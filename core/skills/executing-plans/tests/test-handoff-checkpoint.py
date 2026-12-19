#!/usr/bin/env python3
"""Fixture suite for `handoff-envelope.py checkpoint` — run directly (CI convention):
    python3 core/skills/executing-plans/tests/test-handoff-checkpoint.py

Why this exists: on 2026-12-19 a session wrote its RESUME HERE block by hand, mid-file,
while an older block stayed last in the plan; the successor's `verify` reads the last
block, so it refused the handoff `id-mismatch`. `checkpoint` is the one writer of the
block. This suite holds it to the reader's rules: after it runs, the plan's last block is
the one it wrote, naming the handoff id, the root's realpath and the root's branch, one
field per line; every older block heading is demoted to `**Earlier RESUME HERE (`; a
fenced example is left alone; `verify` agrees; a second run changes nothing; and a call
that would write a block the successor refuses (a done task, a master plan, notes that
smuggle a field) writes nothing.

Stdlib only.
"""
import importlib.util
import json
import os
import pathlib
import re
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPT = os.path.join(os.path.dirname(HERE), "scripts", "handoff-envelope.py")
ENV_VAR = "PLANNING_SUPERVISOR_ID_CMD"
SID = "sup-session_01"
HID = "h-" + "c" * 20
OLD_MID = "h-" + "a" * 20
OLD_LAST = "h-" + "b" * 20
FAILURES = []


def check(cond, msg):
    print(f"  {'ok' if cond else 'FAIL'}: {msg}")
    if not cond:
        FAILURES.append(msg)


def load():
    sys.path.insert(0, os.path.dirname(SCRIPT))
    spec = importlib.util.spec_from_file_location("handoff_envelope", SCRIPT)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def env_for(sid=None, versions=None):
    env = {k: v for k, v in os.environ.items()
           if k not in (ENV_VAR, "PLANNING_HANDOFF_VERSIONS")}
    if sid is not None:
        env[ENV_VAR] = f"{sys.executable} -c 'print({sid!r})'"
    if versions is not None:
        env["PLANNING_HANDOFF_VERSIONS"] = versions
    return env


def run(args, cwd, stdin="", sid=None, versions=None):
    r = subprocess.run([sys.executable, SCRIPT, *args], capture_output=True, text=True,
                       input=stdin, cwd=cwd, env=env_for(sid, versions), timeout=60)
    return r.returncode, r.stdout.strip(), r.stderr.strip()


def git_repo(parent, name, branch):
    d = pathlib.Path(parent) / name
    d.mkdir()
    subprocess.run(["git", "init", "-q", str(d)], check=True)
    subprocess.run(["git", "-C", str(d), "checkout", "-q", "-b", branch], check=True)
    return str(d)


PLAN = """# Project Plan: Fixture
Date: 2026-12-19

## Research Summary
An example block, quoted in a fence, is never a block:

```
**RESUME HERE (2026-01-01):**
handoff_id: h-0123456789abcdef0123
```

## Stage 1: Work
### Task 1.1: First
- **Status:** [x]
- **Test:** `true`

### Task 1.2: Second
- **Status:** [ ]
- **Test:** `true`

**Stage 1 handoff:** written by hand, mid-file, as on 2026-12-19
**RESUME HERE (2026-12-19):**
handoff_id: {mid}
cwd: {root}
branch: feat

## Stage 2: More
### Task 2.1: Third
- **Status:** [ ]
- **Test:** `true`

**RESUME HERE (2026-12-18):**
handoff_id: {last}
cwd: /somewhere/else
branch: old
"""

MASTER = """# Master Plan: Fixture
Date: 2026-12-19

## Sub-plans

### Sub-plan 1: One
- **Status:** [ ]
- **Plan:** ./sub-01-plan.md
- **Depends on:** none
- **Blocks:** none

**Gate:**
- [ ] `true`
"""


def headings(text):
    """(live, demoted, fenced) counts of block headings at column 0."""
    live = demoted = fenced_n = 0
    fenced = False
    for line in text.splitlines():
        if re.match(r"^\s{0,3}(```|~~~)", line):
            fenced = not fenced
            continue
        if line.startswith("**RESUME HERE ("):
            if fenced:
                fenced_n += 1
            else:
                live += 1
        elif line.startswith("**Earlier RESUME HERE (") and not fenced:
            demoted += 1
    return live, demoted, fenced_n


def checkpoint_args(root, plan, locator="Task 1.2", hid=HID):
    return ["checkpoint", "--root", root, "--handoff-id", hid, "--plan", plan,
            "--reason", "reason: requested — the owner asked for a fresh session",
            "--next", locator, "--title", "Second", "--notes", "-"]


