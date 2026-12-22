#!/usr/bin/env python3
"""Structure suite for the run-dedup rules — run directly (CI convention):

    python3 core/skills/executing-plans/tests/test-run-dedup-contract.py

PROSE contracts, not behavior: the suite asserts each rule is stated in every copy an
author or executor reads (core and every `hosts/*/overrides/` copy), using the shared
negation screening (test-gate-remediation-contract.py's affirms_claim). What it pins:

  1. Preflight's baseline runs once, and never on a proven tree. preflight-checks.md holds
     § Baseline: once, and never on a proven tree: the tree hash is read, a recorded full
     pass naming it is cited (commit, tree hash, count, seconds) and nothing runs; else the
     baseline runs once into a log file, and no second run is made to read the first. The
     trunk's Preflight bullet carries the clause on the same line as its retention marker;
     the calibration paragraph takes a cited pass's recorded seconds; close-out step 1's
     report line names what the next Preflight cites; light-plans.md item 1 and
     master-plans.md steps 1 and 5 cite where they confirm a baseline or run the full
     suite; test-scope-tiers.md names Preflight's baseline among the runs a proven tree
     does not repeat.
  2. A stage that changes no code runs no suite, and none is authored for it.
     test-scope-tiers.md holds § A stage that changes no code: code-free is judged over
     `git diff --name-only`, a path in doubt counts as code, its gate runs the validators,
     the build check and each test that names a changed file and no stage-scope or
     plan-scope command, and a recorded pass stands across code-free commits. The
     *Outside a plan* prose row runs those tests too; § Plan-authoring declaration,
     authoring-checklist.md (Standard and Light, the Light list still twelve),
     light-plan-format.md's kept-invariants row and gate template, and
     plan-document-template.md's regression and plan-scope lines author no suite for such
     a stage. The trunk's passed-tree bullet and preflight-checks.md § Baseline carry the
     code-free clause in every copy.
  3. A master's register gate checks integration, not the suite. master-plan-format.md's
     template offers a check over the modules both plans touch and no cross-plan
     regression line, and states beside it that a register gate names those suites, not
     the full suite: each sub-plan's close-out ran it. authoring-checklist.md's `**Gate:**`
     item and test-scope-tiers.md's master bullet say no register gate check is the
     plan-scope or full-suite command.
  4. A design-handoff step tests what it touched. applying-design-handoff/SKILL.md's
     implementation step 5, in every copy, verifies a step's commit outside a plan by the
     suites of what it touched, never the full suite after each step, runs the full suite
     once after the last slice, points at test-scope-tiers.md § Outside a plan, and proven
     trees, and leaves a plan's tiers in charge when executing-plans drives it.

The failure it guards against: one owner's master plan re-ran the previous sub-plan's full
pass at 5 of 5 boundaries on the same tree hash, and ran its full suite about 38 times
where the rules need about 12.
"""
import importlib.util
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
SKILLS = os.path.dirname(os.path.dirname(HERE))
REPO = os.path.dirname(os.path.dirname(SKILLS))
HELPER = os.path.join(HERE, "test-gate-remediation-contract.py")

TRUNK = "skills/executing-plans/SKILL.md"
PREFLIGHT = "skills/executing-plans/references/preflight-checks.md"
CLOSEOUT = "skills/executing-plans/references/close-out.md"
LIGHTPLANS = "skills/executing-plans/references/light-plans.md"
MASTERPLANS = "skills/executing-plans/references/master-plans.md"
TIERS = "skills/planning-projects/references/test-scope-tiers.md"
STAGEGATE = "skills/executing-plans/references/stage-gate.md"
PLANTRUNK = "skills/planning-projects/SKILL.md"

spec = importlib.util.spec_from_file_location("_gate_contract", HELPER)
_helper = importlib.util.module_from_spec(spec)
spec.loader.exec_module(_helper)
affirms_claim = _helper.affirms_claim

FAILED = []


def check(name, ok, detail=""):
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else f" — {detail}"))
    if not ok:
        FAILED.append(name)


def ws(pattern):
    """Every space may be any whitespace run: the references are hard-wrapped."""
    return re.sub(r" ", r"\\s+", pattern)


