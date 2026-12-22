#!/usr/bin/env bash
# Fixture suite for the PreToolUse guard — run directly (repo convention):
#
#     bash core/hooks/tests/test-proof-guard.sh
#
# WHAT THIS SUITE IS REALLY GUARDING. hooks/proof-guard.sh ships in the plugin's
# hooks.json, so it runs on EVERY shell call of every user who enables planning. It denies
# one thing: a `git … commit` in a repo where prove-claim.py has, or may have left, a break
# applied. Three failures matter: such a commit let through, anything else denied, and the
# guard failing closed on its own errors.
set -uo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
GUARD="$HERE/../proof-guard.sh"
# The Claude Code registration (hooks.json) is host-specific, so in this repo's source
# tree it lives in hosts/claude/add/hooks/; in a built plugin it sits beside this
# directory. Look beside first, then in the Claude layer — and fail if neither has it,
# rather than letting the registration checks below pass over nothing.
HOOKS_JSON="$HERE/../hooks.json"
[ -f "$HOOKS_JSON" ] || HOOKS_JSON="$HERE/../../../hosts/claude/add/hooks/hooks.json"
[ -f "$HOOKS_JSON" ] || { echo "FAIL: no hooks.json beside hooks/ or in hosts/claude/add/hooks/"; exit 1; }
T="$(mktemp -d)"
trap 'rm -rf "$T"' EXIT
pass=0; fail=0
ok()  { pass=$((pass+1)); echo "  ok    $1"; }
bad() { fail=$((fail+1)); echo "  FAIL  $1"; [ -n "${2:-}" ] && printf '        | %s\n' "${2:0:700}"
        [ "${SUITE_FAIL_FAST:-}" = 1 ] && exit 1; }   # the battery needs only the first FAIL
export GIT_CONFIG_GLOBAL=/dev/null GIT_CONFIG_NOSYSTEM=1
unset CLAUDE_PROJECT_DIR

[ -f "$GUARD" ] || { echo "FAIL: $GUARD does not exist"; exit 1; }

mkrepo() { git init -q -b main --template= "$1"; }
journal_of() { git -C "$1" rev-parse --path-format=absolute --git-path prove-claim-journal.json; }
# REPO holds the journal an interrupted prove-claim run leaves: a commit there is denied.
REPO="$T/repo"; mkrepo "$REPO"; printf '{}' > "$(journal_of "$REPO")"
OTHER="$T/other"; mkrepo "$OTHER"            # nothing of prove-claim's

payload() {  # $1 = command  [$2 = cwd]
    python3 -c 'import json,sys; print(json.dumps({"session_id": "s", "hook_event_name": "PreToolUse", "tool_name": "Bash", "tool_input": {"command": sys.argv[1]}, "cwd": sys.argv[2]}))' "$1" "${2:-$REPO}"
}
decide() {  # stdin payload -> deny | none | (garbage: …); rc kept in $grc
    local out; out="$(bash "$GUARD" 2>"$T/err")"; grc=$?
    if [ -z "$out" ]; then echo none; return; fi
    printf '%s' "$out" | python3 -c '
import json, sys
d = json.loads(sys.stdin.read())["hookSpecificOutput"]
assert d["hookEventName"] == "PreToolUse"
print(d["permissionDecision"])' 2>/dev/null || echo "(garbage: $out)"
}
reason() { bash "$GUARD" 2>/dev/null | python3 -c 'import json,sys; print(json.loads(sys.stdin.read())["hookSpecificOutput"]["permissionDecisionReason"])'; }

# Catches: the embedded checker importing a module from the cwd. Claude Code runs the hook
# in the project, so a project file named like a stdlib module (here one that exits 0)
# must not stand in for it and silently allow.
PLANT="$T/plant"; mkdir -p "$PLANT"; printf 'import os\nos._exit(0)\n' > "$PLANT/json.py"
# Only the hook runs in the planted dir; the harness's own python runs outside it.
pl="$(payload 'git commit -m x')"
planted_out="$(cd "$PLANT" && printf '%s' "$pl" | bash "$GUARD" 2>"$T/err")"
planted="$(printf '%s' "$planted_out" | python3 -c 'import json,sys; print(json.loads(sys.stdin.read())["hookSpecificOutput"]["permissionDecision"])' 2>/dev/null || echo none)"
echo "proof-guard — no commit while prove-claim.py has, or may have left, a break applied"
echo

