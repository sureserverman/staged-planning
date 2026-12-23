# Task execution — parallelism, test-first, Tier 1, and the executor trailer

The trunk (`../SKILL.md` § Step 3.2 — Split by parallelism and § Step 3.3 — Red-Green loop
(per task)) carries the rules. This file carries what makes each of them hold up: the
reasons behind them, the machinery that only fires on a branch, and the failure modes
that appear when the reasoning is forgotten.

## Why a file conflict serializes

A file conflict is a fact about *scheduling*: it says two tasks cannot run at the same
moment. It does not decide who runs each one. One may run in this session and the other be
dispatched once it is done, or both may be dispatched one after another; each commit's
`Executor:` trailer says which — `Executor: dispatched — planning:<agent>`, `Executor:
inline`, or, where the routing table names no agent for its stack, `Executor: inline
(routing table — no <stack> agent on this host)`.

## An inlined `Dispatch: YES` task is an ordinary outcome

Since 3.0.0 `Dispatch: YES` marks a task that is safe to hand to an agent, and the executor
decides whether it goes to one (`../SKILL.md` § Step 3.2). A `YES` task run inline commits
with `Executor: inline` and owes no reason in the gate report. When a spawn you chose
fails, the task runs inline under `Executor: inline (dispatch failed)`, the reason in the
commit body. A trailer written under 2.x for an authorised inline run still reads as inline.
What `--dispatch-check` fails is a missing record: a rostered `YES` task whose commits carry
no `Executor:` trailer, or no commit at all. The dispatch log holds no
dispatch rows on this host, so a trailer is taken at its word.

One more inline shape is a routing outcome, and on Codex it is the
common one: the routing table names no agent for any stack, so Preflight's roster routes
each stack task `Task N.M → inline (routing table — no <stack> agent on this host)`, and its
commits carry `Executor: inline (routing table — no <stack> agent on this host)`.
`--dispatch-check` counts that trailer as its own term (`; N table-routed inline`) only on a
task the roster routed so; elsewhere it counts as plain inline. A table-routed inline task
still gets the full dispatch brief, the Red-Green budget and its own commit; only the
spawned agent is missing.

## Why there is no third execution mode

The `Dispatch: NO` rule leaves no room for a "delegate output-heavy sequential tasks for
context hygiene" nudge. Such a nudge is optional and discretionary, and it saves no tokens —
the subagent's burn simply moves. What it produces is a third execution mode nobody can
predict from the plan, since a reader of `Dispatch: NO` cannot tell whether a task will run
inline or dispatched, and the choice turns on the executor's judgment about its own context
window. A plan whose task is safe to hand off says `Dispatch: YES` and gets the roster
and the file-conflict rules with it; the executor's context judgment then applies to that
task, in the open. **If a `Dispatch: NO` task really would flood the orchestrator's
context, that is a planning bug** — mark it `Dispatch: YES` in `planning-projects` and the
choice becomes a visible one.

**If the matched stack skill isn't installed**, don't silently substitute a different one —
do the work without it and say so in the result
(`stack-routing.md` § *Resolving a capability that
is not installed*). Codex has no plugin-enablement switch and no capability index, so there
is nothing to resolve from disk. A routed role the installer never wrote cannot be spawned:
the task runs inline under `Executor: inline (dispatch failed)`. Only a missing
`planning:code-reviewer` stops the run, because the mandated reviews need it.

## Why test-first is a rule and not a preference

Written after the implementation, a test's first run cannot distinguish "the behavior is
missing" from "my test is wrong" — both print RED — so the executor debugs its own test
against code it already believes correct, and the task's early cycles are spent repairing
assertions rather than building: every RED is then as likely to be the test's own defect —
an assertion comparing tokens minted fresh per render, say — as anything about the feature.
Running the test **before** the implementation exists costs
one command and converts that ambiguity into information: a test that passes before the work
is done is testing nothing, and a test that fails for the wrong reason is defective *now*,
when it is cheap and unmistakable.

