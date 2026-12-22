// dispatch-log.ts: a subagent's dispatch, start and stop reach .claude/dispatch-log.jsonl
// through hooks/dispatch-log.sh, and no hook or listener ever throws — a throw from a tool
// hook would fail the subagent call.
//   dispatch  the `subagent` tool's execute.before (input.agent, input.description)
//   start     a `session.created` event whose data has a parentID
//   stop      the child session's first `session.execution.{succeeded,failed,interrupted}`
//             (a V2 subagent runs in the background: its call returns at once)
import { test } from "node:test";
import assert from "node:assert/strict";
import { existsSync, mkdirSync } from "node:fs";
import { join } from "node:path";
import {
  call, childCreated, childEnded, fire, loadIndex, logLines, makePackage, newRepo, pluginOf, recordingCtx,
  shellCall, subagentCall, until,
} from "./helpers.mjs";

const pkg = makePackage();
const def = pluginOf(await loadIndex(pkg));
const settle = () => new Promise((r) => setTimeout(r, 400));

async function logged(repo, { directory = repo, plugin = def } = {}) {
  const { ctx, rec } = recordingCtx({ directory, project: repo });
  assert.equal(await call(plugin.setup, ctx), "ok");
  return rec;
}

test("one subagent call writes one dispatch, one start and one stop line under the same child id", async () => {
  const repo = newRepo({ plan: true });
  const rec = await logged(repo);
  assert.equal(await fire(rec, "tool.execute.before", subagentCall("code-reviewer", "Stage 1 Tier-2 review")), "ok");
  rec.emit(childCreated("ses_child", { agent: "code-reviewer" }));
  await until(() => logLines(repo).length === 2);
  rec.emit(childEnded("ses_child"));
  await until(() => logLines(repo).length === 3);
  // A later round of the same child, and the call's own early return, add nothing.
  rec.emit(childEnded("ses_child", "failed"));
  assert.equal(await fire(rec, "tool.execute.after", { ...subagentCall(), status: "completed",
    result: { content: "running", metadata: { sessionID: "ses_child", status: "running" } } }), "ok");
  await settle();
  const lines = logLines(repo);
  assert.deepEqual(lines.map((l) => l.event), ["dispatch", "start", "stop"]);
  // The host's script logs the agent as agent_name.
  assert.equal(lines[0].agent_name, "code-reviewer");
  assert.equal(lines[0].description, "Stage 1 Tier-2 review");
  assert.equal(lines[1].agent_id, "ses_child");
  assert.equal(lines[1].agent_type, "code-reviewer");
  assert.equal(lines[2].agent_id, "ses_child");
});

test("each way a child ends is a stop", async () => {
  for (const how of ["failed", "interrupted"]) {
    const repo = newRepo({ plan: true });
    const rec = await logged(repo);
    rec.emit(childCreated(`ses_${how}`));
    await until(() => logLines(repo).length === 1);
    rec.emit(childEnded(`ses_${how}`, how));
    await until(() => logLines(repo).length === 2);
    assert.equal(logLines(repo)[1].agent_id, `ses_${how}`);
  }
});

test("a child that outlives a server restart gets its stop line from the new process", async () => {
  const repo = newRepo({ plan: true });
  const { ctx, rec } = recordingCtx({ directory: repo, project: repo });
  const parents = { ses_old: "ses_parent", ses_top: undefined };
  ctx.session = { ...ctx.session, get: async ({ sessionID }) => {
    if (sessionID === "ses_hangs") return parents.ses_hangs;
    if (!(sessionID in parents)) throw new Error("no such session");
    return { id: sessionID, parentID: parents[sessionID] };
  } };
  assert.equal(await call(def.setup, ctx), "ok");
  parents.ses_hangs = new Promise(() => {});
  // No session.created here: that event went to the process before the restart.
  rec.emit(childEnded("ses_top"));
  rec.emit(childEnded("ses_gone"));
  rec.emit(childEnded("ses_hangs"));
  rec.emit(childEnded("ses_old"));
  await until(() => logLines(repo).length === 1);
  rec.emit(childEnded("ses_old"));
  await settle();
  assert.deepEqual(logLines(repo).map((l) => [l.event, l.agent_id]), [["stop", "ses_old"]]);
});

