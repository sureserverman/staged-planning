#!/usr/bin/env python3
"""Structure suite for the redundancy-cut rules — run directly (CI convention):

    python3 core/skills/executing-plans/tests/test-redundancy-cuts-contract.py

PROSE contracts, not behavior: the suite asserts each rule is stated in every copy an
executor reads (core and every `hosts/*/overrides/` copy of the executing-plans trunk),
using the shared negation screening (test-gate-remediation-contract.py's affirms_claim).
Where a host moved the rule to a reference (its `## Moved for the load limit` table), the
section of that reference stands for the trunk's paragraph.
What it pins:

  1. An Important fix is not re-reviewed. Step 3.5's **Deep code review (Tier 2)**
     paragraph says, in these words, "An Important fix closes on its fix-scope run: only a
     Critical fix re-dispatches the reviewer, over the fix diff", and points at
     `references/stage-gate.md`, whose § Independent evaluator for non-command checks
     already says an Important finding does not re-dispatch the reviewer.
  2. The executor reads decisions conformance. Step 3.5's **Decisions-conformance check**
     paragraph says, in these words, "The executor reads it itself; no agent is dispatched
     for it", and points at `references/review-scope.md` § Conformance lines do not fund
     an evaluator, which every copy of that reference carries.

The failure it guards against: the rules sat in references the executor reads only on a
branch, so at the gate it re-dispatched a reviewer after Important-only findings (13
times in about 140 sessions, about 830k input tokens each) and dispatched an agent to
read decisions conformance (18 times).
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
STAGEGATE = "skills/executing-plans/references/stage-gate.md"
REVIEWSCOPE = "skills/executing-plans/references/review-scope.md"

spec = importlib.util.spec_from_file_location("_gate_contract", HELPER)
_helper = importlib.util.module_from_spec(spec)
spec.loader.exec_module(_helper)
affirms_claim = _helper.affirms_claim

FAILED = []

IMPORTANT = ("An Important fix closes on its fix-scope run: only a Critical fix "
             "re-dispatches the reviewer, over the fix diff")
EXECUTOR = "The executor reads it itself; no agent is dispatched for it"
CONFORMANCE_REF = "§ Conformance lines do not fund an evaluator"


def check(name, ok, detail=""):
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else f" — {detail}"))
    if not ok:
        FAILED.append(name)


def flat(text):
    return " ".join(text.split())


def read(path):
    if path.endswith(TRUNK):
        return _helper.trunk_text(path)
    with open(path, encoding="utf-8") as fh:
        return fh.read()


def paragraph(text, head):
    """The bold-headed paragraph starting `**<head>`, up to the next blank line; in a
    reference that holds the rule as a section of its own, that section."""
    m = re.search(r"^\*\*" + re.escape(head), text, re.M)
    if not m:
        m = re.search(r"^## " + re.escape(head.rstrip("*").rstrip(".")) + r"$", text, re.M)
        if not m:
            return ""
        end = re.search(r"^## ", text[m.end():], re.M)
        return text[m.start(): m.end() + end.start()] if end else text[m.start():]
    end = re.search(r"\n\s*\n", text[m.start():])
    return text[m.start(): m.start() + end.start()] if end else text[m.start():]


def copies(rel):
    """The core file under core/ and every host override of it, as (label, path)."""
    out = [("core/" + rel, os.path.join(REPO, "core", rel))]
    hosts = os.path.join(REPO, "hosts")
    for host in sorted(os.listdir(hosts)):
        p = os.path.join(hosts, host, "overrides", rel)
        if os.path.isfile(p):
            out.append((f"hosts/{host}/overrides/{rel}", p))
    return out


def main():
    trunks = copies(TRUNK)
    check("the trunk set holds core and at least one host copy", len(trunks) >= 2,
          f"{[label for label, _ in trunks]}")
    for label, path in trunks:
        text = read(path)
        tier2 = flat(paragraph(text, "Deep code review (Tier 2).**"))
        check(f"{label}: an Important fix is not re-reviewed",
              IMPORTANT in tier2
              and affirms_claim(tier2, r"An Important fix closes on its fix-scope run")
              and ("`references/stage-gate.md`" in tier2 or tier2.startswith("## ")),
              f"Tier 2 paragraph: {tier2[:400]}")
        conf = flat(paragraph(text, "Decisions-conformance check (gate criterion, not advisory).**"))
        check(f"{label}: the executor reads conformance",
              EXECUTOR in conf
              and affirms_claim(conf, r"The executor reads it itself")
              and "review-scope.md` " + CONFORMANCE_REF in conf,
              f"conformance paragraph: {conf[:400]}")

    # The pointers land on text that says the same thing.
    for label, path in copies(STAGEGATE):
        text = flat(read(path))
        check(f"{label}: an Important finding does not re-dispatch the reviewer",
              "an Important finding does not re-dispatch the reviewer" in text
              and "## Independent evaluator for non-command checks" in read(path))
    for label, path in copies(REVIEWSCOPE):
        text = read(path)
        check(f"{label}: holds {CONFORMANCE_REF}",
              "**Conformance lines do not fund an evaluator.**" in text
              and "reader is the **executor**" in flat(text))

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
