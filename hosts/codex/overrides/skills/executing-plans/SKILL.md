---
name: executing-plans
description: "Execute a staged, master or light plan: Red-Green loops, stage gates, parallel dispatch, honest close-out."
---

> **This file is long.** If the output you got was cut ("truncated"), read the file again before you act on it: `sed -n '1,300p'`, then the next 300 lines, to the last line.
>
> On Codex, `<planning-plugin>` is this plugin's installed folder: the folder that holds `skills/` and `.codex-plugin/`, which is `../..` from this SKILL.md. In a shell command use its absolute path, quoted.

# Executing Plans

Execute a plan produced by `planning-projects`. Honor the stage-gate model: tasks run through Red-Green loops, a stage's gate must pass before the next stage starts, and independent tasks are dispatched in parallel when the plan's dependency graph allows it.

**Announce at start:** "Using the executing-plans skill to implement `<plan-path>`."

## What this skill expects

The plan file was produced by `planning-projects`. It contains:

- A **Research Summary** (background, not executed)
- A **Preflight** checklist (verified before Stage 1)
- One or more **Stages**, each with:
  - Goal, Depends on, Blocks, Risk, Rollback
  - Ordered **Tasks**, each with `Depends on`, `Blocks`, `Dispatch: YES|NO`, `Test:` (a concrete runnable check), `Red-Green max cycles: N`
  - A **Stage gate** checklist

If the plan doesn't have these fields, stop — it wasn't produced by `planning-projects` and must be either rewritten through that skill or executed manually.

**Exceptions.** A `*-master-plan.md` (`# Master Plan:`) or a `*-light-plan.md` (`# Light
Plan:`). It deliberately has no Preflight, Stages or Tasks (master), or no Research Summary,
Preflight, Risk / Rollback / Blocks / Dispatch fields (light). Do NOT reject either — execute
them per **Master plans** and **Light plans** below.

---

## Reference map

The trunk carries what fires on every run; these load when their condition is met — read
the one you need rather than working from memory.

| Read this | When |
|---|---|
| `references/master-plans.md` | the plan file is a `*-master-plan.md` |
| `references/light-plans.md` | the plan file is a `*-light-plan.md` |
| `references/review-scope.md` | declaring the tier at Preflight, or resolving how format and tier compose — **the authority on both, and on the opt-out rules** |
| `references/preflight-checks.md` | running Preflight — the procedure for each check, and the amendment protocol |
| `references/dispatch-fidelity.md` | the roster or `Review: skip` snapshot needs justifying rather than just following — **and the authority on this host's table-routed inline and its three-term count** |
| `references/task-execution.md` | dispatching or inlining a task, writing its test, or running Tier 1 |
| `references/dispatch.md` | a `Dispatch: YES` task is ready — the procedure and the brief |
| `references/bug-is-a-class.md` | a bug surfaced and the set it belongs to has to be named |
| `references/stage-gate.md` | running a stage gate — report shapes, verify hooks, evaluator, Tier 2, dispositions |
| `references/gate-failure-procedure.md` | a stage gate has failed |
| `references/close-out.md` | every stage is green — the close-out procedure |
| `references/progress-state-file.md` | writing `.claude/plan-progress.json`, or mirroring progress into `update_plan` (the footer bar is opt-in) |
| `references/plan-continue-hook.md` | the Stop hook continued a turn you meant to end, or you need to stop on purpose |
| `references/session-handoff.md` | a stage or sub-plan gate has passed — whether to continue or hand off; or runs with `--adopt-handoff <id>` |
| `../planning-projects/references/owner-decisions.md` | an owner decision's scope is in doubt — what each catalog point asks |
| `references/integration.md` | routing to another skill or agent, or citing the opt-out rules |

Paths are relative to this skill's directory; from a dispatch use
`references/<file>`.

---

## Master plans

A `*-master-plan.md` (or `# Master Plan:` heading) links 2–7 sub-plans through a
`## Sub-plans` register. It has no Preflight, Stages or Tasks — do not reject
it. Execute sub-plans in register dependency order; on each sub-plan's close-out flip its
register `Status`, run that entry's `**Gate:**` checks, append a handoff note, commit
`"Sub-plan N green"`, hand off unless `context-usage.py --sub-plan-boundary --plan <sub-plan>` says
`continue`. **Version bumps defer to the master
close-out** — one feature landing across five sub-plans is one release event, not five.

Run `validate-gate-checks.py` and `validate-dispatch.py` on the master itself, not only on each sub-plan: a master's
cross-plan checks are exactly the ones that prove integration *between* sub-plans, so an
instance-shaped one there survives every sub-plan gate.

Full execution model, critique checklist and close-out: `references/master-plans.md`.

---

## Light plans

A `*-light-plan.md` (or `# Light Plan:` heading) is a single stage of 2–5 tasks with one
gate. It deliberately has **no Research Summary, no Preflight section, and no Risk /
Rollback / Blocks / Dispatch fields** — do not reject it for those. Execute it through the
normal flow with four deltas: Preflight is git-bootstrap plus a green baseline only; every
task runs **inline** (no fan-out); the format sets a **whole-diff** review shape in place of
per-task passes — **that single pre-gate review IS the light plan's Tier-2, so do not also
run a separate stage-gate Tier-2 pass**; and close-out applies a single stated version bump.
**How many passes actually run is the declared tier's call, not the format's**
(`references/review-scope.md`): `none` runs none, `light` and `standard` run that one, `high`
adds a second pass and Tier-1 even here, on the risk-listed tasks its declaration names.

Everything else is unchanged.

Full deltas: `references/light-plans.md`.

---

## Checklist

Work these in order, tracking them in the plan's `Status:` fields and the execution state
(and in `update_plan` when this session lists that tool):

1. **Load and critique the plan** — raise concerns before starting
2. **Run Preflight** — verify every check; stop on failure
3. **For each stage, in order:**
   a. Run each ready task: a `Dispatch: YES` task inline or per `references/dispatch.md`, as Step 3.2 decides; a `Dispatch: NO` task in the main session
   b. Drive each task through its Red-Green loop
   c. Run the stage gate; stop if it fails
   d. After the gate commit, run `context-usage.py`; hand off only on its `handoff` verdict
4. **After all stages green:** hand off for review and merge (Phase Close-out)

---

## Run to completion — don't stop until you have to

Once Preflight passes, **drive the plan straight through to close-out.** Stage boundaries
are checkpoints, not approval gates: commit a passed gate and start the next stage without
asking "should I continue?" — the plan is the approval. Keep going through a
green task, a passed gate, a failed cycle that still has budget, and any surprise you can
resolve from the plan plus evidence.

**Only the documented Stop conditions halt execution.** Everything else is work to push
through. When you do stop, it is because continuing would be guessing or unsafe — say which,
with evidence, and what you need to resume. A context handoff is **not** a licence to stop
early: it happens at a gate, on `context-usage.py`'s `handoff` verdict, never on an
impression that the session is degraded (§ Context resets at stage boundaries).

**Never end a turn on an announcement.** *"Starting Stage 3."* as last words has started
nothing: the tool call opening the announced work goes in the **same turn** as the sentence,
or instead of it — never in place of it (`references/stage-gate.md` § If the gate passes).
A commentary update does not end a turn; an actual final Stop event does.

**On Codex the Stop hook is the mechanical half of this rule.** The plugin's Stop hook,
once the user has trusted it in `/hooks` and in a session started with
`CODEX_PLAN_CONTINUE=1`, continues an owned run whose disposition is
`working` or `repairing`, at every phase, by returning `decision: block` with a reason, which
Codex turns into a new prompt. So a stop on purpose — `set-blocker` or `finish` — is
recorded **before** the message that ends the turn, never after
(`references/plan-continue-hook.md`).

