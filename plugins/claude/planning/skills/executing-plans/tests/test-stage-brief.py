#!/usr/bin/env python3
"""Fixture suite for stage-brief.py — run directly:

    python3 core/skills/executing-plans/tests/test-stage-brief.py

WHAT THIS SUITE IS REALLY GUARDING. The skeleton stage-brief.py writes and the
check the git hook runs (plan-flip-audit's demo_problems / premise_problems) are
two halves of one contract. If they drift, an evaluator that fills the report in
exactly as told is refused at `Stage N green` — or a report that skips an Outcome
is let through. So every case here fills a generated skeleton the way the brief
says, and asks the hook's own check.
"""
import importlib.util
import itertools
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
SCRIPT = HERE.parent / "scripts" / "stage-brief.py"
spec = importlib.util.spec_from_file_location("pfa", HERE.parent / "scripts" / "plan-flip-audit.py")
PFA = importlib.util.module_from_spec(spec)
spec.loader.exec_module(PFA)

passed = failed = 0


def ok(msg):
    global passed
    passed += 1
    print(f"  ok    {msg}")


def bad(msg, detail=""):
    global failed
    failed += 1
    print(f"  FAIL  {msg}")
    if detail:
        print("        | " + str(detail)[:600].replace("\n", "\n        | "))


PLAN = """# Plan

## Stage 2: share

**Goal:** A user can share a cleaned copy from any app.
**Outcomes:** *(added at execution, 2026-10-05)* the user, via another app's share sheet
- Works: the chooser opens with a cleaned copy another app can read.
- A file that is too large → the user sees "file too large" and nothing is shared.
**Risk:** MEDIUM — depends on the sending app's grant.

### Task 2.1: share target
- **Status:** [ ]
- Cleans the shared file.
- **Test:** `true` — it cleans (red if it does not)

## Stage 3: none

**Goal:** Internal refactor.
**Risk:** LOW — nothing user-facing.
"""


def run(*args, repo):
    return subprocess.run([sys.executable, str(SCRIPT), *args, "--repo", str(repo)],
                          capture_output=True, text=True)


def fill_empty(report, verdict="holds", evidence="$ probe.sh share ... -> readable, 0 GPS tags"):
    """fill(), touching only the sections whose Verdict is still empty."""
    out, skip = [], False
    for line in report.splitlines():
        if line.startswith("## Outcome"):
            skip = False
        if line.startswith("Verdict:"):
            skip = bool(line[len("Verdict:"):].strip())
            if not skip:
                line = f"Verdict: {verdict}"
        out.append(line)
        if line.startswith("Evidence:") and not skip:
            out.append(evidence)
    return "\n".join(out) + "\n"


def fill(report, verdict="holds", evidence="$ probe.sh share ... -> readable, 0 GPS tags"):
    out = []
    for line in report.splitlines():
        if line.startswith("Verdict:"):
            line = f"Verdict: {verdict}"
        out.append(line)
        if line.startswith("Evidence:"):
            out.append(evidence)
    return "\n".join(out) + "\n"


print("stage-brief.py")
tmp = Path(tempfile.mkdtemp(prefix="stage-brief-"))
plan = tmp / "2026-10-05-x-plan.md"
plan.write_text(PLAN)
repo = tmp / "repo"
repo.mkdir()
(repo / "settings.gradle.kts").write_text("")
outcomes = PFA.stage_outcomes(PLAN, 2)
base = repo / "proof" / plan.stem / "stage-2"
last = repo / "proof" / plan.stem / "stage-3"

# The Outcomes the hook will hold the report to, with the derivation note stripped.
if outcomes == ["Works: the chooser opens with a cleaned copy another app can read.",
                "A file that is too large → the user sees \"file too large\" and nothing is shared."]:
    ok("stage_outcomes reads the bullets, not the note or the who-line")
else:
    bad("stage_outcomes", outcomes)

r = run("demo", "--plan", str(plan), "--stage", "3", repo=repo)
report = (last / "demo.md").read_text() if (last / "demo.md").is_file() else ""
if r.returncode == 0 and report:
    ok("demo at the last stage writes the report skeleton, though that stage has no Outcomes")
else:
    bad("demo must write the skeleton", r.stderr)

# Catches: an evaluator told to dispatch "exactly as printed" that gets no background-work rules.
if ("by its own completion" in r.stdout and "finished or been stopped" in r.stdout):
    ok("the printed brief carries both background-work rules")
else:
    bad("the printed brief must carry both background-work rules", r.stdout[-300:])

# Catches: a skeleton the hook rejects even when filled in exactly as told.
probs = PFA.demo_problems(fill(report), outcomes)
if not probs:
    ok("the skeleton, filled in as the brief says, passes the hook's check")
else:
    bad("a correctly filled skeleton must pass", probs)

# Catches: an Outcome dropped from the report.
dropped = "\n".join(l for l in fill(report).split("## Outcome 2")[0].splitlines()) + "\n"
if any("Outcome 2: no section" in x for x in PFA.demo_problems(dropped, outcomes)):
    ok("a report missing an Outcome's section does not pass")
else:
    bad("a dropped Outcome must be reported", PFA.demo_problems(dropped, outcomes))

# Catches: the brief's who-line carrying the plan's derivation note.
if "added at execution" not in r.stdout:
    ok("the brief's who-line has the derivation note stripped")
else:
    bad("note leaked into the brief")

# Catches: an unfilled skeleton passing.
if PFA.demo_problems(report, outcomes):
    ok("the untouched skeleton does not pass")
else:
    bad("an empty report must not pass")

# Catches: the brief not carrying the plan's Outcomes word for word, or offering a fallback.
brief = r.stdout
if all(o in brief for o in outcomes) and "do not substitute a test" in brief and "probe app" in brief:
    ok("the brief quotes every Outcome, forbids a test stand-in, and sends Android to a probe app")
else:
    bad("brief content", brief[:800])