**Repairing a wrong RED is not an implementation cycle.** Fixing a test that failed for the
wrong reason does not consume the `Red-Green max cycles` budget — that budget bounds failed
*fix hypotheses about the product*, and spending it on test mechanics would make a careful
test-first task look like a failing one. Repairs are still bounded by honesty: never weaken an
assertion to reach green (`honest-gates`), and if the test cannot be made to fail for the named
reason at all, the task's `Test:` is wrong and that is a plan defect, not a debugging problem.

**A dispatched task shows its red run**, because this session did not watch it: its commit body
and its report hold `RED: <command> failed at <UTC time> — <first failing line>`. The commit check
names a dispatched task commit without it and the audit lists them (finding 16), both advisory.

**The task's `Test:` selector is a naming constraint, applied when the test is written.**
When the plan names `pytest <file> -k <expr>` — or a gate check names a selector this task's
tests are meant to satisfy — **name the tests to match that expression as you write them**.
Sensible names written without it get run, then re-run and renamed once the selector turns
out to collect only half of them, though the constraint was in the task the whole time.
This is the same defect class the Preflight gate-selector probe catches one
phase earlier, and reading the selector before naming the test closes it at zero cost.

## The cases come from the rule

A check made from the one case in front of it holds for that case. The next review then finds
the neighbour, and the round after finds the neighbour's neighbour. So the cases are listed
from the rule before the code exists: `Cases:` in the plan names what may vary, and the sheet
(`stage-brief.py checks`, `../SKILL.md` Step 3.0) has a line for every combination.

- **`expected:` comes first and from the rule.** Copied from what the code returned, it says
  that the code does what it does.
- **Above 48 combinations, group.** Values that get one answer share a group, in the sheet's
  own `Cases:` line. Every value the plan names stands in a group. A group is a claim that its
  values get one answer: the test runs each value, not one for the group.
- **A case that cannot occur** is `impossible — <why>`. "Not handled" is an answer the rule has
  to give, never an impossible case.
- **A rule that changes** in the plan changes the sheet: copy the new `Decides:` line and set each
  result again. The readers refuse a sheet whose `Decides:` line is not the plan's.
- **One line for a case, indented where it wraps.** A note at the margin under it is not read.
- **What the check cannot tell** has its own answer in the plan's `Decides:` line. It is tested
  like any other case.
- **What no reader of the sheet can see:** that a result is right, that a test covers its case,
  or that the sheet came before the code. The gate's reviewers are asked those.

## Why the task's own `Test:` is the whole of its testing

Between the loop starting and the task's commit, the only other tests that may run are a
Tier-1 Critical's fix-scope. **Do not run the plan's `stage-scope:` command inside a task** —
not "for Task 2.3", not as a regression check across the suites the task touched. The stage
gate runs it once, at the gate, and that is where a break in a sibling module surfaces
(`../../planning-projects/references/test-scope-tiers.md` § *A stage-scope pass never runs
inside a task*, which measured, on one owner's plan (undated), a 297-second full regression
run for a single task whose own `Test:` was a one-file `-k` filter). Widening within the
task's own subject — the whole test file instead of one filter, or the class a fix touched —
is task-scope and needs no permission; a genuine class sweep (`../SKILL.md` § A bug found
during execution is a class — sweep it, fix every instance) is likewise untouched.

## After a task commits, the next one starts in the same turn

A committed task is not a place to hand the turn back. **The commit and the next task's
first tool call belong to one turn**, exactly as at a stage boundary (`stage-gate.md` § If
the gate passes, which carries the measurements). The shapes to recognise in your own draft:

| What is written | What it does |
|---|---|
| *"Next is Task 2.2 — parse the config entries."* | Nothing. The turn ends, and the user has to ask again. |
| *"Stage 2 … starting now with Task 2.1."* | Nothing. "Starting now" starts nothing. |
| *"Say the word and I'll start Task 2.4."* | An approval gate the plan already passed. |

The write-up is not the deliverable — the task is. Report the finished task in the same turn
that opens the next one, or defer the prose entirely; a handoff note is owed at a **stage**
boundary, not after every task.

