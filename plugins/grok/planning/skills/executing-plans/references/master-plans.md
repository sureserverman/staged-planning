# Master plans

How `executing-plans` runs a `*-master-plan.md`. Format: `../../planning-projects/references/master-plan-format.md`.

A master plan links 2–7 **sub-plans** — each a standard planning-projects plan in the
same directory — through a `## Sub-plans` register carrying per-entry `Status`, `Plan`
link, `Goal`, `Depends on` / `Blocks`, `Parallel`, and a `**Gate:**` block of cross-plan
integration checks.

**Critique (master-level Phase 1).** Before executing anything: every register `Plan:`
link resolves to an existing file; register `Depends on` / `Blocks` fields are symmetric
and acyclic; every entry ends with a `**Gate:**` block; every sub-plan carries the
`Master:` backlink and is itself a valid planning-projects plan (critique each one on
load, as usual). Surface concerns before starting.

**Step 4a applies here too** — run `validate-gate-checks.py` on the master itself, not only
on each sub-plan as it loads. A master's cross-plan checks live under `**Gate:**` markers
rather than `### Stage N Gate` headings, and those are precisely the checks that prove
integration *between* sub-plans, so an instance-shaped one there survives every sub-plan
gate and surfaces only at the master close-out — the most expensive place to find it.

**Execution model:**

1. **Order by the register graph.** A sub-plan is dispatchable when every entry in its
   `Depends on` is `[x]`. Execute it via the normal single-plan flow — its own
   Preflight, stages, Red-Green loops, gates, and close-out. On an unchanged tree hash, or only code-free commits since, its
   Preflight cites the previous sub-plan's plan-scope pass and runs no baseline
   (`preflight-checks.md` § Baseline: once, and never on a proven tree). `Parallel: YES`
   sub-plans with no repo/file overlap may run concurrently (separate sessions or worktrees), but
   the file-conflict rule applies at this level too: overlapping sub-plans run
   sequentially regardless of the graph. At each of the sub-plan's stage gates, a sub-plan's
   gate evaluator is also briefed with its master register Goal, beside the sub-plan's own
   goal (`stage-gate.md` § Independent evaluator for non-command checks): the register Goal
   is what the next sub-plan reads the output against.
2. **A sub-plan boundary hands off unless context is under 25% or no sub-plan is left, and
   always when the next one runs in another repository under a version-2 reader.** Each sub-plan is a
   natural context-reset boundary (the trunk's Context resets at stage boundaries, scaled
   up): after the `"Sub-plan N green"` commit (item 3), run `../scripts/context-usage.py
   --sub-plan-boundary --plan <the sub-plan that closed>` in the next run_terminal_command call. `handoff` → run session-handoff.md § On `handoff`
   (its id, `RESUME HERE` block and envelope) and stop, naming the plan the block is in for the
   fresh session. At a sub-plan boundary in this same root, the block goes in the next
   sub-plan, the plan the run is then held on; in another root it goes in the closing
   sub-plan, with the boundary flags. `checkpoint` writes it and refuses the closing
   sub-plan or the master in this root (`session-handoff.md` § On `handoff`, step 1);
   `continue` →
   open the next sub-plan now (`session-handoff.md`), or, when its reason says `master
   close-out owed`, go on to step 5 now: no sub-plan is left. The master
   file — register `Status` flips plus its handoff notes — is the cross-session handoff
   artifact; a fresh session needs the master, the next sub-plan, and nothing else.
   The closing sub-plan's close-out has already run `plan-state.py finish`, and a finished
   run cannot be held, so a handoff here holds a fresh run (`close-out.md` § Last step,
   every close-out), and the checkout stays on the sub-plan's branch.
3. **On a sub-plan's close-out** — once the sub-plan file carries a terminal marker — flip the
   master register entry's `- **Status:** [ ]` to `[x]`, run that entry's `**Gate:**`
   checks (they prove integration with previously completed sub-plans — a failure here
   is handled like any stage-gate failure — same severity classification, remediation
   budget, and the same **exit criterion** — findings are not the only way a gate fails; of
   the findings, no Critical remains and each Important leaves the
   gate **fixed**, traced to the responsible sub-plan/task or to the defect class it belongs
   to; a defect this session cannot fix escalates with its blocker named rather than being
   filed, exactly as at a stage gate), append
   a short `**Sub-plan N handoff:**` note under the entry, and commit
   `"Sub-plan N green"`.

   **What flips the entry is a terminal marker in the sub-plan file, and the set has exactly
   three members:** `**Completed:**` alone; `**Completed:**` **together with**
   `**Blocked-accepted:** <date> — <why>` when one of that sub-plan's gate checks is `[~]`; or
   `**Abandoned:**`. All are written into the sub-plan **before** the entry flips. **An
   intention to close out later is not a member of that set.**

   **Why abandonment is in the set, though it is not completion.** The register's vocabulary is
   `[ xX~]` and has no abandoned state, so the only alternative is leaving the entry `[ ]`
   forever — and step 5 needs every entry `[x]` before a master can close, which strands the
   whole decomposition on one sub-plan that will never finish. `[x]` beside a sub-plan carrying
   `**Abandoned:**` is the least-lossy representation available: the register says the entry is
   resolved, and the sub-plan says how. What it must never mean is that the work was done — if
   an abandoned sub-plan's goal still matters, the master is what needs re-scoping.

   **Why the set needs `**Blocked-accepted:**`.** With a blocked gate, three rules collide and
   cannot all hold: this step wants the sub-plan's `**Completed:**` line first;
   `close-out.md` § *Closing a plan whose gate could not be run* forbids a clean
   `**Completed:**` over a `[~]`; and a dependent sub-plan cannot start until this entry reads `[x]`. Something gives,
   and what gives is the record — a register flipped to unblock the next sub-plan, a close-out
   never written, and a master that then declares the decomposition done without coming back.
   `**Blocked-accepted:**` is what dissolves the collision: without it there is no legal way
   through, and the executor has to break one of the three.
