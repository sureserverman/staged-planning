# Phase Close-out — after the last stage

Reached once, at the end of a plan, and only when every stage is green — **or when a stage
gate is BLOCKED (`[~]`) and cannot be unblocked here**, which is not a green stage and is
routed here anyway: § Closing a plan whose gate could not be run is the procedure for it, and
lives in this file because closing out is what it governs. The trunk
(`../SKILL.md` § Phase Close-out — After the last stage) points here; this file is the
procedure. Work the steps in order.

1. Run the plan's **sole plan-scope pass** — the only `clean` and the only full
   expensive-suite run in the whole execution (intermediate gates ran stage-scope), including
   any quarantined slow tests. Use the plan's declared `plan-scope:` command when present. If
   the final stage gate already ran this exact plan-scope pass and no commits landed after it,
   that pass counts — don't run it twice. **Run it last**: steps 2a and 3 read the committed
   diff and land their fixes first, so the tree the pass proves is the tree that merges. A
   commit a Material fix lands after it is proven at fix-scope, never by another plan-scope
   pass (`stage-gate.md` § A review fix does not re-earn the full pass, item 3). When only code-free commits followed a recorded full pass, cite it
   instead, both commits and the name-only diff named
   (`../../planning-projects/references/test-scope-tiers.md` § A stage that changes no code). Its
   report line names the commit, its tree hash (`git rev-parse HEAD^{tree}`), the count and
   the seconds, and step 5's closing note carries it as a `**Full pass:**` line under the
   `**Completed:**` line: the next Preflight cites that line rather than running a baseline
   (`preflight-checks.md` § Baseline: once, and never on a proven tree).
   **On the last sub-plan of a master — the one whose close-out leaves every other register
   entry `[x]` — skip this pass:** the master close-out runs the one full
   pass, after the bumps (`master-plans.md` step 5), over the same code plus the bumps. The
   sub-plan's final gate runs its regressions at stage-scope for the same reason: a gate check
   naming the plan-scope command is amended to the stage-scope command, its was-value kept,
   citing this step. The close-out report says the pass was deferred, in this step's place.
2. Run any integration / e2e tests the plan flagged.

2a. **The tier's Tier-2 pass, if it lands here rather than at a gate.** At `light` the deep
   review is **one `code-reviewer` (read-only) pass over the whole plan diff**
   (`<plan-base>..HEAD`), and this is where it runs — the stage gates deliberately ran none.
   At `standard` and `high` the Tier-2 passes already ran per stage gate, so nothing is owed
   here except `high`'s second independent pass. At `none`, nothing. Handle the verdict by the
   same rules a gate uses: a **Critical blocks the merge** (fix, re-run at fix-scope,
   re-dispatch over the fix diff only — and that re-dispatch counts a remediation round), and every **Important**
   leaves close-out **fixed** per the exit criterion. Report it in the close-out list with the
   agent and the diff range, exactly as a gate report would. This step exists because
   `light`'s single review is the whole plan's only white-box pass; a close-out that forgot it
   would ship a tier that reads as reviewed and was not.

3. **No second evaluator.** The plan's demo ran at its last gate, where the review-scope tier
   funded it (`../references/review-scope.md`; `stage-gate.md` § Independent evaluator for
   non-command checks), and its findings were dispositioned there. Close-out dispatches no
   other. Each Outcome that demo graded `not shown here` goes into the close-out report's
   `ACTION NEEDED:` block, with what a person would need to show it. Before the merge, run
   `python3 <planning-plugin>/skills/executing-plans/scripts/owner-decision.py match --plan <plan> --rule unshown-outcome`: an entry it lists is the owner's answer to whether the
   merge waits for those Outcomes (list them and go on to step 10, or hold the merge), acted
   on and cited by its `OD-N`; the Outcomes are still listed. It decides only whether to hold:
   step 10's own entry for each command, or the owner's confirmation, is still required.
   With none listed, the block asks.
4. **Bump versions for what changed**, as part of close-out rather than a follow-up.
   Breaking/removed → major; new capability → minor; fix/docs/internal → patch. Bump it
   wherever the project records it **and every place that mirrors it** — grep the old version
   string to find them. In a Claude Code plugin marketplace, for example, that is a plugin's
   `.claude-plugin/plugin.json` **and** its root `.claude-plugin/marketplace.json` entry,
   plus `metadata.version` when the marketplace set itself changed. Add a `CHANGELOG.md` entry if the project keeps one, and
   commit the bumps (`"chore: bump <component> to <version>"`). When the right bump is
   genuinely ambiguous, state your call and let the user override — don't silently skip.
   **On a sub-plan, skip this step entirely** — version bumps defer to the master close-out,
   because one feature landing across five sub-plans is one release event and not five
   (`master-plans.md` § *Version bumps are deferred to the master close-out*). Note the
   deferral in the sub-plan's close-out report. Every other step here runs as written.