# Catches: a brief that names one host's install path or one sibling plugin. The probe
# is found by discovery: an installed stage-verify skill whose description matches.
if "~/." not in brief and "android-" not in brief and "stage-verify skill" in brief:
    ok("the brief finds the probe by discovery, naming no install path or sibling plugin")
else:
    bad("host path in the brief", brief[:800])

# Catches: an existing report overwritten (an evaluator's results lost).
last.mkdir(parents=True, exist_ok=True)
(last / "demo.md").write_text("KEEP")
run("demo", "--plan", str(plan), "--stage", "3", repo=repo)
if (last / "demo.md").read_text() == "KEEP":
    ok("an existing report is never overwritten")
else:
    bad("demo overwrote an existing report")

r = run("premise", "--plan", str(plan), "--stage", "2", repo=repo)
prem = (base / "premise.md").read_text() if (base / "premise.md").is_file() else ""
if r.returncode == 0 and "Risk: MEDIUM" in prem and all(o in prem for o in outcomes):
    ok("premise writes a worksheet carrying the Goal, Risk and Outcomes")
else:
    bad("premise worksheet", r.stderr + prem[:400])

if PFA.premise_problems(prem):
    ok("the blank worksheet does not pass")
else:
    bad("a blank worksheet must not pass")

filled = prem.replace("Assumption: ", "Assumption: other apps grant read access when sharing") \
             .replace("Checked: ", "Checked: `probe.sh share ... --no-grant` and with a grant") \
             .replace("Result: ", "Result: with a grant the share target reads it") \
             .replace("Verdict: ", "Verdict: not checkable here — no device attached")
if not PFA.premise_problems(filled):
    ok("a filled worksheet passes, 'not checkable here — <why>' included")
else:
    bad("a filled worksheet must pass", PFA.premise_problems(filled))

# Catches: an empty worksheet, and "not checkable here" with no reason.
if PFA.premise_problems("# nothing here\n"):
    ok("a worksheet with no premise entry does not pass")
else:
    bad("an empty worksheet must not pass")
noreason = filled.replace("Verdict: not checkable here — no device attached", "Verdict: not checkable here")
if PFA.premise_problems(noreason):
    ok("'not checkable here' without a reason does not pass")
else:
    bad("a bare 'not checkable here' must not pass")

# Catches: an unchecked premise not reaching the demo brief.
(base / "premise.md").write_text(filled)
(last / "demo.md").unlink()
r = run("demo", "--plan", str(plan), "--stage", "3", repo=repo)
if "Premises not checked yet: other apps grant read access when sharing" in r.stdout:
    ok("a premise not checkable at Step 3.0 is handed to the demo")
else:
    bad("unchecked premises must reach the brief", r.stdout[:600])

# Catches: a brief for a plan with nothing to demo.
bare = tmp / "2026-10-05-bare-plan.md"
bare.write_text(PLAN.split("## Stage 2")[0] + "## Stage 3: none\n\n**Goal:** g\n**Risk:** LOW\n")
r = run("demo", "--plan", str(bare), "--stage", "3", repo=repo)
if r.returncode == 2 and "no **Outcomes:**" in r.stderr:
    ok("a plan without Outcomes gets no brief, and is told to derive them")
else:
    bad("no-Outcomes plan", (r.returncode, r.stderr))

# Outcome drift: the worksheet's Outcomes against the plan's, owner words on a bullet.
recorded = "Outcomes:\n- Works: a.\n- B fails → c.\n\n## Premise 1\n"
plan_reworded = ("## Stage 2: s\n\n**Goal:** g\n**Outcomes:** u\n- Works: a.\n"
                 "- B fails → d. *(amended 2026-10-06 — owner, 2026-10-06: \"say d\")*\n**Risk:** LOW\n")
plan_silent = plan_reworded.replace(' *(amended 2026-10-06 — owner, 2026-10-06: \"say d\")*', "")
if not PFA.outcome_drift_problems(recorded, plan_reworded, 2) and PFA.outcome_drift_problems(recorded, plan_silent, 2):
    ok("a reworded Outcome stands with the owner's words on its own bullet, not without them")
else:
    bad("bullet-level owner note", (PFA.outcome_drift_problems(recorded, plan_reworded, 2),
                                    PFA.outcome_drift_problems(recorded, plan_silent, 2)))

# Platform: a repo that is not Android does not get Android instructions.
web = tmp / "web"
web.mkdir()
(web / "package.json").write_text('{"scripts": {"dev": "vite"}}')
r = run("demo", "--plan", str(plan), "--stage", "3", repo=web)
if "Web app." in r.stdout and "probe app" not in r.stdout:
    ok("a web project gets browser instructions, not the Android probe")
else:
    bad("platform detection", r.stdout[-600:])

# Catches: a demo brief carrying the stage goal alone. The evaluator is briefed with the
# plan goal, the stage goal and the gate criteria (and a sub-plan's master register Goal),
# or a stage that meets its own goal while the plan's falls short passes unseen.
SUBDIR = tmp / "sub"
SUBDIR.mkdir()
(SUBDIR / "2026-10-05-m-master-plan.md").write_text(
    "# Master Plan: M\n\n## Sub-plans\n\n### Sub-plan 1: S\n- **Status:** [ ]\n"
    "- **Plan:** ./2026-10-05-m-sub-01-s-plan.md\n- **Goal:** MASTERGOAL every copy is clean.\n"
    "- **Depends on:** none\n")
sub = SUBDIR / "2026-10-05-m-sub-01-s-plan.md"
sub.write_text("# Project Plan: PLANTITLE cleaning\nMaster: ./2026-10-05-m-master-plan.md\n\n"
               + PLAN + "\n### Stage 3 Gate\n"
                              "- [ ] **(goal)** `PLANGOAL check every copy`\n"
                              "- [ ] GATECRIT the share target is registered\n")
