#!/usr/bin/env python3
"""The Grok build's hooks, run as Grok runs them.

Each event is routed through the built hooks/hooks.json: every matcher group of the event
whose matcher matches the tool name runs its commands, with a JSON payload on stdin in the
shape grok-probe.sh recorded from Grok 2.0.15 (camelCase fields beside their snake_case
twins), and with the variables Grok sets for a plugin hook (GROK_PLUGIN_ROOT and its alias
CLAUDE_PLUGIN_ROOT, CLAUDE_PROJECT_DIR, GROK_SESSION_ID).

  wiring      Stop, PreToolUse and PostToolUse on run_terminal_command, PreToolUse on
              spawn_subagent, SubagentStart and SubagentStop each reach a script the build ships; Claude Code's tool
              names (Bash, Agent, Task) reach none
  commits     a commit while a proof has the code broken is denied, in the reply form Grok
              reads; an unproven task commit is named to the agent after the command
  dispatch    a spawn_subagent call writes its dispatch line (type and description), and
              SubagentStart and SubagentStop write start and stop lines with the id
  stop        opted in with GROK_PLAN_CONTINUE=1 and a plan in flight, a turn ending on a
              promise is blocked once; never again while stopHookActive is true; never on
              the session-end Stop (reason shutdown); not when the turn ends on a wait;
              not in a session that did not opt in; a finished run whose master has no
              sub-plan left and no closing line is sent on, unless the message asks the owner
"""
import atexit
import datetime
import json
import os
import re
import subprocess
import sys
import tempfile
import shutil

# What this suite makes, and what the programs it starts leave in the temporary folder,
# goes in one folder that is removed at exit.
os.environ["TMPDIR"] = tempfile.tempdir = tempfile.mkdtemp()
atexit.register(shutil.rmtree, tempfile.tempdir, ignore_errors=True)

REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
FAILS = []


def check(ok, msg):
    print(f"{'ok  ' if ok else 'FAIL'} {msg}")
    if not ok:
        FAILS.append(msg)