def flat(text):
    return " ".join(text.split())


def read(path):
    if path.endswith(TRUNK):
        return _helper.trunk_text(path)
    with open(path, encoding="utf-8") as fh:
        return fh.read()


# Slices whose end anchor matched nothing. A fall-through fails OPEN — the assertions keep
# naming their site while reading whatever text follows — so each one is a FAIL of its own.
FELL_THROUGH = []


def section(text, start_pat, end_pat, to_eof=False):
    """The text from start_pat up to end_pat. Only a slice declared `to_eof` may run to the end."""
    m = re.search(start_pat, text, re.M)
    if not m:
        return ""
    rest = text[m.start():]
    e = re.search(end_pat, rest[1:], re.M)
    if e:
        return rest[: e.start() + 1]
    if not to_eof:
        FELL_THROUGH.append(f"{start_pat} (end {end_pat})")
    return rest


def item(text, number, head_pat, end_pat=r"^(?:\d+[a-z]?\. |#)", to_eof=False):
    """A numbered list item `N. <head>` up to the next item at the same depth or a heading."""
    return section(text, rf"^{number}\. {head_pat}", end_pat, to_eof)


def copies(rel):
    """The core file under core/ and every host override of it, as (label, path)."""
    out = [("core/" + rel, os.path.join(REPO, "core", rel))]
    hosts = os.path.join(REPO, "hosts")
    for host in sorted(os.listdir(hosts)):
        p = os.path.join(hosts, host, "overrides", rel)
        if os.path.isfile(p):
            out.append((f"hosts/{host}/overrides/{rel}", p))
    return out


BASELINE_HEAD = r"^## Baseline: once, and never on a proven tree\s*$"
BASELINE_REF = ws(r"§ Baseline: once, and never on a proven tree")
TREE_CMD = "git rev-parse HEAD^{tree}"
CITE_NOTHING = ws(r"cite it and run nothing")
CITATION_FIELDS = ws(r"the commit, the tree hash, the count and the seconds")
RUN_ONCE = ws(r"run the baseline once")
LOG_FILE = ws(r"log file")
SECOND_RUN = ws(r"A second run to read the first one's output is never made")
MEASURED = ws(r"Measured on one owner's")
CODEFREE_HEAD = r"^## A stage that changes no code\s*$"
CODEFREE_REF = ws(r"§ A stage that changes no code")
CODE_FREE_WORDS = r"changes no code|no task changes code"
NAMES_FILE = ws(r"each test that names a changed file")
CHECKLIST = "skills/planning-projects/references/authoring-checklist.md"
MASTERFORMAT = "skills/planning-projects/references/master-plan-format.md"
DESIGN = "skills/applying-design-handoff/SKILL.md"
# Built from parts so this file never matches a sweep for the retired template line.
OLD_TEMPLATE_LINE = "Cross-plan " + "regression check"
MASTER_RULE = "not the full suite: each sub-plan" + "'s close-out ran it"
LIGHTFORMAT = "skills/planning-projects/references/light-plan-format.md"
TEMPLATE = "skills/planning-projects/references/plan-document-template.md"