4. **Version bumps are deferred to the master close-out.** Sub-plan close-outs run all
   their usual steps (full suite, except the last sub-plan's, which step 5 runs once after
   the bumps; the evaluator **its own declared tier calls for**,
   backlog reconcile, workflow audit) EXCEPT step 4, **Bump versions for what changed** — one feature landing
   across five sub-plans is one release event, not five. Note the deferral in each
   sub-plan's close-out.
5. **Master close-out.** When every register entry is `[x]` and every gate passed: run
   the deferred version bumps once across everything the sub-plans touched (all mirrors),
   run the full suite after the bumps (the one full pass of the master, which the last
   sub-plan deferred, `close-out.md` step 1; cited, not re-run, when a recorded pass names
   the tree), run the
   independent evaluator pass **that the master's tier calls
   for** (*Which tier the master close-out runs at*), reconcile the review ledger (*The
   master close-out reconciles the review ledger plan-wide*), then append to the master:
   `**Completed:** YYYY-MM-DD — sub-plans: <list>`.
   A sub-plan closed by `**Abandoned:**` is named in that line as abandoned — `Sub-plan N
   was abandoned` (or `Sub-plan N abandoned`) — so the list cannot read as though its work was
   done; `check-master-register.py` reports `MASTER-CLOSED-OVER-ABANDONED` for one it does not
   name that way.
   The master close-out deletes the sub-plan branches its owner decisions name, each only
   where `owner-decision.py match --at closeout --command '<it>' --require-command` lists it,
   and only once every boundary handoff has been accepted: a sub-plan close-out leaves its
   branch, because the successor's run is held there (`close-out.md` step 10).

   **"Every register entry is `[x]`" is re-derived from the sub-plan files, not read off the
   register.** The register records a flip somebody performed; it is not evidence the flip was
   earned, and the two come apart exactly when step 3 was hard to satisfy. So before the
   master's `**Completed:**` line goes in, check each `[x]` entry against the sub-plan it names:
   **it carries a terminal marker** — any of step 3's three, `**Completed:**`, `**Completed:**`
   with `**Blocked-accepted:**`, or `**Abandoned:**` — and, **for a sub-plan that claims
   completion, no gate check in it is `[~]` without that acceptance beside the close-out line**.
   The second clause does not bind an abandoned sub-plan: its gates are unrun by definition, so
   a `[~]` there is its natural state rather than an unproven claim. (Step 3 and this step must
   name the same set: a checker implementing one clause from each reports abandoned sub-plans
   as unproven — recreating the very deadlock the third marker exists to dissolve.) An entry failing either is not done — it is a flip that outran its
   sub-plan, and the master close-out is the last place it can be caught before the whole
   decomposition is declared finished over it. **The check is a command, not a reading:**
   `python3 <planning-plugin>/skills/executing-plans/scripts/check-master-register.py` reports every
   register/sub-plan disagreement in the records home's `plans/` (`--project <repo>`), in
   both directions, and exits non-zero on any. Run it here. It is deliberately not in the
   repo's validator set — its corpus is the records home, which may sit outside the repo, and
   a repo's build may not depend on plan hygiene stored outside it.

   This is the master's half of the gate-state check: without a cross-check of sub-plan **gate**
   state, a master can be marked `**Completed:**` while a sub-plan gate is `[~]`. Both
   halves are one condition and one check.

   **The master close-out reconciles the review ledger plan-wide,** the same way it
   reconciles dispatch: for each sub-plan, which review tiers ran, over which diff range,
   and a count against what that sub-plan's declared tier owed — written into the master's
   close-out report as `reviews: <n> of <owed>`, one line per sub-plan, then the total. A
   record of many gates and a single evaluator pass is then visible off the record rather
   than recoverable from prose. Measured over three master runs under `review-scope: high`
   (one owner's master plans, undated):
   two ran the gate evaluator for their first sub-plan only, across five and six further
   sub-plans, while every per-gate report was individually honest — the gap is
   one level up, where nothing sums them. This is a close-out rule, not a validator: no
   script sums the ledger across sub-plans (review-ledger-check.py checks one stage at a
   time), so the master's report is the only place the sum can be taken, and it is taken before `**Completed:**` goes in.

   **Which tier the master close-out runs at.** Tiers are declared *per sub-plan*
   (`../references/review-scope.md`), so none of them governs the master itself. The master takes the
   **highest tier any sub-plan declared** — its close-out is the only pass that sees the
   integrated result, and a `high` sub-plan's risk does not stop being the master's
   because a cheap sibling landed after it. Declare that tier in the master close-out
   report the same way a stage gate restates its own.

**Stop conditions are unchanged** and apply inside whichever sub-plan is executing; a
stopped sub-plan blocks its register dependents exactly as a failed task blocks its
`Blocks` list.


## Explicit execution destinations at boundaries

A completed sub-plan can hand off through its parent master's checkpoint while
continuing in a different execution repository. Resolve the next entry through the
explicit root/branch metadata in `master-plan-format.md` and the v2 protocol;
master-origin selection must name its completed current sub-plan. Do not skip the
current entry's integration gate or infer a root from the master plan's location.
Use `session-handoff.md`'s version-2 sequence, retaining the source channel and
creating/resuming the destination's own state. Without a capable reader, report
manual continuation and preserve the predecessor. This does not change the
master's dependency ordering, close-out requirements or owner constraints.
