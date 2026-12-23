#!/usr/bin/env python3
"""Fixture suite for check_sheet.py — run directly (repo convention):

    python3 core/skills/executing-plans/tests/test-check-sheet.py

WHAT THIS SUITE IS REALLY GUARDING. A task says what its check decides, from what evidence,
when it cannot tell, and over which cases. The validator, the stage's sheet, the state tool
and the audit all act on what is missing from those two lines, so one reader says it. The
expected answer of every case below is written beside the case, never computed by the code
under test, and the cases are combined: a line is judged the same whatever stands beside it.
"""
import os
import importlib.util
import itertools
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
MODULE = HERE.parent / "scripts" / "check_sheet.py"

passed = failed = 0


def check(name, cond, detail=""):
    global passed, failed
    if cond:
        passed += 1
        print(f"  ok    {name}")
    else:
        failed += 1
        print(f"  FAIL  {name}")
        if detail:
            print(f"        | {str(detail)[:900]}")


if not MODULE.exists():
    print(f"FAIL: {MODULE} does not exist")
    sys.exit(1)
spec = importlib.util.spec_from_file_location("check_sheet", MODULE)
cs = importlib.util.module_from_spec(spec)
spec.loader.exec_module(cs)

# ---------- every combination of the two lines, on the three kinds of plan

RULE = "whether the record is late — from the commit's date"
# form -> (the line, what is missing, whether the task builds a check)
DECIDES = {
    "full": (f"- **Decides:** {RULE} — cannot tell: a moved clock → it says NOT CHECKED", [], True),
    "nothing with a reason": ("- **Decides:** nothing — skill text", [], False),
    "nothing alone": ("- **Decides:** nothing", ["what the task makes"], False),
    "no evidence": ("- **Decides:** whether the record is late — cannot tell: a moved clock → a note",
                    ["the evidence"], True),
    "no blind spot": (f"- **Decides:** {RULE}", ["the blind spot"], True),
    "absent": (None, ["the `Decides:` line"], None),
}
CASES = {
    "two names": ("- **Cases:** log: open | closed; plan: in git | outside git", [],
                  [("log", ["open", "closed"]), ("plan", ["in git", "outside git"])]),
    "one with a reason": ("- **Cases:** one — a document", [], "one"),
    "one alone": ("- **Cases:** one", ["why there is one case"], "one"),
    "a name with one value": ("- **Cases:** log: open | closed; plan: in git",
                              ["a second value for `plan`"], [("log", ["open", "closed"]), ("plan", ["in git"])]),
    "absent": (None, ["the `Cases:` line"], None),
}
KINDS = {
    "Standard": ("# Project Plan: x\nDate: 2026-10-02\n\n## Preflight\n\n- [ ] tools\n\n", "1.1"),
    "Light": ("# Light Plan: x\nDate: 2026-10-02\n\n**Goal:** g\n\n", "1.1"),
    "sub-plan": ("# Project Plan: x\nMaster: 2026-10-02-x-master-plan.md\n\n## Preflight\n\n- [ ] tools\n\n", "3.2"),
}


def plan(kind, *lines, number=None, tail=""):
    head, own = KINDS[kind]
    body = "".join(f"{line}\n" for line in lines if line is not None)
    return (f"{head}## Stage 1: one\n\n**Goal:** g\n\n### Task {number or own}: the reader\nWhat it does.\n"
            f"- **Status:** [ ]\n{body}- **Test:** `python3 t.py` — passes\n\n### Stage 1 Gate\n\n- [ ] `true`\n{tail}")


print("every combination of the two lines")
for (dn, (dline, dmiss, builds)), (cn, (cline, cmiss, cases)), kind in itertools.product(
        DECIDES.items(), CASES.items(), KINDS):
    got = cs.task_lines(plan(kind, dline, cline))
    one = got[0] if len(got) == 1 else {}
    check(f"{kind}: Decides {dn}, Cases {cn}",
          one.get("task") == KINDS[kind][1] and one.get("missing") == dmiss + cmiss
          and one.get("builds") is builds and one.get("cases") == cases, got)

# ---------- what the parts are, not only that they are there
print("the parts")
full = cs.task_lines(plan("Standard", DECIDES["full"][0], CASES["two names"][0]))[0]
check("each part of a full line is read as written",
      (full["rule"], full["evidence"], full["blind"]) ==
      ("whether the record is late", "the commit's date", "a moved clock → it says NOT CHECKED"), full)
check("a task that makes something says what",
      cs.task_lines(plan("Standard", DECIDES["nothing with a reason"][0], CASES["one alone"][0]))[0]["makes"] == "skill text")
check("the task's stage and title are read", (full["stage"], full["title"]) == (1, "the reader"), full)

# ---------- one part at a time: (what is written after the name, what is missing)
print("one part at a time")
WHOLE_CASES = CASES["two names"][0]
WHOLE_RULE = DECIDES["full"][0]
for said, want in (
        (f"{RULE} — cannot tell: never — both dates are in the commit", []),
        (f"{RULE} — cannot tell: never", ["why it can always tell"]),
        (f"{RULE} — cannot tell: a moved clock", ["what it says when it cannot tell"]),
        (f"{RULE} — cannot tell: a moved clock →", ["what it says when it cannot tell"]),
        (f"{RULE} — cannot tell: → a note", ["when it cannot tell"]),
        (f"{RULE} — cannot tell:", ["the blind spot"]),
        ("whether it is late — from — cannot tell: a → b", ["the evidence"]),
        ("— from the date — cannot tell: a → b", ["the rule"]),
        ("whether it is late", ["the evidence", "the blind spot"]),
        ("", ["the `Decides:` line"]),
        # the form, not the typist: a hyphen pair or an arrow of two signs is the same line
        ("whether it is late -- from the date -- cannot tell: a -> b", []),
        ("Whether it is late — From the date — Cannot tell: a → b", []),
        # "nothing" opening a rule is not the word that says the task decides nothing
        ("nothing is lost between two runs — from the log — cannot tell: a → b", []),
        # the planner's own dashes stay in the part they stand in
        ("whether a `x — from y` span is read — from the plan's text — cannot tell: a — or b → c", []),
        # an unfilled template is not an answer
        ("<the rule, for every case> — from <the evidence> — cannot tell: <when> → <what it says then>",
         ["the rule", "the evidence", "when it cannot tell", "what it says when it cannot tell"]),
        ("[the rule, for every case] — from [the evidence] — cannot tell: [when] → [what it says then]",
         ["the rule", "the evidence", "when it cannot tell", "what it says when it cannot tell"]),
        ("whether a box is ticked — from the box — cannot tell: [~] → NOT RUN", []),
        ("nothing — <what the task makes>", ["what the task makes"]),
        ("TBD — from the date — cannot tell: a → b", ["the rule"]),
        (f"{RULE} — cannot tell: never — <why>.", ["why it can always tell"]),
        # an option in the rule is not the form's own word
        ("whether the audit honours --from HEAD — cannot tell: a → b", ["the evidence"]),
        ("whether `<p>` is kept — from <p> — cannot tell: a → b", [])):
    got = cs.task_lines(plan("Standard", f"- **Decides:** {said}".rstrip(), WHOLE_CASES))[0]
    check(f"Decides: {said or '(empty)'}", got["missing"] == want, got["missing"])