def main():
    # 1. preflight-checks.md § Baseline.
    for label, path in copies(PREFLIGHT):
        sec = section(read(path), BASELINE_HEAD, r"^## ")
        f = flat(sec)
        check(f"{label}: the baseline is cited on a proven tree",
              bool(sec) and TREE_CMD in sec and affirms_claim(sec, CITE_NOTHING)
              and re.search(CITATION_FIELDS, sec) is not None,
              "no § Baseline citing a recorded pass on this tree hash with its four fields")
        check(f"{label}: the baseline runs once",
              bool(sec) and affirms_claim(sec, RUN_ONCE) and re.search(LOG_FILE, sec) is not None
              and re.search(SECOND_RUN, sec) is not None,
              "§ Baseline does not run it once into a log file and forbid the second run")
        check(f"{label}: § Baseline says where a recorded pass is found",
              "`**Full pass:**`" in f and "gh run list" in f,
              "§ Baseline does not say where to look for a recorded pass")
        check(f"{label}: § Baseline gives its measured reason",
              re.search(MEASURED, sec) is not None and "5 of 5" in f,
              "no measured reason in § Baseline")

    # The trunk's Preflight bullet, and the calibration paragraph.
    for label, path in copies(TRUNK):
        text = read(path)
        lines = [ln for ln in text.splitlines() if ln.startswith("- Baseline test suite passes")]
        check(f"{label}: the Preflight bullet runs the baseline once or cites a recorded pass",
              len(lines) == 1
              and "run once, or cited unrun when a recorded pass names this tree hash" in lines[0],
              f"bullet lines: {lines}")
        cal = flat(section(text, r"^### Calibration re-check", r"^### "))
        check(f"{label}: the calibration timing may come from a cited pass",
              "time the stage-scope command at the baseline run" in cal
              and "cited pass" in cal,
              "the calibration paragraph does not take a cited pass's recorded seconds")

    # close-out.md step 1.
    for label, path in copies(CLOSEOUT):
        step = item(read(path), 1, r"Run the plan's \*\*sole plan-scope pass\*\*")
        check(f"{label}: the plan-scope pass's report line names commit, tree hash, count and seconds",
              re.search(ws(r"report line names the commit, its tree hash"), step) is not None
              and "the count and the seconds" in flat(step) and re.search(BASELINE_REF, step) is not None,
              "close-out step 1 does not name what the next Preflight cites")
        check(f"{label}: the plan-scope pass is recorded where the next Preflight reads it",
              "`**Full pass:**`" in flat(step) and "closing note" in flat(step),
              "close-out step 1 names no durable home for the pass")
        check(f"{label}: close-out cites a pass across code-free commits",
              "When only code-free commits followed a recorded full pass, cite it" in flat(step),
              "close-out step 1 runs the plan-scope pass with no code-free citation")
        # Catches: a master's last sub-plan running a full pass the master close-out
        # repeats over the same code plus the bump.
        check(f"{label}: the last sub-plan defers its plan-scope pass to the master",
              "On the last sub-plan of a master" in flat(step) and "skip this pass:" in flat(step)
              and "the one full pass" in flat(step),
              "close-out step 1 does not defer the last sub-plan's pass")

    # light-plans.md item 1.
    for label, path in copies(LIGHTPLANS):
        step = item(read(path), 1, r"\*\*Preflight is git-bootstrap")
        check(f"{label}: a light plan's baseline is cited or run once",
              "recorded pass" in flat(step) and re.search(BASELINE_REF, step) is not None,
              "light-plans item 1 does not carry the citation rule")

    # master-plans.md steps 1 and 5.
    for label, path in copies(MASTERPLANS):
        text = read(path)
        s1 = item(text, 1, r"\*\*Order by the register graph")
        # Step 5 is the file's last item in some host copies.
        s5 = item(text, 5, r"\*\*Master close-out", to_eof=True)
        check(f"{label}: a sub-plan's Preflight cites the previous sub-plan's pass",
              "previous sub-plan's plan-scope pass" in flat(s1)
              and "or only code-free commits since" in flat(s1)
              and re.search(BASELINE_REF, s1) is not None,
              "master-plans step 1 does not cite the previous pass")
        check(f"{label}: the master close-out's full suite is cited on a proven tree",
              "recorded pass" in flat(s5),
              "master-plans step 5 runs the full suite with no citation clause")
        s4 = item(text, 4, r"\*\*Version bumps are deferred")
        check(f"{label}: the last sub-plan defers its plan-scope pass to the master",
              "except the last sub-plan's" in flat(s4)
              and "the one full pass" in flat(s5) and "after the bumps" in flat(s5),
              "master-plans steps 4-5 do not defer the last sub-plan's pass")

    # The final gate's device suite and the planner's final-gate rule: the same exception.
    for label, path in copies(STAGEGATE):
        sec = flat(section(read(path), r"^## Platform stage-verify hook", r"^## "))
        check(f"{label}: the stage-verify hook defers a master's last sub-plan's full suite",
              "master's last sub-plan" in sec, sec[:200])
    for label, path in copies(PLANTRUNK):
        lines = [ln for ln in read(path).splitlines() if ln.startswith("- **Regressions**: Scoped")]
        check(f"{label}: the planner's final gate defers a master's last sub-plan's pass",
              len(lines) == 1 and "master's last sub-plan" in lines[0], f"{lines}")
    # Hosts with no handoff envelope have no `accept` to wait for.
    for label, path in copies(MASTERPLANS):
        if "/opencode/" in label:
            s5 = flat(item(read(path), 5, r"\*\*Master close-out", to_eof=True))
            check(f"{label}: step 5 names no envelope accept on a host that ships none",
                  "handoff has been accepted" not in s5 and "has resumed" in s5, s5[:200])

    # test-scope-tiers.md § Outside a plan, and proven trees.
    for label, path in copies(TIERS):
        sec = section(read(path), r"^## Outside a plan, and proven trees", r"^## ")
        check(f"{label}: a proven tree takes no Preflight baseline",
              "no Preflight baseline" in flat(sec) and re.search(BASELINE_REF, sec) is not None,
              "§ Outside a plan does not name Preflight's baseline")

    # 2. A stage that changes no code.
    for label, path in copies(TIERS):
        text = read(path)
        sec = section(text, CODEFREE_HEAD, r"^## ")
        f = flat(sec)
        check(f"{label}: a code-free stage runs no suite",
              bool(sec) and "git diff --name-only" in sec
              and "A path in doubt counts as code" in f
              and re.search(NAMES_FILE, sec) is not None
              and "It runs no stage-scope or plan-scope command" in f
              and affirms_claim(sec, ws(r"A recorded full pass stands across code-free commits"))
              and re.search(MEASURED, sec) is not None,
              "no § A stage that changes no code with its predicate, its gate and its citation")
        row = [ln for ln in section(text, r"^## Outside a plan, and proven trees", r"^## ").splitlines()
               if ln.startswith("| Prose or docs only")]
        check(f"{label}: the prose row runs each test that names a changed file",
              len(row) == 1 and "each test that names a changed file" in row[0], f"row: {row}")
        rail = flat(item(section(text, r"^## Guard rails", r"^## "), 1, r"\*\*Cost activation"))
        check(f"{label}: the cheap-suite default excepts a stage that changes no code",
              "except the gate of a stage that changes no code" in rail,
              "guard rail 1 still runs the full suite at every gate of a cheap-suite project")
        decl = flat(section(text, r"^## Plan-authoring declaration", r"^## "))
        check(f"{label}: no regression check is authored for a code-free stage",
              "carries no baseline and no regression check" in decl,
              "§ Plan-authoring declaration still authors a suite for a code-free stage")
    for label, path in copies(CHECKLIST):
        text = read(path)
        std = section(text, r"^## Checklist — Standard plans", r"^## ")
        light = section(text, r"^## Checklist — Light plans", r"^## |^\*\*Why")
        std_items = [ln for ln in std.splitlines()
                     if ln.startswith("- [ ] A stage whose tasks change no code carries no regression check")]
        light_items = [ln for ln in light.splitlines() if "full existing test suite passes" in ln]
        n_light = len([ln for ln in light.splitlines() if ln.startswith("- [ ] ")])
        check(f"{label}: no regression check is authored for a code-free stage (checklists)",
              len(std_items) == 1 and re.search(CODEFREE_REF, std_items[0]) is not None
              and len(light_items) == 1 and re.search(CODEFREE_REF, light_items[0]) is not None
              and n_light == 12,
              f"standard {std_items}, light {light_items}, light items {n_light}")
    for label, path in copies(LIGHTFORMAT):
        text = read(path)
        row = [ln for ln in text.splitlines() if ln.startswith("| A single **Stage 1 Gate**")]
        gate = section(text, r"^### Stage 1 Gate", r"^```")
        check(f"{label}: the light format authors no suite for a code-free plan",
              len(row) == 1 and re.search(CODEFREE_REF, row[0]) is not None
              and re.search(CODEFREE_REF, gate) is not None,
              f"row {row}; gate template carries the clause: {bool(re.search(CODEFREE_REF, gate))}")
    for label, path in copies(TEMPLATE):
        lines = read(path).splitlines()
        reg = [ln for ln in lines if ln.startswith("- [ ] [No regressions in touched scope")]
        full = [ln for ln in lines if ln.startswith("- [ ] [Full clean test pass")]
        check(f"{label}: the template's suite lines are skipped for a stage that changes no code",
              len(reg) == 1 and re.search(CODE_FREE_WORDS, reg[0]) is not None
              and len(full) == 1 and re.search(CODE_FREE_WORDS, full[0]) is not None,
              f"regression {reg}; plan-scope {full}")
    for label, path in copies(TRUNK):
        text = read(path)
        f = flat(text)
        check(f"{label}: a passed tree stands across code-free commits",
              "Never re-run a passed tree" in f
              and "nor one only code-free commits followed (`test-scope-tiers.md` § *A stage that "
                  "changes no code*)" in f,
              "the trunk's passed-tree bullet has no code-free clause")
        gate = [ln for ln in text.splitlines() if ln.startswith("- **The final stage's gate runs at plan-scope**")]
        regress = [ln for ln in text.splitlines() if ln.startswith("- **Regressions check runs at stage-scope")]
        closeout = flat(section(text, r"^## Phase Close-out", r"^## "))
        # Catches: a trunk whose final-gate or close-out line still sends a master's
        # last sub-plan through the full pass the master close-out repeats.
        check(f"{label}: the trunk's full-pass lines defer the last sub-plan's pass",
              len(gate) == 1 and "master's last sub-plan" in gate[0]
              and "master's last sub-plan" in closeout,
              f"gate line: {gate[:1]}")
        check(f"{label}: the trunk's full-pass lines cite across code-free commits",
              len(gate) == 1 and "cited when only code-free commits followed a recorded pass" in gate[0]
              and len(regress) == 1 and "none for a stage that changes no code" in regress[0]
              and "cited when only code-free commits followed a recorded pass" in closeout,
              f"final-gate {gate}; regressions {regress}")
    for label, path in copies(PREFLIGHT):
        sec = flat(section(read(path), BASELINE_HEAD, r"^## "))
        check(f"{label}: the baseline citation holds across code-free commits",
              "only code-free commits followed the recorded pass" in sec
              and "both commits and the name-only diff" in sec
              and "A stage that changes no code" in sec,
              "§ Baseline does not carry the citation across code-free commits")

    # 3. A master's register gate.
    for label, path in copies(MASTERFORMAT):
        text = read(path)
        f = flat(text)
        check(f"{label}: a master gate is not the full suite",
              OLD_TEMPLATE_LINE not in text and MASTER_RULE in f
              and "the suites of the modules the sub-plans share" in f,
              "the template still offers the suite, or the rule beside it is missing")
    for label, path in copies(CHECKLIST):
        items = [ln for ln in read(path).splitlines()
                 if ln.startswith("- [ ] Every register entry ends with a `**Gate:**` block")]
        check(f"{label}: a master gate is not the full suite (checklist)",
              len(items) == 1 and "no check there is the plan-scope or full-suite command" in items[0],
              f"items: {items}")
    for label, path in copies(TIERS):
        rel = flat(section(read(path), r"^## Relationship to the other formats", r"^## ", to_eof=True))
        m = re.search(r"\*\*Master plans\*\*.*?(?= - \*\*|$)", rel)
        check(f"{label}: a master gate is not the full suite (test-scope tiers)",
              m is not None and "writes no full-suite check into a register gate" in m.group(0),
              "the master bullet does not bar a full-suite register gate check")

    # 4. A design-handoff step.
    for label, path in copies(DESIGN):
        step = flat(item(read(path), 5, r"\*\*Verify it builds\*\*", end_pat=r"^\s*$"))
        check(f"{label}: a design step tests what it touched",
              "the suites of what it touched" in step
              and "never the full suite after each step" in step
              and "once, after the last slice has landed" in step
              and "§ Outside a plan, and proven trees" in step
              and "the plan's tiers govern" in step,
              f"step 5: {step[:300]}")

    check("every slice found its end anchor", not FELL_THROUGH, f"fell through: {FELL_THROUGH}")

    print()
    if FAILED:
        print(f"{len(FAILED)} check(s) failed:")
        for name in FAILED:
            print("  - " + name)
        return 1
    print("all checks passed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
