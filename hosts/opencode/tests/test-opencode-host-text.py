#!/usr/bin/env python3
"""Suite for what the built OpenCode skills say about OpenCode itself — run directly:
    python3 hosts/opencode/tests/test-opencode-host-text.py

PROSE contracts, not behavior: the text states the host's facts, read from OpenCode 2.6.4's
code and seen in recorded sessions (2026-12-21). Over every text file of
packages/opencode/skills:
  - none says the bar sits under the prompt or needs `cli.json`;
  - none says a `subagent` call returns only when its agent finishes, that OpenCode sends no
    notification, or that nothing wakes the session.
And by file: dispatch.md holds the restart rule and names `background-result`;
stack-routing.md routes a roster's `general-purpose` to `general`; task-execution.md says
not to `sleep`; the trunk names the restart rule and stays at 48,000 bytes or less.

A false sentence in words not listed here is not found.
"""
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(os.path.dirname(HERE)))
SKILLS = os.path.join(REPO, "packages", "opencode", "skills")
RUN = os.path.join(SKILLS, "executing-plans")
TRUNK_MAX = 48000
FALSE = {
    "the bar loads from opencode.json": r"cli\.json",
    "the bar is above the prompt": r"under the prompt",
    "a `subagent` call returns at once": r"call returns (?:only )?when its subagent finishes",
    "OpenCode sends a background-result": r"no harness notification",
    "a background-result wakes the session": r"nothing re-invokes the session",
    "a wait may end the turn": r"[Ww]ait inside the turn",
}
FAILED = []


def check(name, ok, detail=""):
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else f" — {detail}"))
    if not ok:
        FAILED.append(name)


def read(path):
    with open(path, encoding="utf-8") as fh:
        return fh.read()


def section(text, head):
    m = re.search(r"^## " + re.escape(head) + r"$(.*?)(?=^## |\Z)", text, re.M | re.S)
    return " ".join(m.group(1).split()) if m else ""


def main():
    files = [os.path.join(d, f) for d, _, fs in os.walk(SKILLS) for f in fs
             if f.endswith((".md", ".py", ".sh"))]
    check("the package's skills are there to read", len(files) > 50, f"{len(files)} files")
    for name, pattern in FALSE.items():
        # A sentence wraps, so a space matches any run of white space.
        rx = re.compile(pattern.replace(" ", r"\s+"))
        hits = []
        for path in files:
            text = read(path)
            hits += [f"{os.path.relpath(path, REPO)}:{text.count(chr(10), 0, m.start()) + 1}"
                     for m in rx.finditer(text)]
        check(f"no file denies that {name}", not hits, ", ".join(hits))

    ref = lambda name: read(os.path.join(RUN, "references", name))
    restart = section(ref("dispatch.md"), "After a server restart")
    check("dispatch.md: a restart does not end a child, so its result is waited for",
          "does not end" in restart and "`<background-result>`" in restart, restart[:200])
    check("dispatch.md: a child with no result in hand is asked by its id, not sent again",
          "is asked, never replaced" in restart and "`sessionID`" in restart
          and "before dispatching" in restart.lower(), restart[:200])
    check("dispatch.md: ids lost to a compaction are read from the dispatch log",
          "`.claude/dispatch-log.jsonl`" in restart and "only once every child asked has answered" in restart, restart[-900:])
    check("dispatch.md: a shell command cut off is looked at before it is run again",
          "run it again only if it did not finish" in restart, restart[-300:])
    routing = " ".join(ref("stack-routing.md").split())
    check("stack-routing.md: a roster's `general-purpose` is `general`, in the trailer too",
          re.search(r"`general-purpose`[^.]*dispatch `general`", routing) is not None
          and "`Executor: dispatched — general`" in routing)
    waiting = section(ref("task-execution.md"), "Waiting on background work")
    check("task-execution.md: a shell command OpenCode moved to the background is not polled",
          "never `sleep`" in waiting and "`<background-result>`" in waiting, waiting[:200])
    trunk = read(os.path.join(RUN, "SKILL.md"))
    check("the trunk sends a restarted session to that rule",
          "§ After a server restart" in " ".join(trunk.split()))
    size = len(trunk.encode())
    check(f"the trunk is at most {TRUNK_MAX} bytes", size <= TRUNK_MAX, f"{size}")

    print()
    print(f"{len(FAILED)} check(s) failed" if FAILED else "all checks passed")
    return 1 if FAILED else 0


if __name__ == "__main__":
    sys.exit(main())
