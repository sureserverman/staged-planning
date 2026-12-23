#!/usr/bin/env python3
"""Structure suite for the review-cost rules — run directly (CI convention):

    python3 core/skills/executing-plans/tests/test-review-cost-contract.py

PROSE contracts, not behavior: the suite asserts each rule is stated in every copy an
author or executor reads, using the shared negation screening
(test-gate-remediation-contract.py's affirms_claim). What it pins:

  1. `Review: required` is granted by the risk list's paths, never by a word. task-fields.md
     § `Review:` and review-scope.md (core and any host override) say it goes only on a
     task whose `Scope:` names a risk-listed path; no sentence in either grants it for the
     words identity, permission or protocol unless that sentence is negated.
  2. A re-review after a Critical fix covers the fix diff only, and Tier-1's Important
     findings are carried to the gate as advisory. Stated in task-execution.md § Tier 1 and
     stage-gate.md, every copy. The rest of the class — every place that re-dispatches a
     review after a Critical fix (SKILL.md's Tier-1 rule, close-out.md's Tier-2 step) —
     scopes that re-dispatch to the fix diff, so no copy still orders a fresh full review.
  3. After a repair, no record is re-proved for drift. § If the gate fails in
     stage-gate.md, every copy, says proof drift the repair causes is reported by the
     record audit as advisory, and no copy still orders a re-proof of drifted records
     (2.2.0: drift is reported, never blocking).
  4. Below `high`, the gate evaluator is skipped when a recorded command decides the goal.
     stage-gate.md, every copy, holds § Skipped when a recorded command decides the goal:
     the rule, the report line (`evaluator: skipped — goal command`) and demo.md's
     `Decided by:` form. The statements of when the gate evaluator runs carry the
     exception, each pinned: stage-gate.md's opening line, closed-at-two list, "tier's
     call" sentence and demo stand-in paragraph (four pointers outside the subsection);
     SKILL.md's evaluator paragraph and its gate-report reasons bullet (four reasons), or
     the reference a host moved them to;
     review-scope.md's two tables (their standard rows); light-plans.md item 4;
     plan-document-template.md's evaluator comment; README.md's standard row (core). Every
     copy of each. A new statement elsewhere is not found by this
     suite.
  5. One demo per plan (2.2.0). In every review-scope.md copy, both tables' `standard` and
     `high` rows put the gate evaluator "at the plan's last gate", the `light` and `none`
     rows fund none, and the close-out column funds none ("the last gate's demo is the
     plan's demo"). Every trunk's evaluator paragraph (or its host's moved
     section) says the same, and an Outcome the
     session cannot show is "not shown here", a residual and a close-out `ACTION NEEDED:`.
  6. The attack on a check (5.5.0): once per stage that builds a check, at every tier. Every
     review-scope.md copy says so and names it as the exception to "a dispatch is tiered";
     every stage-gate.md copy holds § The attack on the stage's checks with the command, the
     dispatch's description, the same agent for the retry, the owner's decision when it cannot
     be reached, and this host's own way to continue an agent; every trunk's gate step,
     authorization section and Stop conditions name it, and light-plans.md, core/README.md and README.md do.

The failure it guards against: an author who reads "touches something risky" as "mentions
something risky" marks 8 of 17 tasks `Review: required` in one master, and each buys a
Tier-1 review plus a re-review the stage's Tier-2 pass would have covered anyway.
"""
import importlib.util
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
SKILLS = os.path.dirname(os.path.dirname(HERE))
REPO = os.path.dirname(os.path.dirname(SKILLS))
TASKFIELDS = os.path.join(SKILLS, "planning-projects", "references", "task-fields.md")
REVIEWSCOPE = "skills/executing-plans/references/review-scope.md"
TASKEXEC = "skills/executing-plans/references/task-execution.md"
STAGEGATE = "skills/executing-plans/references/stage-gate.md"
TRUNK = "skills/executing-plans/SKILL.md"
CLOSEOUT = "skills/executing-plans/references/close-out.md"
HELPER = os.path.join(HERE, "test-gate-remediation-contract.py")