for said, want in (
        ("a: 1 | 2", []),
        ("a: 1 | 2;", []),
        ("a: 1 | 2; b", ["a name before `b`"]),
        ("a: 1 | 2; : x | y", ["a name before `x | y`"]),
        ("a: 1 | | 2", ["an empty value for `a`"]),
        ("a: 1 |", ["a second value for `a`"]),
        ("a:", ["a second value for `a`"]),
        ("a: 1 | 1", ["a second value for `a`"]),
        ("a: 1 | 2; a: 3 | 4", ["one line of values for `a`, not two"]),
        ("a: `x | y` | `p; q: r`", []),
        ("one — <why>", ["why there is one case"]),
        ("<name>: <a> | <b>", ["the cases, in place of the template's"]),
        ("[name]: [a case] | [another]; [name]: [a case] | [another]", ["the cases, in place of the template's"]),
        ("[name]: open | closed", ["a name before `open | closed`"]),
        ("list: [1, 2] | []", []),
        ("box: [x] | [ ] | [~]", []),
        ("tag: [ERROR] | [WARN]", []),
        ("input: <p> | plain text", []),
        ("log: [a] | [b]", ["a value for `log` in place of `[a]` (one that is a value goes in backticks)",
                            "a value for `log` in place of `[b]` (one that is a value goes in backticks)"]),
        ("log: <b> | plain", ["a value for `log` in place of `<b>` (one that is a value goes in backticks)"]),
        ("log: `<b>` | plain", []),
        # the mark between two names, left out or written as a comma: two names must not read as one
        ("log: open | closed plan: in | out",
         ["the `;` before the next name in `closed plan: in` (a value holding `:` goes in backticks)"]),
        ("log: open | closed, plan: in | out",
         ["the `;` before the next name in `closed, plan: in` (a value holding `:` goes in backticks)"]),
        ("at: `10:30` | noon", []),
        (";", ["a name and its values"]),
        ("", ["the `Cases:` line"])):
    got = cs.task_lines(plan("Standard", WHOLE_RULE, f"- **Cases:** {said}".rstrip()))[0]
    check(f"Cases: {said or '(empty)'}", got["missing"] == want, got["missing"])

# ---------- where the lines stand
print("where the lines stand")
wrapped = plan("Standard", "- **Decides:** whether the record is late — from the\n  commit's date — cannot\n"
               "  tell: a moved clock → a note", "- **Cases:** log: open |\n  closed")
check("a line wrapped over several is one line", cs.task_lines(wrapped)[0]["missing"] == [], cs.task_lines(wrapped))
check("a plan with Windows line ends reads the same",
      cs.task_lines(plan("Standard", WHOLE_RULE, WHOLE_CASES).replace("\n", "\r\n"))[0]["missing"] == [])
fenced = plan("Standard", "```", WHOLE_RULE, WHOLE_CASES, "### Task 1.2: an example", "```")
got = cs.task_lines(fenced)
check("lines and headings in a fenced block are an example", [t["task"] for t in got] == ["1.1"]
      and got[0]["missing"] == ["the `Decides:` line", "the `Cases:` line"], got)
two = plan("Standard", WHOLE_RULE, WHOLE_CASES).replace("### Stage 1 Gate", "### Task 1.2: bare\n- **Status:** [ ]\n\n### Stage 1 Gate")
got = cs.task_lines(two)
check("a task does not borrow the lines of the one before", [(t["task"], len(t["missing"])) for t in got]
      == [("1.1", 0), ("1.2", 2)], got)
twice = cs.task_lines(plan("Standard", WHOLE_RULE, WHOLE_RULE, WHOLE_CASES))[0]
check("a line written twice is not silently one of them", twice["missing"] == ["one `Decides:` line, not 2"], twice)
note = cs.task_lines(plan("Standard", WHOLE_RULE + " *(amended 2026-10-02 — was: nothing)*", WHOLE_CASES))[0]
check("an amendment note is not part of the line", note["missing"] == [] and "amended" not in note["blind"], note)
for number in ("1.2a", "B.1", "4"):
    got = cs.task_lines(plan("Standard", None, None, number=number))
    check(f"a task headed `Task {number}` is a task", [t["task"] for t in got] == [number], got)
BOTH = ["the `Decides:` line", "the `Cases:` line"]
for name, lines, want in (
        ("in an HTML comment", ("<!--", WHOLE_RULE, WHOLE_CASES, "-->"), BOTH),
        ("beside a comment", (WHOLE_RULE + " <!-- to do -->", "<!-- why -->", WHOLE_CASES), []),
        ("under a subheading of the task", ("", "#### Rule", "", WHOLE_RULE, WHOLE_CASES), []),
        ("after a fence nobody closed", ("```", WHOLE_RULE, WHOLE_CASES), []),
        ("with a name in a bullet under `Cases:`", (WHOLE_RULE, "- **Cases:** log: open | closed;", "  - plan: in | out"),
         ["the `Cases:` line in one bullet: what stands under it is not read"]),
        ("with a note in a bullet under `Status:`", ("  - started", WHOLE_RULE, WHOLE_CASES), []),
        ("`Cases:` twice", (WHOLE_RULE, WHOLE_CASES, WHOLE_CASES), ["one `Cases:` line, not 2"])):
    got = cs.task_lines(plan("Standard", *lines))
    check(f"the lines {name}", len(got) == 1 and got[0]["missing"] == want, got)
