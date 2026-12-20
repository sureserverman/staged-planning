// The TUI part: progress-lines.ts, which tui.tsx draws in session.composer.top, and the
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

const WIDE = { groups: [{ name: "plan", done: 3, total: 8, tail: "▶ T2.1 Parse the config" }] };
const cells = (s) => [...s].length;

test("progress lines: a width stretches the bar to fill the line", () => {
  const [line] = lines.progressLines(WIDE, 100);
  assert.equal(cells(line), 100, line);
  // "⚙ plan " + "▐▌" + " 3/8 (38%)" + " ▶ T2.1 Parse the config" is 43 cells, so the bar
  // takes the other 57, filled 3/8 of the way (21 cells).
  assert.match(line, /^⚙ plan ▐█{21}░{36}▌ 3\/8 \(38%\) ▶ T2\.1 Parse the config$/);
});

test("progress lines: a narrow width keeps 10 bar cells and the counts, and cuts the label", () => {
  const doc = { groups: [{ name: "p", done: 3, total: 8, tail: "▶ T2.1 Parse the config" }] };
  const [line] = lines.progressLines(doc, 30);
  assert.equal(cells(line), 30, line);
  assert.match(line, /▐[█░]{10}▌ 3\/8 \(38%\) /);
  assert.ok(line.endsWith("…"), line);
  // Narrower than bar and counts together: the label goes, then the name; the counts stay,
  // and down to "⚙ ▐10 cells▌ 3/8 (38%)" (24 cells) the line still fits.
  for (const w of [27, 25, 24]) {
    const [l] = lines.progressLines(WIDE, w);
    assert.equal(cells(l), w, l);
    assert.match(l, /▐[█░]{10,}▌ 3\/8 \(38%\)$/);
  }
  assert.match(lines.progressLines(WIDE, 24)[0], /^⚙ ▐[█░]{10}▌ 3\/8/);
  // Below that the counts still show, on a line wider than the slot.
  assert.match(lines.progressLines(WIDE, 12)[0], /▐[█░]{10}▌ 3\/8 \(38%\)$/);
  // No width, or a width that is not a number, draws the 20-cell bar.
  assert.match(lines.progressLines(WIDE)[0], /▐█{8}░{12}▌ 3\/8/);
  assert.match(lines.progressLines(WIDE, NaN)[0], /▐█{8}░{12}▌ 3\/8/);
});

test("progress lines: wide characters take two cells each", () => {
  // CJK ideographs and emoji are drawn two cells wide; the line still fills the width.
  const wide = (s) => [...s].reduce((n, c) => n + (/[\u4e00-\u9fff]|\p{Emoji_Presentation}/u.test(c) ? 2 : 1), 0);
  const doc = { groups: [{ name: "计划", done: 1, total: 2, tail: "▶ T1.1 写代码 🚀" }] };
  for (const w of [60, 39, 30]) {
    const [l] = lines.progressLines(doc, w);
    assert.equal(wide(l), w, l);
  }
  // At 39 cells the label has 10 cells: " ▶ T1.1 " and "…" fit, the two-cell 写 does not.
  assert.match(lines.progressLines(doc, 39)[0], / ▶ T1\.1 …$/);
});

test("package exports ./tui", () => {
  const manifest = JSON.parse(readFileSync(join(SHIPPED, "package.json"), "utf8"));
  assert.equal(manifest.exports["./tui"], "./src/tui.tsx");
  assert.ok(existsSync(join(SHIPPED, "src", "tui.tsx")));
  const tui = readFileSync(join(SHIPPED, "src", "tui.tsx"), "utf8");
  assert.match(tui, /from "@opencode\/plugin\/tui"/);
  assert.match(tui, /append: SLOT/);
  assert.match(tui, /const SLOT = "session\.composer\.top"/);
  // No lines, no node: read from the source, since Node cannot render the slot.
  assert.match(tui, /<Show when=\{lines\(\)\.length > 0\}>/);
  // The line spans the slot, and the slot's measured width is what the bar fills.
  assert.match(tui, /<box width="100%" onSizeChange=\{function \(this: any\) \{\s*setWidth\(this\.width\);?\s*\}\}>/);
  assert.match(tui, /progressLines\(doc\(\), width\(\)\)/);
});
