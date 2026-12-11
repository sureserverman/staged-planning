#!/usr/bin/env python3
"""The built Codex plugin's status-line provider, driven over stdio as Codex drives it.

It runs plugins/codex/planning/scripts/statusline-provider.py, so it reads the renderer
the build ships beside it. A snapshot names the thread's folder in
thread.workspace.cwd and the client in app.cli_version, as codex-cli 0.177.1 sends them.
"""
import json
import subprocess
import sys
import tempfile
import time
from pathlib import Path

HERE = Path(__file__).resolve()
REPO = next(d for d in HERE.parents if (d / "core").is_dir() and (d / "hosts").is_dir())
PLUGIN = REPO / "plugins" / "codex" / "planning"
PROVIDER = PLUGIN / "scripts" / "statusline-provider.py"
PLAN_STATE = PLUGIN / "skills" / "executing-plans" / "scripts" / "plan-state.py"
URI = "ui://planning/plan-progress"
RAN, FAILURES = [], []
PLAN = """# Project Plan: Provider

## Stage 1: Bar

**Goal:** draw the bar.

### Task 1.1: First
- **Status:** [x]
- **Depends on:** none
- **Blocks:** Task 1.2
- **Dispatch:** NO
- **Test:** `true`

### Task 1.2: Second
- **Status:** [ ]
- **Depends on:** Task 1.1
- **Blocks:** none
- **Dispatch:** NO
- **Test:** `true`

### Stage 1 Gate
- [ ] `true`
"""
GIT = ["git", "-c", "user.name=t", "-c", "user.email=t@invalid", "-c", "core.hooksPath=/dev/null"]


def check(name, ok, why):
    RAN.append(name)
    if not ok:
        FAILURES.append(f"{name}: {why}")


def converse(messages, timeout=20):
    """Send JSON-RPC lines; return (replies by id, raw stdout lines)."""
    stdin = "".join(json.dumps(m) + "\n" for m in messages)
    r = subprocess.run([sys.executable, "-u", str(PROVIDER)], input=stdin, capture_output=True,
                       text=True, timeout=timeout, cwd=PLUGIN)
    lines = [l for l in r.stdout.splitlines() if l.strip()]
    return {json.loads(l).get("id"): json.loads(l) for l in lines}, lines


def read(cwd, version="0.177.1", rid=2):
    state = {"thread": {"workspace": {"cwd": str(cwd)}, "id": "t"}}
    if version is not None:
        state["app"] = {"cli_version": version}
    return {"jsonrpc": "2.0", "id": rid, "method": "resources/read",
            "params": {"uri": URI, "_meta": {"com.openai/codex-statusline-state": state}}}


def tree(reply):
    return json.loads(reply["result"]["contents"][0]["text"])


def texts(node):
    if isinstance(node, str):
        return node
    if isinstance(node, dict):
        return "".join(texts(c) for c in node.get("children") or [])
    return ""


def main():
    if not PROVIDER.is_file():
        print(f"FAIL: {PROVIDER} is missing; build the codex host first")
        return 1
    init = {"jsonrpc": "2.0", "id": 0, "method": "initialize",
            "params": {"protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": {"name": "t", "version": "1"}}}
    with tempfile.TemporaryDirectory(prefix="codex-provider-") as tmp:
        tmp = Path(tmp)
        replies, lines = converse([init, {"jsonrpc": "2.0", "method": "notifications/initialized"},
                                   {"jsonrpc": "2.0", "id": 1, "method": "tools/list"}])
        tools = replies.get(1, {}).get("result", {}).get("tools", [])
        eps = [e for t in tools for e in ((t.get("_meta") or {}).get("openai/ui") or {}).get("entrypoints", [])]
        check("tools/list advertises one statusline entrypoint",
              len(tools) == 1 and tools[0].get("title") == "Plan progress"
              and eps == [{"type": "statusline", "resourceUri": URI}]
              and len(lines) == 2,
              f"tools {tools!r}, {len(lines)} lines on stdout for 2 requests")

        repo = tmp / "repo"
        repo.mkdir()
        subprocess.run(["git", "init", "-q", "--template=", "-b", "run", str(repo)], check=True)
        (repo / "docs" / "plans").mkdir(parents=True)
        (repo / "docs" / "plans" / "2026-12-11-provider-plan.md").write_text(PLAN)
        subprocess.run(GIT + ["add", "-A"], cwd=repo, check=True)
        subprocess.run(GIT + ["commit", "-q", "-m", "plan"], cwd=repo, check=True)
        for rev, op, payload in ((0, "init", {"plan": "docs/plans/2026-12-11-provider-plan.md",
                                              "source": "test", "scope": "plan"}),
                                 (1, "transition", {"phase": "task", "stage": 1, "task": "1.2",
                                                    "task_desc": "Second"})):
            subprocess.run([sys.executable, str(PLAN_STATE), op, "--repo", str(repo),
                            "--expected-revision", str(rev), "--operation-id", op],
                           input=json.dumps(payload), capture_output=True, text=True, check=True)
        t0 = time.monotonic()
        replies, _ = converse([init, read(repo)])
        took = time.monotonic() - t0
        t = tree(replies[2]) if 2 in replies and "result" in replies[2] else None
        shown = texts(t)
        check("a project with a run gets its bar",
              isinstance(t, dict) and "1/2 (50%)" in shown and "T1.2" in shown and "█" in shown,
              f"tree {t!r}")
        check("a read answers inside Codex's 5-second deadline", took < 5, f"took {took:.1f} s")

        empty = tmp / "empty"
        empty.mkdir()
        subprocess.run(["git", "init", "-q", "--template=", str(empty)], check=True)
        replies, _ = converse([init, read(empty)])
        check("a project with no plan gets a null tree",
              2 in replies and replies[2].get("result") is not None and tree(replies[2]) is None,
              f"reply {replies.get(2)!r}")

        replies, _ = converse([init, read(repo, version=None, rid=2), read(repo, version="0.170.0", rid=3)])
        a = tree(replies[2]) if 2 in replies else None
        b = tree(replies[3]) if 3 in replies else None
        check("an unknown client version gets a literal string",
              isinstance(a, str) and isinstance(b, str) and "0.177.1" in a,
              f"no version -> {a!r}, 0.170.0 -> {b!r}")

    print(f"assertions run ({len(RAN)})")
    for n in RAN:
        print(f"  - {n}")
    if FAILURES:
        print("\nFAILURES:", file=sys.stderr)
        for f in FAILURES:
            print(f"  ✗ {f}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