---

## The plan is the authorization — dispatch without a confirmation turn

**A dispatch this plan mandates is a direct order, and you execute it without asking.** That
covers a review the declared tier calls for, the attack on a stage's checks, and an evaluator the tier funds at a `(judgment)`
gate — **each on the conditions `references/review-scope.md` already sets for it, never beyond
them**. A `Dispatch: YES` task is not a mandated dispatch: whether it goes to a subagent is
your call (Step 3.2), and when you choose to dispatch it you do not ask either. The rule
removes the *asking*, never the *conditions*. Do not spend a
turn on *"shall I fan these out?"* or *"should I dispatch the reviewer?"* — the answer was
given when the plan was handed to you.

**Why this needs saying at all.** A session usually carries a standing caution of roughly the
form *"do not spawn agents unless the user requested it"*, and Codex itself spawns an agent
only when explicitly asked to. That caution is
**conditional, not absolute**, and a plan whose execution model names dispatch points is the
condition being met: **approving the plan WAS the request.**

**The bound, which carries equal weight.** With **no plan in play and no mandate**, the
caution stands and you ask. This rule deletes a confirmation turn where a plan already
authorized the work; it does not authorize dispatch in general, and it never makes a dispatch
the *tier* did not fund (`references/review-scope.md`) suddenly due. A rule stated without its
bound gets over-corrected into its own inverse — a standing refusal to dispatch unless asked —
which strips the same reviews for the opposite reason.

