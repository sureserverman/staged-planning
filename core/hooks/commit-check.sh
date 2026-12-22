#!/usr/bin/env bash
# commit-check.sh — a plugin hook run after each shell command: new commits of the plan in
# flight must carry their proof. The check and its rules are commit_check.py, beside this.
#
# IT RUNS FOR EVERY USER of the plugin and acts only where a plan is in flight. Without
# `git` or `plan-state` in the payload no Python starts: the check remembers the last HEAD
# it judged, so a commit a script made is seen at the next command that mentions git.
#
# IT NEVER FAILS A COMMAND: every path exits 0, and what it has to say is JSON on stdout.
set -uo pipefail
PAYLOAD="$(cat)"
# bash's own match, not grep: a pipe can SIGPIPE the writer under pipefail.
[[ $PAYLOAD =~ git|plan-state ]] || exit 0
command -v python3 >/dev/null 2>&1 || exit 0
# With neither realpath nor readlink -f (older macOS) the path as given: never the working folder.
SELF="${BASH_SOURCE[0]}"
SELF="$(realpath -- "$SELF" 2>/dev/null || readlink -f -- "$SELF" 2>/dev/null || printf '%s' "$SELF")"
HOOK_DIR="$(cd "$(dirname -- "$SELF")" 2>/dev/null && pwd)" || exit 0
# -I (isolated): the repo the hook runs in never reaches sys.path.
printf '%s' "$PAYLOAD" | python3 -I "$HOOK_DIR/commit_check.py" || true
exit 0