def main_cases(mod):
    tmp = tempfile.mkdtemp()
    root = git_repo(tmp, "repo", "feat")
    records = pathlib.Path(tmp) / "records"
    records.mkdir()
    plan = records / "plan.md"
    plan.write_text(PLAN.format(mid=OLD_MID, last=OLD_LAST, root=root))
    notes = "`dispatch: 0 of 2`  `review: none`  `residuals: none`\n**Decisions in force:** DEC-1\n"

    print("checkpoint writes the last block and demotes older ones")
    rc, out, err = run(checkpoint_args(root, str(plan)), cwd=root, stdin=notes)
    check(rc == 0, f"checkpoint exits 0 (rc={rc}, out={out!r}, err={err!r})")
    text = plan.read_text()
    live, demoted, fenced_n = headings(text)
    check(live == 1, f"exactly one live block heading (found {live})")
    check(demoted == 2, f"both older headings demoted to **Earlier RESUME HERE ( (found {demoted})")
    check(fenced_n == 1, "the fenced example is left as it was")
    lines = mod.last_block(text)
    check(lines is not None and mod.block_field(lines, "handoff_id") == HID,
          "the last block names the new handoff id")
    tail = text.rstrip("\n").splitlines()[-len(lines):] if lines else []
    check(lines is not None and tail == lines and lines[0].startswith("**RESUME HERE ("),
          "the block is the end of the file, not inserted mid-file")
    want = {"handoff_id": HID, "cwd": os.path.realpath(root), "branch": "feat",
            "plan": os.path.realpath(plan), "next": "Task 1.2 — Second"}
    for key, value in want.items():
        found = [l for l in (lines or []) if l.startswith(key + ":")]
        check(found == [f"{key}: {value}"], f"`{key}:` has its own line, value {value!r} (found {found})")
    check(any(l.startswith("reason: ") and "the owner asked" in l for l in lines or []),
          "the reason rides the block verbatim, on its own line")
    check("**Decisions in force:** DEC-1" in (lines or []), "the notes from stdin ride the block")

    print("verify reads what checkpoint wrote")
    body = mod.envelope("HANDOFF_READY", HID, SID, str(plan))
    ok = mod.write_handoff_file(root, f"{HID}.ready.json",
                                (json.dumps(body, separators=(",", ":")) + "\n").encode())
    check(ok, "a v1 ready envelope is in place for verify")
    check(mod.verify(root, HID, str(plan)) is None,
          f"verify returns no code (got {mod.verify(root, HID, str(plan))!r})")

    print("a second run with the same id changes nothing")
    before = plan.read_bytes()
    rc, out, err = run(checkpoint_args(root, str(plan)), cwd=root, stdin=notes)
    check(rc == 0 and plan.read_bytes() == before, f"same bytes after a rerun (rc={rc}, err={err!r})")

    print("a call whose block the successor would refuse writes nothing")
    for label, args, stdin, want_rc, want_out in (
            ("a done task", checkpoint_args(root, str(plan), "Task 1.1", "h-" + "d" * 20), "",
             3, "locator-mismatch"),
            ("a task the plan lacks", checkpoint_args(root, str(plan), "Task 9.9", "h-" + "d" * 20), "",
             3, "locator-mismatch"),
            ("notes carrying a branch: field", checkpoint_args(root, str(plan), hid="h-" + "d" * 20),
             "branch: elsewhere\n", 2, ""),
            ("notes carrying a block heading", checkpoint_args(root, str(plan), hid="h-" + "d" * 20),
             "**RESUME HERE (2026-12-19):**\n", 2, ""),
            ("notes opening a fence", checkpoint_args(root, str(plan), hid="h-" + "d" * 20),
             "```\n", 2, "")):
        rc, out, err = run(args, cwd=root, stdin=stdin)
        named = want_out == out if want_out else "notes" in err
        check(rc == want_rc and named and plan.read_bytes() == before,
              f"{label}: refused rc={want_rc} {want_out or 'naming the notes'} "
              f"(rc={rc}, out={out!r}, err={err[-120:]!r}) and the plan unchanged")
    master = records / "master-plan.md"
    master.write_text(MASTER)
    (records / "sub-01-plan.md").write_text(PLAN.format(mid=OLD_MID, last=OLD_LAST, root=root)
                                            .replace("Date: 2026-12-19", "Date: 2026-12-19\nMaster: ./master-plan.md"))
    mbefore = master.read_bytes()
    rc, out, err = run(checkpoint_args(root, str(master), "Task 1.2", "h-" + "e" * 20), cwd=root)
    check(rc == 3 and out != "" and master.read_bytes() == mbefore,
          f"a master plan in the same root is refused (rc={rc}, out={out!r}) and unchanged")


if __name__ == "__main__":
    mod = load()
    main_cases(mod)
    if FAILURES:
        print(f"\n{len(FAILURES)} failure(s)")
        sys.exit(1)
    print("\nall checks passed")
