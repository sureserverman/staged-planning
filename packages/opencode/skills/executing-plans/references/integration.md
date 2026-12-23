# Integration — the skills and agents this one routes to

Consulted when routing to one of them. The trunk (`../SKILL.md` § Integration) names the set;
this file says what each one is for and on what condition it fires.

- **planning-projects** — produces the plan this skill consumes; for decomposed big projects it produces a master plan plus sub-plans (format: its `../../planning-projects/references/master-plan-format.md`), which this skill executes per its master-plan path — sub-plans in register order, cross-plan gates on each completion, version bumps deferred to the master close-out
- **`dispatch.md`** — the procedure for each `Dispatch: YES` task the executor dispatches; a file conflict serializes the dispatches rather than cancelling one. `stack-routing.md` is the table that routes each `Dispatch: YES` task to a stack-matched subagent (e.g. a stack-specialist agent). It routes nothing else: a `Dispatch: NO` task runs inline, with no exception for independent, output-heavy sequential tasks (`task-execution.md` § Why there is no third execution mode)
- **backlog** — invoked to `add` what is **not** a defect: a significant improvement, a decision the user must make, or a task the user chose to skip after a cycle budget exhausted. A defect found during a run is fixed, never filed (`../references/stage-gate.md` § Exit criterion — the dispositions behind it). Also invoked to `remove` items the plan closed in Phase Close-out
- **decisions** — the architectural-decision register, consumed on three paths: `relevant` at Preflight (re-scan and diff against the plan's recorded `## Decisions in force`, since the register accretes between planning and execution), the conformance check at the **final** stage gate and close-out (a contradiction without a `Supersedes` citation is a gate failure wherever it is found — what is scoped to the final gate is the *sweep*, not the rule), and `supersede` / `add` at close-out (recording overrides the plan declared, and constraints execution itself discovered)
- **workflow-spec** — invoked in Phase Close-out to `audit` the cumulative diff against `docs/workflows/`; undeclared `Removed` findings block the merge
- **goal-evaluator role** — the *black-box* gate evaluator: a fresh agent briefed ONLY with the stage/plan goals and gate criteria, never the implementation transcript. Verifies the *goal* is met against the artifact; at the plan's last gate it is a demo of every stage's Outcomes, briefed with the output of `stage-brief.py demo`, using the built product as their user. **When it runs is the declared review scope's call** (`../references/review-scope.md`): never at `none` or `light`; at `standard` and `high` once, at the plan's last gate, and at any gate carrying a `(judgment)` check. There is no close-out evaluator: the last gate's demo is the plan's demo. Where the tier mandates it, skip only on an evidenced user opt-out (quoted) or — below `high` only — when a recorded goal command decides it. **On OpenCode it is a role, not a shipped agent:** dispatch OpenCode's built-in `general` agent in the goal-evaluator role, and name `general`, then the role, in the review line — a report naming `goal-evaluator` as the agent records a dispatch nobody can reproduce.
- **code-reviewer agent** — the *white-box* review (read-only): reads the actual diff and returns a Critical / Important / Suggestion triage. Runs in two tiers, **each gated by the declared review scope** (`../references/review-scope.md`, which is the authority on when either fires) — **Tier 1** per green task, at `high` only or on a task's `Review: required` (a Critical blocks the task within its Red-Green cycle budget), and **Tier 2** never at `none`, at `light` once over the whole plan diff whatever the format, and at `standard`/`high` once per unit the format names — per stage gate for a Standard or Master plan, once over the whole diff for a Direct or Light one (a Critical fails the gate, and an Important leaves the gate fixed per the exit criterion — never merely mentioned, and never merely filed). Distinct axis from the goal-evaluator: *code quality* vs *goal attainment*. Bundled in this package (`agents/code-reviewer.md`) and dispatched by its bare name, `code-reviewer`: OpenCode registers an agent by its file name.
- **the attacker** — a fresh agent that did not build the stage's checks and tries to break them, briefed with the output of `stage-brief.py attack` alone. Once per stage that builds a check, at every tier (`../references/stage-gate.md` § The attack on the stage's checks).
- **applying-design-handoff** — drives a *design-handoff* / *redesign* task: detects the
  handoff pack (on OpenCode a local export only: there is no design tool to read a live
  project from), reproduces it precisely, reshapes functionality to fit (behavior changes
  gated through `workflow-spec` with sign-off), and dispatches the `design-handoff-reproducer`
  agent per slice. Its
  fidelity verify loop is the design-fidelity gate hook
  (`../references/stage-gate.md` § Design-fidelity verify hook (redesign stages)).
- **design-handoff-reproducer agent** — the per-slice reproducer the redesign path
  dispatches: reproduces one normalized spec slice (component/screen + tokens + assets)
  faithfully in the target stack, self-checks against the fidelity rubric, and FLAGs
  behavior changes back instead of applying them.
- **platform stage-verify skills** — invoked at each stage gate to prove the stage on the real artifact when the project type matches. Found by discovery: a platform stage-verify skill, if one is installed whose description matches the project type (e.g. an Android build-and-smoke-test skill). On OpenCode, look it up in the skill tool's list and load it by name: auto-trigger is unreliable there, so a matching skill that is never named never runs. Absence of a match is not a gate failure
- **test-scope-tiers reference** (`../../planning-projects/references/test-scope-tiers.md`) — the shared scope policy the task loop (fix-scope), the stage gate (stage-scope), and Close-out (plan-scope) follow

## Review opt-out

A review **the declared tier mandates** is default-on; a tier that does not mandate one is the
machinery scaling as designed, reported as scope and never as an opt-out
(`../references/review-scope.md`). **Two reasons excuse a mandated review, and the list is
closed at two: an evidenced user opt-out, and a trivial/non-code diff.** A reviewer that
cannot be dispatched is not a third: that is the **Stop condition for a mandated review**
that cannot be run, on the same ground as an unrunnable test. An unrun review is not a
passed review, and it leaves an artifact indistinguishable from a reviewed one — which is
why the resolution is the user's to choose, not the executor's to assume.

**An opt-out is evidenced, not asserted.** A trivial/non-code diff carries its own evidence,
checkable against the diff. A user opt-out is a claim about something outside the artifact,
so recording it means **quoting the user's own words**, with where they were said:

```
Review skipped — user opt-out, Preflight: "don't bother with the reviewer on this one"
```

A `Review: skip` annotation **counts as an opt-out when Preflight's snapshot lists it** — the
snapshot is what makes it evidence, because the executor writes to the plan file throughout
the run, so an annotation read at skip time proves nothing about who put it there. An
annotation missing from that snapshot is an executor-authored note. Cite the snapshot line,
not the task line.

**Executor judgment is not an opt-out.** *"I judged the review unnecessary"*, *"the diff
looked small"* are the executor deciding on the user's behalf and recording it as though the
user had. A skip reported without a quote or a cited snapshot is an **unevidenced skip**: it
reads downstream as a review that did not happen, because that is what it is.

Why the snapshot rather than the task line is the evidence, and the full tier table:
`../references/review-scope.md`.
