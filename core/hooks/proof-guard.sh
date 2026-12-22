#!/usr/bin/env bash
# proof-guard.sh — PreToolUse hook on the shell tool: no commit while a proof has the code broken.
#
# THE ONE RULE. A `git … commit` is denied while a prove-claim.py run is in progress (its
# lock held: it may have a break applied) or an interrupted run's journal is left (its break
# may still be in the tree), because `git commit -a` would carry the break. It holds in every
# repo the command can reach: the payload's cwd, each `cd <dir>`, each `git -C <dir>`. Only
# this plugin's prove-claim takes that lock or writes that journal, so a user who never runs
# it never meets the rule. The check is plan_continue_classify.live_proof_break.
#
# Whether a commit carries its PROOF is not this hook's: commit-check.sh looks after the
# command has run.
#
# It parses no commands beyond those texts: a command parser is one more place for a hole.
#
# IT FAILS OPEN on its own errors: a payload it cannot read, a git it cannot run.
#
# IT STEPS ASIDE UNDER CURSOR. cursor-agent runs a Claude Code plugin's hooks too, and its
# payload carries a top-level `cursor_version` key. This plugin no longer ships a Cursor
# build, and this hook was written for Claude Code's payload: such a one gets no decision.
set -uo pipefail
PAYLOAD="$(cat)"
# Without this word no Python starts: the hook runs on every shell call of every user.
# bash's own match, not grep: a pipe can SIGPIPE the writer under pipefail and a here-string
# can fail to make its temp file, and either would turn a match into a miss — here, allow.
[[ $PAYLOAD =~ commit ]] || exit 0
# With neither realpath nor readlink -f (older macOS) the path as given: never the working folder.
SELF="${BASH_SOURCE[0]}"
SELF="$(realpath -- "$SELF" 2>/dev/null || readlink -f -- "$SELF" 2>/dev/null || printf '%s' "$SELF")"
# The payload goes on fd 3 through a pipe, not in the environment: one environment string is
# capped at 128 KiB, and an exec that fails on a larger one would allow the command.
printf '%s' "$PAYLOAD" | \
PROOF_GUARD_HOOKS="$(cd "$(dirname -- "$SELF")" 2>/dev/null && pwd)" \
python3 -I - 3<&0 <<'PY' || exit 0
import json, os, re, subprocess, sys
from pathlib import Path


def none(note=None):
    if note:
        sys.stderr.write(f"proof-guard: {note}\n")
    sys.exit(0)


def deny(reason):
    print(json.dumps({"hookSpecificOutput": {
        "hookEventName": "PreToolUse", "permissionDecision": "deny",
        "permissionDecisionReason": reason}}))
    sys.exit(0)


try:
    import importlib.util
    spec = importlib.util.spec_from_file_location(
        "plan_continue_classify",
        Path(os.environ.get("PROOF_GUARD_HOOKS", "")) / "plan_continue_classify.py")
    pcc = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(pcc)
except Exception as e:
    none(f"cannot load plan_continue_classify.py ({e})")
try:
    with os.fdopen(3, encoding="utf-8", errors="replace") as fh:
        payload = json.loads(fh.read() or "")
except Exception:
    none("payload is not JSON")
if not isinstance(payload, dict) or "cursor_version" in payload:
    none()
ti = payload.get("tool_input")
command = ti.get("command") if isinstance(ti, dict) else None
if not isinstance(command, str):
    none()


def git(d, *a):
    return subprocess.run(["git", "-C", str(d), *a], capture_output=True, text=True,
                          timeout=10)


# ---- every repo the command can reach (over-inclusive on purpose: a deny here
# is a reason handed to the model, never a trapped session)
cwd = payload.get("cwd") if isinstance(payload.get("cwd"), str) else None
starts = [m.strip("\"'") for m in re.findall(r"\bgit\s+-C\s+(\"[^\"]+\"|'[^']+'|\S+)", command)]
starts += [m.strip("\"'") for m in re.findall(r"\bcd\s+(\"[^\"]+\"|'[^']+'|[^\s;&|)]+)", command)]
starts += [cwd] if cwd else []
repos = []
for s in starts:
    p = Path(os.path.expanduser(s))
    if not p.is_absolute() and cwd:
        p = Path(cwd) / p
    try:
        top = git(p, "rev-parse", "--show-toplevel")
    except Exception:
        continue
    r = Path(top.stdout.strip()) if top.returncode == 0 else None
    if r and r not in repos:
        repos.append(r)


if pcc.mentions_git_commit(command):
    for r in repos:
        try:
            live = pcc.live_proof_break(r)
        except Exception:
            continue
        if live:
            deny(f"Denied: this command commits in {r}, and {live}")

none()
PY
exit 0
