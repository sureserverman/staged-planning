#!/usr/bin/env bash
# dispatch-log.sh — Grok Build hook (PreToolUse matcher spawn_subagent, SubagentStart,
# SubagentStop): log every agent dispatch, start and stop of a plan run. The Grok fork of
# the plugin's dispatch-log.sh.
#
# WHY. A gate report's review line says which reviews were dispatched, and on its own
# that line is a self-report. This hook gathers; review-ledger-check.py decides.
#
# WHAT DIFFERS ON GROK, AND WHY (measured by scripts/probes/grok-probe.sh, grok 2.0.15):
#   * The subagent tool is `spawn_subagent`, its input carrying subagent_type
#     (plugin:agent) and description, as Claude Code's Agent call does.
#   * SubagentStart and SubagentStop carry the agent's id and type as `subagentId` and
#     `subagentType`, with no agent_id or agent_type; the id is the same on both, so a
#     start and its stop still pair.
#   * The project folder is CLAUDE_PROJECT_DIR, which Grok sets for every hook.
#
# INERT UNLESS A PLAN IS IN FLIGHT, and it never blocks: every error exits 0 with empty
# stdout. ONE LINE PER EVENT, appended to $CLAUDE_PROJECT_DIR/.claude/dispatch-log.jsonl:
#   {"ts", "event": "dispatch", "session_id", "subagent_type", "description"}
#   {"ts", "event": "start"|"stop", "session_id", "agent_type", "agent_id"}
# ANY WORKTREE: with no run in flight here, the line goes to the log of the one run in
# flight among the others, and with two or more to neither.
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
if not isinstance(p, dict):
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
if ev == "PreToolUse" and p.get("tool_name") == "spawn_subagent":
    ti = p.get("tool_input")
    if not isinstance(ti, dict):
        sys.exit(0)
    line.update(event="dispatch", subagent_type=ti.get("subagent_type") or "general-purpose",
                description=ti.get("description"))
elif ev in ("SubagentStart", "SubagentStop") and isinstance(p.get("subagentId"), str) \
        and p["subagentId"]:
    role = p.get("subagentType")
    line.update(event="start" if ev == "SubagentStart" else "stop",
                agent_type=role if isinstance(role, str) else None, agent_id=p["subagentId"])
else:
    sys.exit(0)
fd = os.open(log, os.O_WRONLY | os.O_APPEND | os.O_CREAT | os.O_NOFOLLOW, 0o600)
with os.fdopen(fd, "a") as fh:
    fh.write(json.dumps(line) + "\n")
' >/dev/null 2>&1
exit 0