test("a shell call, a top-level session, and an unknown session's end write nothing", async () => {
  const repo = newRepo({ plan: true });
  const rec = await logged(repo);
  assert.equal(await fire(rec, "tool.execute.before", shellCall("echo hi")), "ok");
  const parent = childCreated("ses_top");
  delete parent.data.parentID;
  rec.emit(parent);
  rec.emit(childEnded("ses_top"));
  rec.emit(childEnded("ses_never_seen"));
  rec.emit({ type: "session.renamed", data: { sessionID: "x" } });
  await settle();
  assert.deepEqual(logLines(repo), []);
});

test("no plan in flight: no log (the script's own inertness)", async () => {
  const repo = newRepo({ plan: false });
  mkdirSync(join(repo, ".claude"), { recursive: true });
  const rec = await logged(repo);
  assert.equal(await fire(rec, "tool.execute.before", subagentCall()), "ok");
  await settle();
  assert.equal(existsSync(join(repo, ".claude", "dispatch-log.jsonl")), false);
});

test("the project directory is the location's project, not a directory below it", async () => {
  const repo = newRepo({ plan: true });
  const sub = join(repo, "sub");
  mkdirSync(sub);
  const rec = await logged(repo, { directory: sub });
  rec.emit(childCreated("ses_w"));
  await until(() => logLines(repo).length === 1);
  assert.deepEqual(logLines(repo).map((l) => l.event), ["start"]);
  assert.equal(existsSync(join(sub, ".claude")), false);
});

test("an unreadable payload writes nothing and never throws, from any hook or event", async () => {
  const repo = newRepo({ plan: true });
  const rec = await logged(repo);
  const circular = { agent: "x", description: "y" };
  circular.self = circular;
  for (const ev of [undefined, null, {}, { tool: "subagent" }, { tool: "subagent", input: null },
                    { tool: "subagent", input: "a string" }, { tool: "subagent", input: { agent: 7 } }]) {
    assert.equal(await fire(rec, "tool.execute.before", ev), "ok", JSON.stringify(ev));
  }
  for (const ev of [undefined, null, 5, {}, { type: "session.created" }, { type: "session.created", data: null },
                    { type: "session.created", data: { parentID: "p" } },
                    { type: "session.created", data: { sessionID: 7, parentID: {} } },
                    { type: "session.execution.succeeded", data: null }]) {
    rec.emit(ev);
  }
  assert.equal(await fire(rec, "tool.execute.before", { tool: "subagent", id: "c", input: circular }), "ok");
  await settle();
  // The circular payload is the one subagent call with a usable shape; nothing else may log.
  assert.ok(logLines(repo).every((l) => l.event === "dispatch"));
  // The listener survived all of it.
  rec.emit(childCreated("ses_after"));
  await until(() => logLines(repo).some((l) => l.event === "start"));
});

test("a context with no location, or no event stream, never throws", async () => {
  for (const ctx of [{}, { location: null, tool: { hook: async () => ({}) } },
                     { location: { directory: 5 }, tool: { hook: async () => ({}) }, event: {} }]) {
    const orig = console.error;
    console.error = () => {};
    try {
      assert.equal(await call(def.setup, ctx), "ok");
    } finally {
      console.error = orig;
    }
  }
});

test("a failing, missing or hanging script still lets the subagent run, at once", async () => {
  const repo = newRepo({ plan: true });
  const failing = pluginOf(await loadIndex(makePackage({ hooks: {
    "dispatch-log.sh": "echo boom >&2\necho garbage\nexit 7\n",
    "proof-guard.sh": "exit 0\n",
  } })));
  const missing = pluginOf(await loadIndex(makePackage({ hooks: null })));
  const hanging = pluginOf(await loadIndex(makePackage({ hooks: { "dispatch-log.sh": "sleep 30\n", "proof-guard.sh": "exit 0\n" } })));
  for (const plugin of [failing, missing, hanging]) {
    const rec = await logged(repo, { plugin });
    const t0 = Date.now();
    assert.equal(await fire(rec, "tool.execute.before", subagentCall()), "ok");
    assert.ok(Date.now() - t0 < 1000, "the subagent call waited on the log");
    rec.emit(childCreated());
    rec.emit(childEnded());
  }
  await settle();
  assert.deepEqual(logLines(repo), []);
});
