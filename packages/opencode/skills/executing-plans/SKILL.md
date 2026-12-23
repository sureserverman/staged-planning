---
name: executing-plans
description: Use when you have a planning-projects plan — Standard (staged), master (sub-plans), or light (single-stage) — and need to execute it, driving Red-Green loops and stage gates. Triggers on "execute this plan", "run the plan", "execute the master plan". On OpenCode, invoke this skill by name.
---

> On OpenCode, `<planning-plugin>` is this package's folder: the folder that holds `skills/`, `../..` from the base directory OpenCode prints with this skill. In a shell command use its absolute path, quoted.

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
| `references/dispatch-fidelity.md` | the roster or `Review: skip` snapshot needs justifying rather than just following |
| `references/task-execution.md` | **every stage, before its first task** — splitting the ready tasks, the loop rules, Tier 1, the trailer |
| `references/dispatch.md` | a `Dispatch: YES` task is ready — the procedure and the brief |
| `references/bug-is-a-class.md` | a bug surfaced and the set it belongs to has to be named |
| `references/stage-gate.md` | **every stage gate, before its first check** — the gate in full, report shapes, verify hooks, evaluator, Tier 2, dispositions |
| `references/gate-failure-procedure.md` | a stage gate has failed |
| `references/close-out.md` | every stage is green — the close-out procedure |
| `references/progress-state-file.md` | writing `.claude/plan-progress.json`, or the bar |
| `references/session-handoff.md` | a stage or sub-plan gate has passed — whether to continue or hand off; or runs with `--adopt-handoff <id>` |
| `references/plan-continue-hook.md` | you need to stop on purpose, or to know when OpenCode continues a turn (the idle hook) |
| `../planning-projects/references/owner-decisions.md` | an owner decision's scope is in doubt — what each catalog point asks |
| `references/integration.md` | routing to another skill or agent, or citing the opt-out rules |

Paths are relative to this skill's directory; from a dispatch use
`references/<file>`.

---

## Master plans

