#!/usr/bin/env python3
"""Structure suite for the Environment checklist — run directly (CI convention):

    python3 core/skills/executing-plans/tests/test-environment-checklist-contract.py

PROSE contracts, not behavior. The checklist names the environments that hide defects
from a reviewer whose brief names none: the caller's uid and groups, each target
platform, a file that is missing, unreadable, root-only or not a regular file, an older
peer, a lost or partial answer. What it pins, in core and every `hosts/*/overrides/` copy:

  1. stage-gate.md § Deep code review (Tier 2) carries the list, under a paragraph that
     starts `**Environment checklist.**`, and says when the brief carries it.
  2. gate-failure-procedure.md § A redesign the gate closes on points to that list in
     stage-gate.md, so the redesign review is briefed with it too.
  3. planning-projects' task-fields.md § `Test:` asks a task that reads or writes system
     files to name, in its `Test:`, which variants of that list its bed covers or why none
     applies, and points to stage-gate.md for the list.
  4. The list itself is written once: no other shipped markdown file carries its marker
     line (the file line ending "or a FIFO"). task-fields.md may name single variants
     from the list; this check does not read those.

The failure it guards against: in a recorded run, three environment defects (a caller
outside the group, a root-only included file, a missing main config) each reached a
reviewer or the evaluator a round late, and the one brief that named environments found
them in one round.
"""
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
SKILLS = os.path.dirname(os.path.dirname(HERE))
REPO = os.path.dirname(os.path.dirname(SKILLS))

STAGEGATE = "skills/executing-plans/references/stage-gate.md"
REDESIGN = "skills/executing-plans/references/gate-failure-procedure.md"
TASKFIELDS = "skills/planning-projects/references/task-fields.md"
HEAD = "**Environment checklist.**"
# The phrase only the list carries: a file holding it holds a copy of the list. Built
# from parts, because the Claude build ships this suite and the gate counts the files
# of each build that hold the phrase: this source must not be a second one.
MARK = " ".join(("a symlink", "or a", "FIFO"))
# One phrase per line of the list, so a copy missing a line fails by name.
LINES = ("uid and groups", "each target platform", MARK,
         "an older peer", "a lost or partial answer")

FAILED = []


def check(name, ok, detail=""):
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else f" — {detail}"))
    if not ok:
        FAILED.append(name)


def flat(text):
    return " ".join(text.split())


def read(path):
    with open(path, encoding="utf-8") as fh:
        return fh.read()


def copies(rel):
    """The core file under core/ and every host override of it, as (label, path)."""
    out = [("core/" + rel, os.path.join(REPO, "core", rel))]
    hosts = os.path.join(REPO, "hosts")
    for host in sorted(os.listdir(hosts)):
        p = os.path.join(hosts, host, "overrides", rel)
        if os.path.isfile(p):
            out.append((f"hosts/{host}/overrides/{rel}", p))
    return out


def section(text, title, level=2):
    """The `<level #s> <title>` section, up to the next heading of that level or higher."""
    m = re.search(r"^" + "#" * level + " " + re.escape(title) + r"\s*$", text, re.M)
    if not m:
        return ""
    nxt = re.search(r"^#{1,%d} " % level, text[m.end():], re.M)
    return text[m.start(): m.end() + nxt.start()] if nxt else text[m.start():]


def sources():
    """Every markdown file a build ships from: core/ and each host's overrides/ and add/."""
    roots = [os.path.join(REPO, "core")]
    hosts = os.path.join(REPO, "hosts")
    for host in sorted(os.listdir(hosts)):
        for sub in ("overrides", "add"):
            roots.append(os.path.join(hosts, host, sub))
    for root in roots:
        for d, _, files in os.walk(root):
            for f in files:
                if f.endswith(".md"):
                    yield os.path.join(d, f)


def main():
    gates = copies(STAGEGATE)
    redesigns = copies(REDESIGN)
    check("the stage-gate set holds core and at least one host copy", len(gates) >= 2,
          f"found {[l for l, _ in gates]}")

    missing = []
    for label, path in gates:
        tier2 = section(read(path), "Deep code review (Tier 2)")
        body = flat(tier2)
        if HEAD not in tier2:
            missing.append(f"{label}: no {HEAD} paragraph in § Deep code review (Tier 2)")
            continue
        gone = [w for w in LINES if w not in body]
        if gone:
            missing.append(f"{label}: list lacks {gone}")
        if not all(w in body for w in ("system files", "another user", "protocol")):
            missing.append(f"{label}: does not say which diffs the brief carries it for")
        if "not applicable" not in body:
            missing.append(f"{label}: does not ask the reviewer to answer each line or mark it not applicable")
    check("every stage-gate copy carries the Environment checklist", not missing,
          "; ".join(missing))

    unpointed = []
    for label, path in redesigns:
        body = flat(section(read(path), "A redesign the gate closes on"))
        if not body:
            unpointed.append(f"{label}: no § A redesign the gate closes on")
        elif not ("Environment checklist" in body and "stage-gate.md" in body):
            unpointed.append(f"{label}: no pointer to stage-gate.md's Environment checklist")
    check("every redesign section points to it", not unpointed, "; ".join(unpointed))

    unnamed = []
    for label, path in copies(TASKFIELDS):
        body = flat(section(read(path), "`Test:` — the outcome, and a way to go red", level=3))
        if not body:
            unnamed.append(f"{label}: no § `Test:` section")
            continue
        if not ("Environment checklist" in body and "executing-plans/references/stage-gate.md" in body):
            unnamed.append(f"{label}: § `Test:` does not point to stage-gate.md's Environment checklist")
        if not ("system files" in body and "variants" in body):
            unnamed.append(f"{label}: § `Test:` does not ask a system-file task to name its bed variants")
    check("task-fields points to the Environment checklist", not unnamed, "; ".join(unnamed))

    gate_paths = {os.path.realpath(p) for _, p in gates}
    extra = sorted(os.path.relpath(p, REPO) for p in sources()
                   if os.path.realpath(p) not in gate_paths and MARK in flat(read(p)))
    check("no second copy of the list", not extra,
          f"the list's line '{MARK}' also appears in {extra}")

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