**Waiting is different and is fine — inside the turn.** If the next task cannot start
because a spawned reviewer, an evaluator or a background suite has not reported, say what you
are waiting on and wait for it in this turn: `wait_agent` for a spawned agent, `wait <pid>`
or a sentinel file for a background job. Codex does not re-invoke a run when one of them
finishes, so a turn ended to wait is a turn that waits for the user. Naming the thing you are
waiting for is what separates a legitimate pause from an abandoned promise.

## Waiting on background work

Wait on a background job by its own completion: `wait_agent`, with a timeout of minutes, for
an agent this run spawned (`spawn_agent`, always with `fork_turns: "none"`: `dispatch.md`),
`wait <pid>` for a job this shell started, or a sentinel file the job writes as its last act.
Each of those fires when *that job* ends. A shell call on Codex does not keep its working
directory or its jobs for the next call, so a job meant to outlive one call writes its
sentinel and its pid to files, and is waited on through them.

A process-name search does not. This loop never returns:
`until ! pgrep -f run-tests.sh; do sleep 5; done` — the loop matches its own shell:
`pgrep -f` matches the shell whose command line holds the pattern, and the shell running this
loop is one, so the search always finds it. If a name search is
unavoidable (a job some other process started, with no pid and no sentinel), exclude the
searcher: match on a pattern its own command line cannot contain
(`pgrep -f '[r]un-tests.sh'`).

**What this run started, this run reaps.** At close-out and at a gate that hands off, stop
every background shell, monitor and agent the run started, whether or not its result was
used, before the report or the handoff's block (`close-out.md`, `session-handoff.md` § On
`handoff`).
The list is kept from the ids the launches returned: a background job's pid, noted when it
was launched, and each spawned agent's name. On Codex a background job is stopped with
`kill <pid>`; a spawned agent is collected with `wait_agent`, or ended with
`interrupt_agent` when nobody needs its result, before the report or the handoff.
`list_agents` shows this session's agents; no tool lists its shell jobs, so note each id when it is
launched — in the gate report, and at a handoff in the `running:` line of the notes
`checkpoint` writes into the `RESUME HERE` block, each marked stopped,
since a successor session has no transcript to recover them from. For agents,
`review-ledger-check.py --unstopped` lists those the dispatch log saw start and never stop,
an interrupted one included.
A background subagent's own commands keep running after the subagent returns, so a result in
hand is not proof the work behind it stopped.

## A task test has a time budget

