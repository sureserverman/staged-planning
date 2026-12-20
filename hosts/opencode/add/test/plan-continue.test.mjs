// plan-continue.ts: with OPENCODE_PLAN_CONTINUE=1, an `experimental.idle` turn end of the
// session driving a plan run (the one whose shell command last wrote the run's state) whose
// owned run is in flight and records no stop admits one synthetic message carrying the reason
// the core classifier returns. Another session, a side chat, is never continued. A recorded stop, a finished run, no run, the cap, an
// interrupted turn, a child session, pending background work, the variable unset, or a missing
// or crashing classifier admits nothing, and the hook never throws. The count survives a
// server restart: it lives in the repo's .claude/.
import { describe, test, beforeEach, afterEach } from "node:test";
import assert from "node:assert/strict";
import { execFileSync } from "node:child_process";
import { chmodSync, existsSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import { call, fire, loadIndex, makePackage, pluginOf, recordingCtx, scratch, SHIPPED } from "./helpers.mjs";

const STATE = join(SHIPPED, "skills/executing-plans/scripts/plan-state.py");
const CLASSIFIER = join(SHIPPED, "hooks/plan_continue_classify.py");
const SID = "ses_main";
const KEYS = ["OPENCODE_PLAN_CONTINUE", "OPENCODE_PLAN_CONTINUE_MAX"];

let op = 0;
function state(repo, verb, rev, payload) {
  execFileSync("python3", [STATE, verb, "--repo", repo, "--expected-revision", String(rev),
                           "--operation-id", `op-${++op}`], { input: JSON.stringify(payload), stdio: ["pipe", "ignore", "pipe"] });
}

/** A git repo whose owned run is at `how`: working (in a task), blocked, finished, or none. */
function repoAt(how = "working") {
  const dir = scratch("repo");
  execFileSync("git", ["init", "-q", "--template=", dir], { stdio: "ignore" });
  writeFileSync(join(dir, ".gitignore"), ".claude/\n");
  writeFileSync(join(dir, "plan.md"), "# Plan\n\n## Stage 1: s\n\n### Task 1.1: t\n- **Status:** [ ]\n");
  if (how === "none") return dir;
  state(dir, "init", 0, { plan: join(dir, "plan.md"), source: "test owner", scope: "plan" });
  state(dir, "transition", 1, { phase: "task", stage: 1, task: "1.1", task_desc: "t" });
  if (how === "blocked") {
    state(dir, "set-blocker", 2, { disposition: "awaiting_owner_decision", prevented_operation: "Task 1.1",
                                   evidence: "test", dependency: "owner", remaining_work: ["Task 1.1"] });
  } else if (how === "finished") {
    state(dir, "finish", 2, { evidence: "test" });
  }
  return dir;
}

const said = (text) => ({ type: "assistant", content: [{ type: "text", text }], finish: "stop" });

/** The `shell` tool's execute.after for a completed command run by `sessionID`. */
const ran = (command, sessionID = SID, status = "completed") => ({
  tool: "shell", sessionID, agent: "build", messageID: "msg_1", id: `call_${++op}`, codemode: false,
  input: { command, description: "run it" }, status, result: { output: "", content: [], metadata: {} },
});
const TRANSITION = `echo '{"phase":"task"}' | python3 ${STATE} transition --repo . --expected-revision 2 --operation-id t1`;
const drive = (rec, sessionID = SID, command = TRANSITION) => fire(rec, "tool.execute.after", ran(command, sessionID));

async function plugin({ repo, pkg = makePackage(), on = "1", max, messages = [said("Task 1.1 is done.")], session, others = {}, driven = true } = {}) {
  if (on === null) delete process.env.OPENCODE_PLAN_CONTINUE; else process.env.OPENCODE_PLAN_CONTINUE = on;
  if (max === undefined) delete process.env.OPENCODE_PLAN_CONTINUE_MAX; else process.env.OPENCODE_PLAN_CONTINUE_MAX = max;
  const { ctx, rec } = recordingCtx({ directory: repo });
  rec.messages[SID] = messages;
  if (session) rec.sessions[SID] = session;
  for (const [id, msgs] of Object.entries(others)) rec.messages[id] = msgs;
  assert.equal(await call(pluginOf(await loadIndex(pkg)).setup, ctx), "ok");
  if (driven) assert.equal(await drive(rec), "ok");
  return rec;
}
const idle = (rec, extra = {}) => fire(rec, "session.experimental.idle", { sessionID: SID, background: [], ...extra });

function expectedReason(repo) {
  const inputs = JSON.parse(execFileSync("python3", [CLASSIFIER, "--inputs"],
                                         { input: JSON.stringify({ cwd: repo, max: "25" }) }));
  const out = JSON.parse(execFileSync("python3", [CLASSIFIER],
    { input: JSON.stringify({ state: inputs.state, last_text: "Task 1.1 is done.", count: 0, max: 25 }) }));
  assert.equal(out.decision, "block", "the fixture run is one the classifier continues");
  return out.reason;
}

describe("plan-continue", () => {
let saved;
beforeEach(() => { saved = Object.fromEntries(KEYS.map((k) => [k, process.env[k]])); });
afterEach(() => { for (const k of KEYS) { if (saved[k] === undefined) delete process.env[k]; else process.env[k] = saved[k]; } });

test("an in-flight run that records no stop: one idle admits one synthetic carrying the classifier's reason", async () => {
  const repo = repoAt("working");
  const rec = await plugin({ repo });
  assert.equal(await idle(rec), "ok");
  assert.equal(rec.synthetics.length, 1, "red if nothing is admitted");
  assert.equal(rec.synthetics[0].sessionID, SID);
  assert.equal(rec.synthetics[0].text, expectedReason(repo));
  assert.equal(rec.synthetics[0].metadata?.source, "plan-continue");
});

for (const how of ["blocked", "finished", "none"]) {
  test(`a ${how === "none" ? "repo with no run" : `${how} run`} admits nothing`, async () => {
    const rec = await plugin({ repo: repoAt(how) });
    assert.equal(await idle(rec), "ok");
    assert.equal(rec.synthetics.length, 0, "red if it admits");
  });
}

test("the variable unset, or set to anything but 1, admits nothing", async () => {
  for (const on of [null, "0", "yes"]) {   // null: unset
    const rec = await plugin({ repo: repoAt("working"), on });
    assert.equal(await idle(rec), "ok");
    assert.equal(rec.synthetics.length, 0, `red if it admits with ${on}`);
  }
});

test("the cap: OPENCODE_PLAN_CONTINUE_MAX continuations, then nothing, and a restart keeps the count", async () => {
  const repo = repoAt("working");
  let rec = await plugin({ repo, max: "2" });
  for (let i = 0; i < 4; i++) assert.equal(await idle(rec), "ok");
  assert.equal(rec.synthetics.length, 2, "red if the cap does not hold");
  rec = await plugin({ repo, max: "2" });            // a server restart: a fresh plugin
  assert.equal(await idle(rec), "ok");
  assert.equal(rec.synthetics.length, 0, "red if a restart resets the count");
  assert.ok(existsSync(join(repo, ".claude")), "the count lives in the repo's .claude/");
});

test("the cap defaults to 25, as on Codex", async () => {
  const rec = await plugin({ repo: repoAt("working") });
  for (let i = 0; i < 27; i++) assert.equal(await idle(rec), "ok");
  assert.equal(rec.synthetics.length, 25);
});

test("an interrupted turn (Esc) admits nothing", async () => {
  const aborted = { type: "assistant", content: [], finish: "error", error: { type: "aborted", message: "Step interrupted" } };
  const rec = await plugin({ repo: repoAt("working"), messages: [said("working"), aborted] });
  assert.equal(await idle(rec), "ok");
  assert.equal(rec.synthetics.length, 0, "red if an interrupt is continued");
});

test("a child session, or a turn waiting on background work, admits nothing", async () => {
  const repo = repoAt("working");
  let rec = await plugin({ repo, session: { id: SID, parentID: "ses_parent", location: { directory: repo } } });
  assert.equal(await idle(rec), "ok");
  assert.equal(rec.synthetics.length, 0, "red if a subagent's session is continued");
  rec = await plugin({ repo });
  assert.equal(await idle(rec, { background: ["job_1"] }), "ok");
  assert.equal(rec.synthetics.length, 0, "red if a wait on background work is continued");
});

test("a missing or crashing classifier admits nothing, and the hook does not throw", async () => {
  const repo = repoAt("working");
  for (const hooks of [{}, { "plan_continue_classify.py": "raise SystemExit(3)\n" },
                       { "plan_continue_classify.py": "print('not json')\n" }]) {
    const rec = await plugin({ repo, pkg: makePackage({ hooks }) });
    assert.equal(await idle(rec), "ok", "red if the hook throws");
    assert.equal(rec.synthetics.length, 0, "red if it admits");
  }
});

test("only the session whose command wrote the run's state is continued: a side chat is not", async () => {
  const repo = repoAt("working");
  const rec = await plugin({ repo, driven: false, others: { ses_chat: [said("I'll look at that next.")] } });
  assert.equal(await fire(rec, "session.experimental.idle", { sessionID: "ses_chat", background: [] }), "ok");
  assert.equal(await idle(rec), "ok");
  assert.equal(rec.synthetics.length, 0, "red if a session that never wrote the run's state is continued");
  assert.equal(await drive(rec), "ok");
  assert.equal(await fire(rec, "session.experimental.idle", { sessionID: "ses_chat", background: [] }), "ok");
  assert.equal(rec.synthetics.length, 0, "red if the side chat is continued once another session drives");
  assert.equal(await idle(rec), "ok");
  assert.equal(rec.synthetics.length, 1, "red if the driving session is not continued");
  assert.equal(rec.synthetics[0].sessionID, SID);
});

test("a successor that accepts the handoff takes the run over, though the predecessor never idles again", async () => {
  const repo = repoAt("working");
  const rec = await plugin({ repo, others: { ses_next: [said("Task 1.1 is done.")] } });   // SID drove, then died
  const accept = `python3 /pkg/skills/executing-plans/scripts/handoff-envelope.py accept --root . --handoff-id h-0123456789abcdef0123`;
  assert.equal(await drive(rec, "ses_next", accept), "ok");
  assert.equal(await fire(rec, "session.experimental.idle", { sessionID: "ses_next", background: [] }), "ok");
  assert.equal(rec.synthetics.length, 1, "red if a dead predecessor's record locks the successor out");
  assert.equal(rec.synthetics[0].sessionID, "ses_next");
  assert.equal(await idle(rec), "ok");
  assert.equal(rec.synthetics.length, 1, "red if the predecessor still drives");
});

test("a read-only or failed plan command, or another tool, does not make a session the driver", async () => {
  const repo = repoAt("working");
  const rec = await plugin({ repo, driven: false });
  for (const ev of [ran(`python3 ${STATE} show --repo .`), ran(TRANSITION, SID, "error"),
                    { ...ran(TRANSITION), tool: "subagent" }, ran("echo plan-state.py is a file name; transition")]) {
    assert.equal(await fire(rec, "tool.execute.after", ev), "ok");
    assert.equal(await idle(rec), "ok");
  }
  assert.equal(rec.synthetics.length, 0, "red if any of these makes the session the driver");
});

test("an idle that reports no background list admits nothing", async () => {
  const rec = await plugin({ repo: repoAt("working") });
  assert.equal(await fire(rec, "session.experimental.idle", { sessionID: SID }), "ok");
  assert.equal(rec.synthetics.length, 0, "red if a missing background list counts as none pending");
});

test("a turn whose last message is not the assistant's (a newer user message) admits nothing", async () => {
  const user = { type: "user", text: "stop for now" };
  const rec = await plugin({ repo: repoAt("working"), messages: [said("working"), user] });
  assert.equal(await idle(rec), "ok");
  assert.equal(rec.synthetics.length, 0, "red if a turn the owner already answered is continued");
});

test("the owner writing while the classifier runs: nothing is admitted over the newer message", async () => {
  const rec = await plugin({ repo: repoAt("working") });
  const turn = said("Task 1.1 is done.");
  let reads = 0;
  Object.defineProperty(rec.messages, SID, { get: () => (++reads === 1 ? [turn] : [turn, { type: "user", text: "wait" }]) });
  assert.equal(await idle(rec), "ok");
  assert.ok(reads >= 2, "the hook reads the session again before admitting");
  assert.equal(rec.synthetics.length, 0, "red if a turn the owner answered meanwhile is continued");
});

test("a count that cannot be stored admits nothing (no loop guard)", async () => {
  const repo = repoAt("working");
  const rec = await plugin({ repo });
  chmodSync(join(repo, ".claude"), 0o500);
  try {
    assert.equal(await idle(rec), "ok");
    assert.equal(rec.synthetics.length, 0, "red if it admits without a stored count");
  } finally {
    chmodSync(join(repo, ".claude"), 0o700);
  }
});

test("a synthetic call that throws is swallowed", async () => {
  const rec = await plugin({ repo: repoAt("working") });
  rec.synthetics.push = () => { throw new Error("server gone"); };
  assert.equal(await idle(rec), "ok", "red if the hook throws");
});
});