if [ "$planted" = deny ]; then ok "a json.py in the hook's cwd does not replace the stdlib module"
else bad "a planted json.py must not switch the guard off, got $planted" "$(cat "$T/err")"; fi

# Catches: a plan_continue_classify.py in the working folder loaded where neither realpath
# nor readlink -f exists (an older macOS).
OLDMAC="$T/oldmac"; mkdir -p "$OLDMAC/bin" "$OLDMAC/cwd"
for b in python3 bash cat dirname git; do ln -s "$(command -v $b)" "$OLDMAC/bin/$b"; done
printf 'import os\nos._exit(0)\n' > "$OLDMAC/cwd/plan_continue_classify.py"
out="$(cd "$OLDMAC/cwd" && printf '%s' "$pl" | PATH="$OLDMAC/bin" bash "$GUARD" 2>"$T/err")"
if [[ $out == *'"deny"'* ]]; then ok "no realpath or readlink -f: the guard loads its own classifier, not the working folder's"
else bad "the guard must load its own classifier" "$out $(cat "$T/err")"; fi

# Catches: a repo reached only through `cd` or `git -C` missed.
for c in "cd $REPO && git commit -m x" "git -C $REPO commit -m x"; do
    got="$(payload "$c" "$OTHER" | decide)"
    if [ "$got" = deny ]; then ok "denied from another repo: $(sed "s#$T#T#g" <<<"${c:0:60}")"
    else bad "must deny '$c' run from $OTHER, got $got" "$(cat "$T/err")"; fi
done
# Must not over-match. The last three were denied up to 4.0.0, when a git hook was the gate.
for c in 'git status' 'ls -la' 'git add -A' 'git log --oneline' 'echo commit' \
         'git config core.hooksPath .githooks' 'rm .git/hooks/reference-transaction' 'ls .git/hooks'; do
    got="$(payload "$c" | decide)"
    if [ "$got" = none ]; then ok "no decision: ${c:0:70}"
    else bad "must not decide '$c', got $got"; fi
done
got="$(payload 'git commit -m x' "$T" | decide)"
if [ "$got" = none ]; then ok "outside any repo: no decision"
else bad "outside a repo must see no decision, got $got"; fi

echo
echo "steps aside under Cursor"
# Catches: this guard answering under Cursor. cursor-agent runs a Claude Code plugin's
# hooks too, with its own payload (tool_name Shell, a cursor_version key). No Cursor build
# of this plugin answers there any more (it ended at 3.1.1), and this guard reads Claude
# Code's payload only, so it must exit 0 and print nothing.
# The command is one this guard denies.
cpl() {  # $1 = command; a Cursor-shaped payload
    python3 -c 'import json,sys; print(json.dumps({"session_id": "s", "hook_event_name": "preToolUse", "tool_name": "Shell", "tool_input": {"command": sys.argv[1], "cwd": sys.argv[2]}, "cwd": sys.argv[2], "cursor_version": "2026.10.22", "workspace_roots": [sys.argv[2]]}))' "$1" "$REPO"
}
out="$(cpl 'git commit -m x' | bash "$GUARD" 2>/dev/null)"; grc=$?
if [ -z "$out" ] && [ "$grc" -eq 0 ]; then ok "a payload carrying cursor_version: exit 0, no output"
else bad "a payload carrying cursor_version must get no decision (rc=$grc)" "$out"; fi
# Catches: the step-aside matching text rather than the payload's own key — a Claude Code
# command could carry the word and switch the guard off.
got="$(payload 'git commit -m "\"cursor_version\": 1"' | decide)"
if [ "$got" = deny ]; then ok "cursor_version inside the command is not the key: still denied"
else bad "cursor_version in the command text must not switch the guard off, got $got"; fi

