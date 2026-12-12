#!/usr/bin/env python3
"""The built Codex plugin's status-line provider, driven over stdio as Codex drives it.

It runs plugins/codex/planning/scripts/statusline-provider.py, so it reads the renderer
the build ships beside it. A snapshot names the thread's folder in
thread.workspace.cwd and the client in app.cli_version, as codex-cli 0.177.1 sends them.
SNAPSHOT is the rest of one codex-cli 0.177.3 sent, and the item line it expects is what
that Codex drew itself for the same state (the account's ids and times left out).
"""
import importlib.util
import json
import os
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
ITEMS = ["model-with-reasoning", "current-dir", "git-branch", "branch-changes", "run-state",
         "permissions", "approval-mode", "context-used", "five-hour-limit", "weekly-limit",
         "task-progress"]
SNAPSHOT = {
    "account": {"rate_limits": [{"limit_id": "codex", "limit_name": "codex",
                                 "primary_limit": {"used_percent": 42.0, "window_minutes": 300},
                                 "secondary_limit": {"used_percent": 7.0, "window_minutes": 10080}}]},
    "config": {"statusline_items": ITEMS},
    "thread": {"agent": {"state": "ready"},
               "model": {"display_name": "GPT-6.3-Astra", "provider": "openai", "reasoning_level": "high"},
               "usage": {"context": {}},
               "approval": {"policy": "on-request", "reviewer": "user"},
               "permissions": {"display_name": "Workspace", "type": "managed"}},
}


def check(name, ok, why):
    RAN.append(name)
    if not ok:
        FAILURES.append(f"{name}: {why}")


def converse(messages, timeout=20, home=None):
    """Send JSON-RPC lines; return (replies by id, raw stdout lines)."""
    stdin = "".join(json.dumps(m) + "\n" for m in messages)
    env = dict(os.environ, HOME=str(home)) if home else None
    r = subprocess.run([sys.executable, "-u", str(PROVIDER)], input=stdin, capture_output=True,
                       text=True, timeout=timeout, cwd=PLUGIN, env=env)
    lines = [l for l in r.stdout.splitlines() if l.strip()]
    return {json.loads(l).get("id"): json.loads(l) for l in lines}, lines


def read(cwd, version="0.177.1", rid=2, snapshot=None):
    state = json.loads(json.dumps(snapshot or {}))
    state.setdefault("thread", {}).update({"workspace": {"cwd": str(cwd)}, "id": "t"})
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


def load_provider():
    spec = importlib.util.spec_from_file_location("statusline_provider", PROVIDER)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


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

        # Codex's own line comes first, as Codex drew it; the bar follows.
        replies, _ = converse([init, read(repo, snapshot=SNAPSHOT)], home=tmp)
        t = tree(replies[2]) if 2 in replies and "result" in replies[2] else None
        kids = (t or {}).get("children") or []
        want = ("GPT-6.3-Astra high · ~/repo · run · Ready · Workspace · Ask for approval"
                " · Context 0% used · 5h 58% left · weekly 93% left")
        check("Codex's items come first, in Codex's words, then the bar",
              isinstance(t, dict) and t.get("type") == "col" and len(kids) == 2
              and texts(kids[0]) == want and "1/2 (50%)" in texts(kids[1]),
              f"tree {t!r}")
        colours = [(c.get("props") or {}).get("color") for c in (kids[0].get("children") if kids else [])
                   if isinstance(c, dict)]
        check("each item takes Codex's colour slot",
              colours == ["status-model", "status-path", "status-branch", "status-state",
                          "status-mode", "status-mode", "status-usage", "status-limit",
                          "status-limit"],
              f"colours {colours!r}")

        replies, _ = converse([init, read(empty, snapshot=SNAPSHOT)])
        t = tree(replies[2]) if 2 in replies and "result" in replies[2] else None
        check("a project with no plan keeps Codex's line",
              isinstance(t, dict) and len(t.get("children") or []) == 1
              and texts(t).startswith("GPT-6.3-Astra high · ") and "█" not in texts(t),
              f"tree {t!r}")

        # branch-changes counts the branch's commits since main, not the working tree.
        bc = tmp / "bc"
        bc.mkdir()
        subprocess.run(["git", "init", "-q", "--template=", "-b", "main", str(bc)], check=True)
        (bc / "f").write_text("1\n2\n3\n")
        subprocess.run(GIT + ["add", "-A"], cwd=bc, check=True)
        subprocess.run(GIT + ["commit", "-q", "-m", "a"], cwd=bc, check=True)
        only = {"config": {"statusline_items": ["git-branch", "branch-changes"]}}
        replies, _ = converse([init, read(bc, snapshot=only)])
        on_main = texts(tree(replies[2])) if 2 in replies else None
        subprocess.run(GIT + ["checkout", "-q", "-b", "fx"], cwd=bc, check=True)
        (bc / "f").write_text("1\n2\nX\n4\n5\n")
        subprocess.run(GIT + ["commit", "-q", "-am", "b"], cwd=bc, check=True)
        (bc / "f").write_text("1\n2\nX\n4\n5\n6\n7\n")
        replies, _ = converse([init, read(bc, snapshot=only)])
        on_fx = texts(tree(replies[2])) if 2 in replies else None
        check("branch-changes reads as Codex's",
              on_main == "main · No changes" and on_fx == "fx · +3 -1",
              f"on main {on_main!r}, on fx {on_fx!r}")

        modes = []
        for approval in ({"policy": "on-request", "reviewer": "auto-review"},
                         {"policy": "never", "reviewer": "user"}):
            snap = {"config": {"statusline_items": ["approval-mode", "task-progress", "no-such-item"]},
                    "thread": {"approval": approval}}
            replies, _ = converse([init, read(empty, snapshot=snap)])
            modes.append(texts(tree(replies[2])) if 2 in replies else None)
        check("approval-mode reads as Codex's; an item it cannot draw is left out",
              modes == ["Approve for me", "never"], f"drew {modes!r}")

        mod = load_provider()
        mod.groups_for = lambda cwd: [{"name": f"plan {i}", "done": 1, "total": 2,
                                       "tail": "· S1 · T1.2 Second"} for i in range(40)]
        many = dict(SNAPSHOT, config={"statusline_items": [i for i in ITEMS] * 3})
        many["thread"] = dict(SNAPSHOT["thread"], workspace={"cwd": str(repo)})
        many["app"] = {"cli_version": "0.177.3"}
        t = mod.render(many)
        n = mod.node_count(t)
        check("forty plans under a long item line stay inside Codex's 256 nodes",
              n <= 256 and texts(t["children"][-1]).endswith("more plans"),
              f"{n} nodes, last row {texts(t['children'][-1])!r}")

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
