# Stage 1 premises — 2026-12-19-rollover-root-causes-sub-04-opencode-host-plan

Goal: an OpenCode session running a plan publishes and adopts handoffs exactly as a Claude, Codex or Grok session does, for the supervisor that rolls it over.
Risk: MEDIUM — the handoff protocol on a host that never ran it; remote-agents reads the result.

Outcomes:
- Works: at a gate, an OpenCode session hands off when the owner asked for a rollover or the next sub-plan runs in another repository; it writes the block with `checkpoint`, publishes `ready`, and a fresh OpenCode session started with `--adopt-handoff <id>` verifies and accepts before its Preflight.
- A session with no supervisor reaches a handoff → `ready` prints `unsupervised`, and the owner resumes it by hand as today.

These Outcomes are what `Stage N green` is checked against. Changing one after
this point needs the owner's words in its amendment note: owner, <date>: "<words>".

One entry per thing the Goal, Outcomes or Risk assume about what the code does
not control (the platform, another app, a permission, the engine, a service).
Check each on the real environment before building on it. Verdict: holds, false,
or not checkable here — <why>. A false premise is a Stop condition.

## Premise 1
Assumption: remote-agents puts `PLANNING_SUPERVISOR_ID_CMD` into an OpenCode pane's environment, as it does for every profile, so the OpenCode writer can find its supervisor.
Checked: `grep -n "_with_session_identity" -A20 src/remote_agents/adapters/tmux/profiles.py` in the remote-agents worktree (both launch paths, :277 and :442).
Result: both launch and resume wrap every profile's environment; a pane on a shared OpenCode server (`_on_shared_server`) gets the command alone, without the session id and versions variables (:360-363), so on a shared server the command must name the session by itself.
Verdict: holds

## Premise 4
Assumption: on a shared OpenCode server, where the pane gets `PLANNING_SUPERVISOR_ID_CMD` alone, that command still answers with this session's managed id.
Checked: the same read of `profiles.py` (:360-363); no OpenCode tool shell under remote-agents was run.
Result: the command is set; what it prints inside a shared server's tool shell was not measured.
Verdict: not checkable here — no live OpenCode tool shell under remote-agents has been measured; Sub-plan 5 Task 2.1 measures it

## Premise 2
Assumption: the OpenCode package's tool shell can run the shipped writer: plain `python3` on `skills/executing-plans/scripts/handoff-envelope.py`, and with no supervisor `ready` writes nothing and prints `unsupervised`.
Checked: `python3 packages/opencode/skills/executing-plans/scripts/handoff-envelope.py new-id --root <scratch repo>`; `ready --handoff-id h-0123456789abcdef0123 --plan /nonexistent.md` with `PLANNING_SUPERVISOR_ID_CMD` unset.
Result: `h-190edb996b1fb3db9ffc`, exit 0; `unsupervised`, exit 0.
Verdict: holds

## Premise 3
Assumption: an OpenCode session invokes the skill by name, so a fresh session told "run `executing-plans` with `--adopt-handoff <id>`" reaches the adoption steps.
Checked: `head -4 packages/opencode/skills/executing-plans/SKILL.md`; `grep -n registerSkills hosts/opencode/add/src/index.ts`.
Result: frontmatter `name: executing-plans`, description ends "On OpenCode, invoke this skill by name."; the plugin registers each `skills/<name>/SKILL.md` through `ctx.skill.transform` (:325).
Verdict: holds