A `*-master-plan.md` (or `# Master Plan:` heading) links 2–7 sub-plans through a
`## Sub-plans` register. It deliberately has no Preflight, Stages or Tasks — do not reject
it. Execute sub-plans in register dependency order; on each sub-plan's close-out flip its
register `Status`, run that entry's `**Gate:**` checks, append a handoff note, commit
`"Sub-plan N green"`, then hand off unless `context-usage.py --sub-plan-boundary` says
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
(and in OpenCode's `todowrite` list when this session has that tool):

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

**On OpenCode a turn that ends early is continued by default.** The package's idle hook sends
the session the reason to continue while the owned run is `working` or `repairing`; with
`OPENCODE_PLAN_CONTINUE=0` on the server, the run waits for the user. Either way this rule is
the primary control: keep working in the same turn until a Stop condition, a measured handoff
or close-out ends it, and record a stop (`set-blocker`, `finish`) before the report that names
it (`references/plan-continue-hook.md`).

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
form *"do not call the subagent tool unless the user requested it"*. That caution is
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
is not the executor's call to make). A task dispatch that fails, or whose routed agent is
not installed, is not on that list: the task runs inline under
`Executor: inline (dispatch failed)`. *"I wasn't sure whether to fan out"* has never been on
it either.

**Every brief you dispatch carries the background-work rules.** The agent waits on a background job by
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

1. Read the plan file in full — with `--adopt-handoff <id>`, after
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
   `python3 <planning-plugin>/skills/planning-projects/scripts/validate-dispatch.py <plan>`
   (the sibling skill's script, by the package path, not a path in the repo): a FAIL is a
   wrong `Dispatch:` field, surfaced the same way — advisory on an existing plan too — before Preflight builds a roster from it.

5. **Read the plan's `## Decisions in force`** — the constraints it was written under,
   carried into the file so a session that never reads the register still implements under
   them. Note which tasks carry `Honors DEC-NNN` and which carry `Supersedes …` (a deliberate
   override you record at close-out). **A plan with no such section is not a plan with no
   decisions** — treat its absence as *"not recorded"*, never *"none apply"*, and run the
   Preflight scan.

Keep a checklist mirroring the plan: one task per stage, sub-items per task — in OpenCode's
`todowrite` list when this session has that tool, else in your working notes. Mark the
current stage in progress only when Preflight passes. The plan file's `Status:` flips stay
the authoritative record.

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
- **The dispatch roster is declared** — every `Dispatch: YES` task, with the agent it routes to; see below
- **Pre-existing `Review: skip` annotations are recorded** — the list, at the commit the run starts from; see below
- **Review scope is declared** — which tier the plan's diff warrants, and why; see below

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
   each one whose `Dispatch:` reads `YES` with the agent it routes to per
   `references/stack-routing.md`:

   ```
   Dispatch roster (Dispatch: YES) — <n> of <total> tasks
     Task <N.M> → <agent>
   ```

   A roster covering only the first stage is not a roster. An empty roster is a legitimate
   result — write `0 tasks`, so the absence is recorded as observed rather than as never
   examined.

   **Every roster row names an agent this session can dispatch.** On OpenCode that is one of
   this package's agents (`code-reviewer`, `architecture-researcher`,
   `design-handoff-reproducer`, `claim-verifier`), another installed subagent whose
   description matches the task's stack, or OpenCode's built-in `general` — the routing
   table's fallback — so no task routes to nothing. Write the agent's name without a
   leading `@`. Routing reads it, and `--dispatch-check` counts against it.

   **On OpenCode a dispatch is gated by the calling agent's `subagent` permission.** Judge a
   dispatch by the text it returned, never by an exit status: under `opencode run` a refused
   permission can print a preamble and still exit 0.

2. **Snapshot the `Review: skip` annotations** against the commit the run starts from
   (`Review: skip annotations at <base-sha> — <n> task(s): <Task N.M>, …`; `0 tasks` when
   there are none). The executor writes to the plan file throughout the run, so only an
   annotation in this snapshot is evidence the *user* authored it. Cite the snapshot when you
   skip, not the task line.

No dispatch is probed at Preflight: a `YES` task may run inline, so an unavailable task
dispatch costs the run nothing it needs. An undispatchable review is still a Stop condition.

Why the roster and the snapshot exist: `references/dispatch-fidelity.md`.

### Review scope — the machinery scales to the change

**Declare a tier at Preflight and restate it in every gate report** (`review-scope: light —
prose edits to 3 skill files`). An undeclared run is `standard`. Pick it once, from the
plan's **cumulative diff**, not per task. **The declaration is what makes the choice
reviewable** — downgrading silently and openly produce the same diff.

**What the tier gates** is both review tiers, the gate evaluator and `high`'s second pass. What it does **not** gate is the dispatch roster, the executor trailer,
the dispatched-vs-inline reconciliation, honest-gates disclosure, the class sweep every
surfaced bug requires, the attack on a stage's checks, and the plan's own tests and gate checks: those run at every tier
including `none`.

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
   commands each, before any code. Record them in the worksheet
   `python3 <planning-plugin>/skills/executing-plans/scripts/stage-brief.py premise --plan <plan> --repo <repo> --stage <N>` writes
   (`proof/<plan>/stage-<N>/premise.md`): one entry per assumption — what was checked, the
   command, what came back, and a verdict. Commit it with the stage's first task (with
   `proof/` local, it stays on disk); the `Stage N green` commit is flagged without it.
4. **If one is false, stop** (§ Stop conditions, "The plan's premise is false"). Report the
   evidence and what it means for the Goal, and record the stop with `plan-state.py
   set-blocker` (`awaiting_owner_decision`). Do not build around it, and do not record it as
   a deviation: changing the plan is the owner's decision.
5. **If one cannot be checked here**, its verdict is
   `not checkable here — <why>`; carry on. The demo brief hands it to the evaluator.
6. **Write this stage's sheet of cases before any code** (`stage-brief.py checks`, called
   like `premise`): each `expected:` from the task's rule, never from the code's answer. The
   first task is refused without it (`references/task-execution.md` § The cases come from the rule).

A stage with no `**Outcomes:**` — nobody outside the code meets its result — has no premise
worksheet to write; the other steps still apply to what its Risk line assumes.

### Step 3.1 — Identify what can run now

Scan the stage's tasks. A task is **dispatchable** when every task in its `Depends on` list is green. At stage start, this is every task whose `Depends on` is either empty or lists only tasks from already-green prior stages.

### Step 3.2 — Split by parallelism

**Read `references/task-execution.md` now, before the first task of this stage**: it holds
this step and the next. A `Dispatch: NO` task runs in the main session, always. A
`Dispatch: YES` task is safe to hand to a subagent, and the executor decides whether it goes
to one. Two ready tasks that edit the same file never run at the same moment.

### Step 3.3 — Red-Green loop (per task)

Every task follows this loop. **The test is written first and must go RED for the right
reason before any implementation is attempted.** Then implement, test, and on a failure
diagnose, fix one thing and retest, within the task's `Red-Green max cycles`; a spent budget
is a Stop condition. No task is "done" until its test is green.

**Read `references/task-execution.md` now, unless this stage already has**: it holds loop
rules 1–7, which other files cite by number. Rule 4b: a test for every case.

