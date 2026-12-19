# Stage 2 premises — 2026-12-19-rollover-root-causes-sub-04-opencode-host-plan

Goal: an OpenCode session running a plan continues past an early end of turn through OpenCode's `experimental.idle` hook, bounded like the Codex and Grok Stop hooks, for the owner running a plan on OpenCode.
Risk: HIGH — the plugin adds input to a live session: an unbounded loop spends the owner's model budget, a throw fails the run, and the hook is experimental and may be renamed.

Outcomes:
- Works: a turn that ends while the plan's run is in flight and records no stop goes on in the same execution with the reason the classifier gives; it is not continued once the run records a stop, finishes, or reaches the cap.
- The owner interrupts the turn (Esc) → nothing continues it.

These Outcomes are what `Stage N green` is checked against. Changing one after
this point needs the owner's words in its amendment note: owner, <date>: "<words>".

One entry per thing the Goal, Outcomes or Risk assume about what the code does
not control (the platform, another app, a permission, the engine, a service).
Check each on the real environment before building on it. Verdict: holds, false,
or not checkable here — <why>. A false premise is a Stop condition.

## Premise 1
Assumption: the installed OpenCode (2.6.4) triggers a plugin's `experimental.idle` session hook when a turn ends, with the session's id.
Checked: `strings $(readlink -f $(which opencode)) | grep experimental.idle` (the runtime triggers `"session","experimental.idle",{sessionID,background}` between turns); then `python3 scripts/probes/opencode-idle-probe.py` (Task 2.1) in a throwaway HOME, model ollama-cloud/deepseek-v4.1-flash.
Result: the probe's plugin logged `idle` with the run's sessionID and `background: []`, twice (after each turn).
Verdict: holds

## Premise 2
Assumption: a message a plugin admits with `ctx.session.synthetic` from that hook makes the session take another turn in the same execution, so `opencode run` returns only after it.
Checked: the same probe run; the throwaway store's `session_message` rows in `seq` order and the run's JSON events.
Result: user, assistant ("FIRST"), synthetic (the admitted text), assistant ("CONTINUED"), then one `idle` row with `outcome: succeeded`; no execution end between the two turns. OpenCode's own goal continuation uses the same call from the same hook.
Verdict: holds

## Premise 3
Assumption: the idle hook can only add input, never cancel a stop the owner made: an interrupted turn (Esc) does not reach it as a turn to continue.
Checked: the runtime's trigger site in the binary (`strings … | grep -oE '.{120}experimental\.idle.{200}'`): the hook runs only when the session's state is `BetweenTurns`, and a `Parked` session completes without it.
Result: the trigger is guarded by the BetweenTurns state; whether an Esc interrupt leaves the session Parked or BetweenTurns was not driven here.
Verdict: not checkable here — an interactive Esc needs the TUI; Task 2.2's unit test covers the plugin side (an interrupted turn admits nothing) and the gate's live run drives a continuing plan