for name, head in (("a deep heading", "###### Task 1.2: x"), ("a ticked heading", "### [ ] Task 1.2: x"),
                   ("after a line of inline code", "```run``` it\n\n### Task 1.2: x")):
    got = cs.task_lines(plan("Standard", WHOLE_RULE, WHOLE_CASES, "", head, "- **Status:** [ ]"))
    check(f"a bare task under {name} is seen", [(t["task"], t["missing"]) for t in got] == [("1.1", []), ("1.2", BOTH)], got)
got = cs.task_lines(plan("Standard", WHOLE_RULE, WHOLE_CASES, "", "#### Stage 7 is later", "",
                         "### Task 1.2: x", "- **Status:** [ ]"))
check("a subheading naming a stage does not move the next task there", [t["stage"] for t in got] == [1, 1], got)
for said in (f"{RULE} — cannot tell: <when> → <what it says then>", f"{RULE} — cannot tell: TBD", f"{RULE} — cannot tell: never"):
    got = cs.task_lines(plan("Standard", f"- **Decides:** {said}", WHOLE_CASES))[0]
    check(f"a blind spot not written is None, never its placeholder: {said[-30:]}", got["blind"] is None, got)
done = plan("Standard", WHOLE_RULE, WHOLE_CASES, tail="\n#### Task 1.1 result\n\nIt passed.\n")
check("a result under a task's name is not a second task", len(cs.task_lines(done)) == 1, cs.task_lines(done))
check("a master has no tasks", cs.task_lines("# Master Plan: x\n\n## Sub-plans\n\n### Sub-plan 1: a\n") == [])

# ---------- the stage's sheet: complete, for starting and for closing
print("the stage's sheet")


def staged(decides, cases, more=""):
    return ("# Project Plan: x\n\n## Stage 1: one\n\n### Task 1.1: the reader\n- **Status:** [ ]\n"
            + "".join(f"{line}\n" for line in (decides, cases) if line) + more
            + "\n### Stage 1 Gate\n\n- [ ] `true`\n\n## Stage 2: two\n\n### Task 2.1: later\n- **Status:** [ ]\n")


RULE_LINE = DECIDES["full"][0]
# combinations -> (the plan's `Cases:` line, the sheet's grouped one, the rows that must stand)
SIX = "a: 1 | 2 | 3 | 4 | 5 | 6"
SIZES = {
    1: ("one — a document", None, ["the one case"]),
    48: (f"{SIX}; b: 7 | 8 | 9 | 10; c: x | y", None,
         [f"a: {a}; b: {b}; c: {c}" for a in range(1, 7) for b in (7, 8, 9, 10) for c in "xy"]),
    49: ("a: " + " | ".join(f"v{n}" for n in range(10, 17)) + "; b: " + " | ".join(f"w{n}" for n in range(10, 17)),
         "a: v10, v11, v12, v13 | v14, v15, v16; b: w10 | w11, w12, w13, w14, w15, w16",
         ["a: v10, v11, v12, v13; b: w10", "a: v10, v11, v12, v13; b: w11, w12, w13, w14, w15, w16",
          "a: v14, v15, v16; b: w10", "a: v14, v15, v16; b: w11, w12, w13, w14, w15, w16"]),
}
STATED = {"has both lines": (True, True), "has neither": (False, False), "has one": (True, False)}


def filled_sheet(decides, cases, rows, expected="late", test="t.py::a"):
    return (f"# Stage 1 checks\n\n## Task 1.1: the reader\n{decides}\n- **Cases:** {cases}\n"
            + "".join(f"- {r} — expected: {expected} — test: {test}\n" for r in rows))


for (pname, (hasd, hasc)), n in itertools.product(STATED.items(), SIZES):
    cases, grouped, rows = SIZES[n]
    text = staged(RULE_LINE if hasd else None, f"- **Cases:** {cases}" if hasc else None)
    whole = hasd and hasc
    for state in ("absent", "empty", "ready to start", "ready to close"):
        sheet = {"absent": None, "empty": "",
                 "ready to start": filled_sheet(RULE_LINE, grouped or cases, rows, test=""),
                 "ready to close": filled_sheet(RULE_LINE, grouped or cases, rows)}[state]
        for closing in (False, True):
            got = cs.sheet_problems(text, sheet, 1, closing)
            what = [m for _, m in got]
            if state == "absent":
                want = what == ["the stage's sheet"]
            elif state == "empty":
                want = bool(what) and (n != 48 or not whole or len(what) == 48)
            elif state == "ready to start" and closing:
                want = what == [f"the test of `{r}`" for r in rows]
            else:
                want = what == []
            check(f"plan {pname}, {n} combinations, sheet {state}, {'closing' if closing else 'starting'}",
                  want and all(t == "1.1" for t, _ in got), got[:3])
    # what the tool writes is an unfilled sheet with every row there is to know, and no more
    made = cs.write_sheet(text, None, 1, "x-plan")
    known = whole and n != 49
    check(f"plan {pname}, {n} combinations: the written sheet has {len(rows) if known else 0} rows",
          made.count("— expected:  — test:") == 0 and sum(line.endswith("— expected: — test:") for line in made.splitlines())
          == (len(rows) if known else 0), made[-400:])
    check(f"plan {pname}, {n} combinations: written again, nothing changes", cs.write_sheet(text, made, 1, "x-plan") == made)
    check(f"plan {pname}, {n} combinations: as written it is ready for nothing",
          cs.sheet_problems(text, made, 1, False) != [], made[-300:])
    # filled in where the plan is silent, it gets its rows, and what was filled stays
    lines = made.replace("- **Decides:** \n", RULE_LINE + "\n").replace("- **Decides:**\n", RULE_LINE + "\n")
    lines = "\n".join(f"- **Cases:** {grouped or cases}" if line.strip() == "- **Cases:**" else line for line in lines.splitlines()) + "\n"
    again = cs.write_sheet(text, lines, 1, "x-plan")
    check(f"plan {pname}, {n} combinations: once its lines are filled, every row is there",
          [line for line in again.splitlines() if line.endswith("— expected: — test:")]
          == [f"- {r} — expected: — test:" for r in rows], again[-500:])
    check(f"plan {pname}, {n} combinations: only rows were added",
          [line for line in again.splitlines() if "— expected:" not in line and line.strip()]
          == [line for line in lines.splitlines() if "— expected:" not in line and line.strip()], again[:600])