r = run("demo", "--plan", str(sub), "--stage", "3", repo=web)
need = ["PLANTITLE", "PLANGOAL", "GATECRIT", "MASTERGOAL", "share a cleaned copy"]
missing_bits = [x for x in need if x not in r.stdout]
if r.returncode == 0 and not missing_bits:
    ok("the demo brief carries the plan goal, the master Goal, the stage goal and the gate criteria")
else:
    bad("brief lacks " + ", ".join(missing_bits), r.stdout[-700:] + r.stderr)
if "falls short of the plan goal" in r.stdout:
    ok("the brief makes a stage short of the plan goal Blocking")
else:
    bad("the brief must name the plan-goal Blocking case", r.stdout[-400:])


# ---- The parsers the git hook trusts: every shape a plan or report can take -------
print("\nparsers")


def expect(cond, msg, detail=""):
    (ok if cond else (lambda m: bad(m, detail)))(msg)


def plan_with(block, stage="2"):
    return f"## Stage {stage}: s\n\n**Goal:** g\n{block}\n**Risk:** LOW — none.\n\n### Task {stage}.1: t\n"


# Catches: numbered Outcomes read as none, which skips the gate.
got = PFA.stage_outcomes(plan_with("**Outcomes:** the user\n1. Works: a.\n2) B fails → c."), 2)
expect(got == ["Works: a.", "B fails → c."], "numbered Outcomes are read", got)

# Catches: a note line between the field and its bullets ending the field.
got = PFA.stage_outcomes(plan_with("**Outcomes:** the user\n*(amended 2026-10-06 — owner, 2026-10-06: \"x\")*\n- Works: a."), 2)
expect(got == ["Works: a."], "a note line before the bullets does not end the field", got)

# Catches: a wrapped bullet cut to its first line, so its failure path goes unquoted.
got = PFA.stage_outcomes(plan_with("**Outcomes:** the user\n- Works: a, and when b fails\n  the user sees c.\n- D."), 2)
expect(got == ["Works: a, and when b fails the user sees c.", "D."], "a wrapped bullet keeps its continuation", got)

# Catches: a who-line wrapped before the bullets ending the field, so every Outcome is dropped.
f = PFA.stage_fields(plan_with("**Outcomes:** the author, the owner,\nand the executor.\n- Works: a.\n- B."), 2)
expect(f["outcomes"]["items"] == ["Works: a.", "B."]
       and f["outcomes"]["text"] == "the author, the owner, and the executor."
       and f["goal"]["text"] == "g",
       "a wrapped field line joins the field's text and keeps its bullets", f.get("outcomes"))

# Catches: "Stage 02" naming no stage.
got = PFA.stage_outcomes(plan_with("**Outcomes:** u\n- Works: a.", stage="2"), "02")
expect(got == ["Works: a."], "a zero-padded stage number names the same stage", got)

# Catches: an Outcomes field with no bullets read as a stage without Outcomes.
expect(PFA.has_outcomes_field(plan_with("**Outcomes:** the user sees x"), 2)
       and not PFA.has_outcomes_field(plan_with(""), 2),
       "an Outcomes field is seen even when no bullet parses")

good = "## Outcome 1\n> Works: a.\nVerdict: holds\nEvidence:\n$ run x -> saw the copy, readable\n"
expect(not PFA.demo_problems(good, ["Works: a."]), "a well-formed demo section passes",
       PFA.demo_problems(good, ["Works: a."]))

# Catches: a `>` line in the evidence joining the quote.
quoted_log = good + "> 2026 log: share accepted\n"
expect(not PFA.demo_problems(quoted_log, ["Works: a."]), "a `>` line in the evidence is not part of the quote",
       PFA.demo_problems(quoted_log, ["Works: a."]))

# Catches: a pasted second Verdict deciding, and a qualified verdict read as holds.
two = "## Outcome 1\n> Works: a.\nVerdict: \nEvidence:\n$ run x -> crashed on start\nVerdict: holds\n"
expect(PFA.demo_problems(two, ["Works: a."]), "only the first Verdict counts")
for v in ("holds only on the happy path", "holdsn't", "holds, but the second path crashes",
          "holds. Not on device B"):
    rep = good.replace("Verdict: holds", f"Verdict: {v}")
    expect(PFA.demo_problems(rep, ["Works: a."]), f"verdict {v!r} is not 'holds'")
expect(not PFA.demo_problems(good.replace("Verdict: holds", "Verdict: holds — on both devices"), ["Works: a."]),
       "'holds — <note>' is still holds")
expect(not PFA.demo_problems(good.replace("Verdict: holds", "Verdict: holds (both devices)"), ["Works: a."]),
       "'holds (<note>)' is still holds")
expect(not PFA.demo_problems(good.replace("Verdict: holds", "Verdict: holds."), ["Works: a."]),
       "'holds.' is still holds")

# Catches: an evidence line that looks like a label ending the evidence.
err = "## Outcome 1\n> Works: a.\nVerdict: holds\nEvidence:\nError: none\n$ run x -> saw the readable copy\n"
expect(not PFA.demo_problems(err, ["Works: a."]), "evidence continues past a line like `Error:`",
       PFA.demo_problems(err, ["Works: a."]))

# Catches: one stale owner note excusing every later dropped Outcome.
recorded = "Outcomes:\n- A1.\n- B1.\n\n## Premise 1\n"
one_note = plan_with("**Outcomes:** u *(amended 2026-10-06 — owner, 2026-10-06: \"drop A1\")*\n- C1.")
expect(PFA.outcome_drift_problems(recorded, one_note, 2),
       "two dropped Outcomes need more than one owner note")


