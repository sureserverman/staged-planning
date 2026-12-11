# Dispatch fidelity — why the roster, the trailer and the snapshot exist

An inlined task and a dispatched one produce byte-identical artifacts: the same diff, the
same `Status: [x]`, the same commit subject. Since 3.0.0 that is no longer a defect for a
task — whether a `Dispatch: YES` task goes to an agent is the executor's call
(`../SKILL.md` § Step 3.2). It stays a defect for a **review**: an unreviewed gate reads
exactly like a reviewed one. This file is the reasoning behind what the run still writes
down — the roster, the executor trailer, the `Review: skip` snapshot — and behind the one
dispatch class that is still mandated. `executing-plans` keeps the mechanics; the executor
trailer's rationale stays in the trunk beside the trailer shapes themselves (Step 3.3 rule 7).

### Why a mandated review gets skipped — the precedence rule

Two rules about dispatch live in different places, and nothing forces a session to
reconcile them: a standing session caution of the form *"do not spawn agents unless the
user requested it"* — on Codex, which never spawns an agent unless explicitly asked, it is
the default posture — and the plan's own execution model naming dispatch points
— tier-mandated reviews and evaluators. Nothing arbitrates between the two, so the more
general, more recently read caution wins by default. That is the whole failure — not
carelessness, a genuine precedence question that needs an answer in writing.

The resolution: the caution is **conditional, not absolute**. Approving a plan whose
execution model mandates a review **is** the request the caution is waiting for — the
confirmation already happened at plan approval. So a tier-mandated review and an evaluator
are spawned without a further confirmation turn, and so is a `Dispatch: YES` task the
executor chose to dispatch: `stack-routing.md` § "Not every routed agent can commit" states
the same precedence for the handoff side of this rule.

The bound, stated with equal weight: with no plan in play and no mandate — a question
asked mid-session, a task that would merely *benefit* from fan-out — the caution stands
and you ask. A rule stated without its bound gets over-corrected into its own inverse.