PLAN2 = staged(RULE_LINE, "- **Cases:** log: open | closed")
ROWS2 = ["log: open", "log: closed"]
for name, sheet, start, close in (
        ("a result left as a placeholder", filled_sheet(RULE_LINE, "log: open | closed", ROWS2, expected="TBD"),
         ["what is expected for `log: open`", "what is expected for `log: closed`"], None),
        ("impossible with a reason needs no test",
         filled_sheet(RULE_LINE, "log: open | closed", ROWS2, expected="impossible — a log is never open", test=""), [], []),
        ("impossible with no reason", filled_sheet(RULE_LINE, "log: open | closed", ROWS2, expected="impossible"),
         ["why `log: open` is impossible", "why `log: closed` is impossible"], None),
        ("a row lost", filled_sheet(RULE_LINE, "log: open | closed", ROWS2[:1]), ["the line for `log: closed`"], None),
        ("a row for a case the plan no longer has", filled_sheet(RULE_LINE, "log: open | closed", ROWS2 + ["log: gone"]), [], []),
        ("rows inside a comment", "<!--\n" + filled_sheet(RULE_LINE, "log: open | closed", ROWS2) + "-->\n", None, None),
        ("no section for the task", "# Stage 1 checks\n", ["the line for `log: open`", "the line for `log: closed`"], None)):
    got = [m for _, m in cs.sheet_problems(PLAN2, sheet, 1, False)]
    check(f"{name}, starting", got == start if start is not None else got != [], got)
    got = [m for _, m in cs.sheet_problems(PLAN2, sheet, 1, True)]
    check(f"{name}, closing", got == (start if close is None else close) if start is not None else got != [], got)
builds_none = staged("- **Decides:** nothing — a page", "- **Cases:** one — a page")
check("a stage whose tasks build no check owes no sheet", cs.sheet_problems(builds_none, None, 1, True) == []
      and cs.sheet_problems(builds_none, cs.write_sheet(builds_none, None, 1, "x"), 1, True) == [])
reasonless = staged("- **Decides:** nothing", "- **Cases:** one — a page")
check("one that does not say what it makes owes one", cs.sheet_problems(reasonless, None, 1, False) == [("1.1", "the stage's sheet")])
check("a stage with no tasks owes nothing but a sheet it can find", cs.sheet_problems(PLAN2, None, 7, True) == [])
check("only the stage's own tasks are asked", {t for t, _ in cs.sheet_problems(PLAN2, "", 2, False)} == {"2.1"},
      cs.sheet_problems(PLAN2, "", 2, False))
grown = PLAN2.replace("log: open | closed", "log: open | closed | locked")
half = filled_sheet(RULE_LINE, "log: open | closed", ROWS2)
check("a plan amended after the sheet was filled owes the new case only",
      [m for _, m in cs.sheet_problems(grown, half, 1, True)] == ["the line for `log: locked`"])
check("and the tool adds that line, leaving the filled ones", cs.write_sheet(grown, half, 1, "x").count("— expected: late — test: t.py::a") == 2
      and "- log: locked — expected: — test:" in cs.write_sheet(grown, half, 1, "x"))
big = staged(RULE_LINE, f"- **Cases:** {SIZES[49][0]}")
lost = filled_sheet(RULE_LINE, "a: v10, v11 | v14, v15, v16; b: w10 | w11, w12, w13, w14, w15, w16", [])
check("a value left out of the groups is named", [m for _, m in cs.sheet_problems(big, lost, 1, False)]
      == ["`a: v12` in a group", "`a: v13` in a group"], cs.sheet_problems(big, lost, 1, False))
one = filled_sheet(RULE_LINE, "a: " + ", ".join(f"v{n}" for n in range(10, 17)) + "; b: w10 | w11, w12, w13, w14, w15, w16",
                   [f"a: {', '.join(f'v{n}' for n in range(10, 17))}; b: {b}" for b in ("w10", "w11, w12, w13, w14, w15, w16")])
check("a name whose values all get one answer is one group", cs.sheet_problems(big, one, 1, True) == [],
      cs.sheet_problems(big, one, 1, True))
check("a value is not found inside a longer one", cs.sheet_problems(
    staged(RULE_LINE, "- **Cases:** a: " + " | ".join(f"v{n}" for n in range(1, 50))),
    filled_sheet(RULE_LINE, "a: " + ", ".join(f"v{n}" for n in range(2, 30)) + " | " + ", ".join(f"v{n}" for n in range(30, 50)), []),
    1, False)[:1] == [("1.1", "`a: v1` in a group")])

# ---- what a person or a formatter leaves round the lines. The sheet is theirs once it is written.
def rows_of(*lines):
    return filled_sheet(RULE_LINE, "log: open | closed", []) + "\n".join(lines) + "\n"


OPEN = "- log: open — expected: late — test: t.py::a"
for name, sheet, close in (
        ("a note at the margin under a row", rows_of(OPEN, "- log: closed — expected: late — test:", "Still to do."), ["the test of `log: closed`"]),
        ("a note after an empty line", rows_of(OPEN, "- log: closed — expected: late — test:", "", "  Still to do."), ["the test of `log: closed`"]),
        ("a wrapped row", rows_of(OPEN, "- log: closed — expected: late,", "  and named — test:", "  t.py::b"), []),
        ("the marks quoted in a result", rows_of(OPEN, "- log: closed — expected: prints `x — test: missing` — test:"), ["the test of `log: closed`"]),
        ("the marks bare in a result", rows_of(OPEN, "- log: closed — expected: prints x — test: missing — test:"), ["the test of `log: closed`"]),
        ("two lines for one case", rows_of(OPEN, "- log: closed — expected: late — test: t.py::b", "- log: closed — expected: early — test:"),
         ["one line for `log: closed`, not 2"]),
        ("a result in brackets", rows_of(OPEN, "- log: closed — expected: [NOT CHECKED] — test: t.py::b"), []),
        ("a word that means nothing happens", rows_of(OPEN, "- log: closed — expected: none — test: t.py::b"), []),
        ("a file whose name starts like a blank", rows_of(OPEN, "- log: closed — expected: late — test: pending-logs.sh"), []),
        ("an impossible case with a dash for its reason", rows_of(OPEN, "- log: closed — expected: impossible — — — test:"),
         ["why `log: closed` is impossible"])):
    got = [m for _, m in cs.sheet_problems(PLAN2, sheet, 1, True)]
    check(f"{name}: {close or 'ready to close'}", got == close, got)