spec = importlib.util.spec_from_file_location("_gate_contract", HELPER)
_helper = importlib.util.module_from_spec(spec)
spec.loader.exec_module(_helper)
affirms_claim = _helper.affirms_claim
NEGATION_RE = _helper.NEGATION_RE


def affirms_phrase(hay, target_pat):
    """affirms_claim, with the matched phrase itself blanked before the screen.

    For a rule whose own words are on the negation list: "Important findings are carried
    to the gate as advisory" names `advisory` as its subject, and affirms_claim reads that
    word as the clause withdrawing itself. Everything else in the clause is still screened.
    """
    for m in re.finditer(target_pat, hay, re.I | re.S):
        starts = [b.end() for b in _helper.CLAUSE_START.finditer(hay[:m.start()])]
        after = _helper.SENTENCE_END.search(hay, m.end())
        lo = starts[-1] if starts else 0
        span = hay[lo:m.start()] + " " + hay[m.end():(after.start() if after else len(hay))]
        if not NEGATION_RE.search(re.sub(r"`[^`]*`", " ", span)):
            return True
    return False

FAILED = []


def check(name, ok, detail=""):
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else f" — {detail}"))
    if not ok:
        FAILED.append(name)


def ws(pattern):
    """Every space may be any whitespace run: the references are hard-wrapped."""
    return re.sub(r" ", r"\\s+", pattern)


def read(path):
    if path.endswith(TRUNK):
        return _helper.trunk_text(path)
    with open(path, encoding="utf-8") as fh:
        return fh.read()


def section(text, start_pat, end_pat):
    m = re.search(start_pat, text, re.M)
    if not m:
        return ""
    rest = text[m.start():]
    e = re.search(end_pat, rest[1:], re.M)
    return rest[: e.start() + 1] if e else rest


def evaluator_rule(text):
    """The trunk's evaluator paragraph, or the section a host's reference holds it as."""
    return (section(text, r"^\*\*Independent evaluator for non-command checks\.\*\*",
                    r"^\*\*(?!Independent)")
            or section(text, r"^## Independent evaluator for non-command checks", r"^### "))


def copies(rel):
    """The core file under core/ and every host override of it, as (label, path)."""
    out = [("core/" + rel, os.path.join(REPO, "core", rel))]
    hosts = os.path.join(REPO, "hosts")
    for host in sorted(os.listdir(hosts)):
        p = os.path.join(hosts, host, "overrides", rel)
        if os.path.isfile(p):
            out.append((f"hosts/{host}/overrides/{rel}", p))
    return out


def sentences(text):
    """Sentences, with a table row, list item or heading also ending one."""
    text = re.sub(r"\n(?=[ \t]*(?:[-*+|] |\d+\. |#|```|>))", ".\n", text)
    return re.split(r"(?<=[.;])\s+", text)


FIX_DIFF_ONLY = ws(r"re-review after a Critical fix covers the fix diff only")
IMPORTANT_TO_GATE = ws(r"Important findings are carried to the gate as advisory")
REDISPATCH_SCOPED = r"re-(?:dispatch|spawn)(?: the review)?\s+over\s+the\s+fix\s+diff\s+only"
DRIFT_REPORTED = ws(r"Proof drift the repair causes is reported by the record audit as advisory")
REPROVE_DRIFTED = r"re-prove\s+the\s+drifted"
SKIP_HEAD = r"^### Skipped when a recorded command decides the goal\s*$"
SKIP_RULE = ws(r"the gate evaluator is skipped at a gate whose `\(goal\)` check is a command "
               r"the executor ran green and recorded")
SKIP_EXCEPTION = ws(r"unless a recorded goal command decides it")
LIGHTPLANS = "skills/executing-plans/references/light-plans.md"
GRANT_BY_PATH = ws(r"only on a task whose `Scope:` names a risk-listed path")
KEYWORD = re.compile(r"\b(?:identity|permissions?|protocols?)\b", re.I)


def keyword_grants(text):
    """Sentences naming `Review: required` and a keyword, with no negation in them."""
    bad = []
    for s in sentences(text):
        if "Review: required" in s and KEYWORD.search(s) \
                and not NEGATION_RE.search(re.sub(r"`[^`]*`", " ", s)):
            bad.append(" ".join(s.split())[:120])
    return bad