5. Update the plan document with a closing note: append `**Completed:** YYYY-MM-DD — commits:
   <list>` at the end. **If any gate check in this plan is `[~]`, read
   § Closing a plan whose gate could not be run before you write this line** — a bare
   `**Completed:**` over a blocked gate is the one form of this line that is wrong, and this
   step is where it gets written. **A `[~]` marked `*(person-check: …)*` waits for a person.**
   List each in the report's `ACTION NEEDED:` block, with who has to do what, and run
   `python3 <planning-plugin>/skills/executing-plans/scripts/owner-decision.py match --plan <plan> --rule person-check`.
   An entry it lists is the owner's answer, cited by its `OD-N`: close over the check with a
   `**Blocked-accepted:**` line that quotes it, or hold this line until the person has done it. Holding is a stop:
   record it with `plan-state.py set-blocker` (`waiting_external`, the check as its
   `dependency`), and on a sub-plan leave the register entry `[ ]`. With none listed, ask now,
   in this session, before you write the line (`awaiting_owner_decision`). Also confirm every task's `- **Status:**` is `[x]` (any remaining `[ ]`
   task was not executed — either finish it or note it as deferred). The close-out line +
   all-`[x]` statuses make the plan's done-state unambiguous for any downstream reader.
   Close-out writes no `RESUME HERE` block and runs no `context-usage.py` stop rule — there is
   no next task to hand off to (`session-handoff.md`).
6. **Reconcile the backlog.** Scan the plan for `Closes BL-NNN` references and any tasks that
   implemented an open backlog item. Call the `backlog` skill (`remove`) with that ID list.
   Reference each removed ID in the close-out commit message.

6a. **Run the decisions-conformance check over the plan's whole diff.** This is the second
   of its two runs (the other is the final stage gate) and it is a **close-out criterion, not
   a formality**: a contradiction found here without a `Supersedes` citation blocks the merge
   exactly as it fails a gate, with the same two legal resolutions — re-scope the
   change, or record a deliberate supersede and cite it. It runs here rather than only at the
   gate because close-out itself lands commits the final gate never saw: version bumps, the
   `**Completed:**` line, backlog and register reconciliation. State which IDs were checked
   against which parts of the diff rather than asserting blanket conformance. Skip only when
   the diff is genuinely non-code and no decision in force bears on documentation.

7. **Reconcile the decisions register**, in both directions — this is the *recording* half
   and does not substitute for the sweep in step 6a:
   - **Supersedes citations → record them.** For each `Supersedes DEC-NNN` on a task, call
     the `decisions` skill's `supersede` operation. Until this runs the register still asserts a constraint the code
     no longer honors, and the *next* plan will be written against it.
   - **New constraints created → record them.** Execution discovers what planning couldn't:
     an approach that turned out blocked, a platform limit, a cost knowingly accepted to get
     a stage green. Call `decisions add` with the reason — constraint, evidence, rejected
     alternative, accepted cost. If you cannot name a rejected alternative or a cost, it
     probably wasn't a decision; don't pad the register.
   - Reference the recorded IDs in the close-out report and commit message.