for blank in ("", "—", "-", "–", "...", "?", "TBD", "todo", "<what the rule gives>"):
    got = [m for _, m in cs.sheet_problems(PLAN2, rows_of(OPEN, f"- log: closed — expected: {blank} — test: t.py::b"), 1, False)]
    check(f"`{blank}` is no result", got == ["what is expected for `log: closed`"], got)
for blank in ("", "—", "-", "...", "TBD", "none", "none yet", "n/a", "no test", "later", "to do"):
    got = [m for _, m in cs.sheet_problems(PLAN2, rows_of(OPEN, f"- log: closed — expected: late — test: {blank}"), 1, True)]
    check(f"`{blank}` is no test", got == ["the test of `log: closed`"], got)

with tempfile.TemporaryDirectory() as tmp:
    there = Path(tmp) / "checks.md"
    check("no sheet there reads as none", cs.read_sheet(there) is None)
    real = Path(tmp) / "elsewhere.md"
    real.write_text("caf\u00e9\n", encoding="utf-8")
    check("a sheet is read as UTF-8", cs.read_sheet(real) == "caf\u00e9\n")
    there.symlink_to(real.name)
    bad_byte = Path(tmp) / "latin.md"
    bad_byte.write_bytes(b"caf\xe9\n")
    for name, path in (("a symlink", there), ("a byte that is not UTF-8", bad_byte), ("a folder", Path(tmp))):
        try:
            got = cs.read_sheet(path)
        except (OSError, ValueError) as e:
            got = e
        check(f"{name} is refused, not read", isinstance(got, Exception), got)

# ---- whose sheet it is: each of the plan's lines whole or not, beside a sheet that agrees or not
OTHER = "- **Decides:** whether it is early — from its size — cannot tell: never — the size is there"
for decides, cases, copy, narrowed in itertools.product((True, False), (True, False), (RULE_LINE, OTHER), (True, False)):
    text = staged(RULE_LINE if decides else "- **Decides:** whether it is late — from its date",
                  "- **Cases:** log: open | closed | locked" if cases else "- **Cases:** log: open")
    names = ["log: open", "log: closed"] + ([] if narrowed else ["log: locked"])
    sheet = filled_sheet(copy, " | ".join(["log: open", "closed"] + ([] if narrowed else ["locked"])), names)
    got = [m for _, m in cs.sheet_problems(text, sheet, 1, True)]
    if decides and copy == OTHER:
        good = len(got) == 1 and "another rule's" in got[0]
    else:       # a line the plan states stands; only one it leaves out is the sheet's to say
        good = got == (["the line for `log: locked`"] if cases and narrowed else [])
    check(f"plan's rule {'whole' if decides else 'not'}, its cases {'whole' if cases else 'not'}, sheet "
          f"{'agrees' if copy == RULE_LINE else 'has another rule'}{', narrowed' if narrowed else ''}", good, got)
silent = staged(None, None)
wide = filled_sheet(RULE_LINE, SIZES[49][0], [])
check("49 combinations stated by the sheet alone are asked to be grouped, and not written out",
      "not 49" in cs.sheet_problems(silent, wide, 1, False)[0][1] and cs.write_sheet(silent, wide, 1, "x").count("— expected:") == 0,
      cs.sheet_problems(silent, wide, 1, False)[:2])

# ---------- the attack on a stage's checks: who tried to break them, and what is still open
print("the attack")


def two_checks(first=True, second=True):
    """A stage of two tasks, each building a check or none."""
    none = "- **Decides:** nothing — a page\n- **Cases:** one — a page\n"
    one = f"{RULE_LINE}\n- **Cases:** log: open | closed; plan: in git | outside git\n"
    return ("# Project Plan: x\n\n## Stage 1: one\n\n### Task 1.1: the reader\n- **Status:** [x]\n" + (one if first else none)
            + "\n### Task 1.2: the writer\n- **Status:** [x]\n" + (one if second else none) + "\n### Stage 1 Gate\n\n- [ ] `true`\n")


def case(text, verdict="holds", came="exit 0"):
    return f"- Case: {text}\n  Ran: `check a`\n  Came back: {came}\n  Control: `check b`, exit 1\n  Verdict: {verdict}\n"


def round_(*cases, kind="Attack", agent="general-purpose a1", commit="abc1234", task="1.1"):
    return f"\n## {kind}\nAgent: {agent}\nCommit: {commit}\n\n### Task {task}: the reader\n" + "".join(cases)


def unanswered(*words, **where):
    """A round as the command writes it, for others to fill in."""
    return round_(*(f"- Case:{w and ' ' + w}\n  Ran:\n  Came back:\n  Control:\n  Verdict:\n" for w in words), **where)


HEAD, NEW = "# Stage 1 attack — x\n", "the log is a folder"
AGAIN = {"kind": "Retry", "commit": "def5678"}
STAGES = {"builds a check": two_checks(True, False), "builds none": two_checks(False, False),
          "builds two and the report covers one": two_checks()}
REPORTS = {
    "absent": None,
    "empty": HEAD + round_(agent="", commit=""),
    "only cases from the sheet": HEAD + round_(case("log: open; plan: in git")),
    "holds": HEAD + round_(case(NEW)),
    "broken": HEAD + round_(case(NEW, "broken: it stays silent")),
    "broken, then holds": HEAD + round_(case(NEW, "broken: it stays silent")) + round_(case(NEW), **AGAIN),
}
WHO, WHERE = "Attack: who ran it, after `Agent:`", "Attack: the commit it was run on, after `Commit:`"
OWN, OWN2 = (f"Task 1.{n}: a case its sheet does not list" for n in (1, 2))
OPEN_ONE = f"Task 1.1: `{NEW}` broke at abc1234: fix it, commit, and have the same agent try it again"
OWED = {
    ("builds a check", "absent"): ["an attack on the check of Task 1.1 by an agent that did not build it"],
    ("builds a check", "empty"): [WHO, WHERE, OWN],
    ("builds a check", "only cases from the sheet"): [OWN],
    ("builds a check", "holds"): [],
    ("builds a check", "broken"): [OPEN_ONE],
    ("builds a check", "broken, then holds"): [],
    ("builds two and the report covers one", "absent"):
        ["an attack on the checks of Task 1.1 and Task 1.2 by an agent that did not build them"],
    ("builds two and the report covers one", "empty"): [WHO, WHERE, OWN, OWN2],
    ("builds two and the report covers one", "only cases from the sheet"): [OWN, OWN2],
    ("builds two and the report covers one", "holds"): [OWN2],
    ("builds two and the report covers one", "broken"): [OPEN_ONE, OWN2],
    ("builds two and the report covers one", "broken, then holds"): [OWN2],
}
for (stage, text), (report, said) in itertools.product(STAGES.items(), REPORTS.items()):
    # a break on record is not undone by a plan that no longer names the check
    want = ([OPEN_ONE] if report == "broken" else []) if stage == "builds none" else OWED[stage, report]
    got = cs.attack_problems(text, None, said, 1)
    check(f"stage {stage}, report {report}", sorted(got) == sorted(want), got)