# ---- One demo per plan: the last gate's brief covers every stage ----------------
print("\none demo per plan")
THREE = """# Project Plan: three

## Stage 1: a

**Goal:** g1.
**Outcomes:** the first user
- Works: ONE-A holds.
- ONE-B fails → the user sees why.
**Risk:** LOW

### Task 1.1: t
- **Status:** [ ]

## Stage 2: b

**Goal:** g2.
**Outcomes:** the second user
- Works: TWO-A holds.
**Risk:** LOW

### Task 2.1: t
- **Status:** [ ]

## Stage 3: c

**Goal:** g3.
**Outcomes:** the third user
- Works: THREE-A holds.
**Risk:** LOW

### Task 3.1: t
- **Status:** [ ]

### Stage 3 Gate
- [ ] **(goal)** `true`
"""
three = tmp / "2026-10-05-three-plan.md"
three.write_text(THREE)
trepo = tmp / "three-repo"
trepo.mkdir()
tdir = trepo / "proof" / three.stem
every = [o for s in (1, 2, 3) for o in PFA.stage_outcomes(THREE, s)]

# Catches: an earlier stage still writing a worksheet, so the demo runs at every gate.
r = run("demo", "--plan", str(three), "--stage", "1", repo=trepo)
expect(r.returncode == 0 and not (tdir / "stage-1" / "demo.md").exists()
       and "last gate" in r.stdout and len(r.stdout.strip().splitlines()) == 1,
       "the brief for stage 1 of 3 writes no worksheet and says the demo is owed at the last gate",
       (r.returncode, r.stdout, r.stderr))

# Catches: the last gate's demo covering its own stage only.
r = run("demo", "--plan", str(three), "--stage", "3", repo=trepo)
sheet = (tdir / "stage-3" / "demo.md").read_text() if (tdir / "stage-3" / "demo.md").is_file() else ""
expect(r.returncode == 0 and all(x in r.stdout for x in ("ONE-A", "ONE-B", "TWO-A", "THREE-A")),
       "the last-stage brief names all three stages' Outcomes", r.stdout[:900] + r.stderr)
expect(all(f"Stage {s}" in r.stdout for s in (1, 2, 3))
       and r.stdout.index("ONE-A") < r.stdout.index("TWO-A") < r.stdout.index("THREE-A"),
       "the brief lists each Outcome under its stage, in plan order", r.stdout[:900])
expect(all(f"# Stage {s}" in sheet for s in (1, 2, 3)),
       "the worksheet groups the Outcomes under each stage", sheet[:600])
expect(not PFA.demo_problems(fill(sheet), every),
       "the whole-plan worksheet, filled as told, passes the hook's check", PFA.demo_problems(fill(sheet), every))

# Catches: an Outcome the session cannot show graded Blocking, so it stops the owner.
low = r.stdout.lower()
expect("holds / does not hold / not shown here" in low,
       "the brief's verdict words are holds, does not hold, not shown here", r.stdout[-900:])
expect('"cannot reach"' not in low and "cannot reach by the user" not in low,
       "the brief no longer offers a 'cannot reach' verdict", r.stdout[-900:])
blocking = [s for s in re.split(r"(?<=\.)\s+", " ".join(r.stdout.split())) if "is Blocking" in s]
expect(blocking and not any("not shown here" in s.lower() for s in blocking)
       and any("does not hold" in s.lower() for s in blocking),
       "'does not hold' is Blocking and 'not shown here' is not", blocking)
expect(re.search(r"not shown here.{0,200}what a person would need", " ".join(r.stdout.split()), re.I),
       "'not shown here' asks for what a person would need to show it", r.stdout[-900:])
expect("do not substitute a test" in r.stdout, "the brief still forbids a test standing in for the demo")


# ---- An Outcome the session cannot show says what it needs ----------------------
print("\nneeds: notes")
NOTED = THREE.replace("- Works: TWO-A holds.",
                      "- Works: TWO-A holds. *(needs: a phone with the share app installed)*")
noted = tmp / "2026-10-05-noted-plan.md"
noted.write_text(NOTED)
nrepo = tmp / "noted-repo"
nrepo.mkdir()
ndir = nrepo / "proof" / noted.stem / "stage-3"
nevery = [o for s in (1, 2, 3) for o in PFA.stage_outcomes(NOTED, s)]
expect(nevery == every, "the noted plan quotes the same Outcomes as the plain one", nevery)
r = run("demo", "--plan", str(noted), "--stage", "3", repo=nrepo)
nsheet = (ndir / "demo.md").read_text() if (ndir / "demo.md").is_file() else ""
secs = PFA._sections(nsheet, "Outcome")
two = secs.get(3, "")
# Catches: the note dropped with the other notes, so the demo tries what it cannot show.
expect("> Works: TWO-A holds." in two and PFA._label(two, "Verdict") == "not shown here"
       and PFA._label(two, "Evidence") == "needs: a phone with the share app installed",
       "the noted Outcome is pre-filled: not shown here, with its need as evidence", two)
expect(all(PFA._label(secs.get(k, ""), "Verdict") == "" for k in (1, 2, 4)),
       "the plain Outcomes' verdicts are left empty", nsheet[:900])
expect(not PFA.demo_problems(fill_empty(nsheet), nevery, NOTED, 3),
       "the sheet, its plain Outcomes filled as told, passes the hook's check, read with the plan",
       PFA.demo_problems(fill_empty(nsheet), nevery, NOTED, 3))
flat = " ".join(r.stdout.split())
m = re.search(r"leave[^.]*as written[^.]*\.(.*?)(?:Premises not checked|$)", flat, re.I)
expect(m and "TWO-A holds." in m.group(1) and "needs: a phone with the share app installed" in m.group(1)
       and "ONE-A" not in m.group(1),
       "the brief lists the noted Outcome under a line telling the evaluator to leave it",
       r.stdout[-1500:])
r = run("demo", "--plan", str(three), "--stage", "3", repo=tmp / "plain-repo")
expect("as written" not in r.stdout, "a plan with no needs: note gets no leave-it line", r.stdout[-600:])

# ---------- checks: the stage's sheet, written before its first task
CHECKED = PLAN.replace("- **Test:** `true` — it cleans", "- **Decides:** whether the copy is clean — from its bytes — cannot tell: a format "
                       "it does not know → it says so\n- **Cases:** {cases}\n- **Test:** `true` — it cleans")
