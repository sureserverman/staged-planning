# Plan document format

The literal template `planning-projects` emits. Consulted once, at write time.

## Plan Document Format

Output the plan as a markdown document following this structure. Save it to `<records home>/plans/YYYY-MM-DD-<topic>-plan.md` (`../SKILL.md` § Output location).

```markdown
# Project Plan: [Name]
Date: [YYYY-MM-DD]

## Research Summary

### Online sources
- [What was found, with links]

### Linked notes / local docs
- [Prior decisions, architecture notes]

### Project context
- [Existing patterns, dependencies, test framework]

## Decisions in force

[One NON-CHECKBOX bullet per binding entry — a raw `- [ ]` here would be read as
deferred work by the plan parser (backlog unify) and become a false backlog candidate.]

- DEC-NNN — [title] (accepted; [domains]) — [the constraint in one line]
- DEC-NNN — [title] (accepted; security; from a resolver-listed register) — [the constraint in one line]

**Registers consulted:** [`<records home>/decisions.md`; any register the records resolver lists …]

[The owner's answers to the questions execution would stop for, asked in one batched round
before the plan is presented (`owner-decisions.md`). NON-CHECKBOX bullets, like the section
above. An entry covers only the case it names; execution still stops on anything else. The section holds only one-line entries (or the `none` line) and blank lines: `owner-decision.py` reads nothing else, so this note stays above it.]

## Owner decisions

- **OD-1** — [the decision, in one line] — owner, YYYY-MM-DD: "[their words]" — applies to: [one place: Preflight, close-out, Stage N or Task N.M] (`[each command it covers]`)
- **OD-2** — [the decision] — ask at execution — applies to: [the case]
- **OD-3** — [the answer] — owner, YYYY-MM-DD: "[their words]" — applies to: Rule spent-rounds

## Preflight

- [ ] [Check 1]: [how to verify]
- [ ] [Check 2]: [how to verify]
- [ ] Review scope declared — `review-scope: <none|light|standard|high> — [why, in one clause]`. Emit it in exactly that form: it is the string the executor restates in every gate report, so a plan and its gates read the same. Undeclared means `standard`; a risk-listed area (security/auth, data-destructive, public API, schema/migration) sets `high` whatever the size (`planning/skills/executing-plans/references/review-scope.md`)
- [ ] Dispatch roster — `<n> of <total> tasks`: every `Dispatch: YES` task below, with the subagent type it routes to (`planning/skills/executing-plans/references/stack-routing.md`) — `[Task N.M → <subagent_type>, …]`, or `0 tasks` if the plan has none. The count is what `plan-progress.py --dispatch-check` checks each task's `Executor:` record against at close-out

**Test-scope commands** (per test-scope-tiers.md — only when the full suite exceeds ~5 min):
- stage-scope: [cheap checks in full + expensive suites for touched modules; no clean]
- plan-scope:  [the single full clean pass, quarantined tests included]

**Dry run** ([date], at [short sha] on `[branch]` — what the planner ran before presenting, per dry-run.md):
- Preflight: [n of m checks run now, and what came back; not run: which, and why]
- Commands: [what each Test: and gate command's probe returned; a command that could not start, and what changed]
- Premises: [Stage N — the assumption — the command — what came back — holds / false / not checkable here]

---

## Stage 1: [Name]

**Goal:** [one sentence, naming who it is for]
**Outcomes:** [who uses the product — a person or another program]
- Works: [what they get]
- [a failure that user can cause through the product] → [what they see]
<!-- Outcomes name the person or program that uses the product. Write a failure line only
     for a failure that user can cause through the product's own interface as this plan
     changes it. A stage whose result only a later stage or the project's own tests consume
     omits Outcomes.
     An Outcome the session cannot show by its user's route, with what exists today,
     ends with `*(needs: <what a person would need to show it>)*`: the demo sheet records
     it as `not shown here` and the owner is asked about the merge while the plan is written.
     Keep only Outcomes bullets under the field; indent a wrapped line. The commit hook
     refuses any other line there rather than drop the bullets after it. -->
**Depends on:** none
**Blocks:** Stage 2
**Risk:** LOW | MEDIUM | HIGH — [reason]
**Rollback:** [what to undo and how]

<!-- At the first driveable stage, include one bounded integration smoke case:
**Requirement origin:** [owner requirement / approved design / explicit assumption]
**Early premise:** [actual artifact/route, concrete smoke invocation, evidence reference]
**Evidence claim:** [synthetic / retrospective / prospective / live_local_protocol; claim limits]
**Remaining authorized work:** [what proceeds if this premise or requested live claim is blocked]
These stay on the stage; Step 3.0 runs the early premise's smoke as one of its premise
checks and records it in the worksheet, never a second worksheet. A fixture cannot establish live AI usefulness. -->

### Task 1.1: [description]
- **Status:** [ ]
- **Depends on:** none
- **Blocks:** Task 1.2
- **Dispatch:** YES
- **Scope:** [the set this task sweeps — omit for a single-artifact task]
- **Proof:** required  <!-- OPTIONAL: only on a task whose diff touches a risk-listed path or whose product is a checker that produces a verdict (task-fields.md § `Proof:`); omit on every other task -->
- **Decides:** [the rule, for every case] — from [the evidence it reads] — cannot tell: [when] → [what it says then]
- **Cases:** [what varies]: [a case] | [another]; [what else varies]: [a case] | [another]
- **Test:** `[exact command]` — [every combination of the cases gives what the rule says]
- **Red-Green max cycles:** 3

<!-- Only for comparison experiments: name the original receipt and bound candidate,
     baseline, evidence/split/rubric/dependency identities. Declare evidence class and
     availability/schema/support/usefulness/preference separately, including unknown.
     Follow executing-plans/references/evaluation-evidence-contract.md; reused evidence
     keeps original experiment attribution and never becomes a fresh success. -->

### Task 1.2: [description]
- **Status:** [ ]
- **Depends on:** Task 1.1
- **Blocks:** Task 1.3, Task 2.1
- **Dispatch:** NO (blocked by 1.1)
- **Decides:** nothing — [what the task makes]
- **Cases:** one — [why one case is enough]
- **Test:** `[exact command or criterion]`
- **Red-Green max cycles:** 3

### Stage 1 Gate

<!-- Gate checkbox states: `[ ]` not yet run · `[x]` ran and passed · `[~]` BLOCKED,
     the check could not be run here. `[~]` is not a softer `[x]`: a plan carrying one
     cannot classify as completed, however its close-out line reads. A gate that ran
     and FAILED is not written down at all — it is repaired (honest-gates).
     To close a plan whose gate genuinely cannot be run here, add a terminal
     `**Blocked-accepted:** <date> — <why>` line beside the close-out line. That is
     the author's answer, and it is the ONLY thing that retires such a plan; do not
     edit the `[~]` to `[x]`, which falsifies the record the marker exists to keep. -->
- [ ] **(goal)** [only where this stage's own tasks can make the plan's goal fail: the final gate's goal sweep, naming those tasks; delete the line otherwise, unless this is the plan's final gate. A plan carries one `(goal)` check, in its final gate; an earlier gate repeats it only when that stage's own tasks can make it fail — gate-authoring.md § The plan's goal is one check, in the final gate]
- [ ] [Integration check]
- [ ] [Class predicate — the sweep that proves a set-wide property, e.g. `! grep -rl '<the stale claim>' <scope>`]
- [ ] [No regressions in touched scope (stage-scope — see references/test-scope-tiers.md); a stage that changes no code names its validators, build check and the tests naming its files instead]
- [ ] [Stage goal verified end-to-end]
<!-- The plan's **Outcomes:** get one evaluator, at its last gate, at `standard` and `high`,
     grading every stage's lines as their user, unless a recorded goal command decides it (below `high`, every
     Outcome decided by a ticked gate command; executing-plans stage-gate.md § Skipped when
     a recorded command decides the goal); do not restate them here. A `(judgment)` line also buys an
     evaluator dispatch, and a fresh evaluator never returns empty-handed. Add one only where
     a reader decides something else no command can, and say what:
- [ ] **(judgment)** [what a reader decides here that no command can] -->

---

## Stage 2: [Name]

**Goal:** ...
**Outcomes:** ...
**Depends on:** Stage 1 gate passing
**Blocks:** Stage 3
**Risk:** ...
**Rollback:** ...

[Tasks with Depends on / Blocks / Dispatch fields...]

### Stage 2 Gate
- [ ] **(goal)** [the plan's goal as one cheap sweep over the WHOLE artifact it is about — the final gate carries it]
[Checks...] — if Stage 2 is the plan's final stage, its gate replaces the
regression check above with the plan-scope bullet instead:
- [ ] [Full clean test pass (plan-scope — the plan's single full run); none when no task changes code]
- [ ] **(judgment)** [No change contradicts a decision in force (list the DEC IDs in
      scope, from every register consulted); any Supersedes citation has been recorded via the `decisions` skill's `supersede` operation] — a
      conformance judgment over a diff; no sweep can prove it
```

---