8. **Audit workflow specs.** If `docs/workflows/` exists, call the `workflow-spec` skill
   (`audit`) against the plan's cumulative diff. For every WF-ID the plan declared (`Changes
   WF-NNN`, `Removes WF-NNN`), verify the corresponding block was updated or deleted in this
   branch. **Any `Removed` finding the audit reports that the plan did not declare is a
   regression — stop and escalate before merge.** Surface every `Moved`/`Modified` finding for
   explicit user review.
   **Then, before the report — background work this run started.** List the background tasks
   and agents this run started, by the id each launch result and completion notification
   carried — on OpenCode the pid or child session id noted at launch
   (`task-execution.md` § Waiting on background work) — and stop every shell, monitor and
   agent among them, whether or not its result was used (on OpenCode with the `cancel` tool and
   that id, or `kill` of its pid or process group). Then, from the
   repo root, run
   `python3 <planning-plugin>/skills/executing-plans/scripts/review-ledger-check.py --unstopped --repo <repo root>`.
   It lists each agent the dispatch log shows starting and never stopping. Exit 1 → stop each
   one the same way, and name it in the report by id and type as stopped. Exit 3 (no log) → the
   report says `unstopped: NOT RUN`.

9. Report to the user with:
   - Stages completed
   - Total commits
   - Version bumps applied (component → old → new)
   - Plan location for future reference
   - Reviews that ran: each tier, the agent that ran it, and the diff range it saw — or, for
     one that did not, the same three reasons the gate report uses: the declared tier did not
     mandate it (named as scope, not as an excuse), or an evidenced opt-out or trivial diff
     where it did. Same requirement as the stage gate's, at plan scope: a close-out that says
     the work was reviewed without saying by what, over what, is the claim this list exists to
     stop being unfalsifiable. For a master plan this bullet is the per-sub-plan reconciliation
     `master-plans.md` step 5 defines, in the `reviews: <n> of <owed>` form — one line per
     sub-plan, then the total.
   - **Dispatch reconciled against Preflight's roster, plan-wide.** This is a gate. From the
     repo root run `python3 <planning-plugin>/skills/executing-plans/scripts/plan-progress.py
     --dispatch-check <plan> --since <plan-base>` — by the package path, not `scripts/…`: the
     short form finds nothing from a repo root, and Python's `can't open file` exits 2 like a
     real failure. So decide by what it printed: a `dispatch:` or `FAIL:` line is a result;
     neither is a broken invocation — fix the path and re-run. Exit 0 → state its `dispatch:`
     line, the dispatched and inline counts. Exit 2 → it names each rostered `Dispatch: YES`
     task whose record is missing: no `Executor:` trailer, an unreadable one, or no commit; and
     any task whose `dispatched` trailer has no dispatch in the log. Copy each `NOT CHECKED:`
     line into the report. Fix the record —
     amend the missing or false trailer to say who ran the task — and run it again; a task with no commit in range did not run, or `--since` names the wrong base. Close-out neither
     re-dispatches a task nor asks for an authorisation: an inline `YES` task was the
     executor's call. The roster is declared once for the whole plan; this is where it is
     answered.
   - Backlog items closed (by ID) and any new ones opened during execution
   - Decisions recorded or superseded during close-out (by ID)
   - Workflow audit triage: blocks updated, blocks removed, undeclared changes (if any
     survived escalation)
10. Carry out the merge the plan's `## Owner decisions` records — merge, pull request, branch
    deletion, push, tag, each only where `owner-decision.py match --at closeout --command '<it>'
    --require-command` lists an entry (every qualifier of its `applies to:` holds,
    `../SKILL.md` § Stop conditions), each run exactly as checked — and report what was done.
    Run `plan-state.py finish` (this file's last section) before any of it switches
    off or deletes the run's branch: the run is owned by its branch, and `finish` is
    refused from anywhere else.
    On a sub-plan of a master, a branch deletion waits for the master close-out, and the
    checkout stays on the sub-plan's branch until the successor resumes: a boundary
    handoff's hold (this file's last section) is owned by the branch it is made on. A merge
    that would switch the checkout off that branch waits for the master close-out too;
    any merge runs only as this step's owner-decision match names it.
    With none listed, offer merge / finalize options (worktree cleanup, PR creation, branch
    merge). Do not merge without explicit confirmation; an owner decision `match` lists for
    the step is one.
    The run's worktree (`preflight-checks.md`: the one under `.claude/worktrees/` that has
    the run's branch checked out) is removed, not offered. Remove it after `finish` and
    before any deletion of its branch, which git refuses while a worktree has the branch
    checked out: `git -C <main checkout> worktree remove <path>`, from the main checkout,
    since the session's own folder goes with it. Remove it once the branch is merged, is
    pushed for a pull request (the branch survives the removal), or the owner says to drop
    it; a sub-plan's waits for the master close-out, as its branch does. Removal also
    deletes the worktree's ignored files, its `.claude/` run state included. When it
    refuses over uncommitted changes, or none of those holds, leave it and name it in the
    report with the reason.

## ACTION NEEDED — the one place the close-out report asks for something

Same form as the gate report's (`stage-gate.md` § ACTION NEEDED), and it binds here for the
same reason: a close-out usually ends with a merge offer, which is itself a decision, so a close-out
that also carries an unresolved question is the report most likely to bury one.

