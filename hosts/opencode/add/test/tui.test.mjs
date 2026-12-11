// The TUI part: progress-lines.ts, which tui.tsx draws in prompt.footer.status, and the
// manifest entry OpenCode loads it by. Driven on the shipped package (a fresh build when
// run from the sources), against that package's own renderer.
import { test } from "node:test";
import assert from "node:assert/strict";
import { execFileSync } from "node:child_process";
import { existsSync, mkdirSync, readFileSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import { pathToFileURL } from "node:url";
import { SHIPPED, scratch } from "./helpers.mjs";

const lines = await import(pathToFileURL(join(SHIPPED, "src", "progress-lines.ts")).href);

const PLAN = `# Project Plan: TUI

## Stage 1: Bar

**Goal:** draw the bar.

### Task 1.1: First
- **Status:** [x]
- **Depends on:** none
- **Blocks:** Task 1.2
- **Dispatch:** NO
- **Test:** \`true\`

### Task 1.2: Second
- **Status:** [ ]
- **Depends on:** Task 1.1
- **Blocks:** none
- **Dispatch:** NO
- **Test:** \`true\`

### Stage 1 Gate
- [ ] \`true\`
`;

function git(cwd, ...args) {
  execFileSync("git", ["-c", "user.name=t", "-c", "user.email=t@invalid", "-c", "core.hooksPath=/dev/null", ...args],
               { cwd, stdio: "ignore" });
}

function repoWithRun() {
  const repo = scratch("tui-repo");
  execFileSync("git", ["init", "-q", "--template=", "-b", "run", repo]);
  mkdirSync(join(repo, "docs", "plans"), { recursive: true });
  writeFileSync(join(repo, "docs", "plans", "2026-12-11-tui-plan.md"), PLAN);
  git(repo, "add", "-A");
  git(repo, "commit", "-q", "-m", "plan");
  const ps = join(SHIPPED, "skills", "executing-plans", "scripts", "plan-state.py");
  const steps = [
    ["init", 0, { plan: "docs/plans/2026-12-11-tui-plan.md", source: "test", scope: "plan" }],
    ["transition", 1, { phase: "task", stage: 1, task: "1.2", task_desc: "Second" }],
  ];
  for (const [op, rev, payload] of steps) {
    execFileSync("python3", [ps, op, "--repo", repo, "--expected-revision", String(rev), "--operation-id", op],
                 { input: JSON.stringify(payload), stdio: ["pipe", "ignore", "pipe"] });
  }
  return repo;
}

test("progress lines: a run becomes one line with its counts", async () => {
  const got = await lines.readProgress(repoWithRun(), SHIPPED, 10000);
  assert.equal(got.length, 1, `lines: ${JSON.stringify(got)}`);
  assert.match(got[0], /▐█{10}░{10}▌ 1\/2 \(50%\)/);
  assert.match(got[0], /T1\.2 Second/);
  const two = lines.progressLines({ groups: [{ name: "a", done: 3, total: 4 }, { name: "b", done: 0, total: 2 }] });
  assert.deepEqual(two.map((l) => l.match(/\d+\/\d+ \(\d+%\)/)[0]), ["3/4 (75%)", "0/2 (0%)"]);
});

test("progress lines: no plan gives no lines", async () => {
  const empty = scratch("tui-empty");
  execFileSync("git", ["init", "-q", "--template=", empty]);
  assert.deepEqual(await lines.readProgress(empty, SHIPPED, 10000), []);
  assert.deepEqual(lines.progressLines("not json"), []);
  assert.deepEqual(lines.progressLines({ groups: [] }), []);
  // A plan whose counts disagree draws a full bar rather than throwing in the TUI.
  assert.match(lines.progressLines({ groups: [{ name: "x", done: 5, total: 2 }] })[0], /▐█{20}▌/);
  // A renderer that is missing (or fails) gives no lines rather than an error.
  assert.deepEqual(await lines.readProgress(empty, scratch("no-renderer"), 10000), []);
});

test("package exports ./tui", () => {
  const manifest = JSON.parse(readFileSync(join(SHIPPED, "package.json"), "utf8"));
  assert.equal(manifest.exports["./tui"], "./src/tui.tsx");
  assert.ok(existsSync(join(SHIPPED, "src", "tui.tsx")));
  const tui = readFileSync(join(SHIPPED, "src", "tui.tsx"), "utf8");
  assert.match(tui, /from "@opencode\/plugin\/tui"/);
  assert.match(tui, /append: SLOT/);
  assert.match(tui, /const SLOT = "prompt\.footer\.status"/);
  // No lines, no node: read from the source, since Node cannot render the slot.
  assert.match(tui, /<Show when=\{lines\(\)\.length > 0\}>/);
});
