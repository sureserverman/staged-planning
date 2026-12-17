#!/usr/bin/env bash
# dispatch-log.sh — Claude Code hook (PreToolUse matcher Agent|Task, SubagentStart,
# SubagentStop): log every agent dispatch, start and stop of a plan run.
#
# WHY. A gate report's review line says which reviews were dispatched, and on its
# own that line is a self-report.
# This hook gathers; review-ledger-check.py decides: at each gate it
# compares the claimed reviews with the `dispatch` lines here, and at close-out and
# a handoff it lists agents with a `start` and no `stop`.
#
# INERT UNLESS A PLAN IS IN FLIGHT. It runs on every Agent call of every user who
# enables the plugin, so it does nothing — no Python, no write — unless
# $CLAUDE_PROJECT_DIR/.claude/plan-progress.json exists or the repo has other worktrees (below).
# A `.claude` or log that is a symlink is never written through.
#
# ONE LINE PER EVENT, appended to $CLAUDE_PROJECT_DIR/.claude/dispatch-log.jsonl:
#   {"ts", "event": "dispatch", "session_id", "subagent_type", "description"}
#   {"ts", "event": "start"|"stop", "session_id", "agent_type", "agent_id"}
# PreToolUse does not carry the agent id of the launch it precedes, so a
# dispatch and its start are matched by type, not by id.
#
# IT NEVER BLOCKS. Every error exits 0 with empty stdout: a hook's stdout can be
# read as a decision, and a dispatch must never fail because logging did.
#
# IT STEPS ASIDE UNDER CURSOR. cursor-agent runs a Claude Code plugin's hooks too, and
# its payload carries a top-level `cursor_version` key. This plugin no longer ships a
# Cursor build (it ended at 3.1.1), so no Cursor hook logs either: a payload with that key
# is still left alone (exit 0, no line), since this one reads Claude Code's payload.
#
# ANY WORKTREE. .claude/plan-progress.json is git-ignored, so each worktree has its own.
# With no run in flight in $CLAUDE_PROJECT_DIR (no state, or a finished run), the line goes
# to the log of the one run in flight among the others, and with two or more to neither: a
# line in the wrong run's log would pass that run's review check.
D="${CLAUDE_PROJECT_DIR:-}"
[ -n "$D" ] && { [ -f "$D/.claude/plan-progress.json" ] \
    || [ "$(git -C "$D" worktree list --porcelain 2>/dev/null | grep -c '^worktree ')" -gt 1 ]; } \
    || { cat >/dev/null 2>&1; exit 0; }  # drain stdin: the caller's write must not hit EPIPE
DISPATCH_HOOKS="${BASH_SOURCE[0]%/*}" \
DISPATCH_REPO="$D" python3 -I -c '
import datetime, importlib.util, json, os, sys
from pathlib import Path
try:
    p = json.loads(sys.stdin.read())
except Exception:
    sys.exit(0)
if not isinstance(p, dict) or "cursor_version" in p:
    sys.exit(0)
try:
    spec = importlib.util.spec_from_file_location("dispatch_state_reader",
        Path(os.environ["DISPATCH_HOOKS"]) / "plan_continue_classify.py")
    reader = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(reader)
    root = Path(os.environ["DISPATCH_REPO"])
    state = reader.read_state(root)
    if isinstance(state, dict) and state.get("state_status") == "state_error":
        sys.exit(0)
    if state is None or reader.finished(state, root):
        runs, _ = reader.other_runs(root)
        if len(runs) != 1:
            sys.exit(0)
        root, state = runs[0]
    if not isinstance(state, dict) or state.get("state_status") == "state_error":
        sys.exit(0)
    if reader.finished(state, root):
        sys.exit(0)
except Exception:
    sys.exit(0)
claude, log = root / ".claude", root / ".claude" / "dispatch-log.jsonl"
if not claude.is_dir() or claude.is_symlink() or log.is_symlink():
    sys.exit(0)
ev = p.get("hook_event_name")
line = {"ts": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"),
        "session_id": p.get("session_id")}
if ev == "PreToolUse" and p.get("tool_name") in ("Agent", "Task"):
    ti = p.get("tool_input")
    if not isinstance(ti, dict):
        sys.exit(0)
    line.update(event="dispatch", subagent_type=ti.get("subagent_type") or "general-purpose",
                description=ti.get("description"))
elif ev in ("SubagentStart", "SubagentStop") and p.get("agent_id"):
    line.update(event="start" if ev == "SubagentStart" else "stop",
                agent_type=p.get("agent_type"), agent_id=p.get("agent_id"))
else:
    sys.exit(0)
fd = os.open(log, os.O_WRONLY | os.O_APPEND | os.O_CREAT | os.O_NOFOLLOW, 0o600)
with os.fdopen(fd, "a") as fh:
    fh.write(json.dumps(line) + "\n")
' >/dev/null 2>&1
exit 0
