# `plan-continue` — continuing a run at the end of a turn on OpenCode

**OpenCode has no Stop hook a plugin can answer with "block".** It has
`experimental.idle`, a session hook the runtime calls when a turn ends between turns. The
package's `src/plan-continue.ts` answers it: while a plan's owned run is in flight and
records no stop, it sends the session the reason to continue as a synthetic message, and the
session answers it in the same execution. So a run that drifted into ending its turn is
handed back to itself instead of waiting for the user. The hook adds input; it can never
hold a turn or refuse a stop.

**It is off unless the owner switches it on** (§ Switching it on). Off, nothing continues a
run on this host: `../SKILL.md` § Run to completion is the whole control, and a turn that
ends waits for the user, however much of the plan is left.

## Why a hook, when the rule is already written

`../SKILL.md` § Run to completion says it plainly — *"stage boundaries are checkpoints, not
approval gates"*, *"never end a turn on an announcement"* — and `stage-gate.md` § If the gate
passes and `task-execution.md` restate it at both boundaries where it applies. That is the
primary control. This hook is the net under it: the rule is read once at session start and
the failure happens hundreds of thousands of tokens later, in a session with no compaction
and no error to notice.

Measured over 39 turn ends on a host with a Stop hook (two sessions of one owner's master
plan, 2026-08-29/30):

| Shape | Count | What it cost |
|---|---|---|
| Ended waiting on a dispatched agent or background suite | 30 | Nothing — the host re-invoked within 0.5–51 min |
| Ended on a promise or an approval question, nothing pending | 7 | Idle from 8.1 min to over 8 h per stop |
| Ended otherwise | 2 | Fits neither of those two shapes |

Knowing the rule does not prevent the failure: it fires at a boundary long after the rule
was read. **Do the next piece of work in the same turn**, and end a turn only in one of the
three ways § Three ways to stop on purpose names.

## How the hook decides

The decision is core's: `../../../hooks/plan_continue_classify.py`, shipped unchanged, finds
the repo root from the session's directory and reads `<repo-root>/.claude/plan-progress.json`
with its hardened reader. For an owned run it reads the dispositions
(`execution-state-contract.md`): `working` and `repairing` continue, at every phase,
close-out included; an external wait, an owner decision, a measured handoff and completion
let the turn end. On a legacy state file (no `schema_version`) it continues only a turn that
ends on a promise or an approval question, from the turn's last message. Stale state (an
`updated` absent, in the future or older than 12 h) is never continued. The reason it sends
is built only from clamped state-file fields: a cloned repo's state file is untrusted, and
nothing from it reaches the session unclamped.

The hook adds what OpenCode knows and the classifier cannot. It leaves a turn ended when:

- the turn was interrupted (Esc) or ended on an error: OpenCode records that on the turn's
  last assistant message;
- the session's last message is not the assistant's: the owner already wrote again;
- the session is a subagent's (it has a parent), or the turn is waiting on background work;
- another session drives the run. One OpenCode server hosts many sessions, and the switch
  is the server's, so the first session continued on a run is recorded as its driver
  (`.claude/opencode-plan-continue-driver.json`) and other sessions are left alone. The
  driver releases the run on its first turn end after the run records a stop, so the session
  that resumes it — the successor of a handoff — takes it over;
- it has continued `OPENCODE_PLAN_CONTINUE_MAX` times (default 25, as on Codex) at one
  phase, stage and task. The count is kept per session in the repo's `.claude/`, so a server
  restart does not reset it.

## Three ways to stop on purpose

All three are in this skill's contract; the hook reads the state they write rather than
inventing a fourth:

- Record a documented Stop condition with `plan-state.py set-blocker` **before** the report
  that names it, so the state reads it when the turn ends (`stage-gate.md` § ACTION NEEDED).
  An `ACTION NEEDED:` block alone is not read by the hook: written while the run is still
  `working`, it gets a continuation instead of the user's answer.
- At close-out, record the merge choice with `set-blocker` (an owner decision) or run
  `finish` before the report that offers the merge (`close-out.md`).
- Hand off on **`context-usage.py`'s `handoff` verdict**: a `RESUME HERE` block carrying the
  script's `reason:` line, recorded with `set-blocker` (disposition `handoff`;
  `session-handoff.md` § On `handoff`). The block is written by `checkpoint`, and `ready`
  tells a supervisor the handoff is ready when one runs the session. The hook does not read
  the block: a `RESUME HERE` without the handoff recorded in the state is sent back to work,
  and nothing checks its `reason:` line, so `session-handoff.md`'s rule is that line's only
  enforcement.

Saying what you are waiting on is not a fourth way here: the hook reads no wait marker.
Wait inside the turn instead (`task-execution.md` § Waiting on background work).

## Switching it on

The hook does nothing unless the OpenCode server was started with `OPENCODE_PLAN_CONTINUE=1`
in its environment — on `opencode run --standalone` or a TUI with its own server, the
command's environment; with the background service, the service's. Set
`OPENCODE_PLAN_CONTINUE_MAX` to change the cap. Unset, it is off.

## It fails open, always

No state file, unparseable JSON, a garbage timestamp, stale state, a state file not owned by
you, a missing or crashing classifier, a count or driver record that cannot be stored — every
one of these leaves the turn ended, and the hook never throws. A hook that fails closed would
push a session in a loop the user cannot leave, which is strictly worse than the problem it
solves.

## Not shipped here

The `plan-continue.sh` command hook, its `PLAN_CONTINUE` / `PLAN_CONTINUE_MAX` opt-in, and the
Claude Code planning mod that answers the Stop event first are Claude Code's and do not ship
in this package. The shared classifier `../../../hooks/plan_continue_classify.py` ships, and
both the idle hook and the dispatch logger read the state through it.