def main():
    # --- 1. `Review: required` follows the risk list, not keywords ----------------------
    review = section(read(TASKFIELDS), r"^### `Review:`", r"^### ")
    check("task-fields: § `Review:` located", bool(review))
    check("task-fields: `Review: required` only on a task whose Scope names a risk-listed path",
          affirms_claim(review, GRANT_BY_PATH),
          "no non-negated 'only on a task whose `Scope:` names a risk-listed path'")
    bad = keyword_grants(review)
    check("task-fields: no sentence grants `Review: required` by keyword", not bad,
          "; ".join(bad))
    for label, path in copies(REVIEWSCOPE):
        text = read(path)
        check(f"{label}: `Review: required` only on a task whose Scope names a risk-listed path",
              affirms_claim(text, GRANT_BY_PATH),
              "no non-negated 'only on a task whose `Scope:` names a risk-listed path'")
        bad = keyword_grants(text)
        check(f"{label}: no sentence grants `Review: required` by keyword", not bad,
              "; ".join(bad))

    # --- 2. re-review the fix diff only; Important waits for the gate -------------------
    for rel in (TASKEXEC, STAGEGATE):
        for label, path in copies(rel):
            text = read(path)
            check(f"{label}: the re-review after a Critical fix covers the fix diff only",
                  affirms_claim(text, FIX_DIFF_ONLY),
                  "no non-negated 're-review after a Critical fix covers the fix diff only'")
            check(f"{label}: Important findings are carried to the gate as advisory",
                  affirms_phrase(text, IMPORTANT_TO_GATE),
                  "no non-negated 'Important findings are carried to the gate as advisory'")
    tier1 = re.compile(r"\*\*Critical → blocking\.\*\*.*?(?=\n- \*\*)", re.S)
    for label, path in copies(TASKEXEC):
        m = tier1.search(read(path))
        check(f"{label}: the Tier-1 Critical bullet re-dispatches over the fix diff only",
              bool(m) and re.search(REDISPATCH_SCOPED, m.group(0)) is not None,
              "the Critical bullet re-dispatches the review without scoping it to the fix diff")
    for label, path in copies(TRUNK):
        rule6 = section(read(path), r"^6\. \*\*Quick review gate", r"^7\. ")
        check(f"{label}: rule 6 re-dispatches over the fix diff only",
              bool(rule6) and re.search(REDISPATCH_SCOPED, rule6) is not None,
              "rule 6's Critical re-dispatch is not scoped to the fix diff")
    for label, path in copies(CLOSEOUT):
        step = section(read(path), r"^2a\. ", r"\n(?=\S)")
        check(f"{label}: step 2a re-dispatches over the fix diff only",
              bool(step) and re.search(REDISPATCH_SCOPED, step) is not None,
              "step 2a's Critical re-dispatch is not scoped to the fix diff")

    # --- 3. after a repair, drift is reported, never re-proved ---------------------------
    for label, path in copies(STAGEGATE):
        fails = section(read(path), r"^## If the gate fails", r"^## ")
        check(f"{label}: § If the gate fails reports proof drift as advisory",
              bool(fails) and affirms_phrase(fails, DRIFT_REPORTED),
              "no non-negated 'Proof drift the repair causes is reported …' in § If the gate fails")
        check(f"{label}: no copy still orders a re-proof of drifted records",
              re.search(REPROVE_DRIFTED, read(path), re.I) is None,
              "a 're-prove the drifted …' order is still in the file")

    # --- 4. the gate evaluator is skipped when a recorded command decides the goal -------
    for label, path in copies(STAGEGATE):
        sub = section(read(path), SKIP_HEAD, r"^#{1,3} (?!Skipped when)")
        check(f"{label}: holds § Skipped when a recorded command decides the goal", bool(sub),
              "no '### Skipped when a recorded command decides the goal' heading")
        check(f"{label}: states the skip rule", affirms_claim(sub, SKIP_RULE),
              "no non-negated 'the gate evaluator is skipped at a gate whose `(goal)` check is "
              "a command the executor ran green and recorded'")
        for token in ("evaluator: skipped — goal command", "Decided by:",
                      "an excuse word does not excuse a mandated evaluator"):
            check(f"{label}: the skip subsection names `{token}`", token in " ".join(sub.split()),
                  f"'{token}' missing from the subsection")
    for label, path in copies(STAGEGATE):
        text = read(path)
        sub = section(text, SKIP_HEAD, r"^#{1,3} (?!Skipped when)")
        n = len(re.findall(ws(r"§ Skipped when a recorded command decides the goal"),
                           text.replace(sub, "")))
        check(f"{label}: four statements outside the subsection point to it", n >= 4,
              f"{n} pointer(s) to § Skipped when a recorded command decides the goal")
    for label, path in copies(TRUNK):
        bullet = re.search(r"^- \*\*The gate report names every review that ran.*$", read(path), re.M)
        check(f"{label}: the gate-report bullet lists the skip as a fourth reason",
              bool(bullet) and "**four** reasons" in bullet.group(0)
              and "Skipped when a recorded command decides the goal" in bullet.group(0),
              "the bullet does not name four reasons with the skip pointer")
    for label, path in (copies("skills/planning-projects/references/plan-document-template.md")
                        + [("core/README.md", os.path.join(REPO, "core", "README.md"))]):
        check(f"{label}: its evaluator statement carries the skip exception",
              re.search(SKIP_EXCEPTION, read(path)) is not None,
              "no 'unless a recorded goal command decides it'")
    for label, path in copies(TRUNK):
        para = evaluator_rule(read(path))
        check(f"{label}: the evaluator paragraph carries the skip exception",
              bool(para) and re.search(SKIP_EXCEPTION, para) is not None,
              "no 'unless a recorded goal command decides it' in the evaluator paragraph")
    for label, path in copies(REVIEWSCOPE):
        rows = [ln for ln in read(path).splitlines()
                if re.match(r"^\| (?:\*\*light\*\*|\*\*standard\*\*|`light`|`standard`) \|", ln)]
        check(f"{label}: both tables' light and standard rows carry the skip exception",
              len(rows) == 4 and all(re.search(SKIP_EXCEPTION, r) for r in rows
                                      if re.match(r"^\| (?:\*\*standard\*\*|`standard`) \|", r)),
              f"{len(rows)} rows, {sum(bool(re.search(SKIP_EXCEPTION, r)) for r in rows)} with it")
    for label, path in copies(LIGHTPLANS):
        item = section(read(path), r"^4\. \*\*The evaluator follows the tier", r"^5\. ")
        check(f"{label}: item 4 carries the skip exception",
              bool(item) and re.search(SKIP_EXCEPTION, item) is not None,
              "no 'unless a recorded goal command decides it' in item 4")

    # --- 5. one demo per plan, at the last gate ---------------------------------------
    LAST_GATE = ws(r"at the plan's last gate")
    for label, path in copies(REVIEWSCOPE):
        text = read(path)
        main_rows = {m.group(1): m.group(0).split(" | ")
                     for m in re.finditer(r"^\| \*\*(none|light|standard|high)\*\* \|.*$", text, re.M)}
        depth_rows = {m.group(1): m.group(0).split(" | ")
                      for m in re.finditer(r"^\| `(none|light|standard|high)` \|.*$", text, re.M)}
        check(f"{label}: both tier tables located", len(main_rows) == 4 and len(depth_rows) == 4,
              f"{len(main_rows)} main rows, {len(depth_rows)} depth rows")
        if len(main_rows) == 4 and len(depth_rows) == 4:
            for tier in ("standard", "high"):
                check(f"{label}: the {tier} row's gate evaluator runs at the plan's last gate",
                      re.search(LAST_GATE, main_rows[tier][-2]) is not None
                      and re.search(LAST_GATE, depth_rows[tier][-1]) is not None,
                      f"main: {main_rows[tier][-2][:90]!r} depth: {depth_rows[tier][-1][:90]!r}")
            for tier in ("none", "light"):
                cells = (main_rows[tier][-2], depth_rows[tier][-1])
                check(f"{label}: the {tier} row funds no gate evaluator",
                      all(re.fullmatch(r"\s*(?:skip|no|never|none)\s*\|?\s*", c) for c in cells),
                      f"cells: {cells}")
            closeout = [main_rows[t][-1] for t in ("none", "light", "standard", "high")]
            check(f"{label}: the close-out column funds no second evaluator",
                  all(not re.search(r"\bif\b|\balways\b", c) for c in closeout)
                  and "the last gate's demo is the plan's demo" in " ".join(closeout),
                  f"close-out cells: {closeout}")
    for label, path in copies(TRUNK):
        para = evaluator_rule(read(path))
        flat = " ".join(para.split())
        check(f"{label}: the evaluator paragraph runs the demo once, at the plan's last gate",
              re.search(LAST_GATE, para) is not None and "whose stage has" not in flat
              and "its stage has" not in flat,
              "the paragraph still keys the evaluator on a stage having Outcomes")
        check(f"{label}: an Outcome not shown here is a residual and a close-out ACTION NEEDED",
              "not shown here" in flat and "residual" in flat and "ACTION NEEDED" in flat,
              "no 'not shown here' residual in the evaluator paragraph")
        stops = section(read(path), r"^## Stop conditions", r"^## ")
        check(f"{label}: the Stop condition is 'An Outcome cannot be met as written'",
              "**An Outcome cannot be met as written**" in stops
              and "met or shown as written" not in stops,
              "the Stop bullet still stops on an Outcome that cannot be shown")

    # --- 6. the attack on a check, at every tier ---------------------------------------
    ONCE = ws(r"once per stage that builds a check, at every tier")
    HEAD = "The attack on the stage's checks"
    CONTINUE = {"core": ("SendMessage", "resume_from"), "hosts/codex": ("followup_task",), "hosts/opencode": ("sessionID",)}
    for label, path in copies(REVIEWSCOPE):
        text = read(path)
        check(f"{label}: the attack runs once per stage that builds a check, at every tier",
              affirms_claim(text, ONCE), "no non-negated 'once per stage that builds a check, at every tier'")
        check(f"{label}: the attack is the named exception to a tiered dispatch",
              re.search(ws(r"one that costs a line of text is not\.\*\* The attack is the one exception"), text) is not None,
              "the sentence that tiers every dispatch names no exception")
    for label, path in copies(STAGEGATE):
        sub = " ".join(section(read(path), rf"^## {HEAD}$", r"^## ").split())
        check(f"{label}: holds § {HEAD}", bool(sub), "no such section")
        for token in ("stage-brief.py attack --plan", "`Stage <N> attack`", "the same agent", "ACTION NEEDED", "NOT CHECKED",
                      'owner, <date>: "<their words>"') + CONTINUE[label.split("/overrides")[0].split("/skills")[0]]:
            check(f"{label}: the attack section says `{token}`", token in sub, "missing from the section")
    for label, path in copies(TRUNK):
        text = read(path)
        for name, start, end in (("the gate step", r"^### Step 3\.5", r"^## (?!Step)"),
                                 ("the authorization section", r"^## The plan is the authorization", r"^## "),
                                 ("the Stop conditions", r"^## Stop conditions", r"^## ")):
            check(f"{label}: {name} names the attack", re.search(r"\battack\b", section(text, start, end)) is not None,
                  "no mention of the attack")
        check(f"{label}: the gate step names the command", "stage-brief.py attack" in section(text, r"^### Step 3\.5", r"^## (?!Step)"),
              "no `stage-brief.py attack`")
    for label, path in copies(LIGHTPLANS) + [("core/README.md", os.path.join(REPO, "core", "README.md")),
                                                ("README.md", os.path.join(REPO, "README.md"))]:
        check(f"{label}: names the attack, at every tier",
              re.search(ws(r"attack[^.]*at every tier|at every tier[^.]*attack"), read(path)) is not None,
              "no sentence with the attack and 'at every tier'")

    print()
    if FAILED:
        print(f"{len(FAILED)} check(s) failed:")
        for f in FAILED:
            print("  - " + f)
        return 1
    print("all checks passed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