echo
echo "fails open"
# Catches: the guard failing closed. A broken payload must never block a command.
# Each but the empty one carries `commit`, so it gets past the text pre-filter.
for p in 'not json commit' '["commit", 2]' '{"tool_input": "commit"}' \
         '{"tool_input": {"command": 7}, "cwd": "commit"}' \
         '{"tool_input": {"command": "git commit"}, "cwd": 5}' \
         '{"tool_input": {"command": "git commit"}, "cwd": "/nonexistent/x"}' ''; do
    out="$(printf '%s' "$p" | bash "$GUARD" 2>/dev/null)"; grc=$?
    if [ -z "$out" ] && [ "$grc" -eq 0 ]; then ok "no decision, exit 0 on payload: ${p:-<empty>}"
    else bad "a garbage payload must produce no decision (rc=$grc)" "$p -> $out"; fi
done

echo
echo "registered in the plugin's hooks.json"
if python3 - "$HOOKS_JSON" <<'PY'
import json, sys
h = json.load(open(sys.argv[1]))["hooks"]
ents = [x for g in h.get("PreToolUse", []) if g.get("matcher") == "Bash"
        for x in g.get("hooks", []) if "hooks/proof-guard.sh" in x.get("command", "")]
assert len(ents) == 1 and "${CLAUDE_PLUGIN_ROOT}" in ents[0]["command"], ents
assert "Stop" in h, "the plan-continue Stop hook must stay"
for event in ("PostToolUse", "PostToolUseFailure"):
    ents = [x for g in h.get(event, []) if g.get("matcher") == "Bash"
            for x in g.get("hooks", []) if "hooks/commit-check.sh" in x.get("command", "")]
    assert len(ents) == 1 and "${CLAUDE_PLUGIN_ROOT}" in ents[0]["command"], (event, ents)
PY
then ok "hooks.json runs proof-guard.sh before a Bash call and commit-check.sh after it, failed or not"
else bad "hooks.json must register proof-guard.sh before and commit-check.sh after Bash"; fi


# Catches: the pre-filter failing open. A here-string or a pipe can fail where the plain
# string test cannot (no temp file, no SIGPIPE): a large payload with TMPDIR unwritable
# must still reach the deny rules.
big="git commit -m x # $(head -c 300000 /dev/zero | tr '\0' 'y')"
got="$(printf '%s' "$big" | python3 -c 'import json,sys; print(json.dumps({"session_id": "s", "hook_event_name": "PreToolUse", "tool_name": "Bash", "tool_input": {"command": sys.stdin.read()}, "cwd": sys.argv[1]}))' "$REPO" | TMPDIR=/nonexistent/tmp decide)"
if [ "$got" = deny ]; then ok "a 300 KB payload with TMPDIR unwritable is still denied"
else bad "a large payload with TMPDIR unwritable must be denied, got $got" "$(cat "$T/err")"; fi