_spec = importlib.util.spec_from_file_location("stage_brief", SCRIPT)
BRIEF = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(BRIEF)
repo = tmp / "checks-repo"
repo.mkdir()
own = repo / "x-plan.md"
sheet = repo / "proof" / "x-plan" / "stage-2" / "checks.md"
expect(sheet.parent == BRIEF.stage_paths(own, repo, 2)[0].parent, "the sheet lies beside the stage's premise worksheet")
SIX, FOUR = " | ".join(f"a{n}" for n in range(6)), " | ".join(f"b{n}" for n in range(4))
SEVEN = " | ".join(f"c{n}" for n in range(7))
for n, cases in ((1, "one — a page"), (48, f"p: {SIX}; q: {FOUR}; r: x | y"), (49, f"p: {SEVEN}; q: {SEVEN.replace('c', 'd')}")):
    own.write_text(CHECKED.replace("{cases}", cases))
    before = own.read_text()
    sheet.unlink(missing_ok=True)
    r = run("checks", "--plan", str(own), "--stage", "2", repo=repo)
    made = sheet.read_text()
    want = 0 if n == 49 else n
    expect(r.returncode == 0 and r.stdout.startswith("wrote: ") and made.count("— expected: — test:") == want
           and "Task 2.1" in r.stdout, f"{n} combination(s): {want} lines to fill, and what is owed is said", r.stdout + r.stderr + made[-300:])
    if n == 49:
        expect("combinations or fewer, not 49" in r.stdout, "49 combinations: it asks for groups", r.stdout)
    r = run("checks", "--plan", str(own), "--stage", "2", repo=repo)
    expect(r.returncode == 0 and r.stdout.startswith("nothing to add to: ") and sheet.read_text() == made,
           f"{n} combination(s): run again, it changes nothing", r.stdout)
    if n != 49:
        filled = made.replace("— expected: — test:", "— expected: a clean copy — test:")
        sheet.write_text(filled)
        r = run("checks", "--plan", str(own), "--stage", "2", repo=repo)
        expect(r.returncode == 0 and f"Ready to start. Owed before the stage closes ({n})" in r.stdout
               and r.stdout.count("the test of `") == n and sheet.read_text() == filled,
               f"{n} combination(s): with every result filled it is ready to start, untouched, and each missing test is named", r.stdout)
        sheet.write_text(filled.replace("— test:", "— test: t.py::a"))
        r = run("checks", "--plan", str(own), "--stage", "2", repo=repo)
        expect("Ready to start, and to close." in r.stdout and "Owed" not in r.stdout, f"{n} combination(s): and with every test, to close", r.stdout)
    expect(own.read_text() == before, f"{n} combination(s): the plan is not changed")
sheet.unlink()
own.write_text(PLAN)
r = run("checks", "--plan", str(own), "--stage", "2", repo=repo)
expect(r.returncode == 0 and "- **Decides:**\n- **Cases:**\n" in sheet.read_text() and own.read_text() == PLAN
       and "the `Decides:` line" in r.stdout, "an old plan gets both lines empty in the sheet, and is not changed", r.stdout)
sheet.write_text(sheet.read_text().replace("- **Decides:**\n- **Cases:**\n", "- **Decides:** whether it is clean — from its bytes — cannot tell: "
                                           "never — the bytes are all there is\n- **Cases:** size: small | too large\n"))
r = run("checks", "--plan", str(own), "--stage", "2", repo=repo)
expect(r.stdout.startswith("added to: ") and "- size: too large — expected: — test:" in sheet.read_text(),
       "once its lines are filled, a second run adds its combinations", r.stdout)
sheet.unlink()
r = run("checks", "--plan", str(own), "--stage", "3", repo=repo)
expect(r.returncode == 2 and "no task under a `## Stage 3`" in r.stderr and not (repo / "proof/x-plan/stage-3").exists(),
       "a stage with no task: exit 2, nothing written", r.stderr)
r = run("checks", "--plan", str(own), "--stage", "2", repo=repo)
expect("Not committed yet" not in r.stdout, "outside git it says nothing of a commit", r.stdout)
subprocess.run(["git", "init", "-q", str(repo)], check=True)
r = run("checks", "--plan", str(own), "--stage", "2", repo=repo)
expect("Not committed yet" in r.stdout, "a repo that keeps proof/ in git is told the sheet is not committed", r.stdout)
(repo / ".gitignore").write_text("proof/\n")
r = run("checks", "--plan", str(own), "--stage", "2", repo=repo)
expect("Not committed yet" not in r.stdout, "one that keeps it local is not", r.stdout)
(repo / ".gitignore").unlink()
sheet.unlink()
for name, spoil in (("a folder in its place", lambda: sheet.mkdir()), ("bytes that are not text", lambda: sheet.write_bytes(b"\xff\xfe\x00"))):
    spoil()
    r = run("checks", "--plan", str(own), "--stage", "2", repo=repo)
    expect(r.returncode == 2 and "cannot read or write the sheet" in r.stderr and "Traceback" not in r.stderr,
           f"a sheet it cannot read ({name}): exit 2 with the reason", r.stderr)
    sheet.rmdir() if sheet.is_dir() else sheet.unlink()

# ---- The attack: the brief an agent that did not build the checks gets, and its report -------
print("\nthe attack")
CHECK = """- **Decides:** {rule} — from {evidence} — cannot tell: a moved clock → it says NOT CHECKED
- **Cases:** log: open | closed
"""
A_PLAN = """# Project Plan: attacked

## Stage 1: a

**Goal:** late records are named.
**Outcomes:** the person reading the report
- Works: a record on time is not named.
- A late record → the report names it.
**Risk:** LOW

### Task 1.1: the reader
SECRET-DESCRIPTION of how it is built.
- **Status:** [x]
{one}- **Scope:** `src/late.py`, `src/clock.py`, `tests/test-late.py`,
  and `docs/late.md`
- **Test:** `python3 tests/test-late.py` — SECRET-TEST

### Task 1.2: the writer
- **Status:** [x]
{two}
### Stage 1 Gate
- [ ] `true`
"""
ONE = CHECK.format(rule="whether a record is late", evidence="the commit's date")
TWO = CHECK.format(rule="whether the name is right", evidence="the file's name")
NO_CHECK = "- **Decides:** nothing — a page\n- **Cases:** one — a page\n"
S_STAGES = {"builds a check": (ONE, NO_CHECK), "builds none": (NO_CHECK, NO_CHECK), "builds two and the report covers one": (ONE, TWO)}


