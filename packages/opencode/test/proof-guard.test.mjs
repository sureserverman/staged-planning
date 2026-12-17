// proof-guard.ts: in a repo that opted into the commit gate with a plan in flight, a shell
// command that would switch the gate off gets `effect: deny` and the script's reason from
// the permission `evaluate` hook; everywhere else, and on any error of its own, the
// decision is left as OpenCode made it. The full command comes from the tool call
// (`execute.before`, matched by its call id); the request's resources are the fallback.
import { test } from "node:test";
import assert from "node:assert/strict";
import { mkdirSync } from "node:fs";
import { join } from "node:path";
import { pathToFileURL } from "node:url";
import { call, fire, HOOKS_KEY, loadIndex, makePackage, newRepo, pluginOf, recordingCtx } from "./helpers.mjs";

const denied = `git config ${HOOKS_KEY} /dev/null`;

async function guarded(repo, pkg = makePackage()) {
  const { ctx, rec } = recordingCtx({ directory: repo });
  assert.equal(await call(pluginOf(await loadIndex(pkg)).setup, ctx), "ok");
  return rec;
}

let n = 0;
/** Runs the shell call through both hooks; resolves to the permission event after them. */
async function shell(rec, command, { workdir, resources = [command], effect = "allow", before = true } = {}) {
  const id = `call_${++n}`;
  if (before) {
    const input = workdir === undefined ? { command, description: "run it" } : { command, description: "run it", workdir };
    assert.equal(await fire(rec, "tool.execute.before",
      { tool: "shell", sessionID: "ses_1", agent: "build", messageID: "msg_1", id, codemode: false, input }), "ok");
  }
  const ev = { sessionID: "ses_1", agent: "build", action: "shell", resources, effect,
               source: { type: "tool", messageID: "msg_1", id } };
  assert.equal(await fire(rec, "permission.evaluate", ev), "ok");
  return ev;
}

test("opted in, plan in flight: a command naming the hooks-path key is denied with the guard's reason", async () => {
  const repo = newRepo({ plan: true, optIn: true });
  const ev = await shell(await guarded(repo), denied, { workdir: repo });
  assert.equal(ev.effect, "deny");
  assert.match(ev.message, /^Denied:/);
});

test("the full command decides, not the scanner's pieces: a compound command is matched whole", async () => {
  const repo = newRepo({ plan: true, optIn: true });
  const rec = await guarded(repo);
  const ev = await shell(rec, `echo ok && ${denied}`, { resources: ["echo ok", "git config *"] });
  assert.equal(ev.effect, "deny");
});

test("with no tool call seen, the request's resources are what is checked", async () => {
  const repo = newRepo({ plan: true, optIn: true });
  const ev = await shell(await guarded(repo), "ignored", { before: false, resources: ["echo hi", "rm .git/hooks/reference-transaction"] });
  assert.equal(ev.effect, "deny");
  const ok = await shell(await guarded(repo), "ignored", { before: false, resources: ["git status"] });
  assert.equal(ok.effect, "allow");
});

test("no workdir: the cwd is the session's directory; a relative workdir resolves against it", async () => {
  const repo = newRepo({ plan: true, optIn: true });
  mkdirSync(join(repo, "sub"));
  const rec = await guarded(repo);
  assert.equal((await shell(rec, denied)).effect, "deny");
  assert.equal((await shell(rec, denied, { workdir: "sub" })).effect, "deny");
  const elsewhere = newRepo({ plan: false });
  assert.equal((await shell(await guarded(elsewhere), denied)).effect, "allow");
});

test("an allowed command keeps the effect OpenCode gave it, ask or allow", async () => {
  const repo = newRepo({ plan: true, optIn: true });
  const rec = await guarded(repo);
  for (const effect of ["allow", "ask"]) {
    const ev = await shell(rec, "git status", { workdir: repo, effect });
    assert.equal(ev.effect, effect);
    assert.equal(ev.message, undefined);
  }
});

test("not opted in, or no plan in flight: the command keeps its effect", async () => {
  for (const opts of [{ plan: true, optIn: false }, { plan: false, optIn: true }]) {
    const repo = newRepo(opts);
    assert.equal((await shell(await guarded(repo), denied, { workdir: repo })).effect, "allow", JSON.stringify(opts));
  }
});

test("another action carrying the same text is not examined", async () => {
  const repo = newRepo({ plan: true, optIn: true });
  const rec = await guarded(repo);
  const ev = { sessionID: "s", action: "edit", resources: [denied], effect: "allow" };
  assert.equal(await fire(rec, "permission.evaluate", ev), "ok");
  assert.equal(ev.effect, "allow");
});

test("it fails open: a script printing garbage, a missing script, a hanging script, a malformed event", async () => {
  const repo = newRepo({ plan: true, optIn: true });
  const garbage = makePackage({ hooks: { "proof-guard.sh": 'echo "{not json"\nexit 0\n', "dispatch-log.sh": "exit 0\n" } });
  for (const pkg of [garbage, makePackage({ hooks: null })]) {
    assert.equal((await shell(await guarded(repo, pkg), denied, { workdir: repo })).effect, "allow");
  }
  const hanging = makePackage({ hooks: { "proof-guard.sh": "sleep 30\n" } });
  const { createProofGuard } = await import(pathToFileURL(join(hanging, "src", "proof-guard.ts")).href);
  const { ctx, rec } = recordingCtx({ directory: repo });
  await createProofGuard({ timeoutMs: 300 })(ctx);
  const t0 = Date.now();
  assert.equal((await shell(rec, denied, { workdir: repo })).effect, "allow");
  assert.ok(Date.now() - t0 < 5000, "the hanging script was waited on past its timeout");
  const good = await guarded(repo);
  for (const ev of [undefined, null, {}, { action: "shell" }, { action: "shell", resources: [7] },
                    { action: "shell", resources: "x", source: { id: 3 } }]) {
    assert.equal(await fire(good, "permission.evaluate", ev), "ok", JSON.stringify(ev));
  }
  for (const ev of [undefined, null, {}, { tool: "shell" }, { tool: "shell", input: { command: 7 } }]) {
    assert.equal(await fire(good, "tool.execute.before", ev), "ok", JSON.stringify(ev));
  }
});