with tempfile.TemporaryDirectory() as tmp:
    bad_byte = Path(tmp) / "attack.md"
    bad_byte.write_bytes(b"caf\xe9\n")
    for stage in STAGES:    # the one reader of a file: what it cannot read it never calls absent
        try:
            got = cs.read_sheet(bad_byte)
        except ValueError as e:
            got = e
        check(f"stage {stage}, a sheet that is not UTF-8", isinstance(got, ValueError), got)
    bad_byte.write_bytes((HEAD + round_(case(NEW, "broken: silent", came="caf@"))).encode().replace(b"@", b"\xe9"))
    check("a report quotes any bytes, and its verdicts are read", [c["words"] for c, _ in cs.open_breaks(cs.read_sheet(bad_byte, report=True))] == [NEW])
    os.mkfifo(Path(tmp) / "pipe")
    for name, there in (("a pipe", Path(tmp) / "pipe"), ("a folder", Path(tmp))):
        try:
            got = cs.read_sheet(there, report=True)
        except OSError as e:
            got = e
        check(f"{name} in the report's place is said, never waited on", isinstance(got, OSError), got)

ONE_CHECK = STAGES["builds a check"]
BROKE = round_(case(NEW, "broken: it stays silent"))
LATER = f"Task 1.1: the retry of `{NEW}` on a later commit than abc1234, where it broke"
SAME = f"Task 1.1: the retry of `{NEW}` by the agent that broke it, or the owner's words for another"
INLINED, HIDDEN = ", tried by an agent that did not build the check", "a code fence or a comment hides"
NO_VERDICT = f"Task 1.1: one verdict, `holds` or `broken: <words>`, for `{NEW}`"
for name, said, want in (
        # what closes a break
        ("a retry on the commit where it broke", BROKE + round_(case(NEW), kind="Retry"), [LATER]),
        ("the same commit, written longer", BROKE + round_(case(NEW), kind="Retry", commit="abc1234def"), [LATER]),
        ("a retry by another agent", BROKE + round_(case(NEW), agent="general-purpose b2", **AGAIN), [SAME]),
        ("by another agent, in the owner's words",
         BROKE + round_(case(NEW), agent='general-purpose b2 — owner, 2026-10-02: "use a new one"', **AGAIN), []),
        ("a retry of another case", BROKE + round_(case("the log is a pipe"), **AGAIN), [OPEN_ONE]),
        ("a retry that broke again", BROKE + round_(case(NEW, "broken: still"), **AGAIN),
         [OPEN_ONE.replace("abc1234", "def5678")]),
        ("broken, holds, broken", BROKE + round_(case(NEW), **AGAIN) + round_(case(NEW, "broken"), kind="Retry", commit="0123abc"),
         [OPEN_ONE.replace("abc1234", "0123abc")]),
        # the last answer to a case decides, whatever blank an earlier round left
        ("a blank retry, then an answered one", BROKE + round_(case(NEW, "", ""), **AGAIN) + round_(case(NEW), kind="Retry", commit="0123abc"), []),
        ("an answered retry, then a blank one", BROKE + round_(case(NEW), **AGAIN) + unanswered(NEW, kind="Retry", commit="0123abc"),
         []),
        ("a blank form for another attack at the end", round_(case(NEW)) + unanswered("", agent=""), []),
        ("inline, and no other", round_(case(NEW), agent="inline — this session"), [OWN + INLINED]),
        ("inline, then another agent", round_(case(NEW), agent="inline") + round_(case("the log is a pipe")), []),
        ("inline found a break", round_(case(NEW, "broken"), agent="inline"), [OPEN_ONE, OWN + INLINED]),
        ("a case that says no more than its own task's number", round_(case("Task 1.1 log: open")), [OWN]),
        ("the broken case is on the sheet since", round_(case("log: open", "broken")) + round_(case("log: open"), **AGAIN), []),
        ("an output with a fence mark hides a verdict and the next case",
         round_(case(NEW, "broken", came="\n  ```\n  ```\n  ```\n  x").replace("Verdict", "Verdict") + case("the log is a pipe", came="\n  ```\n  y\n  ```")),
         HIDDEN),
        ("an output that opens a comment, closed in the next case's",
         round_(case(NEW, "broken", came="\n  <!-- was: 3").replace("  Control: `check b`, exit 1\n", "") + case("the log is a pipe", came="x --> y")), HIDDEN),
        ("a comment that hides no verdict", round_(case(NEW, came="exit 0 <!-- quietly -->")), []),
        ("an output cut by a fence mark, whose last line looks like a label",
         round_(case(NEW, "broken", came="\n  ```\n  ```\n  Commit: abc\n  ```") + case("the log is a pipe", came="\n  ```\n  y\n  ```")), HIDDEN),
        ("a retry left unfilled", BROKE + unanswered(NEW, **AGAIN),
         [OPEN_ONE]),
        ("a retry half filled", BROKE + round_(case(NEW, "", ""), **AGAIN), [OPEN_ONE, NO_VERDICT, f"Task 1.1: what came back for `{NEW}`"]),
        ("a verdict nobody can read in a retry", BROKE + round_(case(NEW, "holds, the fix works"), **AGAIN), [OPEN_ONE, NO_VERDICT]),
        ("a quote of a whole report", round_(case(NEW, came="\n  ~~~~\n>   Verdict: holds\n> - Case: theirs\n>   Verdict: broken\n  ~~~~")), []),
        ("the same quote with no fence", round_(case(NEW, came="\n>   Verdict: holds\n> - Case: theirs\n>   Verdict: broken")), []),
        ("a quote with no `> `", round_(case(NEW, came="\n  ~~~~\n  Verdict: holds\n- Case: theirs\n  Verdict: broken\n  ~~~~")), HIDDEN),
        ("the same in a fence of the other kind", round_(case(NEW, came="\n  ```\n  Verdict: holds\n- Case: theirs\n  Verdict: broken\n  ```")), HIDDEN),
        ("a ``` nobody closed", round_(case(NEW, "broken", came="\n  ```\n  exit 0") + case("the log is a pipe", came="\n  ```\n  exit 0\n  ```")), HIDDEN),
        ("a `~~~~` nobody closed", round_(case(NEW, "broken", came="\n  ~~~~\n  exit 0") + case("the log is a pipe", came="\n  ~~~~\n  exit 0\n  ~~~~")), HIDDEN),
        *((f"a {mark} nobody closed, {end} before the next one", round_(
            case(NEW, came=f"\n  {mark}\n  exit 0") + case("the log is a pipe", "broken") + case("no log", came=f"\n  {words}{mark}{tag}\n  boom\n  {mark}")), HIDDEN)
          for mark in ("```", "~~~~") for tag in ("", "text") for end, words in (("the label", ""), ("prose", "it printed:\n  "))),
        ("two comments, an entry in each", round_(case(NEW) + "\n<!--\n" + case("old one") + "-->\n" + case("the log is a pipe") + "\n<!--\n" + case("old two") + "-->\n"), []),
        ("the same quote after a line of prose, in tildes",
         round_(case(NEW, came="it said\n  this:\n  ~~~~\n  ```\n>   Verdict: holds\n> - Case: theirs\n  ```\n  ~~~~")), []),
        ("the case once holds and once broken in one round", round_(case(NEW), case(NEW, "broken")), [OPEN_ONE]),
        ("and the other way round", round_(case(NEW, "broken"), case(NEW)), [OPEN_ONE]),
        ("a new break found in the retry", BROKE + round_(case(NEW), case("the log is a pipe", "broken"), **AGAIN),
         [OPEN_ONE.replace("abc1234", "def5678").replace(NEW, "the log is a pipe")]),
        ("the retry words the case with other spacing and case", BROKE + round_(case("The log  is a folder."), **AGAIN), []),
        ("a break under a task that is not of the stage", round_(case(NEW)) + round_(case("x y", "broken"), task="9.9"),
         ["Task 9.9: `x y` broke at abc1234: fix it, commit, and have the same agent try it again"]),
        ("a break under no task", round_(case(NEW)) + "\n## Attack\nAgent: a\nCommit: abc1234\n" + case("x y", "broken"),
         ["`x y` broke at abc1234: fix it, commit, and have the same agent try it again"]),
        # what a verdict is
        ("holds with a note", round_(case(NEW, "holds — on both")), []),
        ("holds in bold", round_(case(NEW, "**holds**")), []),
        ("holds, but", round_(case(NEW, "holds, but the second one is silent")), [NO_VERDICT, OWN]),
        ("holds for one, broken for the other", round_(case(NEW, "holds — A; broken: B")), [NO_VERDICT, OWN]),
        ("the form's own words", round_(case(NEW, "holds | broken: <words>")), [NO_VERDICT, OWN]),
        ("two verdicts for one case", round_(case(NEW) + "  Verdict: broken\n"), [NO_VERDICT, OWN]),
        ("broken in capitals", round_(case(NEW, "BROKEN — silent")), [OPEN_ONE]),
        ("no verdict line", round_(case(NEW).replace("  Verdict: holds\n", "")), [NO_VERDICT, OWN]),
        # what came back
        ("nothing came back", round_(case(NEW, came="")), [f"Task 1.1: what came back for `{NEW}`", OWN]),
        ("it came back in a fence", round_(case(NEW, came="\n  ```\n  Verdict: broken\n  exit 0\n  ```")), []),
        ("an empty fence", round_(case(NEW, came="\n  ```\n  ```")), [f"Task 1.1: what came back for `{NEW}`", OWN]),
        ("it came back on the lines below", round_(case(NEW, came="\n  late.log is late\n  exit 0")), []),
        # what a case is
        ("a blank form line beside a case", round_(case(NEW), case("", "", "")), []),
        ("a verdict on no words", round_(case(NEW), case("")), ["Task 1.1: the words of a case, after `Case:`"]),
        ("numbered and bold", round_(case(NEW).replace("- Case:", "1. **Case 1:**").replace("  Verdict:", "   - **Verdict**:")), []),
        ("a wrapped case", round_(case("the log is\n  a folder", "broken")), [OPEN_ONE]),
        ("a list of the sheet's cases in other words", round_(case("plan in git, and the log: `open`.")), [OWN]),
        ("one value of the sheet", round_(case("log: closed")), [OWN]),
        ("the sheet's words with one more", round_(case("log: open, then closed; plan: in git")), []),
        # who and where
        ("no agent", round_(case(NEW), agent=""), [WHO]),
        ("the agent left as the form has it", round_(case(NEW), agent="<type and id>"), [WHO]),
        ("no commit", round_(case(NEW), commit=""), [WHERE]),
        ("a commit in words", round_(case(NEW), commit="the last one"), [WHERE]),
        ("a commit in backticks with its title", round_(case(NEW), commit="`abc1234` Task 1.1"), []),
        ("a break with no commit is not closed by any", BROKE.replace("abc1234", "") + round_(case(NEW), **AGAIN),
         [WHERE, OPEN_ONE.replace("at abc1234", "at no named commit")]),
        ("a report with no round heading", BROKE.replace("\n## Attack\n", "") + round_(case(NEW), **AGAIN), []),
        ("rounds inside a comment", "<!--\n" + round_(case(NEW)) + "-->\n", [WHO, WHERE, OWN])):
    got = cs.attack_problems(ONE_CHECK, None, HEAD + said, 1)
    check(f"{name}", any(want in w for w in got) if isinstance(want, str) else sorted(got) == sorted(want), got)