def git(repo, *args):
    return subprocess.run(["git", "-C", str(repo), "-c", "user.name=t", "-c", "user.email=t@example.invalid", "-c", "core.hooksPath=/dev/null",
                           *args], capture_output=True, text=True, check=True).stdout.strip()


def attacked_repo(name, one, two, sheet=True):
    """(plan, repo, folder of the stage's records): a plan outside a repo of one commit, its sheet filled in."""
    plan = tmp / f"{name}-plan.md"
    plan.write_text(A_PLAN.format(one=one, two=two))
    repo = tmp / f"{name}-repo"
    (repo / "src").mkdir(parents=True)
    (repo / "src" / "late.py").write_text("SECRET_CODE = 1\n")
    (repo / ".gitignore").write_text("proof/\n")
    git(repo, "init", "-q")
    git(repo, "add", "-A")
    git(repo, "commit", "-qm", "Task 1.1: read")
    folder = repo / "proof" / plan.stem / "stage-1"
    if sheet and "whether" in one + two:
        run("checks", "--plan", str(plan), "--stage", "1", repo=repo)
        f = folder / "checks.md"
        f.write_text(f.read_text().replace("expected:", "expected: EXPECTED-RESULT").replace("test:", "test: t.py::SECRET-CASE"))
    return plan, repo, folder


def answer(text, verdict="holds", words="the log is a folder"):
    """The report's blank lines filled in as an agent told to would."""
    marks = {"Agent:": "general-purpose a1", "- Case:": words, "Came back:": "exit 0", "Verdict:": verdict}
    return "\n".join(f"{line} {marks[line.strip()]}" if line.strip() in marks else line for line in text.splitlines()) + "\n"


def move(repo, fix=True):
    if fix:
        (repo / "src" / "late.py").write_text(f"SECRET_CODE = {git(repo, 'rev-list', '--count', 'HEAD')}0\n")
    git(repo, "commit", "-qa", "--allow-empty", "-m", "Stage 1 gate fix: SUBJECT-OF-THE-FIX")
    return git(repo, "rev-parse", "HEAD")


for i, (stage, (one, two)) in enumerate(S_STAGES.items()):
    for j, report in enumerate(("absent", "empty", "only cases from the sheet", "holds", "broken", "broken, then holds", "a folder")):
        plan, repo, folder = attacked_repo(f"at{i}{j}", one, two)
        first, path = git(repo, "rev-parse", "HEAD"), folder / "attack.md"
        go = lambda: run("attack", "--plan", str(plan), "--stage", "1", repo=repo)
        two_owed = stage.startswith("builds two")
        name = f"stage {stage}, report {report}"
        if stage == "builds none":
            if report == "a folder":
                path.mkdir(parents=True)
            r = go()
            expect((r.returncode == 2 and "cannot read" in r.stderr if report == "a folder" else
                    r.returncode == 0 and "no attack is owed" in r.stdout and len(r.stdout.splitlines()) == 1)
                   and path.exists() == (report == "a folder"), f"{name}: nothing owed, nothing written", r.stdout + r.stderr)
            continue
        if report == "a folder":
            path.mkdir()
            r = go()
            expect(r.returncode == 2 and "cannot read" in r.stderr and path.is_dir(), f"{name}: said, not replaced", r.stderr)
            continue
        r = go()
        form = path.read_text()
        if report == "absent":
            expect(r.returncode == 0 and f"Commit: {first[:12]}" in form and "You are trying to break" in r.stdout, f"{name}: the form and the brief", r.stdout)
        elif report == "empty":
            again = go()
            expect(path.read_text() == form and "You are trying to break" in again.stdout, f"{name}: the brief again, the form as it was", again.stdout[:300])
            sha = move(repo)
            go()
            expect(f"Commit: {sha[:12]}" in path.read_text(), f"{name}: after a later commit the form names that one", path.read_text())
        else:
            words = "log: open" if report.startswith("only") else "the log is a folder"
            text = answer(form, "broken: silent" if report.startswith("broken") else "holds", words)
            if two_owed:    # the second check gets no case of its own
                head, tail = text.split("### Task 1.2")
                text = head + "### Task 1.2: the writer\n"
            path.write_text(text)
            r = go()
            other = "Task 1.2: a case its sheet does not list" in r.stdout
            if report.startswith("only"):
                expect("Task 1.1: a case its sheet does not list" in r.stdout and other == two_owed, f"{name}: a new case is owed", r.stdout)
            elif report == "holds":
                expect(other == two_owed and ("Nothing is owed" in r.stdout) != two_owed, f"{name}", r.stdout)
            else:
                expect("broke at " + first[:12] in r.stdout and "## Retry" not in path.read_text() and "a later commit" in r.stdout,
                       f"{name}: on the commit where it broke, the fix is asked for", r.stdout)
                sha = move(repo)
                r = go()
                expect("## Retry" in path.read_text() and f"Commit: {sha[:12]}" in path.read_text() and "same agent" in r.stdout
                       and "general-purpose a1" in r.stdout and "SUBJECT-OF-THE-FIX" in r.stdout and "the log is a folder" in r.stdout,
                       f"{name}: after a fix, the retry's form and the message", r.stdout)
                sha2 = move(repo)
                go()
                text = path.read_text()
                expect(text.count("## Retry") == 1 and f"Commit: {sha2[:12]}" in text and sha[:12] not in text,
                       f"{name}: a second fix before the retry: one form, the last commit", text)
                if report.endswith("holds"):
                    path.write_text(answer(text))
                    r = go()
                    expect(other == two_owed and ("Nothing is owed" in r.stdout) != two_owed and "broke at" not in r.stdout, f"{name}: closed", r.stdout)