tmp = tempfile.mkdtemp(prefix="grok-hooks-test-")
try:
    out = os.path.join(tmp, "planning")
    subprocess.run([sys.executable, os.path.join(REPO, "build", "build.py"), "--host", "grok",
                    "--no-lock-check", "--out", out], cwd=REPO, check=True, capture_output=True)
    with open(os.path.join(out, "hooks", "hooks.json")) as fh:
        config = json.load(fh)["hooks"]

    repo = os.path.join(tmp, "repo")
    os.makedirs(os.path.join(repo, ".claude"))
    gitenv = dict(os.environ, GIT_CONFIG_GLOBAL="/dev/null", GIT_CONFIG_NOSYSTEM="1")
    subprocess.run(["git", "init", "-q", "-b", "main", "--template=", repo], check=True, env=gitenv)
    state_path = os.path.join(repo, ".claude", "plan-progress.json")
    log_path = os.path.join(repo, ".claude", "dispatch-log.jsonl")

    def state(phase="task", task="2.1"):
        ts = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        with open(state_path, "w") as fh:
            json.dump({"plan": os.path.join(tmp, "p-plan.md"), "phase": phase, "stage": 2,
                       "task": task, "updated": ts}, fh)

    def commands(event, tool=None):
        """The commands Grok runs for this event: each matcher group that matches."""
        cmds = []
        for group in config.get(event) or []:
            m = group.get("matcher")
            if m and (tool is None or not re.fullmatch(m, tool)):
                continue
            cmds += [h["command"] for h in group.get("hooks") or [] if h.get("type") == "command"]
        return cmds

    def fire(event, payload, env=None, tool=None):
        """Run every hook of the event; returns [(rc, stdout)]."""
        e = {k: v for k, v in gitenv.items() if not k.startswith(("GROK_PLAN_CONTINUE", "PLAN_CONTINUE"))}
        e.update(GROK_PLUGIN_ROOT=out, CLAUDE_PLUGIN_ROOT=out, CLAUDE_PROJECT_DIR=repo,
                 GROK_SESSION_ID=payload.get("sessionId", "s1"))
        e.update(env or {})
        e = {k: v for k, v in e.items() if v is not None}
        res = []
        for c in commands(event, tool):
            r = subprocess.run(["sh", "-c", c], input=json.dumps(payload), capture_output=True,
                               text=True, env=e, cwd=repo)
            res.append((r.returncode, r.stdout))
        return res

    def base(event, snake, sid="s1"):
        return {"hookEventName": event, "hook_event_name": snake, "sessionId": sid,
                "session_id": sid, "cwd": repo, "workspaceRoot": repo,
                "transcriptPath": repo, "transcript_path": repo}

    # --- wiring
    ships = lambda cs: bool(cs) and all(
        os.path.isfile(c.replace('"${GROK_PLUGIN_ROOT}"', out).replace("${GROK_PLUGIN_ROOT}", out)
                       .replace("bash ", "").strip('"')) for c in cs)
    check(ships(commands("Stop")) and "plan-continue.sh" in " ".join(commands("Stop")),
          "Stop runs the shipped plan-continue.sh")
    check(ships(commands("PreToolUse", "run_terminal_command"))
          and "proof-guard.sh" in " ".join(commands("PreToolUse", "run_terminal_command")),
          "PreToolUse on run_terminal_command runs the shipped proof-guard.sh")
    check(ships(commands("PostToolUse", "run_terminal_command"))
          and "commit-check.sh" in " ".join(commands("PostToolUse", "run_terminal_command")),
          "PostToolUse on run_terminal_command runs the shipped commit-check.sh")
    for ev, tool in (("PreToolUse", "spawn_subagent"), ("SubagentStart", None), ("SubagentStop", None)):
        check(ships(commands(ev, tool)) and "dispatch-log.sh" in " ".join(commands(ev, tool)),
              f"{ev}{' on ' + tool if tool else ''} runs the shipped dispatch-log.sh")
    check(not any(commands(e, t) for e in ("PreToolUse", "PostToolUse") for t in ("Bash", "Agent", "Task")),
          "no hook is wired to Claude Code's tool names")

    # --- commits
    state()

    def shell(cmd, event="PreToolUse", snake="pre_tool_use"):
        p = base(snake, event)
        p.update(toolName="run_terminal_command", tool_name="run_terminal_command",
                 toolInput={"command": cmd, "description": "x"},
                 tool_input={"command": cmd, "description": "x"}, toolUseId="t1", tool_use_id="t1")
        return fire(event, p, tool="run_terminal_command")

    def denied(res):
        for _, so in res:
            try:
                d = json.loads(so)
            except ValueError:
                continue
            h = d.get("hookSpecificOutput") or {}
            if h.get("permissionDecision") == "deny" or d.get("decision") == "deny":
                return True
        return False
    journal = os.path.join(repo, ".git", "prove-claim-journal.json")
    open(journal, "w").write("{}")
    check(denied(shell("git commit -a -m x")), "a commit while a proof may have the code broken is denied")
    check(not denied(shell("git status")), "an ordinary git command is not denied")
    os.remove(journal)
    check(not denied(shell("git commit -a -m x")), "an ordinary commit is not denied")

    def told(res):
        return " ".join(json.loads(so)["hookSpecificOutput"]["additionalContext"] for _, so in res if so.strip())
    after = lambda cmd: told(shell(cmd, "PostToolUse", "post_tool_use"))
    plan_file = os.path.join(tmp, "p-plan.md")
    open(plan_file, "w").write("# Plan\n\n### Task 9.1: calc\n- **Status:** [ ]\n- **Proof:** required\n- It adds.\n"
                               "- **Test:** `python3 t.py` — it adds (red if it subtracts)\n")
    after("git status")
    subprocess.run(["git", "-C", repo, "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q",
                    "--allow-empty", "-m", "Stage 9 Task 9.1: calc"], check=True, env=gitenv)
    check("Task 9.1 claim 1: no record" in after("git commit -m x"),
          "an unproven task commit is named to the agent after the command")
    check(after("git status") == "", "and once for that HEAD")
    os.remove(plan_file)

    # --- dispatch
    if os.path.exists(log_path):
        os.remove(log_path)
    p = base("pre_tool_use", "PreToolUse")
    ti = {"description": "Stage 2 Tier-2 review", "prompt": "go", "subagent_type": "planning:code-reviewer"}
    p.update(toolName="spawn_subagent", tool_name="spawn_subagent", toolInput=ti, tool_input=ti)
    fire("PreToolUse", p, tool="spawn_subagent")
    p = base("subagent_start", "SubagentStart")
    p.update(subagentId="child-1", subagentType="planning:code-reviewer", description="Stage 2 Tier-2 review")
    fire("SubagentStart", p)
    p = base("subagent_stop", "SubagentStop", sid="child-1")
    p.update(phase="gate", subagentId="child-1", subagentType="planning:code-reviewer",
             stopHookActive=False, stop_hook_active=False, lastAssistantMessage="done",
             last_assistant_message="done")
    fire("SubagentStop", p)
    rows = [json.loads(l) for l in open(log_path)] if os.path.exists(log_path) else []
    check(any(r.get("event") == "dispatch" and r.get("subagent_type") == "planning:code-reviewer"
              and r.get("description") == "Stage 2 Tier-2 review" for r in rows),
          "a spawn_subagent call writes its dispatch line")
    check(any(r.get("event") == "start" and r.get("agent_id") == "child-1"
              and r.get("agent_type") == "planning:code-reviewer" for r in rows)
          and any(r.get("event") == "stop" and r.get("agent_id") == "child-1" for r in rows),
          "SubagentStart and SubagentStop write start and stop lines with the agent's id")

    # --- stop
    def stop(message, active=False, reason="end_turn", opt="1", sid="a"):
        p = base("stop", "Stop", sid=sid)
        p.update(reason=reason, stopHookActive=active, stop_hook_active=active,
                 lastAssistantMessage=message, last_assistant_message=message,
                 backgroundTasks=[], sessionCrons=[])
        res = fire("Stop", p, env={"GROK_PLAN_CONTINUE": opt})
        for _, so in res:
            try:
                d = json.loads(so)
            except ValueError:
                continue
            if d.get("decision") == "block":
                return "block"
        return "allow"
    state(task="2.2")
    check(stop("Next is Task 2.3.", sid="b1") == "block", "a turn ending on a promise is blocked")
    check(stop("Next is Task 2.3.", active=True, sid="b1") == "allow",
          "never blocked again while stopHookActive is true")
    check(stop("Next is Task 2.3.", reason="shutdown", sid="b2") == "allow",
          "the session-end Stop (reason shutdown) is never blocked")
    check(stop("Waiting on the reviewer agent to report.", sid="b3") == "allow",
          "a turn ending on a wait is not blocked")
    check(stop("Next is Task 2.3.", opt=None, sid="b4") == "allow",
          "a session that did not opt in is left alone")

    # --- a finished run whose master has no sub-plan left
    done = os.path.join(tmp, "done")
    subprocess.run(["git", "init", "-q", "--template=", done], check=True)
    with open(os.path.join(done, "one-plan.md"), "w") as fh:
        fh.write("# Project Plan: one\nMaster: ./m-master-plan.md\n## Stage 1: W\n### Task 1.1: W\n- **Status:** [x]\n"
                 "**Completed:** 2026-10-31 — done\n")
    def master(line):
        with open(os.path.join(done, "m-master-plan.md"), "w") as fh:
            fh.write("# Master Plan: m\n## Sub-plans\n### Sub-plan 1: A\n- **Status:** [x]\n- **Plan:** ./one-plan.md\n"
                     "- **Depends on:** none\n**Gate:**\n- [x] done\n\n" + line)
    master("")
    ps = os.path.join(out, "skills", "executing-plans", "scripts", "plan-state.py")
    for rev, (op, payload) in enumerate((("init", {"plan": "one-plan.md", "scope": "fixture", "source": "owner: run it"}),
                                         ("finish", {"evidence": "closed out"}))):
        r = subprocess.run([sys.executable, ps, op, "--repo", done, "--expected-revision", str(rev), "--operation-id", f"d{rev}"],
                           input=json.dumps(payload), capture_output=True, text=True, env=gitenv)
        assert json.loads(r.stdout)["status"] == "ok", r.stdout + r.stderr
    repo = done
    check(stop("All done.", sid="c1") == "block", "finished run: the master's close-out is owed")
    check(stop("ACTION NEEDED: which tag?", sid="c2") == "allow", "finished run: a turn that asks the owner ends")
    master("**Completed:** 2026-10-31 — sub-plans: 1\n")
    check(stop("All done.", sid="c3") == "allow", "finished run: a closed master lets the turn end")
finally:
    shutil.rmtree(tmp, ignore_errors=True)

print(f"\n{'FAIL' if FAILS else 'OK'}: {len(FAILS)} failure(s)")
sys.exit(1 if FAILS else 0)