**What still halts a dispatch**: a review or evaluator the tier mandates cannot be dispatched
(a documented Stop condition — the user chooses, and reviewing the work yourself in its place
is not the executor's call to make), or `planning:code-reviewer` is not installed. A task
dispatch that fails, or a task role that is not installed, is not on that list: the task runs
inline under `Executor: inline (dispatch failed)`. *"I wasn't sure whether to fan out"* has
never been on it either.

**Every message you spawn an agent with says to spawn none, and carries the background-work rules.** The agent waits on a background job by
its own completion (`references/task-execution.md` § Waiting on background work), and an
agent returns only after its own background work has finished or been stopped, and says which.

Why a skipped mandated dispatch leaves no trace: `references/dispatch-fidelity.md`.

---

## A bug found during execution is a class — sweep it, fix every instance

**Any defect you find during a run is one sample of a class until a command proves
otherwise.** This fires wherever a bug surfaces: a RED test inside a Red-Green loop, a
finding from either review tier, an evaluator finding, a failed gate check, or something you
simply notice while editing a file. It is **not** scoped to gates.

When you find one:

1. **Diagnose evidence-first** before generalizing. A set derived
   from a wrong root cause is a *wrong set*, swept confidently, reporting green.
2. **Name the set, and enumerate it with a command** — grep the defect's distinguishing
   string, list every sibling of the failing artifact's kind, list every caller of the changed
   symbol. The task's `Scope:` field is a starting point, not an authority. **When no `Scope:`
   exists, you still enumerate**; an undeclared set is still a set.
3. **Fix every member the sweep returns, in the same change** — not the instance that
   happened to surface.
4. **Write the command down** — in the commit body, or in the gate report when a gate is what
   surfaced the bug.

**The whole project is the search space, not the plan's blast radius** — "out of scope"
describes a plan's *subject matter*, never a defect's *reach*. **Where the sweep stops:** it covers the defect's
own predicate — whatever makes an instance an instance — and nothing wider; it is not a licence
to refactor whatever lives nearby. **A class you cannot express as a command is
absence-shaped: assert the property rather than extend the list.** Disclose the limit.
**It costs a command, never a dispatch**, so it belongs with the untiered
mandates and runs at **every** review tier, including `none`.

Both shapes, the repeat trigger, where the sweep stops, and the dispatch-shaped
consequence when it widens the diff into a risk-listed area: `references/bug-is-a-class.md`.

---

## Phase 1 — Load and critique

1. Read the plan file in full — with `--adopt-handoff <id>` (`$planning:executing-plans
   --adopt-handoff <id>`, typed by a supervisor), after
   `references/session-handoff.md` § Adopting a handoff verifies it
2. Verify the structure: Research Summary, Preflight, Stages with the expected fields. **For
   a light plan those first two and the Risk / Rollback / Blocks / Dispatch fields are
   correctly absent — do not flag it**; verify instead a single stage of 2–5 tasks, each with
   a `Status` and a runnable `Test:`, plus one gate. A light plan with a second stage or a
   6th task should have been Standard — flag that.
3. Critique: is any task's test vague ("should work")? Is any stage oversized (>7 tasks)? Is any dependency cycle present? Does any task modify a file that a parallel sibling also modifies? (The parallel-conflict and stage-oversize checks are moot for a light plan — one stage, inline execution.)
4. **If concerns exist, surface them to the user before starting.** A plan with an unrunnable test or a dependency cycle will waste an entire Red-Green budget before the problem is found

4a. **Classify the plan's gate checks** — run
   `python3 <planning-plugin>/skills/planning-projects/scripts/validate-gate-checks.py <plan>`
   and surface the result with the other concerns. An **INSTANCE-SHAPED** check names one
   artifact where the goal is a property of many, so it cannot fail on the siblings that make
   the defect class — each survivor costs another remediation round, and catching it here is
   the cheapest it will ever be.

   **Advisory on an existing plan, mandatory on a new one** — say which case you are in.
   `(judgment)` is the sanctioned escape hatch for a check that genuinely needs a reader.
   Beside it run
   `python3 <planning-plugin>/skills/planning-projects/scripts/validate-dispatch.py <plan>`:
   a FAIL is a wrong `Dispatch:` field, surfaced
   the same way — advisory on an existing plan too — before Preflight builds a roster from it.

5. **Read the plan's `## Decisions in force`** — the constraints it was written under,
   carried into the file so a session that never reads the register still implements under
   them. Note which tasks carry `Honors DEC-NNN` and which carry `Supersedes …` (a deliberate
   override you record at close-out). **A plan with no such section is not a plan with no
   decisions** — treat its absence as *"not recorded"*, never *"none apply"*, and run the
   Preflight scan.

When this session lists a task-list tool (`update_plan`), mirror the plan in it: one step per
task of the current stage, which is in progress only when Preflight passes. The plan's own
`Status:` fields and the execution state are the record either way
(`references/progress-state-file.md` § Readers on Codex). **Progress is a state
write or a tool call, never a message**: a checklist posted as a reply is noise in the turn,
and a reply that ends the turn waits for the user.

## Phase 2 — Preflight

Run every check in the Preflight section and report pass/fail:

- Tools installed and at compatible versions
- Dependencies resolvable
- APIs reachable, keys valid
- Access / permissions verified — a hardware or remote target is proven by an executed probe, never by an environment variable; see below
- Baseline test suite passes — run once, or cited unrun when a recorded pass names this tree hash
- **Version control is live** — see below
- **Decisions in force are current** — see below
- **Every gate selector collects something** — probed with `--collect-only`, not assumed; see below
- **Calibration re-check** — review-scope, test-scope commands and roster recomputed from today's rules rather than trusted from the plan file; see below
- **The dispatch roster is declared** — every `Dispatch: YES` task, with its route: an installed role, or the table-routed inline; see below
- **Pre-existing `Review: skip` annotations are recorded** — the list, at the commit the run starts from; see below
- **Review scope is declared** — which tier the plan's diff warrants, and why; see below
- **The sandbox and the hooks are reported** — run `python3 <planning-plugin>/scripts/host-check.py --project <repo>` in the sandbox, without asking for approval, and repeat its three lines in the report; none of them stops the run

**If any check fails, stop and report which check failed and how it failed.** Do not
proceed to Stage 1.

The procedure for each — the steps, the worked examples, the reasons behind them:
`references/preflight-checks.md`.

### Decisions re-check (the plan's snapshot can be stale)

The register **accretes between planning and execution**, so re-run the `decisions` skill's
`relevant` operation and diff it against the plan's `## Decisions in force`: a new entry in
scope, or a superseded one the plan honors, is surfaced before Stage 1; unchanged → one line;
no section → the scan result is the working set. A report, not a stop — unless it
invalidates a task, which returns the plan to `planning-projects`.

### Calibration re-check (the plan's ceremony can be stale)

Recompute the review-scope tier, the test-scope commands and the roster from today's rules
(`references/review-scope.md`, `../planning-projects/references/test-scope-tiers.md`, the
plan's `Dispatch:` fields), **time the stage-scope command at the baseline run** (or take a cited pass's seconds), and diff
against the plan's declarations. Unchanged → one line. Changed, or a stage-scope command over
~5 minutes → amend under the protocol, stating both values.
**What is never recomputed: the plan's facts** — tasks, `Test:` fields, gate checks'
substance, `Scope:` sets; recalibration changes only what the run *costs*. Procedure:
`references/preflight-checks.md`.

### Amending authored ceremony

An amendment is legal only when all three hold: **unexecuted checks only** (never a passed
gate's or an `[x]` task's — that edits the evidence), **the annotation cites the authorizing
rule**, and **the was-value survives**. Amending a check to make a *failing* gate pass is the
gate-failure procedure, not recalibration. Protocol:
`references/preflight-checks.md`.

### Gate-selector probe (a gate that cannot pass is a plan defect, not a gate failure)

For every gate check invoking pytest whose target file exists now, run
`pytest --collect-only -q <the check's selector>`. **Collects ≥1** → proceed. **Collects 0 and
no task creates that test** (or the target file does not exist and no task creates it) →
**plan defect**: stop and return it to `planning-projects` (§ When to revisit earlier steps).
**Collects 0 but a task's `Test:` builds toward it** → expected; record which task satisfies
it. A **command, not a dispatch**, so it is not tier-gated; its position is once at
Preflight, never per stage.

### Git bootstrap (hard prerequisite for commit-per-task)

Every task commits its own work (the Red-Green loop's rule 7), so a working
repo must exist before Stage 1. Not a repo → `git init`, a sane `.gitignore`, an initial
commit so the first task has a parent, then *offer* a remote — never push a repo public
without consent. On `main`/`master` → do NOT execute here; branch or worktree first (Safety
rails). Dirty with unrelated changes → surface them; don't sweep them into the first task's
commit. A missing remote is **not** a stop condition; only an un-initializable repo blocks.
Decision tree: `references/preflight-checks.md`.

### Dispatch roster

1. **Enumerate the roster** — sweep **every task in the plan, across all stages**, and list
   each one whose `Dispatch:` reads `YES` with the route it takes per
   `references/stack-routing.md` — the role where the table
   names one, or the table-routed inline where it names none:

   ```
   Dispatch roster (Dispatch: YES) — <n> of <total> tasks
     Task <N.M> → planning:architecture-researcher
     Task <N.M> → inline (routing table — no rust agent on this host)
   ```

   **The route is this host's addition, and it is not decorative.** The routing table names
   only this plugin's roles, so every stack task routes inline. A roster that only counted
   tasks would make those declared inline routes indistinguishable from dispatches that were
   simply dropped, and `plan-progress.py --dispatch-check` reconciles a table-routed trailer
   only on a task the roster routed so.

   A roster covering only the first stage is not a roster. An empty roster is a legitimate
   result — write `0 tasks`, so the absence is recorded as observed rather than as never
   examined. Routing reads it, and `--dispatch-check` counts against it.

   **Confirm the reviewer is installed**, and every role the roster names:
   `planning-<agent>.toml` under `$CODEX_HOME/agents`, `~/.codex/agents` when `CODEX_HOME` is
   unset; `python3 <planning-plugin>/scripts/install-agents.py --install` writes the missing
   ones. A missing `planning:code-reviewer` fails Preflight at tier `standard` or `high`; a
   missing task role only sends its task inline.

2. **Snapshot the `Review: skip` annotations** against the commit the run starts from
   (`Review: skip annotations at <base-sha> — <n> task(s): <Task N.M>, …`; `0 tasks` when
   there are none). The executor writes to the plan file throughout the run, so only an
   annotation in this snapshot is evidence the *user* authored it. Cite the snapshot when you
   skip, not the task line.

No dispatch is probed at Preflight: a `YES` task may run inline, so an unavailable task
dispatch costs the run nothing it needs. An undispatchable review is still a Stop condition.

**A table-routed inline is the routing table working.** The table answering "no agent for
this stack on this host" routed the task; record the route and keep going.

Why the roster and the snapshot exist: `references/dispatch-fidelity.md`.

### Review scope — the machinery scales to the change

**Declare a tier at Preflight and restate it in every gate report** (`review-scope: light —
prose edits to 3 skill files`). An undeclared run is `standard`. Pick it once, from the
plan's **cumulative diff**, not per task. **The declaration is what makes the choice
reviewable** — downgrading silently and openly produce the same diff.

**What the tier gates** is both review tiers, the gate evaluator and `high`'s second pass. What it does **not** gate is the dispatch roster, the executor trailer,
the dispatched-vs-inline reconciliation, honest-gates disclosure, the class sweep every
surfaced bug requires, the attack on a stage's checks, and the plan's own tests and gate checks: those run at every tier
including `none`. The line is cost — a mandate costing an
agent dispatch is tiered, a mandate costing a line of text is not. The attack is the one exception.

**The format decides the review's SHAPE. The tier decides its DEPTH.** **Resolve a
disagreement by the risk floor**, not by taking the lighter or the heavier option: touching a
risk-listed area sets `high` whatever the size, and **size alone never escalates**.
**Risk-listed names a path a task's diff touches, never a project's subject matter**: a
`high` declaration that would bind more than a third of the plan's tasks is re-derived per
task (`references/review-scope.md` § Risk-listed names a path, not a project). A tier is
a floor, not a ceiling — escalate mid-plan when the diff turns out riskier than it looked and
say so in the gate report; never quietly de-escalate.

`references/review-scope.md` is the authority — the tier table, which tasks a `high`
declaration binds, the per-sub-plan rule for masters, and the opt-out rules.

## Phase 3 — Stage execution

For each stage in order:

### Step 3.0 — Test the stage's premise first, in the real environment

A stage opens only when every stage in its `**Depends on:**` has a fully `[x]` gate: run `python3 <planning-plugin>/skills/executing-plans/scripts/plan-progress.py --stage-order-check --stage <N>` from the repo root first; exit 2 is a Stop condition.

Every check after this point — tests, proofs, reviews — compares the code with the plan.
None of them can tell you the plan is wrong about the world. So before the first task, find
out whether it is.

1. **Outcomes.** A stage that delivers something to a person or another program but has no
   `**Outcomes:**` (a plan written before stages carried them) gets them now, from the Goal
   and the Research Summary, under its `**Goal:**`, marked `*(added at execution, <date>)*`.
2. **List what the stage assumes about things you do not control.** Read the Goal, the
   Outcomes and the **Risk** line. Each names something outside the code that must hold:
   the platform routes a request to this app, another app sends a certain input, a
   permission exists, an API or service behaves a certain way, a device has a capability.
   A HIGH Risk line is an assumption by definition.
3. **Check each one on the real environment, with what exists right now** — the attached
   device, the running service, the real CLI. Not the docs and not the code: one or two
   commands each, run before any code is written for it. Record them in the worksheet
   `python3 <planning-plugin>/skills/executing-plans/scripts/stage-brief.py premise --plan <plan> --repo <repo> --stage <N>` writes
   (`proof/<plan>/stage-<N>/premise.md`): one entry per assumption — what was checked, the
   command, what came back, and a verdict. Commit it with the stage's first task (with
   `proof/` local, it stays on disk); the `Stage N green` commit is flagged without it.
4. **If one is false, stop** (§ Stop conditions, "The plan's premise is false"). Report the
   evidence and what it means for the Goal, and record the stop with `plan-state.py
   set-blocker` (`awaiting_owner_decision`). Do not build around it, and do not record it as
   a deviation: changing the plan is the owner's decision.
5. **If one cannot be checked here** (no device attached, no access), its verdict is
   `not checkable here — <why>`; carry on. The demo brief hands it to the evaluator.
6. **Write the stage's sheet, with or without Outcomes, before any code.** Run
   `python3 <planning-plugin>/skills/executing-plans/scripts/stage-brief.py checks --plan <plan> --repo <repo> --stage <N>`:
   it writes `proof/<plan>/stage-<N>/checks.md`, a line for each case of every check the stage
   builds. Fill each `expected:` from the task's rule, never from what the code returned. A
   case the rule does not answer is a gap in the rule: settle it here. `plan-state.py` refuses
   the stage's first task until the sheet is filled. Commit it like the premise worksheet. Why:
   `references/task-execution.md` § The cases come from the rule.

A stage with no `**Outcomes:**` — nobody outside the code meets its result — has no premise
worksheet to write; the other steps still apply to what its Risk line assumes.

### Step 3.1 — Identify what can run now

Scan the stage's tasks. A task is **dispatchable** when every task in its `Depends on` list is green. At stage start, this is every task whose `Depends on` is either empty or lists only tasks from already-green prior stages.

### Step 3.2 — Split by parallelism

- Tasks with `Dispatch: NO` → work in the main session, always
- Tasks with `Dispatch: YES` → your call, made as they become ready:
  - two or more ready together → dispatch them per `references/dispatch.md`, concurrently, as many as Codex has free slots
  - one task whose work would crowd this session's context (a wide sweep, long tool output) → dispatch it
  - otherwise → run it inline

**`Dispatch: YES` marks a task that is safe to hand to a subagent** — independent of its
ready siblings, with a `Scope:`. The executor decides whether it goes to one. A `YES` task run
inline is an ordinary outcome: its `Executor: inline` trailer records it, and it owes no
reason. A `Dispatch: NO` task is never handed to a subagent. No confirmation turn either way
(§ The plan is the authorization — dispatch without a confirmation turn).

**File-conflict check:** two ready tasks that edit the same file never run at the same
moment. Before dispatching, verify no two parallel tasks edit the same file; if they do,
serialize the dispatches, or run one in the main session and dispatch the other once it is
done. A dispatched task's commit carries `Executor: dispatched — planning:<agent>`.

**If a dispatch you chose fails**, run the task in the main session and let the trailer
record `Executor: inline (dispatch failed)`, with the reason in the commit body. A failed task
dispatch is not a Stop condition; an undispatchable review is.

**The table-routed inline has its own trailer.** Where the
routing table names no agent for a task's stack — on Codex, every stack — the task runs
inline in this session on the full dispatch brief, with its own commit and the trailer
`Executor: inline (routing table — no <stack> agent on this host)`. The table decided it,
Preflight's roster declared it, and the gate counts it as its own term.

**If the matched stack skill isn't installed**, don't silently substitute a different one —
do the work without it and say so in the result. Codex has no plugin-enablement switch and no
capability index, so there is nothing to resolve from disk; a routed role the installer
never wrote cannot be spawned: its task runs inline under `Executor: inline (dispatch failed)`.

Why there is no third execution mode: `references/task-execution.md`.

### Step 3.3 — Red-Green loop (per task)

Every task follows this loop. **The test is written first and must go RED for the right
reason before any implementation is attempted.** No task is "done" until its test is green.

```
 Write the test → Run it → RED for the named reason?
                              │              │
                              no            yes
                              ↓              ↓
              the TEST is wrong,        Implement → Test → Pass? ──yes──► Next task
              not the code —                        │
              repair and re-run                     no
              (not an implementation                ↓
               cycle)                            Diagnose → Fix → Retest
                                                    (max `Red-Green max cycles` per task)
```

A test written after the implementation cannot distinguish "the behavior is missing" from "my
test is wrong" — both print RED. **Repairing a wrong RED is not an implementation cycle** and
does not consume the budget, which bounds failed *fix hypotheses about the product*; repairs
are still bounded by honesty — never weaken an assertion to reach green (`honest-gates`).
**When the plan names a `pytest <file> -k <expr>` selector, name the tests to match it as you
write them.** The reasons behind all three: `references/task-execution.md`.

**Loop rules:**

1. **One fix per cycle.** Don't shotgun. Isolate, fix that one thing, retest.
2. **Diagnose before fixing, then fix the class.** Read the error, form a hypothesis, confirm it against the code, then write the fix. On the **second** RED cycle for a task, stop improvising and diagnose evidence-first: one failed targeted fix is bad luck, two says the hypothesis is wrong rather than the patch. Once the diagnosis holds, the repair is class-scoped — **A bug found during execution is a class** applies here exactly as it does at a gate, and a RED test is the earliest, cheapest place it fires.
3. **Respect the cycle budget** (plan-set, default 3). On exhaustion stop and escalate — three failed targeted fixes means the approach is wrong, not the implementation. If the user skips rather than re-plans, `backlog add` the task; don't silently drop it.
4. **Never skip the test — and never widen it into a regression sweep.** The task's Test field is the gate; "it looks right" is not green. It is also the **whole** of the task's testing: **do not run the plan's `stage-scope:` command inside a task**. The stage gate runs it once, at the gate. Widening within the task's own subject — the whole test file instead of one filter, or the class a fix touched — is task-scope and needs no permission; a genuine class sweep is untouched.
4a. **Prove it, where the plan asks.** A task carrying
   `Proof: required` is proven with `prove-claim.py claim` before its Status flips. With the
   work staged, run `python3 <planning-plugin>/skills/executing-plans/scripts/prove-claim.py claim` for the task's **first claim
   and each claim marked `(red if …)`** — `--test` a command from the task's `Test:`;
   revert the fix (not the test) as `--break`, a patch a shell redirect writes into `"${TMPDIR:-/tmp}"` (scratch too, never a literal `/tmp/`):

   ```
   python3 <planning-plugin>/skills/executing-plans/scripts/prove-claim.py claim --repo <repo> --plan <plan> --task <N.M> --claim 1 --break <patch> --test "<a command from the task's Test:>" --build "<the project's build command>"
   ```

   It writes
   a record only after watching that test pass, go RED under the break and the tree come
   back — `git add proof/` with the commit. Any other task goes from green to its commit.
   A requirement may be recorded — checkable → `prove-claim.py req`, else `prove-claim.py
   deviation`; finding 9 reports the rest of a task that owes a proof or has a
   record. It runs on the host, **never on a device, VM
   or instrumented suite**: prove it against the host-side test guarding the same line, or
   record the device-only claim with `prove-claim.py deviation --claim`. Corollaries: enumerate the
   population **as a command, before patching**; **build fixtures from the requirement,
   never from observed behavior**; and before writing a CHECKER rather than a test, ask
   whether the mechanism can decide the property at all. Why:
   `../honest-gates/SKILL.md` § *A test does not exist until its mutant dies*.

4b. **Run every case on the stage's sheet.** A task that builds a check is green when a test
   ran each of its lines and got the `expected:` written there; name that test after `test:`.
   A different answer means the code or the rule is wrong: say which, and never edit
   `expected:` to match the code. A failure the sheet has no case for is a case it lacked: add
   it, and ask what the listed cases took for granted.
5. **Flip the task's Status to `[x]` the moment its test is green**, in the same change as the work — except for a plan the repo does not contain, where rule 7 says what happens instead. It is the authoritative done-marker; downstream tools (backlog unify) read it rather than guessing from gates or git. **The flip records that the task is done, never who did it** — an inlined task and a dispatched one write the identical `[x]`, so rule 7's trailer is the only artifact carrying that.
6. **Quick review gate (Tier 1) — `high` tier's risk-listed tasks and `Review: required` tasks only.** Whether it runs comes from `references/review-scope.md`; do not re-derive it. **At `none`, `light` and `standard` there is no per-task review**: a green task goes straight to its commit, and the stage's Tier-2 pass is where its diff is read. When it does run: after the test is green and Status is flipped but **before** the commit, spawn `planning:code-reviewer` (read-only) as a **fresh agent seeing only the task diff** — never the executor self-reviewing. A **Critical is blocking** (fix inline, sweep its class, re-run at fix-scope, re-spawn the review over the fix diff only — all against the same cycle budget); **Important / Suggestion are advisory**, appended to the plan as `**Review notes (Task N.M):** …` for the gate's deep review to triage. Trivial/non-code diffs skip it — but a docs change *asserting* a command, flag, exit code, default or path is not trivial. Full machinery: `references/task-execution.md`.
7. **Commit after each green task** (`"Stage 2 Task 2.3: parse config entries"`), including the work, any Tier-1 fixes, and — where this repo contains the plan — the flipped `Status: [x]`. The per-task commit is the unit of record and what makes a mid-plan stop recoverable. A passed gate adds its own `"Stage N green"` commit: keep **both** granularities, never collapse to one.

   **The plan file may sit outside the repo it plans** — a records resolver can
   put the records home outside the repo, in no git repository: edit the plan at its
   absolute path and run every git command from the repo root, never `cd` to the plan's
   directory first (a chained `git add` there dies on `fatal: not a git repository` after the
   plan edit landed). A plan outside the repo has its `Status: [x]` flip ride no commit
   (`references/task-execution.md`).

   **Every per-task commit ends with an executor trailer** — the last line of the message, taking one of these shapes:

   ```
   Executor: inline
   Executor: dispatched — planning:<agent>
   Executor: dispatched — planning:<agent>, planning:<agent>          (one task, several agents)
   Executor: inline (routing table — no <stack> agent on this host)
   Executor: inline (dispatch failed)                                (the body says why)
   ```

   **The table-routed shape is not interchangeable with `inline (dispatch failed)`.** The
   first says the routing table was consulted and answered "inline" — the mechanism worked
   as routed. The second says the mechanism was unavailable. Writing the second where the
   first is true invents a failure that did not happen. A bare `Executor: inline` is a task
   the executor chose to run inline, a `Dispatch: NO` task or a `YES` task alike.

   **Keep the trailer to one physical line** — an unindented wrap ends the trailer block, so
   the trailer vanishes from every `%(trailers:…)` query, silently. Put the reason
   in the body; keep the trailer bare. **Name the actual role that ran the work**,
   not the routing table's suggestion, and say so when a dispatch failed and finished inline.
   **Only name a role this install has written** (`$CODEX_HOME/agents/`) — a trailer naming
   an agent that does not exist here is the same false record as a wrong one.
   **A trailer that misstates who ran the task is worse than none** — it converts a visible
   gap into a false record. A routed agent that cannot commit does not become an inline task:
   the trailer records who did the work, not who typed `git commit`
   (`references/task-execution.md`).

### Step 3.4 — Propagate unblock

When a task finishes green, scan its `Blocks` field. For each blocked task, check whether ALL of its `Depends on` items are now green. If yes, it becomes dispatchable — return to Step 3.1.

### Step 3.5 — Stage gate

**These bind every gate**, restated rather than cited — a pointer to a rule goes unread:

> **A gate is green only when its real command ran in the current environment and actually
> passed. Nothing else counts as green.** **If you cannot make the real check run here, the
> gate is BLOCKED, not green** — one that ran and failed is RED, and takes the gate-failure
> procedure below. **Violating the letter of a gate is violating its spirit.** **And a
> sentence asserting behavior is itself a claim that something was verified** — cite the
> `file:line`. **Never collapse BLOCKED into GREEN.** **A gate whose commands ran over
> uncommitted edits proves nothing about what the branch records** — commit first, then
> run it. A BLOCKED gate takes neither branch: stop on it, name the blocker and the exact
> command that cannot run, try to unblock it, and escalate — and **write the checklist item
> as `- [~]`, never `- [x]` with a note explaining it away.** `[~]` is the gate checklist's
> BLOCKED state and it parses everywhere the plan tooling reads; a ticked box carrying
> *(amended — exit 2)* is a GREEN check to every reader, so the plan reads as finished.
> Prohibitions: `honest-gates`.

**On Codex the `[~]` marker carries more weight, not less.** Codex's footer bar is off by
default, so no `⊘ GATE BLOCKED` glyph may catch a `[~]` you forgot to escalate. Its readers are
the plan-status contract — where a `[~]` outranks the close-out line and the plan classifies
`blocked` (`references/close-out.md`) — and the next human. A `[~]` quietly edited to `[x]`
is caught only by plan-flip-audit findings 2 and 5.

When every task in the stage is green, run the stage gate:

- Run each check against its specific pass criterion, in order; stop at the first failure
- **Regressions check runs at stage-scope on intermediate gates:** cheap host-side checks in full, expensive suites (device/instrumented/e2e) restricted to the modules the stage's commits touched — never `clean`. Use the plan's declared `stage-scope:` command when its Preflight carries a "Test-scope commands" block; when the full suite is cheap (<~5 min), just run it in full (none for a stage that changes no code). Policy: `../planning-projects/references/test-scope-tiers.md`.
- **The final stage's gate runs at plan-scope**, together with close-out — the plan's one full clean pass, cited when only code-free commits followed a recorded pass. On a master's last sub-plan it runs at stage-scope: the master close-out runs the full pass after the bumps (`references/close-out.md` step 1).
- **A review or remediation fix re-runs at `fix-scope` — never the full suite or the
  stage-scope command**; the gate stands on that plus the recorded stage-scope result
  (`references/stage-gate.md` § *A review fix does not re-earn the full pass*). Never re-run a
  passed tree (`test-scope-tiers.md` § *Outside a plan, and proven trees*), nor one only
  code-free commits followed (`test-scope-tiers.md` § *A stage that changes no code*).
- **The record audit runs at every stage gate:** `python3 <planning-plugin>/skills/executing-plans/scripts/plan-flip-audit.py <plan> --repo <repo-root> --require-all-checks`,
  plus one `--repo` per further repository the stage's tasks commit in — exit 1, a `blocking` finding, fails the gate. Exit 2 is an error to fix first; name each
  `advisory` finding (exit 4) in the report. Report each check it lists NOT RUN (exit 3) as
  unrun.
  A case of the stage's sheet with no result or no test blocks (finding 17); the report
  names the sheet (`references/stage-gate.md` § The stage's sheet).
- **A stage that builds a check is attacked before it closes, at every tier.** An agent that did
  not build it gets the brief `stage-brief.py attack` prints, as `Stage N attack`, beside the
  reviews. The run cannot leave the stage without its report, nor with a break the same agent has
  not tried again (`references/stage-gate.md` § The attack on the stage's checks).
- A scoped gate report states what scope actually ran (honest-gates disclosure) — e.g. "gate green — stage-scope: `:payments` instrumented + full `check`."
- **The gate report states the stage's dispatched-vs-inline counts** — one `dispatch:` line, read off the executor trailers rather than from memory, and reconciled against the roster Preflight declared. An inlined `Dispatch: YES` task is counted, and owes no reason. A stage that dispatched all it marked still says `dispatch: 4 of 4`; silence is never interpreted. **An empty trailer value is `unknown`, never `inline`.** On this host the line carries a **third term** whenever the roster routed a task inline — `dispatch: 3 of 5 rostered tasks dispatched; 1 table-routed inline; 1 inline` — per `references/dispatch-fidelity.md` § Counting on this host: the routing table's decision and the executor's are counted apart.
- **The gate report names every review that ran, the agent that ran it, and the diff it saw** — and, for one that did not, which of the **four** reasons applies: the declared tier never mandated it (a *scope* statement, needing no excuse), or, where the tier did mandate it, an evidenced opt-out, a trivial/non-code diff, or — for the gate evaluator below `high` only — a recorded goal command that decides the goal (`references/stage-gate.md` § Skipped when a recorded command decides the goal). Never report a tier-scoped absence as an opt-out. Name the agent by a role Codex can actually spawn — an installed role such as `planning:code-reviewer`, or `planning:goal-evaluator` for the evaluator. An agent spawned with no custom role never satisfies a review line: the ledger cannot tell it from any other untyped spawn.
  **A mandated review the executor ran itself is a substitution, not a review**, legal only
  where the **user** authorised it — an undispatchable reviewer is a Stop condition, not a
  licence. The review line records it, quoting them; **with no recorded reason the gate
  fails.** Bound: only reviews the declared tier mandates, never a dispatch beyond
  it — and within it, the mandate IS the authorization to **dispatch** it.

- **One `ACTION NEEDED:` block, or none** — a report that carries one does not also say it is proceeding. Either the decision blocks the next stage, so say so and stop, or it is not an ask at all (`references/stage-gate.md`). On Codex, record the decision with `plan-state.py set-blocker` before the report goes out: a report written under `gate` is otherwise continued past its own question by the Stop hook.

**Platform stage-verify hook.** After the stage's own gate checks pass, **if the project's
platform ships a stage-verify skill, invoke it as the final gate step** — it proves the stage
on the real artifact, not just the test suite; a failure there is a gate failure. Find it
among installed skills by a description matching the project type (Android: `settings.gradle`).
Brief it with the gate's tier: stage-scope at an intermediate gate, the full device suite at
the final one — and that run **is** the plan-scope pass's device portion, not an addition to
it. No matching skill installed → note it; that is not itself a gate failure.

**A redesign stage carries the design-fidelity hook** in the same position — the
`applying-design-handoff` fidelity verify loop, graded by a separate evaluator; if the tier
does not fund that evaluator, **the hook does not run and the gate report says so**.

Exact report shapes, both hooks' full procedure, the evaluator's briefing, and the Tier-2
pass: `references/stage-gate.md`.

**Reviews reading the same diff are dispatched together, not in sequence** — on Codex, every
`spawn_agent` of the batch, each with `fork_turns: "none"`, before the first `wait_agent`. A gate's Tier-2
pass, `high`'s second pass and the gate evaluator (or its demo of the committed build) depend
on none of each other's findings — one batch, one triage, one round of fixes. Only Tier-1 stays
sequential: it reads one task's diff, before its commit. Why:
`references/stage-gate.md` § *Same-diff reviews go out together*.

**Independent evaluator for non-command checks.** **Whether it runs comes from
`references/review-scope.md` — do not re-derive it**: never at `none` or `light`; at
`standard` and `high` once, at the plan's last gate, and at a `(judgment)` gate — unless a recorded goal command decides it (`references/stage-gate.md` § Skipped when a
recorded command decides the goal), below `high` only. Run command checks yourself; dispatch a fresh evaluator for the judgment
checks (on Codex, the `planning:goal-evaluator` role), briefed ONLY with the plan goal,
the stage goal and the gate's pass criteria — never the transcript or your own summary. **At the last gate it demos** every stage's Outcomes
as their user meets them, briefed by `stage-brief.py demo`, never reading the diff; one it
cannot show is `not shown here`, a residual and close-out `ACTION NEEDED:`. The session that wrote the code grades its own work too generously. A declared tier that does not
mandate one is **scope**, reported as such and never as an opt-out; an evaluator that cannot
be dispatched is a Stop condition, not a skip.

**Brief it to grade by severity, not just pass/fail** — **Blocking** (the goal in scope is
not met; the gate does not pass), **Material** (real defect, goal still met — fixed, its
class swept), **Minor** (nit; recorded in the gate report and the handoff note, never
blocking). **Tell it explicitly that a FAIL carrying no Blocking finding is a pass with
recorded residuals**, or it will withhold PASS to seem rigorous and hand the loop an
unsatisfiable condition: a fresh judgment agent reading a real artifact essentially always
finds *something*, so "no adverse findings" is not a reachable state to wait for. **A
Material fix is proven at fix-scope without re-dispatching the evaluator; re-dispatch is
owed only to a Blocking fix** (`references/stage-gate.md` § Independent evaluator for non-command checks).

**Deep code review (Tier 2).** Whether it runs, and at what shape, comes from
`references/review-scope.md`. It is a gate criterion, not advisory — a **Critical** here is a
**gate failure**, and every **Important** leaves the gate **fixed** per the exit criterion,
its class swept. **Brief it to audit the stage's behavioral claims as a set**: the stage
view is where a claim that was true when written and false after a later task shows up.
An Important fix closes on its fix-scope run: only a Critical fix re-dispatches the
reviewer, over the fix diff (`references/stage-gate.md` § Independent evaluator for
non-command checks).

**Decisions-conformance check (gate criterion, not advisory).** Run it at the **final** stage
gate and at close-out, over the plan's cumulative diff — not at every intermediate gate. A
contradiction is a **gate failure wherever it is found**; what is scoped to the
final gate is the *sweep*, not the rule, so an intermediate stage that knowingly lands one
raises it when it sees it. Two legal resolutions, and only two: **re-scope the change**, or
**record a deliberate supersede** (the `decisions` skill's `supersede` operation) and cite `Supersedes DEC-NNN — <why>`
on the task. "The decision seems outdated" is not a third option. State **which IDs were
checked against which parts of the diff** rather than asserting blanket conformance.
The executor reads it itself; no agent is dispatched for it
(`references/review-scope.md` § Conformance lines do not fund an evaluator).

**Exit criterion — what "the gate passed" means.** This governs **every** gate pass, not only
one reached by repairing a failure:

> A gate passes when **no Critical finding remains** and **every Important finding is
> fixed**, its class swept under the class-sweep rule. Suggestions are **recorded in the gate report and carried into the stage handoff
> note**, never blocking.

**Findings are not the only way a gate fails.** The platform stage-verify hook, the
decisions-conformance sweep and an unrecorded review substitution each fail it on their own,
whatever the finding list says.

**A defect is fixed. The backlog is for what is not a defect** — a significant improvement, or
a decision the user must make. A defect you genuinely cannot fix here **escalates with its
blocker named**, and that valve is evidenced, not asserted. It is deliberately *not* "the
detector returned silent": a fresh judgment agent never reports zero findings, so a gate with
that exit condition is not a gate but a loop. Dispositions, the measured backlog
drift, and what a scope guardrail actually bounds: `references/stage-gate.md`.

**If the gate fails:** a gate is one caller of **A bug found during execution is a class**,
and the sharpest one — detection at a gate is goal-scoped while repair defaults to
instance-scoped, so a class with N instances costs about N rounds, each looking like fresh
news.

1. **Classify every finding** as **Critical**, **Important** or **Suggestion** — the same
   scale the review tiers use, so a gate finding and a review finding are graded once.
2. **Run the shared rule: diagnose evidence-first, then name the set.** Diagnose
   evidence-first before generalizing; derive the set from the failing task's `Scope:`
   field where it declares one, enumerate it with a command, and **write the command down**
   in the gate report. A set derived from a wrong root cause is a wrong set, swept
   confidently, reporting green.
3. **Add a test covering the set**, not the one file that failed, and fix **every member the
   sweep returns in this round**.
4. **Re-run the task's Red-Green loop**, then re-verify narrowly plus the sweep.

**Remediation budget — default 2 rounds per gate.** A plan may override it, and the gate
report states the count. **Required verification belongs to the active round.** A separately initiated
critique reserves new work; an unread redesign's owed review does not.
**Before dispatching a further round, run `python3 <planning-plugin>/skills/executing-plans/scripts/plan-progress.py --budget-check` from the repo root** —
untiered, a command not a dispatch, read-only. Read it by what it printed: exit 2 is a spent
budget only with `budget_exhausted:` on stderr, since Python's own `can't open file` exits 2
too (`references/gate-failure-procedure.md` § The read-only budget projection). V2 reads validated completed/active accounts:
finish authorized active work at the ceiling; admit new work only via begin-round.
`budget_exhausted` is a Stop condition: escalate the residual list. `state_error`
requires instrument diagnosis, never permission or proof of exhaustion. Strategy
assessment grants no round; original extensions survive restart. Mechanics:
`references/execution-state-contract.md`; repair bounds: `references/gate-failure-procedure.md`.

**If the gate passes** — no Critical remains, every Important is fixed, and no
finding-independent condition is outstanding — mark the
stage complete, append the stage's handoff note to the plan,
commit with `"Stage N green"`, and start Step 3.0 for the next stage. The gate report states
the remediation rounds spent, every Suggestion recorded, and any finding escalated rather than
fixed, so "green" never reads as "nothing was found".

---

## Context resets at stage boundaries

Long executions degrade and compaction loses unpredictable detail; structured resets beat
degraded context, and the plan file is already the handoff artifact.

- **Stage gates are the reset points.** After each gate passes, append a handoff note to the
  plan file under the stage: the deviations, surprises and decisions a fresh context needs
  that the Status flips don't capture, plus — copied verbatim from the gate report, not
  re-derived — its `dispatch:`, `review:` and `residuals:` lines and the **Decisions in
  force** still binding. **The dispatch and review lines are carried here for the same
  reason**, and they earn the space: the dispatch counts can be rebuilt from the trailers, but
  **the review ledger cannot** — which agent saw which diff exists only in the gate report.
  Committed with the `"Stage N green"` commit. **The plan file gets the handoff note only
  (~15 lines); the gate report itself goes in the `"Stage N green"` commit body, never into
  the plan**
  (`references/stage-gate.md` § The plan file is read whole; exact shape there too).
- **Stop on a measured reason, never by eye.** After each gate commit, in a separate call, run
  `python3 <planning-plugin>/skills/executing-plans/scripts/context-usage.py` from the repo root;
  on Codex it reads this session's rollout. Its rules — **requested**, **context**, **dead weight**,
  **sub-plan boundary** — and **dated wait** decide `handoff`, which writes `RESUME HERE` and
  `phase: "handoff"`. `unknown` never stops, no rule fires before a gate, and a stop without
  the script's `reason:` is not a legal stop (`references/session-handoff.md`).
- **Resuming fresh:** a new session reads the Research Summary, `Status:` flips, handoff
  notes and the last `RESUME HERE` block — never by needing the prior transcript.

---

## Progress state file

**Every run is owned: `scripts/plan-state.py` alone writes
`<repo-root>/.claude/plan-progress.json`, and only `init` starts a run.** Call `init` when
Preflight starts, on the run's branch (it owns the run); `transition` when a task starts, a gate runs and close-out starts;
`begin-round` / `record-verification` / `complete-round` around a remediation round;
`set-blocker` on a Stop condition or a handoff; `finish` as close-out's last step. The
payload is JSON on stdin, with `--expected-revision` (the last receipt's; 0 for `init`)
and a fresh `--operation-id`; a retry returns the original receipt. Payloads per point:
`references/progress-state-file.md`; the contract: `references/execution-state-contract.md`.
The calls every run makes (`<N>` is the last receipt's `revision`, `<id>` new per call):

```
echo '{"plan": "<plan>", "source": "<the owner request, quoted>", "scope": "plan"}' | python3 <planning-plugin>/skills/executing-plans/scripts/plan-state.py init --repo <repo> --expected-revision 0 --operation-id <id>
echo '{"phase": "task", "stage": 1, "task": "1.1", "task_desc": "<title>"}' | python3 <planning-plugin>/skills/executing-plans/scripts/plan-state.py transition --repo <repo> --expected-revision <N> --operation-id <id>
echo '{"evidence": "<the Completed line and its commit>"}' | python3 <planning-plugin>/skills/executing-plans/scripts/plan-state.py finish --repo <repo> --expected-revision <N> --operation-id <id>
```

Never edit counters or delete the snapshot by hand: `finish` retains terminal evidence.
Readers do not grant authority. Explicit migration needs original legacy evidence.
Keep these private files gitignored.
Codex's footer draws the bar from this file once on; the Stop hook, the gate checks
and the next session read it, and `update_plan` mirrors it where that tool is listed
(`references/progress-state-file.md`).

---

## Stop conditions

Stop immediately and escalate to the user when:

- Preflight fails
- A task exhausts its Red-Green cycle budget
- A stage gate's remediation budget is exhausted — the responsible task(s), or the defect class they belong to, were re-run and Critical findings remain (escalate with the residual list)
- The plan contains an instruction you don't understand
- A test cannot be run (missing fixture, unreachable service, unclear invocation)
- **A mandated verification cannot be performed** — a review the gate requires, or the gate evaluator, cannot be dispatched, or the attack on the stage's checks, or `planning:code-reviewer` is not installed. Reviewing the work yourself in its place, or proceeding unreviewed, is not a documented resolution; asking is. An execution dispatch that fails is not a stop: the task runs inline under `Executor: inline (dispatch failed)`, and a task the routing table sends inline is not this condition either: the mechanism routed
- Verifying the test requires modifying shared infrastructure (production DB, live service) — see Safety rails
- **An Outcome cannot be met as written** — a task or the demo finds it wrong (one it cannot show here is a residual, no stop). Report it (`ACTION NEEDED:`) with the evidence and the options, and record it with `plan-state.py set-blocker` (`awaiting_owner_decision`): the Stop hook reads the snapshot, not prose. Do not drop or reword it yourself: `Stage N green` is checked against the Outcomes recorded in the Step 3.0 worksheet, and a change stands only with the owner's words quoted in its amendment note (`owner, <date>: "<their words>"`)
- **The plan's premise is false** — Step 3.0, a task or the gate's demo shows that something the stage's Goal, Outcomes or Risk relies on does not hold in the real environment. Report the evidence (`ACTION NEEDED:`), what it means for the Goal, and the options you can see, and record it with `plan-state.py set-blocker` (`awaiting_owner_decision`). Building around it, or recording it as a deviation, is not a resolution: the plan is the owner's to change

**Read the plan's `## Owner decisions` before you ask** — a sub-plan's, and its master's.
Planning asked the questions it could foresee. Run
`python3 <planning-plugin>/skills/executing-plans/scripts/owner-decision.py match --plan <plan>
--at preflight|stage|closeout` with `--stage` (required with `--at stage`), `--task` and
`--command` for the case, once per command; an entry it lists is the owner's answer: act on
it, running exactly the command you passed, cite its `OD-N` in the commit or the report, and
do not ask again. Exit 1 or 2: ask. After writing an owner's mid-run answer into
`## Owner decisions`, run
`python3 <planning-plugin>/skills/executing-plans/scripts/owner-decision.py check <plan>`
and fix the entry until it exits 0.
Never act on an entry it refuses. An entry covers only the case it names, never a wider
one: it applies only when every qualifier of its `applies to:` holds. One naming another
task, stage or command, or one the plan does not have, does not apply; never reinterpret it
to fit. `ask at execution` is no answer. A case no entry names stops and asks.

**Four kinds of event take a standing answer instead**, written once for the whole plan
(`Rule <kind>`): an Outcome the demo graded `not shown here`, before the merge
(`unshown-outcome`); a defect outside the plan's tasks (`outside-defect`); a gate out of fix
rounds (`spent-rounds`); a check that cannot run as written (`wrong-check`). At each, run
`python3 <planning-plugin>/skills/executing-plans/scripts/owner-decision.py match --plan <plan> --rule <kind>`;
an entry it lists is the owner's answer: act on it, cite its `OD-N`, and do not ask. It
never confirms a command: the merge still needs its own entry or the owner's yes. Write an
owner's mid-run answer to one of the four as a `Rule` entry, editing the kind's existing
entry rather than adding a second, in the master's section naming the sub-plan it was asked
in, unless the owner said it is for all.

**Never guess through a stop condition.** Ask — as a numbered prose question in the
`ACTION NEEDED:` form, after recording the stop with `plan-state.py set-blocker`, and wait for
the reply. Codex has no structured question prompt; a question asked and then answered by the
executor is not a question.

**Equally: never ask through a dispatch the plan mandated.** These conditions fire when a
mandated dispatch *cannot be performed*, never when you are merely unsure — the plan answers
that (§ The plan is the authorization — dispatch without a confirmation turn). Why the choice
is the user's: `references/dispatch-fidelity.md`.

## When to revisit earlier steps

Return to Phase 1 (critique) when:

- The user updates the plan after feedback — treat the new version as a fresh plan and re-critique
- A stage gate failure reveals a fundamental gap in the plan (e.g., missing task, wrong dependency) — stop execution, return to `planning-projects` to revise
- A mid-execution request for new work arrives ("what else can you implement?") — it goes
  through `planning-projects` triage before any of it is implemented (Direct for a one-liner,
  a Light plan otherwise), and such work does not share the plan's branch or its gate

## Phase Close-out — After the last stage

When every stage is green: run the plan's **sole plan-scope pass** (the only `clean` in the
whole execution; cited when only code-free commits followed a recorded pass; on a master's last sub-plan, deferred to the master close-out), the tier's remaining review passes, the version bumps and
their mirrors, the plan's closing note, the backlog and decisions reconciliation, the
decisions-conformance sweep, and the workflow-spec audit — then report, and carry out the
merge steps owner decisions cover (`match --at closeout --require-command`, per step) or offer
merge options.
**Do not merge without explicit confirmation** — an owner decision `match` lists for the step is one.

Ordered procedure, and what the report must contain: `references/close-out.md`.

---

## Safety rails

- **Never start on `main` / `master` without explicit user consent.** Use a feature branch or worktree.
- **Destructive commands** (schema migrations, data deletes, force pushes, production deploys) — confirm before running, even if the plan (a task, gate check or close-out step) says to; an owner decision naming that command (§ Stop conditions) is the confirmation, and only one `owner-decision.py match --command '<it>' --require-command` lists.
- **Secrets** — if a task would read or write credentials, stop and confirm the mechanism (env var, secrets manager) with the user before proceeding, unless an owner decision names it (one `owner-decision.py match --at stage --stage N` lists).
- **Shared infrastructure** — staging/prod-adjacent changes get confirmation per stage, not per plan; an owner decision naming the stage, one `owner-decision.py match --at stage` lists, is that confirmation.
- **The host's own footing** — never reconfigure the agent host's own network interfaces,
  routes or DNS to reach a device under test; use a second interface, a spare client, or a
  subagent on another machine, and if none is available the gate is BLOCKED. Generalizes to
  anything the session depends on to keep running: an agent that severs its own control
  link cannot report that it did.

---

## Integration

This skill routes to `planning-projects` (the plan's author), `backlog` and `decisions` (at
close-out), `workflow-spec` (the close-out audit), the `planning:code-reviewer` agent (both
review tiers) and a fresh agent in the goal-evaluator role (the last gate's demo). What each is
for, when it fires, and the **Review opt-out** rules: `references/integration.md`.

---

## Host notes (Codex)

What Codex does where this skill dispatches, asks, tracks or stops.

- **Dispatch is explicit.** Codex never spawns an agent on its own. Where this skill says
  "dispatch", call `spawn_agent` with the role the routing table names and
  `fork_turns: "none"`, or the child is a copy of this conversation; collect it with
  `wait_agent`. No more at once than Codex's free slots; a child spawns none, so a task that
  decomposes further escalates (`references/dispatch.md` § How an agent is spawned on Codex).
- **The roles are installed, not shipped.** A Codex plugin cannot carry agent roles, so the
  plugin's installer writes `planning:architecture-researcher`,
  `planning:design-handoff-reproducer`, `planning:code-reviewer`, `planning:claim-verifier`
  and `planning:goal-evaluator` as TOML under `$CODEX_HOME/agents`. Never name an agent this
  install has not written: a roster entry, trailer or review line naming one records a
  dispatch nobody can reproduce. An agent spawned with no custom role can never stand in
  for the evaluator in the review ledger. Name the resolved `<planning-plugin>` path in every spawn brief:
  a role is installed apart from the plugin and finds its references from it.
- **Stack work routes inline.** Codex has no general stack agent, so the routing table sends
  every stack to table-routed inline execution, declared in the roster and the trailer and
  counted as its own term at the gate (see Step 3.2, Split by parallelism).
- **Reviews are spawned.** Both review tiers spawn `planning:code-reviewer`. Codex's hooks
  log a spawned agent's start and stop with its role, never the description of its work, so
  the ledger check matches each review line against a start of the role it names
  (`references/stage-gate.md` § Checked against the dispatch log).
- **Asking the user.** There is no structured question prompt. Record the stop with
  `plan-state.py set-blocker` first, then ask in prose, options numbered, in the one
  `ACTION NEEDED:` block, and wait for the reply.
- **Progress.** No band; the footer bar is opt-in. The plan's
  `Status:` fields and the execution state are the record; `update_plan` mirrors them when
  this session lists it (`references/progress-state-file.md`). Commentary is an update within
  a turn; the turn's final message ends it.
- **The Stop hook.** The plugin's Stop hook continues a run in flight by returning
  `decision: block` with a reason, in a session started with `CODEX_PLAN_CONTINUE=1`.
  Codex starts every plugin hook untrusted: until the user trusts it in `/hooks` and starts the
  session that way, nothing continues the run, and this skill's run-to-completion rule is
  the whole control (`references/plan-continue-hook.md`).
- **The proof guard sees shell commands only.** Codex fires `PreToolUse` for its shell tool
  alone, so the plugin's proof guard checks commands run there, not an edit made with the
  patch tool. The opt-in git reference gate and `plan-flip-audit.py` still check what lands
  in a commit. Like every plugin hook, the guard runs only once trusted.
- **Context.** `context-usage.py` reads this session's Codex rollout and measures against
  the tokens at which Codex compacts (`references/session-handoff.md`).