# Whatever state a report is in, the command changes nothing somebody wrote, says the same when it is
# run again, and names one thing to do next; doing that, over and over, ends in "Nothing is owed".
ACTIONS = {"brief": "You are trying to break", "retry": "To try again, each with its control", "fix": "Fix each break",
           "finish": "Finish the report first", "done": "Nothing is owed"}
FIRST = {   # what the first round holds under each check
    "blank": ("", "", ""), "new, holds": ("the log is a folder", "exit 0", "holds"), "listed, holds": ("log: open", "exit 0", "holds"),
    "broken": ("the log is a folder", "silent", "broken: silent"), "listed, broken": ("log: open", "silent", "broken: silent"),
    "prose": ("I tried it", "", ""), "words only": ("the log is a folder", "", ""), "no verdict": ("the log is a folder", "exit 0", ""), "odd verdict": ("the log is a folder", "exit 0", "fails"),
    "not UTF-8": ("the log is a folder", "caf\udce9", "broken: silent")}
WHO_TRIED = {"unnamed": "", "named": " general-purpose a1", "inline": " inline — this session"}
NEXT = ("none", "blank", "blank, the owner named another", "blank, a case of its own", "half answered", "an odd verdict", "another agent held it", "no commit",
        "held where it broke", "held, only records changed", "held on a fix")


def entry(words, came, verdict):
    f = lambda s: f" {s}" if s else ""  # noqa: E731
    return f"- Case:{f(words)}\n  Ran:\n  Came back:{f(came)}\n  Control:\n  Verdict:{f(verdict)}\n"


def converges(numbered):
    """None when every rule above holds from this state on, else what went wrong."""
    n, (two, first, who, after, log) = numbered
    plan, repo, folder = attacked_repo(f"cv{n}", ONE, TWO if two else NO_CHECK)
    path, book = folder / "attack.md", repo / ".claude" / "dispatch-log.jsonl"
    read, write = lambda: path.read_bytes().decode("utf-8", "surrogateescape"), lambda text: path.write_bytes(text.encode("utf-8", "surrogateescape"))  # noqa: E731
    (repo / ".gitignore").write_text("proof/\n.claude/\n")
    sha = move(repo)
    say = lambda rows: book.write_text("".join(json.dumps({"session_id": "s", **r}) + "\n" for r in rows))  # noqa: E731
    rows = [{"event": "open", "plan": str(plan), "ts": "2020-01-01T00:00:00+00:00"},
            {"event": "dispatch", "description": "Stage 1 Tier-2 review", "ts": "2020-01-02T00:00:00+00:00"}]
    book.parent.mkdir()
    (book.parent / "plan-progress.json").write_text(json.dumps({"plan": str(plan), "phase": "gate", "stage": 1}))
    if log:
        say(rows)
    text = f"# Stage 1 attack — x\n\n## Attack\nAgent:{WHO_TRIED[who]}\nCommit: {sha[:12]}\nAssumption:\n\n### Task 1.1: the reader\n" + entry(*FIRST[first])
    if first == "prose":
        text = "I tried it all afternoon, and it never broke\n"
    if after != "none":
        at = sha if after == "held where it broke" else move(repo, fix=False) if after == "held, only records changed" else move(repo)
        agent = ' explorer b2 — owner: "use a new one"' if "the owner named" in after else " explorer b2" if after.startswith("another") else WHO_TRIED[who]
        text += f"\n## Retry\nAgent:{agent}\nCommit:{'' if after == 'no commit' else ' ' + at[:12]}\n\n### Task 1.1\n" + entry(
            FIRST[first][0], *(("exit 0", "") if after == "half answered" else ("exit 0", "holds, the fix works") if after == "an odd verdict" else
                               ("", "") if after.startswith("blank") else ("exit 0", "holds")))
        text += "- Case: a pipe as the log\n" if after.endswith("of its own") else ""
    write(text)
    if after.startswith("blank"):
        move(repo)
    # all that is there before the command first runs is somebody's, but a retry's form nobody touched
    seen, mine = [], text.rpartition("\n## Retry")[0] if after == "blank" else text
    for step in range(12):
        r = run("attack", "--plan", str(plan), "--stage", "1", repo=repo)
        now = read()
        if r.returncode:
            return seen, "exit", r.stderr[-300:]
        if not now.startswith(mine):
            return seen, "lost", mine[-200:]
        said = [k for k, words in ACTIONS.items() if words in r.stdout]
        takes_over = "You take over from another agent" in r.stdout
        if said != (["brief", "retry"] if takes_over else said[:1]) or not said:
            return seen, "actions", said, r.stdout[:300]
        if (said != ["done"]) != ("Owed before anyone builds" in r.stdout) and first != "blank":
            return seen, "what is owed is not said", said
        again = run("attack", "--plan", str(plan), "--stage", "1", repo=repo)
        if read() != now or [k for k, words in ACTIONS.items() if words in again.stdout] != said:
            return seen, "a second run differs", said
        if step == 0 and "the owner named" in after and who != "unnamed" and "broken" in FIRST[first][2] and not takes_over:
            return seen, "a replacement gets no brief", said
        if step == 0 and first == "blank" and who != "unnamed" and (now != mine or "Wait for its report" not in r.stdout):
            return seen, "a form somebody is named on is given to another", said
        act = "retry" if takes_over else said[0]
        seen.append(act)
        gate, notes = PFA.scan_sheets(plan, plan.read_text(), repo)
        if [f["severity"] for f in gate] != ([] if act == "done" else ["blocking"]):
            return seen, "the audit does not agree", str(gate)[:300]
        if act == "done":
            return None
        if act == "fix":
            move(repo)
        elif act == "brief":        # a fresh agent does what the brief says, and is named afterwards
            head, _, tail = now.rpartition("## Attack")
            tail = re.sub(r"^Agent:.*$", "Agent: general-purpose c3", tail, count=1, flags=re.M)
            tail = tail.replace("- Case:\n", "- Case: a log nobody closed\n").replace("Came back:\n", "Came back: exit 0\n").replace("Verdict:\n", "Verdict: holds\n")
            write(head + "## Attack" + tail)
            if log:
                rows.append({"event": "dispatch", "description": "Stage 1 attack", "subagent_type": "general-purpose", "ts": "2099-01-01T00:00:00+00:00"})
                say(rows)
        elif act == "retry":
            head, _, tail = now.rpartition("## Retry")
            write(head + "## Retry" + tail.replace("Came back:\n", "Came back: exit 0\n").replace("Verdict:\n", "Verdict: holds\n"))
        else:                       # each line that is owed says what to put right, and that is done
            text = re.sub(r"^Agent:$", "Agent: general-purpose a1", now, flags=re.M).replace("Came back:\n", "Came back: exit 0\n")
            text = re.sub(r"^Commit:$", f"Commit: {git(repo, 'rev-parse', 'HEAD')[:12]}", text, flags=re.M).replace("- Case:\n", "- Case: a log nobody closed\n")
            text = re.sub(r"(- Case: a pipe as the log\n)(?!  )", r"\1  Came back: exit 0\n  Verdict: holds\n", text)
            write(text.replace("Verdict:\n", "Verdict: holds\n").replace("Verdict: fails", "Verdict: broken: it fails").replace("holds, the fix works", "holds"))
        mine = read()
    return seen, "never done", r.stdout[:400]


