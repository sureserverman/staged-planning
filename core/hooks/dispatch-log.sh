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
# enables the plugin, so it does nothing — no Python, no write — unless there is a
# .claude/plan-progress.json at or above the payload's `cwd` (for a stop, also the folder the
# agent was launched from) or in $CLAUDE_PROJECT_DIR, or the project's repo has other
# worktrees (below).
# A `.claude` or log that is a symlink is never written through.
#
# WHOSE LOG. The run the session drives takes the line, when it is in a worktree of the
# project or of the payload's `cwd`: the payload's `transcript_path` holds the receipts of its
# plan-state.py calls. Else the run in flight in the worktree that holds `cwd`, which follows
# the session into a worktree or another repo, while $CLAUDE_PROJECT_DIR stays where the
# session started. With no run in that worktree, or a state there that cannot be
# read, $CLAUDE_PROJECT_DIR decides. A run whose state has not moved for 12 hours gives way to
# one that has: it was probably left behind. A stop goes to the log that holds the agent's
# start, also looked for in the folder its own transcript opens with and in those other
# worktrees, since the session can move while the agent works. NOT COVERED: a session that
# drives a run in another repo and stays in its own folder.
#
# ONE LINE PER EVENT, appended to that folder's .claude/dispatch-log.jsonl:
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
[ -n "$D" ] || { cat >/dev/null 2>&1; exit 0; }  # drain stdin: the caller's write must not hit EPIPE
PAYLOAD="$(cat)"
state_above() {  # $1 = the payload's cwd: is there a state file in it or a folder above it?
    local d="$1" n=0
    while [ "$n" -le 16 ] && [ -n "$d" ]; do
        [ -f "$d/.claude/plan-progress.json" ] && return 0
        d="${d%/*}"; n=$((n+1))
    done
    return 1
}
# A cheap look only, to leave Python alone where no run can be: Python reads the payload
# itself. The key is not matched inside a string, where its quotes are escaped. A path with
# an escape in it goes to Python. A stop also looks from where its agent was launched.
CWD_KEY='"cwd":[[:space:]]*"([^"]*)"'; C=""
[[ "$PAYLOAD" =~ $CWD_KEY ]] && C="${BASH_REMATCH[1]}"
AGENT_KEY='"agent_transcript_path":[[:space:]]*"([^"]*)"'; L=""
[[ "$PAYLOAD" =~ $AGENT_KEY ]] && [ -f "${BASH_REMATCH[1]}" ] \
    && [[ "$(head -c 262144 "${BASH_REMATCH[1]}" 2>/dev/null)" =~ $CWD_KEY ]] && L="${BASH_REMATCH[1]}"
[ -f "$D/.claude/plan-progress.json" ] || [[ "$C$L" == *\\* ]] || state_above "$C" || state_above "$L" \
    || [ "$(git -C "$D" worktree list --porcelain 2>/dev/null | grep -c '^worktree ')" -gt 1 ] \
    || exit 0
printf '%s' "$PAYLOAD" | DISPATCH_HOOKS="${BASH_SOURCE[0]%/*}" \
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
    ev = p.get("hook_event_name")

    def in_flight(state, root):
        return isinstance(state, dict) and state.get("state_status") != "state_error" \
            and not reader.finished(state, root)

    def run_at(folder):
        """The run of the worktree that holds this folder, or None."""
        here = reader.find_repo_root(folder) if isinstance(folder, str) \
            and os.path.isabs(folder) and os.path.isdir(folder) else None
        state = reader.read_state(Path(here)) if here else None
        named = in_flight(state, here) and isinstance(state.get("plan"), str) and state["plan"]
        return (Path(here), state) if named else None

    def run_of_project():
        root = Path(os.environ["DISPATCH_REPO"])
        state = reader.read_state(root)
        if state is None or reader.finished(state, root):
            runs, _ = reader.other_runs(root)
            return runs[0] if len(runs) == 1 and in_flight(runs[0][1], runs[0][0]) else None
        return (root, state) if in_flight(state, root) else None

    def launch_folder():
        """Where a stopped agent was launched: the first folder its own transcript names."""
        text = reader.read_own_file(p.get("agent_transcript_path"), 64 * 1024 * 1024) or ""
        for row in text.split("\n", 20)[:20]:
            try:
                folder = json.loads(row).get("cwd")
            except Exception:
                continue
            if folder:
                return folder

    def last_event(root):
        """The last of this agent in the log there: "start", "stop", or None for no start."""
        last = None
        for row in (reader.read_own_file(root / ".claude" / "dispatch-log.jsonl",
                                         64 * 1024 * 1024) or "").splitlines():
            try:
                row = json.loads(row)
            except Exception:
                continue
            if isinstance(row, dict) and row.get("agent_id") == p.get("agent_id") \
                    and (row.get("event") == "start" or last and row.get("event") == "stop"):
                last = row["event"]
        return last

    def stale(run):
        return reader.stale_message(run[1]) is not None

    runs = [r for r in (run_at(p.get("cwd")), run_of_project()) if r]
    runs.sort(key=stale)   # stable: cwd first
    known = list(runs)
    for root in [Path(os.environ["DISPATCH_REPO"])] + [r[0] for r in runs[:1]]:
        known += [r for r in reader.other_runs(root)[0] if in_flight(r[1], r[0])]
    driven = reader.driven_run(p.get("transcript_path"), [r for r in known if not stale(r)])
    runs = [driven] * bool(driven) + runs
    if ev == "SubagentStop":
        known = [(r[0], last_event(r[0])) for r in runs + [run_at(launch_folder())] + known if r]
        runs = [r for r in known if r[1] == "start"] or [r for r in known if r[1]] or runs
    if not runs:
        sys.exit(0)
    root = runs[0][0]
except Exception:
    sys.exit(0)
claude, log = root / ".claude", root / ".claude" / "dispatch-log.jsonl"
if not claude.is_dir() or claude.is_symlink() or log.is_symlink():
    sys.exit(0)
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