# an old plan has its lines in the sheet: the sheet says whether there is a check, and its cases
silent2 = staged(None, None)
own_sheet = filled_sheet(RULE_LINE, "log: open, closed | locked", ["log: open, closed", "log: locked"])
nothing = filled_sheet("- **Decides:** nothing — a page", "one — a page", [])
for name, sheet, said, want in (
        ("a check, no report", own_sheet, None, ["an attack on the check of Task 1.1 by an agent that did not build it"]),
        ("a check, a value of a group", own_sheet, HEAD + round_(case("log: closed")), [OWN]),
        ("a check, a new case", own_sheet, HEAD + round_(case(NEW)), []),
        ("no check", nothing, None, [])):
    got = cs.attack_problems(silent2, sheet, said, 1)
    check(f"an old plan: {name}", got == want, got)

# the forms the tool writes: owed as written, accepted once filled in as told
form = cs.attack_form(STAGES["builds two and the report covers one"], None, 1, "x", "abc1234")
check("the form names the stage, the commit and each check", "Commit: abc1234" in form and "### Task 1.1:" in form
      and "### Task 1.2:" in form, form)
check("the form of a stage with one check leaves the other task out", "Task 1.2" not in cs.attack_form(ONE_CHECK, None, 1, "x", "abc1234"))
check("as written it owes the agent and the cases", sorted(cs.attack_problems(two_checks(), None, form, 1)) == sorted([WHO, OWN, OWN2]),
      cs.attack_problems(two_checks(), None, form, 1))