states = [s for s in itertools.product((False, True), FIRST, WHO_TRIED, NEXT, (False, True))
          if (s[3] == "none" or "broken" in FIRST[s[1]][2]) and s[0] <= s[4]]
with ThreadPoolExecutor(12) as pool:
    wrong = [(s, w) for s, w in zip(states, pool.map(converges, enumerate(states))) if w]
expect(not wrong, f"from each of {len(states)} states of a report: nothing written is lost, one next step, and the steps end",
       "\n".join(str(w) for w in wrong[:6]) + f"\n{len(wrong)} wrong")
expect(len(states) > 300, "the states are there to be tried", str(len(states)))

plan, repo, folder = attacked_repo("brief", ONE, TWO)
r = run("attack", "--plan", str(plan), "--stage", "1", repo=repo)
sha = git(repo, "rev-parse", "HEAD")
for what, there in (("the Outcomes", "A late record → the report names it."), ("each rule", "whether a record is late"),
                    ("the second rule", "whether the name is right"), ("the evidence", "the commit's date"),
                    ("the blind spot", "a moved clock → it says NOT CHECKED"), ("each case tried", "log: closed"),
                    ("what each case gives", "EXPECTED-RESULT"), ("which program it is", "src/late.py"), ("the commit", sha[:12]),
                    ("where the report goes", str(folder / "attack.md")), ("how to log the dispatch", "`Stage 1 attack`"),
                    ("the blind spot is attacked too", "claim, not an excuse"), ("what the cases take for granted", "take for granted"),
                    ("a control", "control"), ("the background rule", "by its own completion"),
                    ("and to stop what it started", "finished or been stopped")):
    expect(there in r.stdout, f"the brief holds {what}", r.stdout)
body = r.stdout.split("everything below", 1)[-1]
for what, gone in (("the task's description", "SECRET-DESCRIPTION"), ("a test's name", "SECRET-CASE"), ("the test line", "SECRET-TEST"),
                   ("the code", "SECRET_CODE"), ("a test file", "test-late.py"), ("the plan's path", str(plan))):
    expect(gone not in body, f"the brief leaves out {what}", body)

(repo / "src" / "late.py").write_text("CHANGED = 1\n")
r = run("attack", "--plan", str(plan), "--stage", "1", repo=repo)
expect("not committed" in r.stderr, "an uncommitted change is said: the attack is on the commit", r.stderr)
plan, repo, folder = attacked_repo("a folder", ONE, NO_CHECK)
r = run("attack", "--plan", str(plan), "--stage", "1", repo=repo)
line = next(x for x in r.stdout.splitlines() if "git -C" in x)
got = subprocess.run(["bash", "-c", line + ' && ls "$D"/src && rm -rf "$D"'], capture_output=True, text=True, env={**os.environ, "TMPDIR": str(tmp)})
expect(got.stdout.split() == ["late.py"], "the printed command makes the copy, from a path with a space too", got.stdout + got.stderr)
plan, repo, folder = attacked_repo("nosheet", ONE, NO_CHECK, sheet=False)
r = run("attack", "--plan", str(plan), "--stage", "1", repo=repo)
expect(r.returncode == 2 and "sheet" in r.stderr and not (folder / "attack.md").exists(), "with no sheet it asks for the sheet first", r.stderr)
bare = tmp / "no-git"
bare.mkdir()
shutil.copytree(tmp / "brief-repo" / "proof", bare / "proof")
(bare / "proof" / "brief-plan" / "stage-1" / "attack.md").unlink()
r = run("attack", "--plan", str(tmp / "brief-plan.md"), "--stage", "1", repo=bare)
expect(r.returncode == 2 and "commit" in r.stderr and not (bare / "proof" / "brief-plan" / "stage-1" / "attack.md").exists(),
       "with no commit there is nothing to attack", r.stderr)
r = run("attack", "--plan", str(plan), "--stage", "7", repo=repo)
expect(r.returncode == 2, "a stage the plan does not have is an error", r.stdout + r.stderr)

subprocess.run(["rm", "-rf", str(tmp)])
print(f"\npassed {passed}, failed {failed}")
sys.exit(1 if failed else 0)