A task carrying `Proof: required` is proven, with its work staged, before its Status flips:

```
python3 <planning-plugin>/skills/executing-plans/scripts/prove-claim.py claim --repo <repo> --plan <plan> --task <N.M> --claim 1 --break <patch> --test "<a command from the task's Test:>" --build "<the project's build command>"
```

Every green task flips its `Status: [x]` and gets its own commit (`"Stage 2 Task 2.3: parse
config entries"`), whose last line, on one physical line, is `Executor: inline`,
`Executor: dispatched — <agent>` or `Executor: inline (dispatch failed)`. A
`Review: required` task, and at `high` a risk-listed one, is reviewed before that commit
(rule 6).

### Step 3.4 — Propagate unblock

When a task finishes green, scan its `Blocks` field. For each blocked task, check whether ALL of its `Depends on` items are now green. If yes, it becomes dispatchable — return to Step 3.1.

### Step 3.5 — Stage gate

**Read `references/stage-gate.md` now, before this gate's first check**: it opens with
this step in full, and takes two reads. When every task in the stage is green:

> **A gate is green only when its real command ran in the current environment and actually
> passed.** If the real check cannot run here, the gate is BLOCKED, not green: write the item
> `- [~]`, never a ticked box with a note, name the blocker and escalate.
> **Never collapse BLOCKED into GREEN.** Commit first, then run it.

1. **Run each check against its pass criterion**, in order; stop at the first failure. The
   regressions check runs at stage-scope, at plan-scope on the final stage (not on a master's
   last sub-plan: the master close-out runs that pass), and a fix re-runs at fix-scope only.
2. **Run the record audit**; exit 1 fails the gate:
   `python3 <planning-plugin>/skills/executing-plans/scripts/plan-flip-audit.py <plan> --repo <repo-root> --require-all-checks`
3. **Dispatch every review the declared tier mandates, in one batch**
   (`references/review-scope.md`, which also says when a recorded goal command stands in):
   `code-reviewer` over the stage diff, a second pass at `high`, and `general` as the evaluator
   at a `(judgment)` gate and at the plan's last gate, where `stage-brief.py demo` writes its
   brief. A stage that builds a check gets its attack in
   the same batch: `stage-brief.py attack` prints the brief. A review you ran yourself is a substitution, not a review; one that cannot be dispatched is a Stop condition.
4. **Write the gate report**: its `dispatch:` line (dispatched-vs-inline counts, from the
   trailers) and its `review:` line (each review, the agent that ran it, the diff it saw),
   held to the dispatch log by `review-ledger-check.py`, whose exit 1 fails the gate.
   The final gate adds the decisions-conformance check, and a platform's stage-verify skill,
   where one is installed, is the last step of every gate.
5. **Apply the exit criterion.** It governs every gate pass:

> A gate passes when **no Critical finding remains** and **every Important finding is
> fixed**, its class swept. Suggestions are recorded in the gate report and the handoff note,
> never blocking.

A defect is fixed; the backlog is for what is not a defect. One that cannot be fixed here
escalates with its blocker named.

**If the gate fails**, classify every finding, diagnose evidence-first, sweep the class, and
re-verify narrowly. The budget is **2 rounds per gate** by default. Before a further round run
`python3 <planning-plugin>/skills/executing-plans/scripts/plan-progress.py --budget-check`
from the repo root: `budget_exhausted` is a Stop condition, and the printed token decides,
never the exit status alone.

**If the gate passes**, mark the stage complete, append its handoff note to the plan, commit
`"Stage N green"` with the gate report in its body, run `context-usage.py`, and unless it says
`handoff` start Step 3.0 for the next stage in the same turn.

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
  on OpenCode it reads this session's context from OpenCode's own session store. Its rules —
  **requested**, **context**, **dead weight**, **sub-plan boundary** — and **dated wait**
  decide `handoff`, which writes `RESUME HERE` and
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

OpenCode draws the bar over the prompt from this file, once the package is in
`opencode.json` `plugins`; it has no band. The file is the recoverable execution state, and its
readers here are that bar, the gate checks of
`scripts/plan-progress.py` (`--budget-check`, `--stage-order-check`, `--dispatch-check`),
the next session and any human (`references/progress-state-file.md`).

---

## Stop conditions

Stop immediately and escalate to the user when:

