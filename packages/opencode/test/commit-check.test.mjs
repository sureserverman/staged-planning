// commit-check.ts: after a shell command, an unproven task commit is added to the result the
// model reads, on a completed and on a failed call; the command's own output stays, and
// everything else, and every error of the adapter's own, adds nothing.
import { test } from "node:test";
import assert from "node:assert/strict";
import { execFileSync } from "node:child_process";
import { mkdirSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import { pathToFileURL } from "node:url";
import { call, fire, loadIndex, makePackage, newRepo, pluginOf, recordingCtx } from "./helpers.mjs";

const PLAN = "# Plan\n\n### Task 1.1: calc\n- **Status:** [ ]\n- **Proof:** required\n- It adds.\n"
  + "- **Test:** `python3 t.py` — it adds (red if it subtracts)\n";

function commit(dir, subject) {
  execFileSync("git", ["-C", dir, "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q", "--allow-empty", "-m", subject]);
}

/** A repo with a plan in flight, already seen once by the check. */
async function running(pkg = makePackage()) {
  const repo = newRepo({ plan: true });
  writeFileSync(join(repo, "plan.md"), PLAN);
  commit(repo, "base");
  const { ctx, rec } = recordingCtx({ directory: repo });
  assert.equal(await call(pluginOf(await loadIndex(pkg)).setup, ctx), "ok");
  await after(rec, "git status");
  return { repo, rec };
}

/** Runs the hook on a finished shell call; resolves to the event as the hook left it. */
async function after(rec, command, over = {}) {
  const ev = { tool: "shell", sessionID: "ses_1", id: "call_1", input: { command }, status: "completed",
               result: { output: { exit: 0 }, content: [{ type: "text", text: "own output" }] }, ...over };
  assert.equal(await fire(rec, "tool.execute.after", ev), "ok");
  return ev;
}

test("an unproven task commit is added to the result, after the command's own output", async () => {
  const { repo, rec } = await running();
  commit(repo, "Stage 1 Task 1.1: calc");
  const ev = await after(rec, "git commit -m x");
  assert.deepEqual(ev.result.content[0], { type: "text", text: "own output" });
  assert.match(ev.result.content[1].text, /NOT PROVEN[\s\S]*Task 1\.1 claim 1: no record/);
  assert.equal(ev.result.content.length, 2);
  assert.equal((await after(rec, "git status")).result.content.length, 1, "told twice for one HEAD");
});

test("a note told before comes back as the script's one line; another session is told in full", async () => {
  const { repo, rec } = await running();
  mkdirSync(join(repo, "proof"));
  writeFileSync(join(repo, "proof", "notes.txt"), "a note\n");
  execFileSync("git", ["-C", repo, "add", "-f", "proof"]);
  const told = async (over) => {
    commit(repo, "Stage 1 green");
    return (await after(rec, "git commit -m x", over)).result.content[1].text;
  };
  const full = /^  - [0-9a-f]{10}: proof\/notes\.txt: not a proof record/m;
  assert.match(await told(), full);
  assert.match(await told(), /^commit check: same 1 note\(s\) as before \([0-9a-f]{10}: proof\/notes\.txt: [^\n]*\)$/);
  assert.match(await told({ sessionID: "ses_child" }), full);
});

test("a failed call carries it at the end of its message", async () => {
  const { repo, rec } = await running();
  commit(repo, "Stage 1 Task 1.1: calc");
  const ev = await after(rec, "git commit -m x && false", { status: "error", result: undefined, error: { message: "exit 1" } });
  assert.match(ev.error.message, /^exit 1\n\ncommit check: NOT PROVEN/);
});

test("a workdir names the repo the command ran in", async () => {
  const { repo } = await running();
  const { ctx, rec } = recordingCtx({ directory: "/" });
  assert.equal(await call(pluginOf(await loadIndex(makePackage())).setup, ctx), "ok");
  commit(repo, "Stage 1 Task 1.1: calc");
  const ev = await after(rec, "git commit -m x", { input: { command: "git commit -m x", workdir: repo } });
  assert.equal(ev.result.content.length, 2);
});

test("another tool, a plain command and a commit naming no task add nothing", async () => {
  const { repo, rec } = await running();
  commit(repo, "notes");
  assert.equal((await after(rec, "git commit -m notes")).result.content.length, 1);
  assert.equal((await after(rec, "ls")).result.content.length, 1);
  commit(repo, "Stage 1 Task 1.1: calc");
  assert.equal((await after(rec, "git commit -m x", { tool: "edit" })).result.content.length, 1);
});

test("it fails open: garbage, a missing script, a hanging script, a malformed event", async () => {
  for (const hooks of [{ "commit-check.sh": 'echo "{not json git"\n' }, null]) {
    const { ctx, rec } = recordingCtx({ directory: "/" });
    assert.equal(await call(pluginOf(await loadIndex(makePackage({ hooks }))).setup, ctx), "ok");
    assert.equal((await after(rec, "git commit -m x")).result.content.length, 1);
  }
  const hanging = makePackage({ hooks: { "commit-check.sh": "sleep 30\n" } });
  const { createCommitCheck } = await import(pathToFileURL(join(hanging, "src", "commit-check.ts")).href);
  const { ctx, rec } = recordingCtx({ directory: "/" });
  await createCommitCheck({ timeoutMs: 300 })(ctx);
  const t0 = Date.now();
  assert.equal((await after(rec, "git commit -m x")).result.content.length, 1);
  assert.ok(Date.now() - t0 < 5000, "the hanging script was waited on past its timeout");
  for (const ev of [undefined, null, {}, { tool: "shell" }, { tool: "shell", input: { command: 7 } },
                    { tool: "shell", input: { command: "git" }, status: "completed" }]) {
    assert.equal(await fire(rec, "tool.execute.after", ev), "ok", JSON.stringify(ev));
  }
});