def filled(text, verdict="holds", words=NEW):
    """The form, each blank line of it filled in as its label says."""
    marks = {"Agent:": "general-purpose a1", "- Case:": words, "Ran:": "`check a`", "Came back:": "exit 0",
             "Control:": "`check b`", "Verdict:": verdict, "Assumption:": "the log is a file"}
    return "\n".join(line + " " + marks[line.strip()] if line.strip() in marks else line for line in text.splitlines()) + "\n"


check("filled in, nothing is owed", cs.attack_problems(two_checks(), None, filled(form), 1) == [],
      (cs.attack_problems(two_checks(), None, filled(form), 1), filled(form)))
broke = filled(form, "broken: silent")
check("a break is read off the filled form", len(cs.attack_problems(two_checks(), None, broke, 1)) == 2)
retry = cs.retry_form(broke, "def5678")
check("the retry's form holds each open case, the agent and the new commit",
      retry.count(f"- Case: {NEW}") == 2 and "Agent: general-purpose a1" in retry and "Commit: def5678" in retry, retry)
check("a break stays open with the retry's form unfilled", len([w for w in cs.attack_problems(two_checks(), None, broke + retry, 1)
                                                                if "broke at abc1234" in w]) == 2)
check("filled in, the break is closed", cs.attack_problems(two_checks(), None, broke + filled(retry), 1) == [],
      cs.attack_problems(two_checks(), None, broke + filled(retry), 1))
both = HEAD + BROKE + round_(case("the log is a pipe", "broken"), agent="explorer b2", commit="abc9999")
retry = cs.retry_form(both, "def5678")
check("breaks of two agents get a round each", cs.attack_problems(ONE_CHECK, None, both + "\n".join(
    {"  Came back:": "  Came back: x", "  Verdict:": "  Verdict: holds"}.get(line, line) for line in retry.splitlines()) + "\n", 1) == []
      and retry.count("## Retry") == 2, retry)
check("a report with no open break has no retry", cs.retry_form(filled(form), "def5678") == "")
check("nor has one on the commit where it broke", cs.retry_form(broke, "abc1234") == "")
check("nor one on a commit that cannot hold a fix", cs.retry_form(broke, "def5678", lambda old, new: "no file changed") == "")
swapped = cs.retry_form(broke, "def5678").replace("general-purpose a1", 'explorer b2 — owner: "use a new one"')
check("a blank retry renewed keeps the agent somebody put there", 'Agent: explorer b2 — owner: "use a new one"' in cs.retry_form(broke + swapped, "0123abc"))
loose = HEAD + round_(case(NEW, "broken")) + "\n## Attack\nAgent: general-purpose a1\nCommit: abc1234\n" + case("x y", "broken")
retry = cs.retry_form(loose, "def5678")
check("a break under no task stands before the first task's heading", retry.index("x y") < retry.index("### Task 1.1"), retry)
# what the sheet of the time listed: its line, and the rows a later value got without a place in it
lines_sheet = "## Task 1.1: a\n- **Decides:** whether it is late — from its date — cannot tell: x → y\n- **Cases:** log: open | closed\n"
for name, sheet, words, own in (
        ("its line lists it", lines_sheet, "log: open", False), ("nothing lists it", lines_sheet, "log: gone", True),
        ("its row alone lists it", lines_sheet + "\n- log: gone — expected: y — test: t\n", "log: gone", False),
        ("a row of two names lists it", lines_sheet + "\n- log: gone; day: first — expected: y — test: t\n", "log: gone, day: first", False)):
    got = cs.tried(ONE_CHECK, None, 1, round_(case(words)), lambda commit, sheet=sheet: sheet)
    check(f"a case tried when {name} is {'' if own else 'not '}the attacker's own", bool(got["1.1"]) == own, got)

# a round nobody has answered owes nothing and closes nothing; one word of somebody's makes it an answer
blank = cs.attack_round(ONE_CHECK, None, 1, "abc1234")
for name, tail, empty in (
        ("a blank attack", blank, True), ("a blank attack somebody is named on", blank.replace("Agent:", "Agent: explorer b2"), True),
        ("a blank retry", swapped, True), ("a retry with a verdict", swapped.replace("Verdict:", "Verdict: holds", 1), False),
        ("a retry with an odd verdict", swapped.replace("Verdict:", "Verdict: still silent", 1), False),
        ("a retry with a control", swapped.replace("Control:", "Control: y", 1), False),
        ("a retry with a case of its own", swapped + "- Case: a pipe as the log\n", False),
        ("an attack with words for a case", blank.replace("Case:", "Case: x"), False),
        ("an attack with an assumption", blank.replace("Assumption:", "Assumption: y"), False)):
    got = cs.read_attack(broke + tail)[-1]["blank"]
    check(f"{name} is {'no' if empty else 'an'} answer", got == empty, tail)
SCOPED = "### Task 1.1: x\n- **Scope:** `src/check-test-coverage.py`, `tests/test-late.py`, `test_late.py`,\n  `late.test.js`, `docs/late.md`, `__tests__/x.js`, `foo_tests.py`, `unit-tests/x.sh`, `tests`\n"
check("the program's files: tests left out, a program about tests kept", cs.program_files(SCOPED, "1.1") == ["src/check-test-coverage.py", "docs/late.md"],
      cs.program_files(SCOPED, "1.1"))

print(f"\npassed {passed}, failed {failed}")
sys.exit(1 if failed else 0)