```
ACTION NEEDED: <one line naming the decision>
  1. <option>
  2. <option>
```

One block, last, options numbered. **A close-out report carrying an `ACTION NEEDED:` block
does not also announce that it is proceeding** — to a merge, a tag, or anything else.

**Step 10's merge offer is the block whenever `match` lists no owner decision for the merge.** The
close-out then ends in a decision the user owns, so the block is present: with no other
decision it carries the merge options alone, and with one it carries both, numbered
together. When `match` listed an owner decision for every merge step and nothing else needs the user, the
close-out carries no block and says what it did. What may never happen is a separate `ACTION NEEDED:` block for some other decision
*plus* a freestanding merge offer elsewhere in the report — that reconstructs the pairing this
form exists to forbid, out of two individually well-formed halves. Anything the user does not
have to decide is not an `ACTION NEEDED:` item at all.

**On OpenCode, record the state before the report.** Unless `OPENCODE_PLAN_CONTINUE=0`, the
package's idle hook continues an owned run whose disposition is `working` or `repairing`, at
every phase, close-out included, so a run still `working` when it writes its report is sent
back over its own merge offer. So make the close-out transition (`plan-state.py transition`)
when close-out starts, and before the report that offers the merge, record the merge choice
with `plan-state.py set-blocker` (`awaiting_owner_decision`) or, when nothing is left to ask,
run `plan-state.py finish`. Do not finish early to force the stop: where the block asks
something the user must answer before the merge, record the decision instead. With the hook
off, nothing resumes the session over the block, and the record is what the next session, or
the user coming back to the question, reads.

**Tier: untiered.** This mandate costs a line of text, not an agent dispatch, so it
runs at every review scope including `none` — named here because a new mandate states the
rule that gates it rather than leave it inferred: an inferred tier gets guessed differently
by each reader.

## Closing a plan whose gate could not be run

A `[~]` gate check outranks the close-out line: the plan classifies `blocked`, stays in
flight for every reader of the plan-status contract, because a check that could not
run means completion was never proven. That is correct and it is not the end of the story —
a plan can be genuinely finished with a check that will never run here.