A task's `Test:` is its whole testing
(§ Why the task's own `Test:` is the whole of its testing), and without a budget nothing bounds what it costs. Measured on one owner's plan
(undated): a task test that collected a 3,132-test suite ran 3.5 h inside one Red-Green loop.

**On a plan that declares test-scope commands, a task's `Test:` runs under a task-test budget:
300 s by default.** A plan overrides it with a Preflight line, `task-test budget: N s`
(`../../planning-projects/references/test-scope-tiers.md`). The budget is passed to the proof
as `prove-claim.py --timeout N`; every proof record carries the measured `elapsed_s` of its
baseline and break runs, so the cost is on record whether or not it runs over.

The budget bounds each run of the test, not their sum, and nothing applies it for you:
`prove-claim.py`'s own `--timeout` default is 3600 s, and no tool reads the Preflight line —
the executor passes the budget.

**A test over the budget is a Stop condition**, reported like a spent cycle budget:
record it with v2 `set-blocker` with the overrun evidence, prevented operation, dependency
and remaining work (legacy projection: `phase: "blocked"`, note `task test over N s`).
`prove-claim.py` exits 4 without a record when the run before the break goes over; a test that hangs only
under the break exits 1 ("hung … inconclusive") — a stop all the same, because the test
cannot be timed. The test is never narrowed to fit: cost is an argument
for re-planning the task, made to the user, never a licence to prove less. Position:
test-scope tier task, and only on a plan that declares test-scope commands, where
the suite is expensive enough for the budget to bind.

## Tier 1 — the quick per-task review

Whether it runs comes from `../references/review-scope.md`; do not re-derive it. **At `none`,
`light` and `standard` there is no per-task review**: a green task goes straight to its
commit, and the stage's Tier-2 pass is where its diff is read. Tier 1 runs when the declared
tier is `high` **and this task is one the declaration names** — a **risk-listed task**, whose
`Scope:`/diff touches the risk-listed area — or when *this* task carries `Review: required`,
the per-task opt-in that buys one risky task a review without raising the whole plan's tier.
A `high` declaration naming no tasks binds all of them; an ordinary task in a `high` plan
whose own diff touches nothing risk-listed does **not** run Tier 1, and the gate report
records that as scope (`Tier-1: not run — tier high, task not risk-listed`), never as an
opt-out. Describe a Tier-1 spawn by its task (`Stage 2 Task 2.3 quick review`), and name the
task in its review line. Codex's dispatch log cannot carry that description, so the ledger
check matches the line against a start of the role it names (`stage-gate.md` § Checked
against the dispatch log).

**Why Tier 1 is not the default.** Unconditional per-task review makes a nine-task plan pay
nine review dispatches plus their re-dispatches after fixes, and the findings run
overwhelmingly to the verification apparatus rather than the product. What Tier 1 uniquely
buys is catching a Critical *before* it is built on — worth an agent when the change is risky,
not worth nine when it is prose. Tier 2 still reads every line of the same diff at the gate;
what a `standard` plan gives up is latency, not coverage. That is the trade, and it is why
`high` keeps Tier 1 and why a single dangerous task can buy it back by annotation.

When it does run: after the test is green and Status is flipped but **before** the commit,
dispatch `planning:code-reviewer` (read-only) as a **fresh dispatch seeing only the task
diff** — never the executor self-reviewing — briefed with the task description and its
`Test:`. **Brief it to check behavioral claims too**: every sentence in the diff asserting
what the code does (a default, an exit code, a count, an "every") is verified against the
source or flagged, per `honest-gates`. Handle by severity:

- **Critical → blocking.** A Critical finding means the task is not actually done. Fix it
  inline (one fix per cycle, diagnose first — same discipline as the Red-Green loop),
  sweeping its class per `../SKILL.md` § A bug found during execution is a class — sweep it,
  fix every instance, then **re-run at fix-scope** — the task's own `Test:` plus the test
  classes the fix touched, never the full suite
  (`../../planning-projects/references/test-scope-tiers.md`) — **and re-dispatch the review over the fix diff only.** The re-review after a Critical
  fix covers the fix diff only: the commits made since its verdict, briefed with the finding
  they answer. The task's other lines were read once, and the gate's Tier-2 reads them again.
  Critical-review cycles count against the *same* `Red-Green max cycles` budget as test
  failures; on exhaustion, escalate like any other budget exhaustion (`../SKILL.md` § Stop
  conditions). The executor applies the fix; the reviewer only ever reports.
- **Important / Suggestion → advisory.** Important findings are carried to the gate as
  advisory: the gate's Tier-2 pass triages them with the stage diff, and its exit criterion
  is where each is fixed. Do not act on them now. Append them to the plan file
  as a note under the task (`**Review notes (Task N.M):** …`) so the stage gate's deep review
  can triage the batch. They never block the task.
- **Skip for trivial/non-code diffs.** Docs-only, config-only, pure version-bump, or
  comment-only diffs don't need Tier 1 even at `high` — note the skip and proceed. Honor a
  `Review: skip` task annotation and the global opt-out the same way — but an opt-out is
  **evidenced, not asserted** (`../references/integration.md` § Review opt-out): note the skip
  *with* the quote or the cited annotation, never as a bare "skipped". A task where the *tier*
  never called for Tier 1 needs none of this: that is scope, recorded once by the declared
  tier, not a per-task skip to evidence.

  **Exception — docs that assert executable behavior are not a trivial diff.** A docs change
  **asserting a fact about** commands, flags, env vars, exit codes, defaults, paths or
  invocation examples makes exactly the **behavioral claims** `honest-gates` governs under its
  rule that a behavioral claim is a gate too, and prose is where they go unchecked longest: no compiler, no
  test. Such a diff does **not** auto-skip Tier 1. The test is *asserting*, not *mentioning* —
  naming a flag in a heading or an unchanged sample claims nothing and still skips. The Tier-1
  dispatch is scoped to the task *diff*, which bounds what it reviews, not what it may read,
  so the reviewer opens the cited source to check the claim.

Tier 1 does **not** pause to ask the user — only to fix autonomously within budget,
preserving run-to-completion.

## The executor trailer — why it exists, and how it breaks

**Keep the trailer to one physical line.** Git folds a continuation into the preceding
trailer only when it is **indented**; an unindented wrap ends the block instead, so the
trailer vanishes from every `%(trailers:…)` query with no error at all. The rule in the trunk
is deliberately stricter than git — one physical line, never a folded continuation — because
"indent it and it still parses" is a detail nobody checks at commit time and the failure
is silent. Put the reason in the body; keep the trailer bare.

**A routed agent that does not commit does not become an inline task.** When a spawned
agent does the work and reports without committing, this session runs the `Test:` and writes
the commit, and **the trailer still names the agent** — it records who did the work, not who
typed `git commit` (`stack-routing.md` § *Not
every routed agent can commit*).

Name the actual role that ran the work (`planning:<agent>`), not the routing table's
suggestion, and only a role this install has written — a trailer naming an agent that does
not exist here is the same false record as a wrong one — and
say so when a dispatch failed and finished inline: who ran each task is the record this
trailer keeps. **A trailer that misstates who ran the task is worse
than none** — it converts a visible gap into a false record. Why a trailer at all: every
other artifact is byte-identical whether a task ran inline or dispatched, so
`git log --format='%(trailers:key=Executor,valueonly)' <base>..HEAD` is the only check
that can read who ran each task straight off the log.

## Committing a task whose plan lives outside the repo

Rule 7 mandates committing the work, the Tier-1 fixes and the flipped `Status: [x]` together,
which reads as one action and is two whenever the plan sits **outside the repo it plans**.
A configured records resolver can put the records home — and so `<records home>/plans/` —
outside the repo, often on storage that is not a git repository at all.

The two halves, and where each runs:

| The edit | The commit |
|---|---|
| The plan file, at its **absolute path**, from wherever you are | The **repo root**, with `git add`/`git commit` |

**Never change directory into the plan's directory to make the edit.** The failure this
prevents is a single chained command that moves into the plan's directory, edits the file
there, and then runs `git add -A && git commit`. The edit lands, the git command dies on `fatal: not a git repository`, and the task's work is left
uncommitted while the plan already reads `[x]`. That ordering is what makes it worth a rule:
the failure is not "the commit did not happen", it is "the marker and the commit disagree",
which is the one state the `Status:` flip exists to make impossible.

**What becomes of the flip.** For an in-repo plan the `Status: [x]` flip is part of the task's
commit, exactly as rule 7 says. For a plan **outside the repo** it rides no commit at all: the
flip is written to the plan file in the records home and is authoritative there, and the
task's commit carries only the work. Nothing is lost — backlog unify
(`../../backlog/scripts/backlog-unify.py`) reads the plan file, not the log, and on Codex
`plan-progress.py` reads only a plan's roster and its gate boxes — but a gate report that claims the flip was committed is claiming something
that did not happen, so say which case the run is in.

## Comparison experiments

When a task evaluates candidate versus baseline, use
[evaluation-evidence-contract.md](evaluation-evidence-contract.md). Bind both
alternatives and every declared dependency before comparing outcomes. Keep runtime
availability, schema, support, usefulness and owner preference separate; preserve
unknown and failed/tied observations. Record metadata only. Reuse is attributed to
the original experiment and cannot supply a fresh success or owner acceptance.