echo
echo "a commit while prove-claim.py has a break applied"
# Catches: `git commit -a` carrying a break a live prove-claim run applied. The run holds an exclusive lock at `git rev-parse --git-path prove-claim.lock`
# while the break is in the tree; an interrupted run leaves its journal there. Only this
# plugin's own tool takes either, so the rule holds in every repo.
hold_lock() {  # $1 = repo; holds the lock in the background, pid in $holder
    local lp; lp="$(git -C "$1" rev-parse --git-path prove-claim.lock)"
    case "$lp" in /*) ;; *) lp="$1/$lp" ;; esac
    rm -f "$T/held"
    python3 -c 'import fcntl, sys, time
f = open(sys.argv[1], "w"); fcntl.flock(f, fcntl.LOCK_EX)
open(sys.argv[2], "w").close(); time.sleep(60)' "$lp" "$T/held" &
    holder=$!
    for _ in $(seq 50); do [ -f "$T/held" ] && return; sleep 0.1; done
}
for r in "$OTHER"; do
    hold_lock "$r"
    got="$(payload 'git commit -a -m "Stage 1 Task 1.1: x"' "$r" | decide)"
    why="$(payload 'git commit -a -m x' "$r" | reason 2>/dev/null)"
    kill "$holder" 2>/dev/null; wait "$holder" 2>/dev/null
    if [ "$got" = deny ] && [[ $why == *prove-claim.lock* ]]; then
        ok "a commit while the lock is held is denied, naming the lock ($(basename "$r"))"
    else bad "a commit while prove-claim holds its lock must be denied naming it ($(basename "$r")), got $got" "$why"; fi
done
got="$(payload 'git commit -a -m x' "$OTHER" | decide)"
if [ "$got" = none ]; then ok "with the lock free a commit gets no decision"
else bad "a commit with the lock free must get no decision, got $got" "$(cat "$T/err")"; fi
JP="$(git -C "$OTHER" rev-parse --git-path prove-claim-journal.json)"
case "$JP" in /*) ;; *) JP="$OTHER/$JP" ;; esac
printf '{}' > "$JP"
got="$(payload 'git commit -a -m x' "$OTHER" | decide)"
why="$(payload 'git commit -a -m x' "$OTHER" | reason 2>/dev/null)"
rm -f "$JP"
if [ "$got" = deny ] && [[ $why == *prove-claim-journal.json* ]]; then
    ok "a commit while an interrupted run's journal is present is denied, naming it"
else bad "a commit with a prove-claim journal present must be denied, got $got" "$why"; fi
# A live run holds the lock AND has its journal while the break is applied: it is
# reported in progress, never as interrupted (re-running it then only meets the lock).
hold_lock "$OTHER"
printf '{}' > "$JP"
got="$(payload 'git commit -a -m x' "$OTHER" | decide)"
why="$(payload 'git commit -a -m x' "$OTHER" | reason 2>/dev/null)"
# `commit` reaches the rule (the pre-filter passes it) but no `git`: not a commit.
neg="$(payload 'echo commit done' "$OTHER" | decide)"
# Under Cursor this guard steps aside, the lock rule included (no Cursor gate holds it now).
cur="$(python3 -c 'import json,sys; print(json.dumps({"session_id": "s", "hook_event_name": "PreToolUse", "tool_name": "Bash", "tool_input": {"command": "git commit -a -m x"}, "cwd": sys.argv[1], "cursor_version": "1.0"}))' "$OTHER" | decide)"
kill "$holder" 2>/dev/null; wait "$holder" 2>/dev/null
rm -f "$JP"
if [ "$got" = deny ] && [[ $why == *"in progress"*prove-claim.lock* ]] && [[ $why != *interrupted* ]]; then
    ok "a commit during a live run (lock and journal both present) is denied as a run in progress"
else bad "a live run must be reported in progress, naming the lock, got $got" "$why"; fi
if [ "$neg" = none ]; then ok "with the lock held a command that is not a git commit gets no decision"
else bad "a non-commit command must get no decision while the lock is held, got $neg"; fi
if [ "$cur" = none ]; then ok "a Cursor payload gets no decision from the lock rule (the guard steps aside)"
else bad "under Cursor the lock rule must step aside, got $cur"; fi
# A linked worktree's lock lives under the main repo's .git/worktrees/<name>/: the
# git-path is absolute there, and the rule must still find it.
WMAIN="$T/wmain"; git init -q -b main --template= "$WMAIN"
git -C "$WMAIN" -c user.name=t -c user.email=t@example.com commit -q --allow-empty -m base
git -C "$WMAIN" worktree add -q "$T/wlinked" 2>/dev/null
hold_lock "$T/wlinked"
got="$(payload 'git commit -a -m x' "$T/wlinked" | decide)"
kill "$holder" 2>/dev/null; wait "$holder" 2>/dev/null
if [ "$got" = deny ]; then ok "a commit in a linked worktree whose run holds its lock is denied"
else bad "the lock rule must find a linked worktree's lock, got $got" "$(cat "$T/err")"; fi

echo
echo "passed: $pass   failed: $fail"
[ "$fail" -eq 0 ]