The measured cost of getting it wrong (one owner's plan execution, undated): 37 commits with
zero agent dispatches — every review tier and evaluator pass the plan specified silently
skipped. Nothing shows it, because an unreviewed gate and a reviewed one produce the same
artifact. A skipped review leaves the defects it would have found inside gates that read as
passed. That record is why reviews stay mandated while task dispatch became the executor's
call: in one owner's audit of 59 runs (2026-11), code reviews found the
real defects, and task agents were 2.1% of token spend.

The over-correction is a failure in its own right, at equal weight: a standing refusal to
dispatch agents unless explicitly asked inverts the rule instead of scoping it, and
strips the same reviews for the opposite reason. Both errors produce the same artifact: a
plan that reads as reviewed and was not.

| Situation | Dispatch? |
| --- | --- |
| user asks a question, no plan in play | No — inline |
| plan approved, the tier mandates a review or evaluator | YES — the approval is the request |
| plan approved, `Dispatch: YES` tasks ready | The executor's call (`../SKILL.md` § Step 3.2), without asking either way |
| plan approved, the routing table itself answers *inline* for the task | Inline — the table routed; never a Stop condition |
| plan approved, a task dispatch fails | Run the task inline under `Executor: inline (dispatch failed)` |
| plan approved, a mandated review cannot be spawned | **Stop** — the user chooses, and the gate report lists what actually ran |
| no plan; a task merely *would benefit* from fan-out | No — ask first |

### Dispatch roster

1. **Enumerate the roster.** Sweep **every task in the plan**, across all stages, and
   list in the Preflight report each task whose `Dispatch:` field reads `YES`, with the
   route it takes per `stack-routing.md` — the
   role where the table names one, or the table-routed inline where it names none:

   ```
   Dispatch roster (Dispatch: YES) — <n> of <total> tasks
     Task <N.M> → planning:architecture-researcher
     Task <N.M> → inline (routing table — no rust agent on this host)
     …
   ```

   **The route column is not decorative on this host.** The routing table names only this
   plugin's roles, so every stack task routes inline. Write the inline route exactly in
   that form: `plan-progress.py --dispatch-check` counts a table-routed trailer as its own
   term only on a task the roster routed so.

   The roster is what routing and role installation read: it names, before Stage 1, the
   role each task would go to, so a role the installer never wrote is found at Preflight,
   not in the middle of a stage. Confirm that each role the roster names, and
   `planning:code-reviewer`, is installed (`planning-<agent>.toml` under
   `$CODEX_HOME/agents`, `~/.codex/agents` when `CODEX_HOME` is unset;
   `python3 <planning-plugin>/scripts/install-agents.py --install` writes the missing ones).
   The roster is also what `--dispatch-check` counts against at close-out: each rostered
   task's commits must carry an `Executor:` trailer, so who ran it is on the record.

   The roster is a **sweep over the task set**, never one worked example: a report
   naming a single task cannot fail on its siblings. A roster covering only the first
   stage is not a roster. An empty roster is a legitimate result — write `0 tasks`, so
   the absence is on the record as observed rather than as never examined.

   No dispatch is probed at Preflight. A `YES` task may run inline, so a dead dispatch
   path costs a task nothing it needs; a mandated review that cannot be spawned is a
   Stop condition at the gate that needs it.

2. **Snapshot the `Review: skip` annotations.** In the same sweep, list every task
   already carrying `Review: skip`, and record it in the Preflight report against the
   commit the run starts from:

   ```
   Review: skip annotations at <base-sha> — <n> task(s): <Task N.M>, …
   ```

   This is what makes the annotation usable as evidence later. `Review: skip` says *the
   user chose not to review this task* — but the executor writes to the plan file on
   every task (Status flips, review notes), so an annotation read at skip time cannot
   distinguish one the user authored from one the executor added ten minutes earlier.
   The snapshot fixes the reference point: an annotation in this list was there before
   the run touched anything, and one that is not **is not evidence of a user opt-out**,
   whatever it says. Cite the snapshot when you skip, not the task line.

   Same shape as the decisions re-check, and for the same reason: an artifact the
   run can modify is not evidence about the run unless you pin it first. Write `0 tasks`
   when there are none — an empty list observed beats an absent one.

**A table-routed inline never fires a Stop condition.** The routing table answering "no
agent for this stack on this host" is the mechanism working: it routed. Record the route
and keep going.

### The trailer shape this host relies on

The executor trailer's shapes live in the trunk (Step 3.3 rule 7). One of them exists for
the table-routed inline:

```
Executor: inline (routing table — no <stack> agent on this host)
```

It says the routing table was consulted and answered "inline". `Executor: inline (dispatch
failed)` says a dispatch the executor chose was **unavailable**. Write the one that is true:
each is a different fact about the run.

### Counting on this host

The gate's dispatch line carries **three** terms when the roster routed a task inline —
*dispatched*, *table-routed inline*, and *inline* — because a table-routed inline is
neither of the other two:

```
dispatch: 3 of 5 rostered tasks dispatched; 1 table-routed inline; 1 inline
```

Close-out's plan-wide `--dispatch-check` states the same terms over `<plan-base>..HEAD`; it
fails (exit 2) only a rostered task whose commits record no `Executor:` trailer, or that
has no commit. It is a differently-*scoped* count, not a differently-*defined* one:
per-stage gates each reconcile their own slice, so the plan-wide line holds only if every
stage gate ran and reported.

**If Preflight fails, stop.** Report which check failed and how it failed. Do not proceed to Stage 1. A broken baseline makes every downstream Red-Green loop noise.

## Why an unperformable review is a Stop condition

The review entry in `../SKILL.md` § *Stop conditions* keeps a symmetry with the rest of
the list. "A test cannot be run" blocks, because an unrunnable check is not a passed
check — and a mandated review or evaluator that cannot be run is the same fact about a
different mechanism. What lets the asymmetry survive without a rule is that the substitute
looks like the work: an unreviewed gate reads exactly like a reviewed one, and a review the
executor ran on its own work grades it too generously. That is the reason it needs a rule
rather than judgment — the failure is invisible in the artifact, so nothing downstream will
raise it. **The choice belongs to the user**: they can make the reviewer spawnable (install
its role), or authorise the substitution in their own words. What the executor may not do
is make that call silently on their behalf.

A task dispatch is not on this list. A task the executor runs inline is its own call, and
a dispatch that fails sends the task inline under `Executor: inline (dispatch failed)` —
the trailer records it, and nothing is lost but parallelism.

The other half of the symmetry: the Stop condition fires when a mandated review *cannot be
performed*, never when the executor is merely unsure whether to perform one — that
question the plan already answered, and asking it again is the confirmation turn the
trunk's authorization rule deletes.