**Write `**Blocked-accepted:** <date> — <why>` beside the `**Completed:**` line.** It records
that someone looked, understood, and closed the plan anyway; it does not claim the gate ran.
Short of abandoning the plan outright, it is the only thing that retires one — `**Abandoned:**`
is terminal over a `[~]` too (`master-plans.md` step 3's third marker), but that closes the plan
by giving up on it rather than by accepting the block.

**"Someone" is the user, not the executor.** A BLOCKED gate is already a Stop condition that
escalates, so the acceptance is theirs to give and this line is where their answer is written
down. An executor that writes its own `Blocked-accepted:` has not recorded a decision; it has
recorded that it decided, and that is refused here as everywhere else.

**Do not edit the `[~]` to `[x]`.** That is the falsification the marker exists to prevent:
the plan would read as finished over a check nobody ran. The block is the record; the acceptance is the decision.

**On OpenCode the marker is drawn only while the TUI is open.** The package's slot shows
`⊘ GATE BLOCKED` above the prompt when it is loaded (`progress-state-file.md`), but a headless
`opencode run` draws nothing, so no glyph will catch a `[~]` nobody escalated there. The
plan-status contract's readers and this section are the whole mechanism, and a `[~]` quietly promoted to `[x]` is caught only where
`plan-flip-audit.py`'s findings reach: a `(judgment)` box with no evaluator artefact, or a box
whose own text voids it.

**Unless the check has since actually run and passed — then tick it, and say why you could.**
This is the one case where the box moves, and it is not the falsification this section
forbids: editing a still-unrunnable check claims a proof nobody has, whereas here the proof
exists and can be named.
Write `- [x] <the check> *(ran YYYY-MM-DD — <the evidence>)*` and name what made it runnable,
usually a sibling sub-plan landing. `**Blocked-accepted:**` is the wrong marker for it — that
one says the gate was accepted UNRUN, so writing it over a check that ran is false in the
other direction, and the plan would carry an acceptance it never needed. A careful author hits
this whenever a master's forward-looking check (*"verified when sub-plan 02 runs"*) comes true;
without this case the contract could express that state only by choosing between two wrong
answers.

**Write it at column 0, flush with the `**Completed:**` line**, and name the blocked gate check
in its text.

**The natural-seeming place does not parse.** Indented two spaces under the `[~]` item it
accepts — where it would sit right beside the box it explains — `**Blocked-accepted:**` is
invisible to `BLOCKED_ACCEPTED_RE`, which anchors to line start. `plan_blocked()` then
stays true and the plan stays on the in-flight board, having done everything right.

### On a sub-plan, this line is load-bearing for the master

**A sub-plan's close-out line is what authorizes flipping its master register entry** to `- **Status:** [x]`
(`master-plans.md` step 3), so on a sub-plan it is not only this plan's record — it is the
master's precondition. That makes deferring it a different act here than on a standalone plan:
a sub-plan whose close-out is postponed leaves the master with no legal way to advance.

**So when the gate is blocked, write both markers now rather than deferring the close-out**, unless
the owner's `person-check` answer is to hold it (step 5).
The pairing — `**Completed:**` plus `**Blocked-accepted:**` — is the whole point: it lets the
register flip on an honest record instead of forcing the choice between an unearned `[x]` and a
sub-plan that cannot unblock its dependents. Deferring "until the gate can be run" fails in a
predictable way: the register gets flipped anyway to let the next sub-plan start, the
close-out is never written, and the master then declares the decomposition done over a
sub-plan that never closed.

## Last step, every close-out

**First run the record audit once more**, `plan-flip-audit.py <plan> --repo <repo>
--require-all-checks`, while the dispatch log is still in place. The last stage's gate could not
judge its own green, so only this run can name its review as late or its commit's date as moved.
Read its exit as a gate does.

Run `plan-state.py finish` with actual close-out evidence and retain the
terminal snapshot and its receipts; `finish` removes the run's pointer itself. The terminal run is immutable: nothing mutates it, and the
next `init`, on this branch or another, moves it to `.claude/plan-state-archive/<run_id>.json`
itself before starting the new run. Never move or delete a state file by hand unless a refusal asks for
it: a refusal about a leftover run ends with the command to run, `plan-state.py release` for one whose
snapshot, branch or folder is gone, and `release` keeps a copy. A damaged file names its fault and no command: report
it to the owner. Archive `.claude/dispatch-log.jsonl`
into `.claude/plan-state-archive/` too, so the next plan's review claims are checked against a log of its own run. This applies to every close-out,
blocked or clean — it is a `##` section rather than a trailing line because a line inside the
blocked-gate section is one a reader working an unblocked plan never reaches.

**A sub-plan of a master that hands off at its boundary still runs `finish` here.** A
finished run cannot be held, so the boundary's handoff hold (`master-plans.md` step 2) goes on
a fresh run: `init` one with the run's original owner source and scope — on the next sub-plan
when it runs in this repository, on the closing sub-plan when it runs in another repository —
then `set-blocker` it with disposition handoff and publish `ready` (without
`--sub-plan-boundary` for the first, with it for the second). That `init` archives the
finished run into `.claude/plan-state-archive/`. Holding the finished run instead is refused: `set-blocker` exits 4,
"terminal run cannot be mutated".

**`finish` ends the run, not the master.** Its receipt's `next` says what is left there, and so does
the run card, before `finish` and after it: the sub-plan's register entry and its gate (`master-plans.md` step 3), then
the next sub-plan, or, when no sub-plan is left, the master's own close-out (`master-plans.md`
step 5). Go on to it in the same turn: the master is not over until its own closing line is written.


## Answering a pending request after completion

After `plan-state.py finish`, run `python3 <planning-plugin>/skills/executing-plans/scripts/handoff-envelope.py finished --root <repo root> --plan <absolute plan path>`.
It writes a v2 `HANDOFF_FINISHED` only for this session's pending v2 request and a
terminal owned run whose whole single/master workflow has green tasks, gates and
close-out markers. A sub-plan closing while its master has more work writes no
success signal: continue the master's normal boundary procedure instead, and run the call again
once the master's own closing line is written.
`no-request` (exit 0) includes no request, another session's request and a legacy v1
request; it creates no file. A refusal (exit 3) names the unmet condition and leaves
state and existing outcomes intact. Retrying the same successful request reuses the
immutable outcome. It never starts a successor or changes a failed/cancelled run.
This command is the read-only state / channel publication exception after finish;
no execution-state mutation follows a terminal run. A blocked-accepted close-out
cannot answer as successful workflow completion. Completion consumption remains a
separate supervisor integration obligation.