- Preflight fails
- A task exhausts its Red-Green cycle budget
- A stage gate's remediation budget is exhausted — the responsible task(s), or the defect class they belong to, were re-run and Critical findings remain (escalate with the residual list)
- The plan contains an instruction you don't understand
- A test cannot be run (missing fixture, unreachable service, unclear invocation)
- **A mandated verification cannot be performed** — a review the gate requires, or the gate evaluator, cannot be dispatched, or the attack on the stage's checks. Reviewing the work yourself in its place, or proceeding unreviewed, is not a documented resolution; asking is. An execution dispatch that fails is not a stop: the task runs inline under `Executor: inline (dispatch failed)`
- Verifying the test requires modifying shared infrastructure (production DB, live service) — see Safety rails
- **An Outcome cannot be met as written** — a task or the demo finds it wrong (one it cannot show here is a residual, no stop). Report it (`ACTION NEEDED:`) with the evidence and the options, and record it with `plan-state.py set-blocker` (`awaiting_owner_decision`): the next reader reads the snapshot, not prose. Do not drop or reword it yourself: `Stage N green` is checked against the Outcomes recorded in the Step 3.0 worksheet, and a change stands only with the owner's words quoted in its amendment note (`owner, <date>: "<their words>"`)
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

**Never guess through a stop condition.** Ask — with OpenCode's `question` tool where this
session allows it (`opencode run` denies it), else as a numbered prose question in the
`ACTION NEEDED:` form, after recording the stop with `plan-state.py set-blocker`; then end
the turn and wait for the reply.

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

This skill routes to `planning-projects` (which produced the plan), `backlog` and `decisions` (at
close-out), `workflow-spec` (the close-out audit), the `code-reviewer` agent (both
review tiers) and a fresh `general` agent in the goal-evaluator role (the last gate's demo).
What each is for, on what condition it fires, and the **Review opt-out** rules:
`references/integration.md`.

---

## Host notes (OpenCode)

What OpenCode does where this skill dispatches, asks, tracks or stops.

- **Dispatch** is the `subagent` tool with the agent's name; the calling
  agent needs the `subagent` permission. Dispatch the whole ready set before waiting on any
  result. This package's agents — `code-reviewer`, `architecture-researcher`,
  `design-handoff-reproducer`, `claim-verifier` — are registered by file name, and OpenCode's
  built-in `general` agent is the fallback and the goal-evaluator role's agent.
- **No table-routed inline route.** Every routing-table row names an agent this session can
  dispatch, so a `Dispatch: YES` task the executor dispatches always names one, and the
  gate's dispatch line keeps its two terms.
- **When `subagent` is denied for this session**, a `Dispatch: YES` task runs inline under
  `Executor: inline (dispatch failed)`, never reported as dispatched. A review or the gate
  evaluator that cannot be dispatched still stops the run: say which permission to grant
  (§ Stop conditions).
- **Both review tiers dispatch `code-reviewer`**; the gate evaluator (the last gate's demo)
  dispatches `general` in the goal-evaluator role. Nothing is reviewed in-session by the executor.
- **The executor trailer names the agent**, without `@`: `Executor: dispatched —
  code-reviewer`, one physical line.
- **Exit status is not evidence.** Under `opencode run` a refused permission — an
  `external_directory` read or write outside the repo is the known case — prints a preamble
  and still exits 0. Every check here that confirms something asserts on the returned
  content or on the file that should have been written, never on a zero exit.
- **A server restart ends no child.** After its notice, wait for the agents already sent;
  never send them again (`references/dispatch.md` § After a server restart).
- **Continuing at a turn's end is on by default.** OpenCode has no Stop hook; the package's
  idle hook continues a run whose owned state is in flight. With `OPENCODE_PLAN_CONTINUE=0`,
  § Run to completion — don't stop until you have to is the whole control. Either way a state
  write is what marks a stop as on purpose (`references/plan-continue-hook.md`).
- **Progress.** The package's bar is drawn over the prompt; no band.
  The plan's `Status:` fields and the execution state are the record, mirrored in the `todowrite` list where this session has it.
- **Asking the user.** OpenCode's `question` tool asks a structured question in an
  interactive session; `opencode run` denies it, so there ask in prose, options numbered, in
  the one `ACTION NEEDED:` block, and end the turn.
- **Hooks.** The package's TypeScript adapters drive the core shell hooks: the proof guard
  checks each `shell` call before it runs, and the dispatch logger writes
  `.claude/dispatch-log.jsonl` from task-tool and child-session events, so both modes of
  `review-ledger-check.py` run here. Its dispatch rows name the agent under `agent_name`.
- **Context.** `context-usage.py` reads OpenCode's session store and its config, not a
  transcript (`references/session-handoff.md`).
- **Skills are invoked by name.** OpenCode's natural-language auto-trigger is unreliable, so
  load a skill this one routes to by its name (`backlog`, `decisions`, …).
