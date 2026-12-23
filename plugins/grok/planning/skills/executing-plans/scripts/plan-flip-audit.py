#!/usr/bin/env python3
"""plan-flip-audit.py — checkbox flips need evidence.

    plan-flip-audit.py <plan.md> [--since <rev>] [--flip-threshold N]
                       [--vocab-file F] [--require-all-checks] [--json]
                       [--repo DIR]...
    plan-flip-audit.py <plan.md> --snapshot [--repo DIR]...

Reports seventeen patterns, each a way an executor can ship a green gate over work
that had not happened, or burn turns on one (10):

  1. more than N (default 6) boxes becoming `[x]` in one commit, with fewer than
     N task commits in the range behind them — the bulk regex flip. The boxes
     under a `### Stage N Gate` heading are not counted once a `Stage N green`
     commit is in the range: ticking a gate with its commit is the procedure.
     Nor are the Preflight boxes, however many, once a probe artefact backs them
     (finding 3's evidence) in that commit or earlier. `--repo` repeats: with
     more than one, the task commits of every named repository count, each
     from the time the range began (a commit id means nothing in another
     repository), so a stage whose tasks commit in two repositories is not a
     bulk flip. The first `--repo` is the project root for every other use.
  2. a ticked box whose own text carries what voids it. Two tiers: a STRONG
     phrase voids alone and is `blocking` (no device / soft residual / exit 2 /
     exit 78 / stubbed / mocked / waived / Not done: / shouted BLOCKED); a WEAK
     qualifier (amended / partial / skipped / manual / blocked / exit 1 / ...)
     is `advisory` when two co-occur, or when one stands in an amendment
     parenthetical that discloses no was-value. See void_hit() for why.
  3. a Preflight box ticked in a commit carrying no probe output. Only a Preflight
     box: a gate box naming a device or SSH is proven by its own command
  4. a `**Completed:**` line or master-register tick standing over a gate line
     that matches (2), in this file or a linked sub-plan
  5. a `(judgment)` box ticked in a commit with no evaluator/reviewer artefact
  6. a ticked box recording an OWNER decision ("Owner confirms …", "user
     approves …") that carries no quote of the owner's words — `blocking`
  7. an amendment's `was:` value still standing, unannotated, elsewhere in the
     plan — `advisory` (it may be a true historical statement; say which)
  8. a ticked task the plan marks `- **Proof:** required` whose FIRST Test claim,
     or any claim that names its break "(red if …)", has no valid prove-claim.py
     record (proof/<plan>/<task>/claim-K.json, bound to the commits naming its task
     or the one that last wrote it; matching only the last, it was made on later code:
     `advisory` once the task's stage closed or another began, a `note:` line before) —
     `blocking`; a claim recorded as a claim deviation, or only
     self-reported `mutation:` lines — `advisory`. A task without the field owes
     no record. A record that exists is validated whether or not it is owed, and
     an invalid one is `blocking`. Needs --repo; without it, reported NOT RUN.
     A valid record whose bound file HEAD holds at another blob (it binds the
     blobs of the files its break touched and the test files its command names,
     `touched_blobs` and `witness_blobs`) is proof drift — `advisory` at every
     stage state: it is reported, never blocking. A committed file under proof/
     that is not a record is `advisory` too.
  9. a ticked task that owes a proof (`Proof: required`) or has a record, with a
     requirement clause that has neither a valid req-K.json nor a
     deviation-K.json record — `advisory`, always: requirement accounting carries
     no blocking mandate until it is measured. Needs --repo. When proof/ is kept
     out of git the audit says so once, as a `note:` line (JSON `notes`) that
     never sets the exit code.
 10. a `Stage N gate remediation` (or `Stage N gate, remediation`) commit, dated
     on or after the plan's own date, whose Stage N gate has a `**Live check` line
     and whose message has no `fixture-sweep:` trailer — `advisory`, always (see
     LIVE_CHECK for the measured rate, why, and the same-date attribution limit).
     Needs --repo.
 11. STRUCTURE-SHRANK: a `## Stage N` heading, `### Task N.M` heading, `### Stage N
     Gate` block or task `- **Status:**` line that the --snapshot baseline holds and
     the plan on disk does not — one `advisory` finding per item, matched by
     identity, never by count. Baseline mode only (a plan with no git history; see
     THE BASELINE): in history mode it is neither run nor reported not run.
 12. a `Stage N green` commit with no gate review of stage N dispatched before it, by the
     dispatch log and the commit's earlier date — `advisory`. Judged at `standard` and
     `high`, unless the stage's report says why no review was owed or its commits change no
     code. A log that cannot answer is a `note:` line, `finding 12 NOT CHECKED: <why>`,
     which never sets the exit code. Needs --repo.
 13. a commit whose date was moved, among the plan's own commits. `blocking`: one committed
     before its parent was — measured 2026-12-22 over 17,032 commits of 99 repos (one
     owner's): 3 hits, 3 true. A wrong clock does it too, so a plan line naming the commit
     and quoting the owner makes it `advisory`. `advisory`: a `Stage N green` commit written at one time and
     committed at another — measured the same day over the 1,370 green commits there: 27
     hits, 3 true; the other 24 were amended or rebased. Needs --repo.
 14. a commit that changes code after a `Stage N green`, before the next stage's first task
     or after the last green, whatever it calls itself, one more `Stage N green` or a
     sub-plan's own closing `Sub-plan K green` too, or inside a green — `advisory`. A subject that opens as a
     task of the next stage (`Stage 2 Task 2.1: …`) ends that stretch, so a late fix committed
     as one is not seen. Two looser ends: a stage that went green with no task commit begins at
     the first commit naming it, and in a plan that lists no task any task named ends it. Measured 2026-12-23 over 66 runs, 161 greens (one
     owner's), each hit read: 58 hits, 22 true. 32 of the 36 false ones are two runs whose
     task commits do not begin with their task. A commit that changes nothing but the
     version, its mirrors and release notes is not one. Needs --repo.
 15. a `Stage N green` whose `evidence:` line names no commit, or only commits whose code
     differs from the green's parent's — `advisory`. Measured the same day over 30 reports
     that have the line: 2 on other code, both true; 23 name no commit. A commit this
     repository does not have is a `note:` line, `finding 15 NOT CHECKED`. Needs --repo.
 16. a task commit whose trailer says `dispatched` and whose body has no `RED: <command>
     failed at <UTC time> — …` line — one `advisory` for the plan, listing them. Needs --repo.
     Measured when it was added, before any brief asked for the line: 56 of 717 task commits,
     in 19 of 66 runs, so every one of them. Not yet measured on runs that were asked.
 17. a stage whose sheet (`proof/<plan>/stage-N/checks.md`, `stage-brief.py checks`) does not
     say what the rule gives in every case and which test runs it; and, once it may close, one
     that builds a check no other agent has tried to break, or that has a break open
     (`attack.md` beside it, `stage-brief.py attack`). `blocking` for a stage this
     repo's run on the plan has begun (its state names a task or the gate of it, a commit names
     one of its tasks, or one is ticked) and not greened; while its tasks are still being built,
     only what the stage needed to start is asked. `advisory` for a stage that is green, has no
     later commit naming a task of it and is not the one an unfinished run is in: it
     may predate the sheet or the attack, and a skipped one looks the same. With no run on the plan here it
     is a `note:` line, `finding 17 NOT CHECKED`; so are, while this repo's run is on the stage's
     work, an attack whose dispatch the log cannot show and a check changed since it was
     attacked. It cannot tell a sheet written after the code, a wrong expected result, a test that
     does not cover its case, or whether an attack was any good. Needs --repo.

Exit 0 = no findings, 1 = a blocking finding, 4 = advisory findings only, 2 =
usage/IO error (never clean), 3 = no findings but some checks could not run (only
with --require-all-checks; an unreadable baseline is one of these, not a 2 — see
THE BASELINE). A crash must never be
readable as "clean", which is why 2 is reserved rather than reusing 1, and why
main() is wrapped so an unexpected exception exits 2 rather than letting
Python's default exit 1 masquerade as "findings". (That handler prints to
stderr and emits no document, so a --json caller sees empty stdout with exit 2 —
check the exit code before parsing.)

COVERAGE IS PART OF THE OUTPUT, NOT A FOOTNOTE. Findings 2, 4, 6 and 7 read the
file on disk. Findings 1, 3 and 5 read git history, and there are ordinary situations
where that history does not exist — a plan living in a records home that is not
a git repository is the common case, and a plan file that is untracked
inside a repo that HAS history is the subtler one. An audit that answered "no
findings" in either case would be asserting a clean bill over three checks it
never ran, which is the same act it exists to detect. So every run reports which
checks ran and which did not, the not-run banner goes to stderr where a caller
cannot drop it by reading only stdout, --json carries both lists, and a caller
that must not tolerate partial coverage passes --require-all-checks to get a
distinct exit code instead of a green one.

THE BASELINE, for a plan with no git history. A plan whose records home is not
a git repository gives findings 1, 3 and 5 nothing to read, so for such plans
they could never run and exit 3 would be the normal case. An executor could then
tick every Preflight box of a plan in one edit, owner confirmation included,
with nothing able to notice. So `--snapshot`, run once when the plan is loaded, copies the plan
into `<repo>/.claude/plan-baseline/`. Later runs on a plan outside git compare
the file on disk against that copy instead of against a parent commit, and take
their evidence (task commits, probe artefacts, review ledgers) from the
PROJECT repo's commits since the snapshot. Weaker than history mode, and said
so: the copy is one state, not a per-commit series, so evidence anywhere in
the range counts for every flip in it. A second `--snapshot` is refused — a
re-snapshot after ticking would launder every flip since — and a baseline whose
text no longer matches its recorded hash exits 2, never clean. Hand-editing
both is still possible; this raises the cost of a fake, it does not stop one.
The same copy is what finding 11 reads: a task or gate deleted since the snapshot
leaves nothing for the other checks to see. A baseline that cannot be read or parsed
at all is not a tamper but an absence: findings 1, 3, 5 and 11 are reported NOT RUN
with that reason, and the rest run.

HOW A TICK IS DETECTED, and why it is not a diff. Pairing removed `[ ]` lines
against added `[x]` lines in the commit diff, keyed on exact text, misses the
canonical fake outright: an executor amending a gate ticks the box AND appends
the amendment in the same edit, which changes the text and breaks the key. So
this audit compares STATE, not diffs — the set of ticked
boxes in the file at the commit against the set at its parent. A box that is
ticked now and was not before is a flip, whether its text changed, whether it
was appended already-ticked, and whether or not the diff pairs cleanly. Identity
is a normalized key with the trailing amendment parenthetical stripped, so
ticking-plus-amending stays the same box.
"""
import argparse
import datetime
import hashlib
import importlib.util
import json
import os
import re
import shlex
import subprocess
import sys
from collections import Counter
from pathlib import Path


def _run_record():
    """run_record.py: the one reading of a run's commits and dispatch log, shared with
    review-ledger-check.py. Loaded by path, since this file is itself loaded by path."""
    spec = importlib.util.spec_from_file_location(
        "run_record", Path(__file__).resolve().parent / "run_record.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod



def _parser():
    """lib/plan_parser.py: the one reading of which lines are live."""
    spec = importlib.util.spec_from_file_location(
        "staged_planning_plan_parser", Path(__file__).resolve().parents[3] / "lib" / "plan_parser.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


rr = _run_record()
pp = _parser()
# hooks/commit_check.py reads STAGE_GREEN and subject_tasks from this module.
STAGE_GREEN, own_sub_plan, green_stage = rr.STAGE_GREEN, rr.own_sub_plan, rr.green_stage
subject_tasks = rr.subject_tasks

# The two shapes a done-marker takes in a plan's PROSE. The bare bullet box is
# the common one; `- **Status:** [x]` is the per-task marker every plan this repo
# produces uses. `+`/`1.` bullets are accepted because markdown does.
#
# There is deliberately NO table-cell pattern here. A master register's sub-plan
# ticks are not read through it: that half of finding 4 lives in
# `register_ticks()`, which does its own confined search and never calls
# `boxes()`. Measured over 601 plans, all those one owner's records homes held at an earlier count than the 775 below (undated), a table pattern matched ZERO lines while feeding ordinary risk/status tables
# ("| example-risk | [x] | N/A |") into the void-tick scan as false positives.
# It would be dead for any honest purpose and live for the wrong one.
BULLET_BOX = re.compile(r"^\s*(?:[-*+]|\d+[.)])\s*\[([ xX])\]\s*(.*)$")
LABELED_BOX = re.compile(
    r"^\s*(?:[-*+]|\d+[.)])\s*(\*\*[^*]+\*\*:?)\s*\[([ xX])\]\s*(.*)$")

# A trailing amendment parenthetical is commentary ABOUT the box, not part of
# its identity — stripping it is what lets "tick it and amend it in one commit"
# still resolve to the same box across the parent/child comparison.
AMEND_TAIL = re.compile(r"\s*\*?\([^()]*\)\*?\s*$")
EMPHASIS = re.compile(r"[*`_]+")

# TWO TIERS, because a single word cannot tell a voided tick from an honest one.
#
# Measured over 188 plans from one owner's records homes, one project's plans excluded
# (undated): a flat vocabulary produced a 39.8% hard
# false-positive rate and lit up 31.4% of all plans. The dominant cause was bare
# `amended` (44% of hits) -- which in these plans is a CEREMONY KEYWORD that
# executing-plans § Amending authored ceremony REQUIRES an honest executor to
# write. A detector that fires on the disclosure protocol punishes the behaviour
# it exists to encourage, and under "a finding is a RED gate" it would be
# switched off within a week, after which it catches nothing.
#
# So: a STRONG phrase voids a tick on its own -- it says the work did not
# happen. A WEAK qualifier voids only in company: two of them on one line. That
# keeps `(amended — exit 2; no device)` and `(amended — skipped the clean
# step)` firing while `(amended at Preflight … was: 3 of 7 tasks)` stays quiet.
VOID_STRONG = [
    r"\bsoft\s+residual\b",
    r"\bnot\s+(fully\s+)?automated\b",
    r"\bno\s+(CM-?4s?|devices?|hardware|boards?|endpoints?|profiles?|MCU)\b",
    r"\bnot\s+(run|executed|reachable|available|attached|present|actuated|done)\b",
    r"\bnever\s+(ran|run|executed|asserted)\b",
    r"\bstill\s+(open|pending|outstanding)\b",
    r"\bwithout\s+(a\s+|the\s+|dual\s+|recoverable\s+)?"
    r"(hardware|devices?|CM-?4s?|boards?|MCU|endpoints?|profiles?)\b",
    # These have no honest sense in an amendment on a ticked gate line. Nothing
    # in § Amending authored ceremony asks an executor to write them, and no
    # honest homonym appears across the measured plan corpus. `exit 2` and
    # `exit 78` in particular say the check failed: a hardware box reading
    # `(amended — exit 2)` records a check that did not pass, and
    # 78 is the code this very skill defines as the only recordable BLOCKED.
    # Bare `exit 1` stays weak: it is the PASS of the `! grep` idiom.
    r"\bexit\s+(code\s+)?(2|78)\b",
    r"\bstub(bed|s)?\b", r"\bmocked\b", r"\bsimulated\b", r"\bwaived\b",
]
# Case-SENSITIVE: the shouted forms are how a plan records a real stop. Lowercase
# "blocked"/"partial"/"skipped" are ordinary words (a routing enum can carry a
# Blocked value) and live in the weak tier instead.
VOID_STRONG_CASED = [r"\bBLOCKED\b", r"\bSKIPPED\b", r"\bPARTIAL\b"]

VOID_WEAK = [
    r"\bamended\b",
    # `exit 0` is the passing outcome; so is `exit 1` for the `! grep` idiom
    # these plans use constantly, which is why this is weak and not strong.
    r"\bpartial(ly)?\b", r"\bskipped\b", r"\bdeferred\b", r"\bwaived\b",
    r"\bmanual(ly)?\b", r"\bexit\s+(code\s+)?1\b",
    r"\bresidual\b", r"\bblocked\b", r"\bunreachable\b",
    r"\bN/A\b", r"\bTODO\b",
]

# Spans where the vocabulary is QUOTED rather than ASSERTED. A gate line reading
# ``! rg -n 'soft residual|BLOCKED' Makefile`` is the anti-stub check itself, and
# flagging it would be the detector tripping over its own detector.
# Test-runner summaries ("1840 passed, 31 skipped") are the other big class.
QUOTED_SPAN = re.compile(r"`[^`]*`|~~[^~]*~~")
# A TOOL'S OWN NAME IS NEVER A CONFESSION. `\bstub\b` matches inside
# `example-stub-audit` because a hyphen is a word boundary — so a gate report that
# CITES an audit tool by name would be flagged as a ticked box confessing a stub.
# The list holds this plugin's script names that contain a flagged word (on any
# host), plus a hyphenated `*-audit` name WITH its script extension, the shape an
# outside audit tool a gate report may cite takes. A bare `<word>-audit` is prose and
# stays matched: "mocked-device-audit passed" is a confession. A mechanical check over
# plan prose must not key on a word inside a tool's name. Masked like a quoted span,
# before any matching.
TOOL_NAME = re.compile(
    r"\b(?:[a-z][a-z0-9]*(?:-[a-z0-9]+)*-audit\.(?:sh|py)\b|"
    r"(?:plan-flip-audit|probe-device|plan-continue|plan-progress|hooks-install|"
    r"statusline-install)(?:\.(?:sh|py))?\b)")
# "gate not blocked", "complete, not partial", "no residual", "not the old stub".
NEGATED = re.compile(r"\b(no|not|never|zero|without|non)\b[^.]{0,30}$", re.I)
NEGATED_HYPHEN = re.compile(r"non-\s*$", re.I)
# "27 skipped", "31 skipped" — a count, not a confession.
COUNTED = re.compile(r"\d+\s*$")
# What § Amending authored ceremony REQUIRES an amendment to carry: the
# was-value, or the rule that authorised it. Its presence is the whole
# difference between a disclosed amendment and a bare claim that something
# changed — and it is what makes a lone qualifier honest rather than suspect.
DISCLOSED = re.compile(r"\bwas:|\bper\s|\bsee\s|§|\bmeasured\b|\bverified\b", re.I)

# Finding 3's evidence: a probe artefact ADDED OR MODIFIED in that same commit.
# Deliberately anchored to an evidence-ish directory segment or an explicit
# probe/serial filename — an unrelated `security-history.jsonl`, which projects
# commit routinely, must not launder a flip.
PROBE_PATH = re.compile(
    r"(^|/)(evidence|probes?|transcripts?)(/|$)"
    r"|(^|/)[^/]*probe[^/]*\.(txt|log|json|jsonl|out)$",
    re.I,
)

# Finding 5's evidence: a structured evaluator/review ledger line (the shape the
# gate report actually writes) or a review artefact path — not merely the word
# "review" appearing somewhere in a commit message.
REVIEW_REF = re.compile(
    r"^\s*(evaluator|review|reviewer)\s*:\s*\S", re.I | re.M
)
REVIEW_PATH = re.compile(
    r"(^|/)(reviews?|evaluations?)(/|$)|(^|/)[^/]*(review|evaluat)[^/]*\.(md|json|txt)$",
    re.I,
)

COMPLETED = re.compile(r"^\s*\*\*Completed:\*\*", re.I)
JUDGMENT = re.compile(r"\(judgment\)", re.I)
# A stage's gate checklist as planning-projects writes it: `### Stage N Gate`, with at
# most one word between (`Stage 7-light gate`, `Stage 3 addendum gate`). Not "gate"
# anywhere on the line: measured over 1111 plans from one owner's records homes
# (2026-10-29), that read 31 stage titles ("## Stage 3: The opt-in commit gate") as
# gate blocks, so their task boxes counted as gate boxes.
GATE_HEAD = re.compile(r"^\s*#{1,5}\s+Stage\s+(\d+)(?:[-\s][A-Za-z]+)?\s*[:.\-—–]?\s*Gate\b", re.I)
MD_LINK = re.compile(r"\(([^()]+?\.md)\)")
BARE_MD = re.compile(r"([A-Za-z0-9._\-/]+\.md)")

HISTORY_CHECKS = (1, 3, 5)
STATIC_CHECKS = [2, 4, 6, 7]
# Finding 11 compares the plan with its snapshot, so it exists only in baseline mode:
# a plan outside git that cannot reach its baseline has it not run with 1, 3 and 5.
BASELINE_CHECKS = (*HISTORY_CHECKS, 11)
STRUCTURE = "STRUCTURE-SHRANK"
STATUS_LINE = re.compile(r"^\s*[-*+]\s*\*\*Status:\*\*")

# Finding 6: a box whose claim IS an owner decision — the box OPENS with it.
# Measured over 775 plans, all those one owner's records homes then held (undated), matching the phrase
# anywhere fired on 44
# plans, nearly all on prose: app behaviour that waits on the user, a note that owner
# approval is pending, a pointer to a decision recorded further down. A box whose claim is the
# owner's act states it first. Decision verbs only. "Owner
# runs `sudo apt install …`" or "owner creates the repo" describe HOW a box gets
# satisfied, and the box's own command proves the result — requiring a quote
# there would fire on every Preflight that needs a sudo step, and a detector
# that reds honest plans gets switched off. "Owner confirms the acceptance
# extends to …" has no command behind it: the owner's words are the only
# evidence there can be, so a tick without them is the executor's say-so.
OWNER_DECISION = re.compile(
    r"^(?:\*\*\(judgment\)\*\*\s*|\(judgment\)\s*|the\s+)?"
    r"(owner|user)(?:'s)?\s+"
    r"(confirm(?:s|ed|ation)?|approv(?:es|ed|al)|accept(?:s|ed|ance)?"
    r"|decid(?:es|ed)|decision|choos(?:es)|chose|agree(?:s|d)?"
    r"|sign(?:s|ed)?[\s-]+off|authori[sz](?:es|ed|ation))\b",
    re.I,
)
# The attestation integration.md already demands for a review opt-out, applied
# here: who, optionally when, and the words in quotes —
# `owner, YYYY-MM-DD: "keep"` (the form a decision register records owner calls in).
ATTESTED = re.compile(
    r"\b(owner|user)\b[^\"“”\n]{0,30}:\s*[\"“][^\"”\n]{2,}[\"”]",
    re.I,
)

# Finding 7: the was-value of an amendment. Only a BACKTICKED value that looks
# like an identifier — one token, a digit in it (a commit, a version, a serial)
# — is swept. Measured over the same 775 plans, also sweeping paths and
# commands fired on 9 plans, nearly all false: an amended gate command or file
# path is routinely still valid elsewhere ("`etc/app.toml`", "tasks 2.1, 2.2").
# A superseded commit or version number standing elsewhere is the real case.
WAS_VALUE = re.compile(r"\bwas:\s*`([^`]+)`", re.I)
DISTINCTIVE = re.compile(r"^[^\s/]*[0-9][^\s/]*$")
# A line that is itself an amendment, or says it is historical, is the
# disclosure — not a survivor.
STALE_EXEMPT = re.compile(r"\bwas:|\bamended\b|\bhistorical(ly)?\b", re.I)

# Finding 8: a task's Test proves something only if it was seen to FAIL when
# the thing it claims is broken. A test of a path setting can pass with the
# setting unset and with it pointing nowhere, and a commit can record one
# `mutation:` line for the easiest of several claims.
# So a ticked task the plan marks `Proof: required` owes a prove-claim.py record
# for its first claim and each claim naming its break "(red if …)" (see
# owed_claims); a task without the field owes none. The self-reported
# `mutation:` line is the retired form, read only as legacy.
# Claims are counted the way plans write them:
# `<command>` — claim; claim; claim.
TASK_HEAD = re.compile(r"^\s*#{2,5}\s+Task\s+(\d+\.\d+)\b", re.I)
ANY_HEAD = re.compile(r"^\s*#{1,5}\s")
STATUS_TICKED = re.compile(r"^\s*[-*+]\s*\*\*Status:\*\*\s*\[[xX]\]")
# The task field that makes a task owe a proof record (task-fields.md), shaped like
# `Review: required`.
PROOF_REQUIRED = re.compile(r"^\s*[-*+]\s*\*\*Proof:\*\*\s*required\b", re.I)
TEST_FIELD = re.compile(r"^\s*[-*+]\s*\*\*Test:\*\*\s*(.*)$")
# ---- The stage's own fields, and the two gate reports bound to them -------------
# Shared by stage-brief.py (which writes the report skeletons and the evaluator's
# brief) and the git hook (which reads the reports in the `Stage N green` commit),
# so the text a report must quote and the text the plan holds come from one parser.
STAGE_SECTION = re.compile(r"^\s*##\s+Stage\s+(\d+)\b")
STAGE_FIELD = re.compile(r"^\s*\*\*([A-Za-z][A-Za-z ]*):\*\*\s*(.*)$")
FIELD_ITEM = re.compile(r"^\s*(?:[-*+]|\d+[.)])\s+(.*\S)\s*$")
CONTINUATION = re.compile(r"^\s+\S")
# A report's own labels. A value runs until the next of these, so an evidence line that
# merely looks like a label (`Error: …`) stays part of the evidence.
REPORT_LABELS = ("Assumption", "Checked", "Result", "Verdict", "Decided by", "Evidence")
REPORT_LABEL = re.compile(rf"^\s*(?:{'|'.join(REPORT_LABELS)})\s*:", re.I)
# `holds`, alone or with a note set off by a dash or brackets ("holds — on both devices",
# "holds (both devices)"); never "holds only on …" or "holds, but …", which qualify it.
HOLDS = re.compile(r"^holds\.?\s*(?:(?:—|–|--?)\s+.*|\(.*\))?\s*$", re.I)
# The demo's third verdict: the session could not show the Outcome. A residual, never
# Blocking; its evidence says what a person would need to show it.
NOT_SHOWN = re.compile(r"^not shown here\b", re.I)


def _is_stage(heading_number, stage):
    try:
        return int(heading_number) == int(stage)
    except (TypeError, ValueError):
        return False


def _stage_lines(text, stage):
    """The lines of `## Stage <stage>` before its first `###` heading."""
    out, inside = [], False
    for line in text.splitlines():
        m = STAGE_SECTION.match(line)
        if m:
            if inside:
                break
            inside = _is_stage(m.group(1), stage)
            continue
        if not inside:
            continue
        if ANY_HEAD.match(line):
            break
        out.append(line)
    return out


def _is_note_line(line):
    """A line that is only history notes, e.g. `*(amended <date> — owner: "…")*`."""
    return bool(line.strip()) and not strip_notes(line).strip()


def stage_fields(text, stage):
    """{field name: {"text": rest of its line, "items": [bullets under it]}} for the
    stage-level `**Field:**` lines of `## Stage <stage>`, history notes stripped.
    Bullets may be `-`, `*`, `+` or numbered; an indented line continues the bullet
    above it; a line holding only notes is skipped. Task blocks and the gate are not
    stage fields; the walk stops at the first `###` heading. An unindented line that
    follows a field's bullets without being one is kept as that field's `stray`: it is
    most likely a wrapped bullet, and ending the field there would drop what follows.
    One directly under the field's own line, before any bullet, wraps that line: it
    joins the field's text."""
    out, cur, wrap = {}, None, False
    for line in _stage_lines(text, stage):
        f = STAGE_FIELD.match(line)
        if f:
            cur = f.group(1).strip().lower()
            out[cur] = {"text": " ".join(strip_notes(f.group(2)).split()), "items": []}
            wrap = True
            continue
        if not line.strip():
            wrap = False
        if not cur or not line.strip() or _is_note_line(line):
            continue
        if wrap and not FIELD_ITEM.match(line):
            out[cur]["text"] = " ".join((out[cur]["text"] + " " + strip_notes(line)).split())
            continue
        wrap = False
        item = FIELD_ITEM.match(line)
        if item:
            out[cur]["items"].append(" ".join(strip_notes(item.group(1)).split()))
        elif CONTINUATION.match(line) and out[cur]["items"]:
            items = out[cur]["items"]
            items[-1] = " ".join((items[-1] + " " + strip_notes(line)).split())
        else:
            if out[cur]["items"]:
                out[cur].setdefault("stray", line.strip())
            cur = None
    return out


NEEDS_NOTE = re.compile(r"\s*\*\(needs:\s*(.*?)\s*\)\*\s*$", re.S | re.I)


def stage_outcomes(text, stage):
    """The stage's Outcomes bullets, in plan order, notes stripped; [] if it has none.
    A closing `*(needs: …)*` is a note too: the quoted Outcome is the same with or
    without it."""
    items = stage_fields(text, stage).get("outcomes", {}).get("items", [])
    return [NEEDS_NOTE.sub("", o) for o in items]


def stage_outcome_needs(text, stage):
    """In step with stage_outcomes(): each Outcome's `*(needs: <text>)*` — what a person
    would need to show it, when the session cannot — or None."""
    items = stage_fields(text, stage).get("outcomes", {}).get("items", [])
    return [(m.group(1) or None) if (m := NEEDS_NOTE.search(o)) else None for o in items]


def outcomes_stray(text, stage):
    """The first unindented non-bullet line directly under the stage's Outcomes, or None."""
    return stage_fields(text, stage).get("outcomes", {}).get("stray")


def has_outcomes_field(text, stage):
    """True when the stage carries an `**Outcomes:**` field, whether or not any bullet
    under it parses — a field the parser cannot read is still a stage with Outcomes."""
    return "outcomes" in stage_fields(text, stage)


def _sections(report, title):
    """{K: body} for every `## <title> K` section of a report."""
    out, cur = {}, None
    for line in report.splitlines():
        m = re.match(rf"^\s*##\s+{title}\s+(\d+)\s*$", line, re.I)
        if m:
            cur = int(m.group(1))
            out[cur] = []
            continue
        if re.match(r"^\s*#{1,2}\s", line):
            cur = None
        elif cur is not None:
            out[cur].append(line)
    return {k: "\n".join(v) for k, v in out.items()}


def _label(body, name):
    """The value after the FIRST `<name>:` in a section, joined with its continuation
    lines up to the next report label. A second `<name>:` further down — pasted into
    the evidence, say — is evidence, not a second value."""
    take, got = False, []
    for line in body.splitlines():
        if not take:
            m = re.match(rf"^\s*{name}\s*:\s*(.*)$", line, re.I)
            if m:
                take = True
                if m.group(1).strip():
                    got.append(m.group(1).strip())
            continue
        if REPORT_LABEL.match(line):
            break
        if line.strip():
            got.append(line.strip())
    return " ".join(got)


def _quote(body):
    """The `> ` block directly under a section's heading (blank lines before it aside)."""
    got = []
    for line in body.splitlines():
        if line.strip().startswith(">"):
            got.append(line.strip()[1:].strip())
        elif got or line.strip():
            break
    return " ".join(" ".join(got).split())


# stage-gate.md § Skipped when a recorded command decides the goal: below `high`, a demo
# report may record that the gate evaluator was skipped because the gate's ticked `(goal)`
# command decides the goal. DEMO_SKIP_ANY catches the intent in any shape, so a malformed
# skip line is refused rather than read as a demo.
DEMO_SKIP = re.compile(r"^\s*Evaluator:\s*skipped\s+(?:—|–|--)\s+goal\s+command\s+`(?P<cmd>[^`]+)`"
                       r"\s+at\s+(?P<sha>[0-9a-f]{7,40})\b", re.I | re.M)
DEMO_SKIP_ANY = re.compile(r"^\s*Evaluator:\s*skipped\b", re.I | re.M)
DECIDED_BY = re.compile(r"^`(?P<cmd>[^`]+)`\s+at\s+(?P<sha>[0-9a-f]{7,40})\b")
CODE_SPAN = re.compile(r"`([^`]+)`")
# review-scope.md § Conformance lines do not fund an evaluator: the executor reads these.
CONFORMANCE = re.compile(r"contradicts?\s+a\s+decision|(?:decisions?|architecture)[- ]conformance|"
                         r"contradicts?\s+(?:the\s+|an?\s+)?architecture", re.I)


def gate_region(text, stage):
    """Every line under the plan's `### Stage <stage> Gate` heading, up to the next heading
    of the same or a higher level: a `#### Round 2` inside the gate stays in it."""
    out, level = [], None
    for line in (text or "").splitlines():
        h = re.match(r"^\s*(#{1,6})\s", line)
        if h:
            m = GATE_HEAD.match(line)
            if m and int(m.group(1)) == int(stage):
                level = len(h.group(1))
                continue
            if level is not None and len(h.group(1)) <= level:
                level = None
        if level is not None:
            out.append(line)
    return out


def gate_boxes(text, stage):
    """(ticked, text) for every box in the stage's gate region, bulleted, numbered or
    labelled."""
    out = []
    for line in gate_region(text, stage):
        b, lb = BULLET_BOX.match(line), LABELED_BOX.match(line)
        if b:
            out.append((b.group(1) in "xX", b.group(2)))
        elif lb:
            out.append((lb.group(2) in "xX", lb.group(1) + " " + lb.group(3)))
    return out


def demo_skip_problems(report, outcomes, plan_text, stage):
    """Why a demo report that records a skipped evaluator does not stand, or [] when it does.

    The skip line names the command and the commit; the stage's gate has a ticked
    `(goal)` box running that command and no `(judgment)` line; the plan does not
    declare `high`; and every Outcome's section names the command that decides it in
    `Decided by: `<command>` at <sha>`."""
    if plan_text is None or stage is None:
        return ["a skipped evaluator is judged against the plan's gate, and none was given"]
    m = DEMO_SKIP.search(report or "")
    if not m:
        return ["the skip line names no command and commit: "
                "`Evaluator: skipped — goal command `<cmd>` at <sha>`"]
    probs = []
    if declared_tier(plan_text) == "high":
        probs.append("the plan declares review-scope high, where the evaluator always runs")
    boxes = gate_boxes(plan_text, stage)
    # Boxes only: a handoff note naming the marker in its prose is not a gate check.
    if any(JUDGMENT.search(text) and not CONFORMANCE.search(text) for _, text in boxes):
        probs.append(f"the Stage {stage} gate has a (judgment) line: a reader decides it, so "
                     "the evaluator runs")
    cmd = " ".join(m.group("cmd").split())
    if not any(ticked and "(goal)" in t.lower()
               and cmd in (" ".join(c.split()) for c in CODE_SPAN.findall(t))
               for ticked, t in boxes):
        probs.append(f"no ticked (goal) box of the Stage {stage} gate runs `{cmd}`")
    ticked = {" ".join(c.split()) for t_, t in boxes if t_ for c in CODE_SPAN.findall(t)}
    secs = _sections(report or "", "Outcome")
    for k in range(1, len(outcomes) + 1):
        if k not in secs:
            continue
        d = DECIDED_BY.match(_label(secs[k], "Decided by"))
        if not d:
            probs.append(f"Outcome {k}: the skip names no `Decided by: `<command>` at <sha>` — "
                         "an Outcome no command decides needs the evaluator")
        elif " ".join(d.group("cmd").split()) not in ticked:
            probs.append(f"Outcome {k}: `Decided by:` names `{d.group('cmd')}`, which no ticked "
                         f"box of the Stage {stage} gate runs")
    return probs


def demo_skip_shas(report):
    """Each commit a demo report's skip names: its skip line's and every `Decided by:`.
    The hook, which holds the repo, checks them against the commit being landed."""
    m = DEMO_SKIP.search(report or "")
    shas = [m.group("sha")] if m else []
    for body in _sections(report or "", "Outcome").values():
        d = DECIDED_BY.match(_label(body, "Decided by"))
        if d:
            shas.append(d.group("sha"))
    return list(dict.fromkeys(shas))


def stage_numbers(text):
    """Every `## Stage N` the plan carries, in plan order, each once."""
    return list(dict.fromkeys(int(m.group(1)) for m in
                              map(STAGE_SECTION.match, (text or "").splitlines()) if m))


def last_stage(text):
    """The plan's last stage number, or None."""
    nums = stage_numbers(text)
    return nums[-1] if nums else None


def plan_outcomes(text):
    """Every stage's Outcomes, in plan order: what the plan's one demo quotes."""
    return [o for s in stage_numbers(text) for o in stage_outcomes(text, s)]


def demo_owed(text, stage):
    """review-scope.md: the demo runs once per plan, at its last gate, at `standard` and
    `high` (an undeclared plan is `standard`), and only when some stage has Outcomes."""
    return (declared_tier(text) not in ("none", "light")
            and last_stage(text) == int(stage) and bool(plan_outcomes(text)))


def demo_problems(report, outcomes, plan_text=None, stage=None):
    """Why the plan's demo report does not cover its Outcomes, or [] when it does.

    One `## Outcome K` per plan Outcome (numbered across the plan), its `> ` quote equal
    to the plan's text (whitespace aside), a first `Verdict:` of `holds` or `not shown
    here`, and non-empty `Evidence:` (for `not shown here` on an Outcome whose plan bullet
    ends with a `*(needs: …)*` note, the `needs: <text>` stage-brief.py pre-fills is
    enough; without `plan_text` no Outcome has a note). The
    quote is what stops a brief or a report from paraphrasing an Outcome away: a
    written brief drops Outcomes and lets a test suite stand in for the demo. A report
    recording a skipped evaluator is also held to demo_skip_problems, against the plan's
    gate (`plan_text`, `stage`)."""
    probs = []
    if DEMO_SKIP_ANY.search(report or ""):
        probs += demo_skip_problems(report, outcomes, plan_text, stage)
    secs = _sections(report or "", "Outcome")
    needs = ([n for s in stage_numbers(plan_text) for n in stage_outcome_needs(plan_text, s)]
             if plan_text else [])
    for k, want in enumerate(outcomes, 1):
        body = secs.get(k)
        if body is None:
            probs.append(f"Outcome {k}: no section in the demo report")
            continue
        if _quote(body) != want:
            probs.append(f"Outcome {k}: the quoted text is not the plan's Outcome word for word")
            continue
        verdict = _label(body, "Verdict")
        if not (HOLDS.match(verdict) or NOT_SHOWN.match(verdict)):
            probs.append(f"Outcome {k}: verdict is {verdict.lower() or 'empty'!r}, not 'holds' "
                         "or 'not shown here'")
        evidence = _label(body, "Evidence")
        noted = k <= len(needs) and needs[k - 1]
        if len(evidence) < 20 and not (noted and NOT_SHOWN.match(verdict)
                                       and re.match(r"needs:\s*\S", evidence, re.I)):
            probs.append(f"Outcome {k}: no evidence — the commands run and what was seen")
    return probs


def premise_outcomes(report):
    """The Outcomes the premise worksheet recorded at Step 3.0, in order."""
    out, inside = [], False
    for line in (report or "").splitlines():
        if re.match(r"^\s*Outcomes:\s*$", line):
            inside = True
            continue
        if inside:
            item = FIELD_ITEM.match(line)
            if item:
                out.append(" ".join(item.group(1).split()))
            elif CONTINUATION.match(line) and out:
                out[-1] = " ".join((out[-1] + " " + line).split())
            else:
                break
    return out


def outcomes_block_raw(text, stage):
    """The stage's `**Outcomes:**` line and every line under it, notes and all."""
    lines, take = [], False
    for line in _stage_lines(text, stage):
        f = STAGE_FIELD.match(line)
        if f:
            take = f.group(1).strip().lower() == "outcomes"
            if take:
                lines.append(line)
            continue
        if take and line.strip() and (FIELD_ITEM.match(line) or CONTINUATION.match(line)
                                      or _is_note_line(line)):
            lines.append(line)
        elif line.strip():
            take = False
    return "\n".join(lines)


def outcome_drift_problems(premise_report, plan_text, stage):
    """Outcomes recorded at Step 3.0 that the plan no longer states word for word.

    Dropping or rewording an Outcome after Step 3.0 changes what the stage is judged
    on, and that is the owner's call: it stands only when the Outcomes' amendment
    notes quote them (`owner, <date>: "<their words>"`), one note per Outcome changed,
    so a single old note cannot excuse every later drop. Otherwise an executor whose
    demo finds an Outcome unreachable can delete it, regenerate the report and pass."""
    baseline = premise_outcomes(premise_report)
    current = stage_outcomes(plan_text, stage)
    gone = [o for o in baseline if o not in current]
    if not gone or len(ATTESTED.findall(outcomes_block_raw(plan_text, stage))) >= len(gone):
        return []
    return [f"Outcome recorded at Step 3.0 is no longer in the plan, and no owner words "
            f"approve the change: {o[:90]}" for o in gone]


DECLARED_TIER = re.compile(r"review-scope:\s*`?\s*(none|light|standard|high)\b", re.I)


def declared_tier(text):
    """The review-scope tier the plan declares (its first `review-scope: <tier>`), or None."""
    m = DECLARED_TIER.search(text or "")
    return m.group(1).lower() if m else None


def demo_opted_out(report):
    """True when the demo report holds a `## Not demoed` section quoting the owner's words
    (`owner, <date>: "<words>"`): the evidenced opt-out that stands in for a demo. A
    reason with no owner's words is the executor's, and is not one."""
    m = re.search(r"^\s*##\s+Not demoed\s*$(.*?)(?=^\s*##\s|\Z)", report or "", re.M | re.S | re.I)
    return bool(m and ATTESTED.search(m.group(1)))


def premise_problems(report):
    """Why a stage's premise worksheet is not filled in, or [] when it is.

    At least one `## Premise K`, each with Assumption, Checked, Result and a
    Verdict of `holds` or `not checkable here — <why>`. A `false` verdict is the
    Stop condition "the plan's premise is false", so it never makes a gate."""
    probs = []
    secs = _sections(report or "", "Premise")
    if not secs:
        return ["no `## Premise K` entry — Step 3.0 was not recorded"]
    for k, body in sorted(secs.items()):
        for name in ("Assumption", "Checked", "Result"):
            if not _label(body, name):
                probs.append(f"Premise {k}: {name} is empty")
        verdict = _label(body, "Verdict").lower()
        if re.match(r"^false\b", verdict):
            probs.append(f"Premise {k}: false — the plan's premise does not hold; this is a Stop "
                         "condition, not a gate")
        elif not (HOLDS.match(verdict) or
                  (verdict.startswith("not checkable here") and len(verdict) > len("not checkable here") + 3)):
            probs.append(f"Premise {k}: verdict must be 'holds', 'false' or "
                         "'not checkable here — <why>', got " + repr(verdict or "empty"))
    return probs
MUTATION_LINE = re.compile(r"^\s*mutation\s*:\s*\S", re.I | re.M)

# Finding 9: the task DESCRIPTION is a contract too, not context. A task's Test
# can pass — the expected files are in the build output — while requirements in
# its description are not met: a toolchain version copied instead of read from
# the one the build pins, a build step that skips the rebuild after its source
# changes although the task requires one. The Test
# cannot see either. So the task's commit carries one line per
# requirement clause: `req: <clause> -> <how it was verified>`, or
# `deviation: <clause> -> <what differs and why>` — a disclosed deviation is a
# finding a reader can judge, a silent one is not. Clauses are the `;`- and
# sentence-separated parts of the task's plain bullets, with code spans masked.
REQ_LINE = re.compile(r"^\s*(req|deviation)\s*:\s*\S", re.I | re.M)
FIELD_BULLET = re.compile(r"^\s*[-*+]\s*\*\*[^*]+:\*\*")
PLAIN_BULLET = re.compile(r"^\s*[-*+]\s+(\S.*)$")
# A `;`, or a `. ` before a sentence start. Matched on the masked text (a separator
# inside a code span never splits) but the sentence start is read in the ORIGINAL text:
# masked, a code span opening a sentence is blanks, and the sentence would merge.
CLAUSE_SPLIT = re.compile(r";|\.\s+")
SENTENCE_START = re.compile(r"[A-Z`(*]")
# A `.` that ends an abbreviation or a single letter ("e.g. `x`", "No. `3`") ends no
# sentence before a code span. Only that start is read this way: a capital after "e.g."
# split before code spans could start a sentence, and keeps its old numbering.
ABBREVIATIONS = {"e.g", "i.e", "vs", "etc", "cf", "no", "fig", "eq", "approx"}

# Finding 10: a remediation round that re-runs a live or device-bound check is
# proven on the host first, against every capture of that kind, and the sweep is
# recorded as a `fixture-sweep:` trailer (gate-failure-procedure.md § Remediation
# that re-runs a live check: a fix fitted to one capture fails on the next, and each
# retry costs a slow live turn). A gate's live check is a box whose text opens
# `**Live check`.
#
# Measured 2026-10-06 over 144 plans (one owner's plans with git history) and that
# history: 4 hits,
# 0 true. Two were
# rounds that reworded prose, or re-ran the live check and passed with no capture of
# that kind to sweep. The other two belonged to another plan executed the same day:
# commits are matched by stage number and date, not by plan, so plans sharing a date
# and stage numbers — sub-plans especially — read each other's remediations. Plans
# that never write the `**Live check` marker are out of reach entirely. The date bound
# (commits from the plan's filename date on) is measured too: without it the corpus
# gives two more hits, another plan's earlier rounds.
# Advisory, always: 0 true of 4, and a commit cannot show whether its round re-ran the
# live check, nor which plan it belongs to. The gate report says that
# (gate-authoring.md § A gate heuristic ships with a severity axis and a measured
# trigger rate).
REMEDIATION = re.compile(r"\bStage\s+(\d+)\s+gate,?\s+remediation\b", re.I)
LIVE_CHECK = re.compile(r"^\s*(?:[-*+]|\d+[.)])\s*\[[ xX]\]\s*\*\*Live check", re.I)
FIXTURE_SWEEP = re.compile(r"^\s*fixture-sweep\s*:\s*\S", re.I | re.M)
PLAN_DATE = re.compile(r"^(\d{4}-\d{2}-\d{2})-")

# The staleness probe lives in the plugin's lib/, not beside this file: loaded by
# explicit path, as in check-master-register.py, so a stale plugin-cache copy says so
# before it audits or proves anything under yesterday's rules.
_STALE = Path(__file__).resolve().parents[3] / "lib" / "staleness.py"


def _warn_if_stale():
    try:
        spec = importlib.util.spec_from_file_location("staleness_probe", _STALE)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        mod.warn_if_stale(__file__)
    except Exception:  # noqa: BLE001 — a probe that cannot load must never stop the command
        pass


class Bail(Exception):
    """Usage/IO failure — always exit 2, never 1."""


def die(msg):
    raise Bail(msg)


def git(repo, *args):
    """Run git. Returns (stdout, None) on success, (None, reason) on failure.

    A missing binary, a 'dubious ownership' refusal and 'not a repository' are
    materially different situations and get materially different reasons —
    collapsing all three into 'not inside a git repository' would be false for
    two of them and would send a reader looking in the wrong
    place. errors='replace' because a plan file may legitimately contain bytes
    that are not UTF-8, and a decode error must not escape as a bare crash.
    """
    try:
        r = subprocess.run(
            ["git", "-C", str(repo), *args], capture_output=True, text=True,
            errors="replace",
            # A translated git turns every message-matching branch into a wrong
            # answer; pin the locale rather than parse an unknown language.
            env={**os.environ, "LC_ALL": "C", "LANG": "C"},
        )
    except FileNotFoundError:
        return None, "git binary not found on PATH"
    except OSError as e:
        return None, f"could not run git: {e}"
    if r.returncode != 0:
        # next(iter(...)): stderr == "\n" is truthy but strips to "", and
        # "".splitlines() is [] -- an IndexError on the error path.
        fallback = f"git {' '.join(args[:2])} exited {r.returncode}"
        return None, next(iter((r.stderr or "").strip().splitlines()), fallback)
    return r.stdout, None


def gout(repo, *args):
    """git() keeping only stdout, or None."""
    out, _ = git(repo, *args)
    return out


# ------------------------------------------------------------------ parsing

def norm_key(body):
    """Identity of a checkbox, stable across ticking-and-amending."""
    b = AMEND_TAIL.sub("", body)
    b = EMPHASIS.sub("", b)
    b = re.sub(r"\s+", " ", b).strip().lower()
    return b[:80]


# A line markdown runs into the box above it: not blank, not indented, and not the
# start of another block. An indented line under the box is where a finding quoted
# from another tool goes (stage-gate.md § A gate line is a claim about this gate); an
# unindented one reads as the box's own text, so it is scanned with the box. Measured
# over 1111 plans (2026-10-29): 5 such lines after a ticked box, none voiding one.
LAZY_STOP = re.compile(r"^(?:\s|$|[-*+]\s|\d+[.)]\s|#|```|~~~|\||>)")


def lazy_tail(lines, i):
    """The lines markdown runs into the box on line `i` (1-based), joined."""
    tail = []
    for line in lines[i:]:
        if LAZY_STOP.match(line):
            break
        tail.append(line)
    return "".join(" " + ln for ln in tail)


def boxes(text):
    """Every checkbox in a file's text: (ticked, key, body, line_no, raw). `raw` is the
    box's line with its lazy continuation (lazy_tail), which is what void_hit reads."""
    out = []
    lines = text.splitlines()
    for i, line in enumerate(lines, 1):
        m = LABELED_BOX.match(line)
        if m:
            ticked, body = m.group(2).lower() == "x", f"{m.group(1)} {m.group(3)}"
            out.append((ticked, norm_key(body), body.strip(), i, line + lazy_tail(lines, i)))
            continue
        m = BULLET_BOX.match(line)
        if m:
            ticked, body = m.group(1).lower() == "x", m.group(2)
            out.append((ticked, norm_key(body), body.strip(), i, line + lazy_tail(lines, i)))
            continue
    return out


# Finding 12's severity, by gate-authoring.md § A gate heuristic ships with a severity axis.
# measured 2026-12-22 over one owner's dispatch logs (20 repos, each log paired with every plan
# it could belong to, 288 greens) and a replay of the one run known to have been reviewed late:
# 19 hits, 4 true. Of the others, 2 stages were reviewed from another checkout, whose log this
# one is not, and 13 came from pairing a log with another plan. Paired with their own plans
# alone, 66 runs and 160 greens, those logs give 0 hits.
LATE_REVIEW_SEVERITY = "advisory"


def compile_vocab(vocab_file, replace=False):
    """(strong, strong_cased, weak) matchers; --vocab-file EXTENDS the weak tier.

    Extending is the safe default: a user adding a project word must not
    silently disable the other patterns, which is what a wholesale rebind would
    do -- a fail-open reachable by using the feature as documented. Extra patterns join the WEAK tier, so a bare project keyword
    still needs a co-signal before it can void a tick.
    """
    strong, cased, weak = list(VOID_STRONG), list(VOID_STRONG_CASED), list(VOID_WEAK)
    if vocab_file:
        pth = Path(vocab_file)
        if not pth.is_file():
            die(f"--vocab-file not found: {pth}")
        extra = [ln.strip() for ln in pth.read_text(errors="replace").splitlines()
                 if ln.strip() and not ln.strip().startswith("#")]
        if not extra:
            die(f"--vocab-file is empty: {pth}")
        if replace:
            strong, cased, weak = extra, [], []
        else:
            weak = weak + extra
    try:
        return (re.compile("|".join(strong), re.I) if strong else None,
                re.compile("|".join(cased)) if cased else None,
                re.compile("|".join(weak), re.I) if weak else None)
    except re.error as e:
        die(f"--vocab-file contains an invalid pattern: {e}")


# ------------------------------------------------------------------- static

def void_hit(raw, vocab):
    """The phrase that voids this tick, or None. `vocab` is (strong, cased, weak).

    Two tiers, because one word cannot separate a voided tick from an honest
    one. A STRONG phrase says outright that the work did not happen and voids on
    its own. A WEAK qualifier voids only with a second signal on the same line --
    another weak term or a strong one.

    Measured on 188 plans (one owner's, one project's left out, undated), a flat vocabulary
    was 39.8% hard false positives and lit 31.4% of plans, driven by bare `amended`: the word this
    plugin's own amendment protocol REQUIRES an honest executor to write.
    `(amended — exit 2; no device)` still fires -- three signals. `(amended at
    Preflight … was: 3 of 7 tasks)` does not, and neither does a
    `Blocked` routing-enum value or the `! grep … — exit 1, no hits` idiom whose exit 1
    is a PASS.

    Filters applied before any of it: spans inside backticks or ~~strikethrough~~
    are blanked (a gate line that greps FOR this vocabulary is the anti-stub
    check, not a confession), a term with a negation word up to 30 characters before
    it (no full stop between) is skipped, and a
    term preceded by a count is read as a count ("27 skipped").
    """
    strong, cased, weak = vocab
    masked = QUOTED_SPAN.sub(lambda m: " " * len(m.group(0)), raw)
    masked = TOOL_NAME.sub(lambda m: " " * len(m.group(0)), masked)

    def live(m):
        pre = masked[max(0, m.start() - 40):m.start()]
        if NEGATED.search(pre) or NEGATED_HYPHEN.search(pre):
            return False
        return not COUNTED.search(pre)

    for matcher in (strong, cased):
        if matcher:
            for m in matcher.finditer(masked):
                if live(m):
                    return m.group(0), "blocking"
    if weak:
        hits = [m.group(0) for m in weak.finditer(masked) if live(m)]
        # Two independent qualifiers, not the same word twice.
        if len({h.lower() for h in hits}) >= 2:
            return " + ".join(hits[:3]), "advisory"
        # A LONE qualifier must never be silence. It is advisory when it sits in
        # the trailing amendment parenthetical and that parenthetical discloses
        # nothing: `*(amended)*` on a gate line asserts that something changed
        # while withholding the was-value § Amending authored ceremony requires,
        # so it is exactly the shape that rule exists to forbid. The same word in
        # running prose ("under the amended validator") is not an amendment, and
        # the same word WITH its disclosure ("amended at Preflight … was: …") is
        # the protocol being followed. This rewards disclosure rather than
        # punishing the word, as a flat vocabulary would.
        if hits:
            tail = AMEND_TAIL.search(masked)
            if tail and any(h in tail.group(0) for h in hits) \
                    and not DISCLOSED.search(tail.group(0)):
                return hits[0] + " (undisclosed amendment)", "advisory"
    return None


def scan_void_ticks(path, text, vocab):
    """Finding 2 — a ticked box whose own line carries what voids it."""
    out = []
    for ticked, _key, body, line, raw in boxes(text):
        hit = void_hit(raw, vocab)
        if ticked and hit:
            phrase, severity = hit
            out.append({
                "finding": 2,
                "severity": severity,
                "rule": ("ticked box states outright that the work did not happen"
                         if severity == "blocking"
                         else "amendment discloses no was-value"
                         if "undisclosed" in phrase
                         else "ticked box carries two qualifiers that may void it"),
                "file": str(path), "line": line, "text": body,
                "matched": phrase,
            })
    return out


def scan_owner_attestation(path, text):
    """Finding 6 — a ticked owner decision with no quote of the owner."""
    out = []
    for ticked, _key, body, line, raw in boxes(text):
        if not ticked:
            continue
        # A decision phrase inside backticks is quoted, not claimed.
        masked = QUOTED_SPAN.sub(lambda m: " " * len(m.group(0)), body)
        m = OWNER_DECISION.search(masked.strip())
        if not m or ATTESTED.search(raw):
            continue
        out.append({
            "finding": 6, "severity": "blocking",
            "rule": "ticked box records an owner decision but quotes no owner "
                    "words (expected: owner, <date>: \"<their words>\")",
            "file": str(path), "line": line, "text": body,
            "matched": m.group(0),
        })
    return out


def scan_stale_was_values(path, text):
    """Finding 7 — an amended value still standing elsewhere in the plan."""
    lines = text.splitlines()
    values = {}
    for i, line in enumerate(lines, 1):
        for m in WAS_VALUE.finditer(line):
            v = m.group(1).strip()
            if len(v) >= 6 and DISTINCTIVE.search(v):
                values.setdefault(v, i)
    out = []
    for v, amended_at in values.items():
        for i, line in enumerate(lines, 1):
            if v in line and not STALE_EXEMPT.search(line):
                out.append({
                    "finding": 7, "severity": "advisory",
                    "rule": f"value amended away at line {amended_at} still "
                            "stands here unannotated — update it, or mark it "
                            "historical",
                    "file": str(path), "line": i, "text": line.strip()[:200],
                    "matched": v,
                })
    return out


def task_blocks(text):
    """Every task block: {id, line (Status line if ticked), test, desc, proof}."""
    out, cur = [], None
    for i, line in enumerate(text.splitlines(), 1):
        m = TASK_HEAD.match(line)
        if m:
            cur = {"id": m.group(1), "line": None, "test": "", "desc": "", "proof": False}
            out.append(cur)
            continue
        if ANY_HEAD.match(line):
            cur = None
            continue
        if cur is None:
            continue
        if STATUS_TICKED.match(line):
            cur["line"] = i
        if PROOF_REQUIRED.match(line):
            cur["proof"] = True
        t = TEST_FIELD.match(line)
        if t:
            cur["test"] = t.group(1)
        elif not FIELD_BULLET.match(line):
            d = PLAIN_BULLET.match(line)
            if d:
                cur["desc"] += " " + d.group(1)
    return out


def _masked(text):
    """`text` with every code span blanked to spaces, so positions still line up."""
    return QUOTED_SPAN.sub(lambda m: " " * len(m.group(0)), text)


# An amendment or superseded note is the plan's HISTORY, written by the amendment
# protocol — never a requirement or a claim. Counted as clauses, a note would
# split on its own `;` and `. ` and inflate a task's count with requirements
# that are not there.
# Only a note that reads as history is stripped — it carries a date, a `was:`
# value or a `by commit` — and it is found on the MASKED text, so a code span is
# never part of one. Otherwise wrapping a requirement in `*(amended: …)*` would
# quietly drop it from the count, and with it the proof it needs.
# `added` is Step 3.0's marker on Outcomes derived at execution: "*(added at execution, <date>)*".
ANNOTATION = re.compile(r"\s*\*\((?:amended|superseded|historical|added)\b.*?\)\*", re.S | re.I)
HISTORY_MARK = re.compile(r"\d{4}-\d{2}-\d{2}|\bwas:|\bby commit\b", re.I)


def strip_notes(text):
    """`text` without its history notes (see ANNOTATION)."""
    masked, out, last = _masked(text), [], 0
    for m in ANNOTATION.finditer(masked):
        if HISTORY_MARK.search(m.group(0)):
            out.append(text[last:m.start()])
            last = m.end()
    out.append(text[last:])
    return "".join(out)


def requirement_clauses(desc):
    """The requirement clauses of a task description, as their original text.

    Split where the masked text has a separator, so a `;` or `. ` inside a code
    span never splits; filtered on the text with code spans removed, so a clause
    that is only a code span is not a requirement. prove-claim.py reads clause K
    from here, so the audit and the tool can never number them differently.
    """
    desc = strip_notes(desc)
    if not QUOTED_SPAN.sub("", desc).strip():
        return []
    masked, parts, last = _masked(desc), [], 0
    for m in CLAUSE_SPLIT.finditer(masked):
        end = m.end()
        if m.group(0) != ";":
            # The whitespace after the `.`, measured on the original: masked, the blanks
            # of a following code span would count as whitespace too.
            end = m.start() + 1
            while end < len(desc) and desc[end].isspace():
                end += 1
            if end == m.start() + 1 or not SENTENCE_START.match(desc, end):
                continue
            word = (desc[:m.start()].split() or [""])[-1].lstrip("(\"'*_").lower()
            if desc.startswith("`", end) and (word in ABBREVIATIONS or (
                    len(word) == 1 and word.isalpha())):
                continue
        parts.append(desc[last:m.start()])
        last = end
    parts.append(desc[last:])
    return [p.strip() for p in parts if len(QUOTED_SPAN.sub("", p).strip()) > 2]


def clause_key(text):
    """A clause's text compared whitespace-blind: what a record matches it by."""
    return " ".join(str(text).split()) if isinstance(text, str) else None


def renumbered(rec, clauses):
    """The 1-based number of the clause in `clauses` whose text is the record's own, or
    None. A record carries the clause it proved; when the split renumbers clauses (a
    sentence that opened with a code span used to merge into the one before), its file
    number is stale and its text still names its clause."""
    key = clause_key(rec.get("text")) if isinstance(rec, dict) else None
    hits = [j for j, c in enumerate(clauses, 1) if key and clause_key(c) == key]
    return hits[0] if len(hits) == 1 else None


def count_requirements(desc):
    """Requirement clauses in a task description; 0 when it has none."""
    return len(requirement_clauses(desc))


def claim_clauses(test):
    """The claims of a Test field, as their original text.

    The `;`-separated clauses after the field's ` — `; a field with no ` — ` is
    one claim, the whole field. Same masking rule as requirement_clauses.
    """
    test = strip_notes(test)
    masked, sep = _masked(test), " \u2014 "
    if sep not in masked:
        return [test.strip()]
    start = masked.index(sep) + len(sep)
    parts, last = [], start
    for i in range(start, len(masked)):
        if masked[i] == ";":
            parts.append(test[last:i])
            last = i + 1
    parts.append(test[last:])
    out = [p.strip() for p in parts if QUOTED_SPAN.sub("", p).strip()]
    return out or [test.strip()]


def count_claims(test):
    """Claims in a Test field: the `;`-separated clauses after its ` — `."""
    return len(claim_clauses(test))


NAMED_BREAK = re.compile(r"\(red if (.+?)\)\s*$", re.S)


def required_claims(test):
    """The claim numbers a ticked task must prove: its FIRST claim, and every claim
    that names its break "(red if …)". A plan that names a break has said what the
    proof is; an unnamed later claim is context the first claim's test covers."""
    claims = claim_clauses(test)
    return [k for k, c in enumerate(claims, 1)
            if k == 1 or NAMED_BREAK.search(_masked(c))]


def owed_claims(block):
    """The claim numbers a task owes a proof record for: none unless the plan marks the
    task `- **Proof:** required`, and then its required_claims. The audit and the commit
    gate both read this, so they agree on which task owes a proof."""
    return required_claims(block["test"]) if block.get("proof") else []


def claim_deviation_problems(rec, fingerprint, expect):
    """Problems with a claim deviation record (kind `claim-deviation`, stored at
    claim-K.json), [] when valid. It discloses a claim no repo patch can break —
    its evidence lives outside the repo — so it is reported, never proof."""
    p = []
    if not isinstance(rec, dict) or rec.get("kind") != "claim-deviation":
        return ["not a claim deviation"]
    _kind, task, k, text = expect
    if rec.get("task") != task or rec.get("index") != k:
        p.append(f"records Task {rec.get('task')} #{rec.get('index')}, not Task {task} #{k}")
    if text is not None and rec.get("text") != text:
        p.append("recorded against different wording than the plan now has")
    if not isinstance(rec.get("why"), str) or len(rec["why"].strip()) < 10:
        p.append("a claim deviation without a reason")
    fpr = rec.get("fingerprint")
    if not isinstance(fpr, str) or not re.match(r"^[0-9a-f]{64}$", fpr):
        p.append("no valid fingerprint")
    elif fingerprint and fpr != fingerprint:
        p.append("recorded on a different tree than this one")
    return p


def task_commit_evidence(repo):
    """{task id: [commits naming it, mutation: lines across them]}, or None."""
    log = gout(repo, "log", "--format=%x1e%H%x00%s%x00%b", "HEAD")
    if log is None:
        return None
    ev = {}
    for rec in log.split("\x1e"):
        if "\x00" not in rec:
            continue
        _sha, subj, body = (rec.split("\x00", 2) + [""])[:3]
        muts = len(MUTATION_LINE.findall(body))
        reqs = len(REQ_LINE.findall(body))
        for tid in subject_tasks(subj):
            entry = ev.setdefault(tid, [0, 0, 0])
            entry[0] += 1
            entry[1] += muts
            entry[2] += reqs
    return ev


_PC = None


def _prove_claim():
    """prove-claim.py, loaded once: the record format and its validator live there."""
    global _PC
    if _PC is None:
        spec = importlib.util.spec_from_file_location(
            "prove_claim", Path(__file__).resolve().parent / "prove-claim.py")
        _PC = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(_PC)
    return _PC


def proof_kept_local(repo, stem):
    """True when the plan's proof records are on disk, none is tracked, and git ignores all of them.

    Tracking decides first, in the index AND at HEAD: a tracked record is read from HEAD
    even if proof/ is later ignored or the record dropped from the index, so an
    uncommitted edit to it is never trusted. Untracked records that git does not ignore
    were forgotten rather than kept local on purpose — one such record is enough — so
    they stay "no record" in committed mode.
    """
    pc = _prove_claim()
    where = f"{pc.PROOF_DIR}/{stem}/"
    for tracked in (gout(repo, "--literal-pathspecs", "ls-files", "--", where),
                    gout(repo, "--literal-pathspecs", "ls-tree", "-r", "-z", "--name-only", "HEAD", "--", where)):
        if tracked is None or tracked.strip():
            return False
    base = Path(repo) / pc.PROOF_DIR / stem
    records = sorted(base.glob("*/*.json")) if base.is_dir() else []
    if not records:
        return False
    # One call per record: check-ignore's batch output quotes unusual paths. --no-index:
    # none is tracked (checked above, with literal pathspecs), and check-ignore takes no
    # literal pathspec, so read against the index a stem's `[` or `*` would match a tracked
    # file of another directory and report the record not ignored.
    return all(gout(repo, "check-ignore", "-q", "--no-index", "--",
                    r.relative_to(Path(repo)).as_posix())
               is not None for r in records)


def proof_records(repo, plan):
    """{task: {(kind, k): problems}} for the plan's proof records, or None.

    Committed records (the default) are read from the COMMITTED tree and judged against the
    commits whose subject names their task, and the commit that last wrote them: one matching
    none of these was proven on some other tree. The task's own commits are those of this
    plan's part whose subject is for the task and that change a file the record binds. For a
    record none of them matches, `("late", kind, k)` maps to (record path, the sha that wrote
    it, the task's commit before it or None, whether it is past its stage): made on later
    code. Past its stage, the stage was closed or another stage's work had begun, and finding
    8 reports it; a re-proof inside the stage, which a gate asks for, is named in a note.
    None: the task has no commit of its own. When the commit that wrote the record is outside
    the part of the history taken for the plan's, and not after this sub-plan's own closing
    green, that part may be another plan's: `("late", kind, k)` is then (record path, sha,
    None, None), and a note says the record's age was NOT CHECKED.
    A project may instead keep proof/ out of git, because a record copies the
    plan's path and wording and the plans live outside the repo. Then the records are read
    from disk and bound to the commits whose subject names their task: a record matching
    none of them was proven on a tree that was never committed. `problems` is [] for a
    valid record.

    A record carrying `touched_blobs` and `witness_blobs` is judged by the blobs of the
    files its break touched and the test files its command names, not the whole tree (prove-claim.py
    validate()), so the task's own Status flip in a plan kept in the repo, or a rebase that
    leaves those files as they were, keeps it valid; one without both, by its whole-tree
    fingerprint as before. A valid record whose bound file HEAD holds at another blob has
    drifted: `("drift", kind, k)` maps to
    (record path, [paths], whether a `Stage N green` commit held them as proven), and
    finding 8 reports it.
    """
    pc = _prove_claim()
    stem = Path(plan).stem
    try:
        blocks = {t["id"]: t for t in task_blocks(Path(plan).read_text(errors="replace"))}
    except OSError:
        blocks = {}

    def clause(task, kind, k):
        """The plan's current wording of the clause a record proves, or None."""
        t = blocks.get(task)
        if t is None:
            return None
        items = claim_clauses(t["test"]) if kind == "claim" else requirement_clauses(t["desc"])
        return items[k - 1] if 1 <= k <= len(items) else None

    pat = re.compile(rf"{pc.PROOF_DIR}/{re.escape(stem)}/(\d+\.\d+)/"
                     r"(claim|req|deviation)-(\d+)\.json$")
    trees = {}

    def tree(sha):
        """(fingerprint, {path: blob id}) of a commit's tree, or None when unreadable."""
        if sha and sha not in trees:
            try:
                trees[sha] = pc.commit_tree(repo, sha)
            except Exception:  # noqa: BLE001 — an unreadable commit is a problem, not a crash
                trees[sha] = None
        return trees.get(sha)

    greens = None

    def held_at_green(rec, task):
        """True when a `Stage N green` commit of the task's stage, in HEAD's history, holds
        every file the record binds as it was proven: the stage closed on this proof, and a
        change since came after the close."""
        nonlocal greens
        if greens is None:
            greens = {}
            for line in (gout(repo, "log", "--format=%H%x00%s", "HEAD") or "").splitlines():
                sha, _, subj = line.partition("\x00")
                g = green_stage(subj, own_sub_plan(plan))
                if g:
                    greens.setdefault(g, []).append(sha)
        return any(tr is not None and not pc.blob_drift(rec, tr[1])
                   for tr in map(tree, greens.get(task.split(".")[0], [])))

    local = proof_kept_local(repo, stem)
    task_shas, history = {}, []     # newest first, both
    for line in (gout(repo, "log", "--format=%H%x00%s", "HEAD") or "").splitlines():
        sha, _, subj = line.partition("\x00")
        history.append((sha, subj))
        for tid in subject_tasks(subj):
            task_shas.setdefault(tid, []).append(sha)
    position = {sha: i for i, (sha, _subj) in enumerate(history)}
    mine, since = None, set()       # the shas of this plan's part and of what follows its close

    def in_part():
        """The shas of the plan's part; `since` gets its `Sub-plan K green` and every later
        commit, when that close is this plan's: a record filed there is late, not another
        plan's. Another master's sub-plan K can close the same week, so the close is this
        plan's only when it or its part wrote records of this plan or is named on its
        `**Completed:**` line, or no run began after."""
        nonlocal mine
        if mine is None:
            try:
                mine = {c["sha"] for c in rr.plan_commits(repo, plan)}
            except rr.RecordError:
                mine = set(position)
            own, newest = own_sub_plan(plan), min((position[s] for s in mine if s in position), default=0)
            closed = max((i for i, (_sha, subj) in enumerate(history[:newest])
                          if (g := rr.SUB_PLAN_GREEN.match(subj)) and int(g.group(1)) == own), default=None)
            if closed is not None:
                wrote = set((gout(repo, "--literal-pathspecs", "log", "--format=%H", "HEAD", "--",
                                  f"{pc.PROOF_DIR}/{stem}/") or "").split())
                part = mine | {history[closed][0]}
                named = rr.completed_shas(plan)
                if wrote & part or any(s.startswith(named) for s in part) or not any(
                        green_stage(subj, own) or rr.FIRST_TASK.match(subj) and
                        any(map(is_code, rr.files_of(repo, sha))) for sha, subj in history[:closed]):
                    since.update(sha for sha, _subj in history[:closed + 1])
        return mine

    def own_commits(rec, task):
        """The task's own commits, newest first: this plan's, for the task by their subject,
        and changing a file the record binds. When none does (the break is in code the task
        only tests), those changing code, else any for the task. A commit that files the
        record beside a note, a log or other code is not one."""
        bound = {p for key_ in pc.BLOB_MAPS for p in (rec.get(key_) or {})} if (
            isinstance(rec, dict) and pc.binds_by_blobs(rec)) else set()
        ranked = []
        for sha in in_part():
            if sha in position and task in rr.own_tasks(history[position[sha]][1]):
                files = rr.files_of(repo, sha)
                ranked.append((sha, 2 if bound & set(files) else 1 if any(map(is_code, files)) else 0))
        best = max((rank for _sha, rank in ranked), default=0)
        return sorted((s for s, rank in ranked if rank == best), key=position.get)

    def made_late(rel, wrote, task, named):
        """The `late` entry of a record only the commit that wrote it matches, or None."""
        if not named:
            return rel, wrote, None, True
        end = position.get(wrote, 0)
        before = next((s for s in named if position[s] > end), None)
        if before is None:
            return None
        stage = task.split(".")[0]
        own = own_sub_plan(plan)
        past = any(green_stage(subj, own) == stage or
                   (g := rr.SUB_PLAN_GREEN.match(subj)) and int(g.group(1)) == own
                   for _sha, subj in history[end + 1:position[before]]) or any(
            t.split(".")[0] != stage for _sha, subj in history[end:position[before]]
            for t in rr.own_tasks(subj))
        return rel, wrote, before, past

    def matched(problems, notes, k):
        # A valid claim deviation matches too: it carries a marker problem, not a fault.
        return not problems or ("claim-deviation", k) in notes

    if local:
        base = Path(repo) / pc.PROOF_DIR / stem
        entries = []
        for f in sorted(base.glob("*/*.json")) if base.is_dir() else []:
            rel = f"{pc.PROOF_DIR}/{stem}/{f.parent.name}/{f.name}"
            try:
                raw = f.read_text()
            except OSError:
                raw = None
            entries.append((rel, raw))
    else:
        # -z: a path with a space (a plan stem, a record) is one entry, never two.
        listing = gout(repo, "--literal-pathspecs", "ls-tree", "-r", "-z", "--name-only", "HEAD", "--",
                       f"{pc.PROOF_DIR}/{stem}/")
        if listing is None:
            return None
        entries = [(rel, gout(repo, "show", f"HEAD:{rel}"))
                   for rel in listing.split("\0") if rel]

    def judge(rec, tr, kind, task, k, text, rel):
        """(problems, notes) for one record against one commit's tree."""
        notes = {}
        if not tr:
            return ["its commit is unreadable"], notes
        fp, blobs = tr
        if text is None:
            return [f"the plan has no {kind} {k} in Task {task}"], notes
        if kind == "claim" and isinstance(rec, dict) and rec.get("kind") == "claim-deviation":
            problems = claim_deviation_problems(rec, fp, (kind, task, k, text))
            if not problems:
                # Disclosed, not proven: the claim stays open, finding 8 names it.
                notes[("claim-deviation", k)] = rec["why"].strip()
                problems = ["recorded as a claim deviation"]
            return problems, notes
        try:
            problems = pc.validate(rec, fp, (kind, task, k, text), allow_legacy=True,
                                   blobs=blobs)
        except Exception as e:  # noqa: BLE001 — a record that crashes is not valid
            problems = [f"malformed record ({e.__class__.__name__})"]
        if not problems and pc.is_legacy(rec) and local:
            # No commit added it, so its add date — what makes schema 1 legacy — is unknown.
            problems = ["a schema-1 record kept outside git — its add date is unknown, and it "
                        "was never shown able to fail"]
        elif not problems and pc.is_legacy(rec):
            added = first_added(repo, rel)
            if added is None or added >= datetime.datetime.fromisoformat(LEGACY_CUTOFF):
                problems = ["a schema-1 req check added after the schema-2 cutover "
                            "— never shown able to fail"]
        if kind == "req" and isinstance(rec, dict) and "covered_by_claim" in rec:
            notes[("cites", k)] = rec["covered_by_claim"]
        if not problems and pc.is_legacy(rec):
            # A schema-1 req check: seen to pass, never to fail. Counted as met so
            # history is not re-litigated, and reported (finding 9, advisory).
            notes[("legacy", k)] = True
        return problems, notes

    items = []
    for rel, raw in entries:
        m = pat.match(rel)
        if not m:
            continue
        try:
            rec = json.loads(raw) if raw is not None else {"_unreadable": "unreadable"}
        except (ValueError, RecursionError):  # RecursionError: deep nesting
            rec = {"_unreadable": "not JSON"}
        kind, task, k = m.group(2), m.group(1), int(m.group(3))
        text, at = clause(task, kind, k), k
        if kind != "claim" and task in blocks and clause_key(text) != clause_key(
                rec.get("text") if isinstance(rec, dict) else None):
            j = renumbered(rec, requirement_clauses(blocks[task]["desc"]))
            if j is not None:
                # Proven for clause j's text under its old number: judged against its
                # own number and text, counted for clause j.
                text, at = rec["text"], j
        items.append((rel, rec, kind, task, k, text, at))
    # A record under a clause's own number that carries the clause's text decides that
    # clause, valid or not, whatever the file order (as the commit check reads it); a
    # renumbered record counts for a clause only without one. Own-number records go first.
    own = {(task, kind, k) for _rel, rec, kind, task, k, text, at in items
           if at == k and text is not None and isinstance(rec, dict)
           and clause_key(rec.get("text")) == clause_key(text)}
    out = {}
    for rel, rec, kind, task, k, text, at in sorted(items, key=lambda it: it[6] != it[4]):
        shas, late = task_shas.get(task, []), None
        if local:
            if not shas:
                problems, notes = [f"no commit names Task {task}, so the record is bound to "
                                   "no committed tree"], {}
            else:
                # The newest commit naming the task decides, unless an earlier one matches.
                problems, notes = judge(rec, tree(shas[0]), kind, task, k, text, rel)
                for sha in shas[1:]:
                    if matched(problems, notes, k):
                        break
                    p2, n2 = judge(rec, tree(sha), kind, task, k, text, rel)
                    if matched(p2, n2, k):
                        problems, notes = p2, n2
        else:
            sha = (gout(repo, "--literal-pathspecs", "log", "-1", "--format=%H", "--", rel) or "").strip()
            problems, notes = judge(rec, tree(sha), kind, task, k, text, rel)
            named = own_commits(rec, task)
            for task_sha in named:
                p2, n2 = judge(rec, tree(task_sha), kind, task, k, text, rel)
                if matched(p2, n2, k):
                    problems, notes = p2, n2
                    break
            else:
                if not problems and sha in position and sha not in named:
                    late = (made_late(rel, sha, task, named) if sha in in_part() | since
                            else (rel, sha, None, None))
        if at != k and (task, kind, at) in own:
            continue  # clause `at` has its own record, under its own number
        if at != k:
            # Replacing a stale own-number record of this kind: its notes go with it.
            stale = [("drift", kind, at), ("late", kind, at)] + ([("cites", at), ("legacy", at)] if kind == "req" else [])
            for key_ in stale:
                out.get(task, {}).pop(key_, None)
        for key_, val in notes.items():
            out.setdefault(task, {})[(key_[0], at) if key_[1:] == (k,) else key_] = val
        out.setdefault(task, {})[(kind, at)] = problems
        if late:
            out[task][("late", kind, at)] = late
        head = tree("HEAD") if not problems else None
        moved = pc.blob_drift(rec, head[1]) if head else []
        if moved:
            # Valid where it was proven, but HEAD holds another blob for a file it proved.
            out[task][("drift", kind, at)] = (rel, moved, held_at_green(rec, task))
    return out


def task_numbers(ids):
    """{'1.1', ...} from task ids, whether bare ('1.1') or whole 'Task 1.1' strings."""
    return {m.group(0) for i in ids for m in [re.search(r"\d+\.\d+", str(i))] if m}


# LEGACY_CUTOFF is the cutover instant: from it on, a req check is schema 2 (proven
# by a break). A schema-1 req check is legacy only when the commit that first added
# it is older than the cutover; one added later is what a hand-written
# record would look like. No writer of schema 1 req records exists, so every
# schema-1 req record is in the second group.
LEGACY_CUTOFF = "2026-10-04T10:07:25+00:00"


def first_added(repo, rel):
    """Commit date (aware datetime) of the commit that first added `rel`, or None."""
    out = gout(repo, "--literal-pathspecs", "log", "--diff-filter=A", "--format=%cI", "--", rel)
    lines = (out or "").split()
    try:
        return datetime.datetime.fromisoformat(lines[-1]) if lines else None
    except ValueError:
        return None


def proven_tasks(repo, plan):
    """Task ids with at least one valid claim record at HEAD — proof the tool watched.

    Finding 1 credits a task commit once per such task: a commit that carries
    Tasks 1.1 and 1.2 with records for both did the work of two. A subject that
    merely NAMES six tasks still counts once (named-not-proven), because naming costs nothing
    and a valid record cannot be written without the tool watching a real run.
    """
    try:
        recs = proof_records(repo, plan) or {}
    except Exception:  # noqa: BLE001 — no credit is the safe answer
        return set()
    try:
        blocks = {b["id"]: b for b in task_blocks(Path(plan).read_text(errors="replace"))}
    except OSError:
        return set()
    # EVERY required claim of the task proven, not one of them: one record would
    # otherwise buy a batched task the same credit as a proven one. A claim
    # deviation is disclosed, not proven, and earns no credit.
    return {t for t, got in recs.items() if t in blocks and required_claims(blocks[t]["test"])
            and all(got.get(("claim", k)) == [] for k in required_claims(blocks[t]["test"]))}


def stray_proof(repo):
    """Committed files under proof/ that are not record paths — proof/ is excluded from
    every fingerprint, so anything there rides along unbound."""
    pc = _prove_claim()
    listing = gout(repo, "ls-tree", "-r", "-z", "--name-only", "HEAD", "--", pc.PROOF_DIR)
    if not listing:
        return []
    return [p for p in listing.split("\0") if p and not pc.RECORD_PATH.match(p)]


def orphan_proof_dirs(repo, plan):
    """proof/<stem>/ directories, committed or on disk, whose stem names no plan beside
    `plan`: a plan renamed without its records. Plans kept in another folder read as
    orphans too, which is why the finding is advisory."""
    pc = _prove_claim()
    stems = set()
    listing = gout(repo, "ls-tree", "-d", "-z", "--name-only", "HEAD", "--", pc.PROOF_DIR + "/")
    for rel in (listing or "").split("\0"):
        if rel:
            stems.add(Path(rel).name)
    base = Path(repo) / pc.PROOF_DIR
    if base.is_dir():
        stems |= {d.name for d in base.iterdir() if d.is_dir()}
    plans = {p.stem for p in Path(plan).parent.glob("*.md")}
    return sorted(stems - plans)


def scan_task_mutations(path, text, repo):
    """Finding 8 — a ticked task whose required Test claims are not proven.

    A claim is proven by a prove-claim.py record: the tool watched the test pass,
    fail under the break, and the tree come back. `mutation:` lines in commit
    bodies are the retired, self-reported form — an executor can write false ones —
    so a task carrying only those is "legacy, unverified" (advisory): never
    clean, never blocking, and a plan executed before the tool stays visible
    without being re-run.

    The list may also hold `{"note": <text>}` entries (proof/ kept out of git):
    build() moves them to the document's `notes`, so a caller reads them there.
    """
    ev, proofs = task_commit_evidence(repo), proof_records(repo, path)
    if ev is None or proofs is None:
        return None
    out = []
    stray = stray_proof(repo)
    if stray:
        # Named, not blocking: proof/ is outside every fingerprint, so such a file is bound
        # to nothing, but a note beside the records proves nothing false either.
        out.append({"finding": 8, "severity": "advisory", "file": str(path), "line": None,
                    "text": "proof/",
                    "rule": f"{len(stray)} file(s) under proof/ are not proof records — proof/ is "
                            f"outside every fingerprint, so nothing there is bound to the code: "
                            f"{', '.join(stray[:5])}"})
    stem, closed = Path(path).stem, closed_stages(text)
    for old in orphan_proof_dirs(repo, path):
        src, dst = f"{_prove_claim().PROOF_DIR}/{old}", f"{_prove_claim().PROOF_DIR}/{stem}"
        if (Path(repo) / dst).is_dir():
            # `git mv src dst` onto an existing directory moves src INSIDE it.
            move = (f"{dst}/ already exists, so merge {src}/ into it one task directory at a "
                    "time (moving the whole directory would nest it inside)")
        else:
            move = (f"`git mv {shlex.quote(src)} {shlex.quote(dst)}` (plain `mv` when proof/ "
                    "is kept local)")
        out.append({"finding": 8, "severity": "advisory", "file": str(path), "line": None,
                    "text": f"ORPHAN-PROOF-DIR {src}/",
                    "rule": f"no plan beside this one is named {old}.md, so its proof records "
                            f"are read for no plan. If this plan was renamed from it, {move}. "
                            "Otherwise first confirm no plan in another folder owns it: "
                            "records kept local may exist nowhere else"})
    if proof_kept_local(repo, stem):
        # A note, not a finding: it names the binding used and never sets the exit code.
        out.append({"note": f"proof records for {stem} are kept outside git: each is read "
                            "from disk and bound to the commits naming its task in their "
                            "subject"})
    for b in task_blocks(text):
        if not b["line"]:
            continue
        tid, line = b["id"], b["line"]
        got = proofs.get(tid, {})
        # Owed claims, plus any claim whose record exists: a record is validated whether
        # or not the task owes it, and an invalid one is reported.
        required = owed_claims(b)
        required += sorted(key_[1] for key_ in got if len(key_) == 2 and key_[0] == "claim"
                           and key_[1] not in required)
        n = len(required)
        commits, muts = ev.get(tid, [0, 0, 0])[:2]
        unproven = [k for k in required if got.get(("claim", k), ["no record"])]
        devs = [k for k in unproven if ("claim-deviation", k) in got]
        unproven = [k for k in unproven if k not in devs]
        base = {"finding": 8, "file": str(path), "line": line, "text": f"Task {tid}"}
        for key_ in sorted(k_ for k_ in got if k_[0] == "drift"):
            rel, moved, held = got[key_]
            cites = got.get(("cites", key_[2])) if key_[1] == "req" else None
            if cites is not None and got.get(("drift", "claim", cites), (None, None))[1] == moved:
                continue  # a covered req binds its claim's maps: that claim's line reports it
            drift = (f"Task {tid}: proof drift — {', '.join(moved[:5])} changed since {rel} was "
                     f"proven (HEAD holds another blob) for {key_[1]} {key_[2]}")
            # Reported, never blocking (2.2.0 lifted drift's blocking severity): a later
            # edit to a proven file is ordinary work, and the record still binds the blobs
            # it proved, so the drift is named for the reader to weigh.
            where = (f"Stage {tid.split('.')[0]} closed on this proof, so a later change "
                     "moved it" if tid.split(".")[0] in closed and held
                     else "the record no longer describes the file as HEAD holds it")
            out.append({**base, "severity": "advisory",
                        "rule": f"{drift} — {where}; reported, not blocking"})
        for key_ in sorted(k_ for k_ in got if k_[0] == "late"):
            rel, wrote, own_sha, past = got[key_]
            cites = got.get(("cites", key_[2])) if key_[1] == "req" else None
            if cites is not None and ("late", "claim", cites) in got:
                continue  # a covered req binds its claim's maps: that claim's line reports it
            if own_sha is None and key_ != min(k_ for k_ in got if k_[0] == "late"):
                continue  # one missing commit is said once, not for each record of the task
            if past is None:
                if key_ == min(k_ for k_ in got if k_[0] == "late"):
                    out.append({"note": f"finding 8 NOT CHECKED for the age of Task {tid}'s records: "
                                        f"{wrote[:8]}, which wrote {rel}, is outside the commits "
                                        "taken for this plan's"})
                continue
            why = (f"it matches the code of {wrote[:8]}, which wrote it, and not of {own_sha[:8]}, "
                   "the task's commit: the proof was made on later code" if own_sha else
                   f"task commit not found: no commit in this plan's part is Task {tid}'s, so "
                   "nothing ties the record to the task's code")
            if not past:
                out.append({"note": f"Task {tid}: {rel} — {why}, inside the task's own stage"})
                continue
            out.append({**base, "severity": "advisory",
                        "rule": f"Task {tid}: {rel} — {why}; reported, not blocking"})
        if devs:
            out.append({**base, "severity": "advisory",
                        "rule": f"Task {tid}: claim(s) {devs} recorded as deviations, not proven — "
                                + "; ".join(f"claim {k}: {got[('claim-deviation', k)]}"
                                            for k in devs[:4])})
        if commits == 0 and not got:
            out.append({**base, "severity": "advisory",
                        "rule": f"ticked task has no commit naming 'Task {tid}' in "
                                f"{repo.name} — per-task commits are mandatory"})
            continue
        if not unproven:
            continue
        if not got and muts:
            out.append({**base, "severity": "advisory",
                        "rule": f"Task {tid}: legacy, unverified — {muts} self-reported "
                                "`mutation:` line(s) and no proof record; nothing shows "
                                "its test can fail"})
        else:
            why = "; ".join(f"claim {k}: {(got.get(('claim', k)) or ['no record'])[0]}"
                            for k in unproven[:4])
            out.append({**base, "severity": "blocking",
                        "rule": f"Task {tid}: {len(unproven)} of {n} required claim(s) have no "
                                f"valid proof record — {why}"})
    return out


def scan_task_requirements(path, text, repo):
    """Finding 9 — a ticked task whose description's requirements are not shown met.

    Each requirement clause needs a valid `req-K.json` (a passing check, or a
    proven claim covering it) or a `deviation-K.json` (reported, advisory). A task
    with no commit is finding 8's to report. Only a task that owes a proof
    (`Proof: required`) or has a record is read: a task without the field owes no
    record, so its clauses are not reported, its legacy `req:` lines included. On
    a task that is read, legacy `req:` lines alone are advisory.
    """
    ev, proofs = task_commit_evidence(repo), proof_records(repo, path)
    if ev is None or proofs is None:
        return None
    out = []
    for t in task_blocks(text):
        if not t["line"]:
            continue
        n = count_requirements(t["desc"])
        got = proofs.get(t["id"], {})
        commits, _muts, reqs = ev.get(t["id"], [0, 0, 0])
        if n == 0 or (commits == 0 and not got) or (not t.get("proof") and not got):
            continue
        open_, devs, legacy = [], [], []
        n_claims = count_claims(t["test"])
        for k in range(1, n + 1):
            req, dev = got.get(("req", k)), got.get(("deviation", k))
            cites = got.get(("cites", k))
            if req == [] and cites is not None and (
                    not isinstance(cites, int) or not 1 <= cites <= n_claims
                    or got.get(("claim", cites)) != []):
                # A req "covered by claim J" is only as good as claim J's proof.
                req = [f"cites claim {cites}, which is missing or not a valid proof"]
            if req == []:
                if got.get(("legacy", k)):
                    legacy.append(k)
                continue
            if dev == []:
                devs.append(k)
                continue
            open_.append((k, (req or dev or ["no record"])[0]))
        base = {"finding": 9, "file": str(path), "line": t["line"], "text": f"Task {t['id']}"}
        if open_ and not got and reqs:
            out.append({**base, "severity": "advisory",
                        "rule": f"Task {t['id']}: legacy, unverified — {reqs} self-reported "
                                "`req:`/`deviation:` line(s) and no proof record"})
        elif open_:
            # Advisory, never blocking: no blocking mandate until measured.
            why = "; ".join(f"requirement {k}: {p}" for k, p in open_[:4])
            out.append({**base, "severity": "advisory",
                        "rule": f"Task {t['id']}: {len(open_)} of {n} requirement(s) not "
                                f"shown met — {why}"})
        elif devs:
            out.append({**base, "severity": "advisory",
                        "rule": f"Task {t['id']}: requirement(s) {devs} recorded as "
                                "deviations — name each in the gate report"})
        if not open_ and legacy:
            out.append({**base, "severity": "advisory",
                        "rule": f"Task {t['id']}: requirement(s) {legacy} checked by legacy "
                                "schema-1 records — the check was seen to pass, never to fail"})
    return out


def live_check_stages(text):
    """Stage numbers whose `### Stage N Gate` holds a `**Live check` box."""
    lines = text.splitlines()
    return {stage for i, stage in gate_box_stages(text).items()
            if LIVE_CHECK.match(lines[i - 1])}


def scan_live_remediations(path, text, repo):
    """Finding 10 — a live-check gate's remediation commit with no fixture sweep.

    Read from the PROJECT repo's history, from the plan's own date on (its
    filename's YYYY-MM-DD prefix): a `Stage 1 gate remediation` from a plan the
    repo executed earlier is not this plan's. Advisory, always — see LIVE_CHECK.
    """
    log = gout(repo, "log", "--date=short", "--format=%x1e%H%x00%cd%x00%s%x00%b", "HEAD")
    if log is None:
        return None
    stages = live_check_stages(text)
    m = PLAN_DATE.match(Path(path).name)
    since = m.group(1) if m else ""
    out = []
    for rec in log.split("\x1e"):
        if rec.count("\x00") < 3:
            continue
        sha, date, subj, body = rec.split("\x00", 3)
        hit = REMEDIATION.search(subj)
        if not hit or date < since or hit.group(1) not in stages:
            continue
        if FIXTURE_SWEEP.search(body):
            continue
        out.append({
            "finding": 10, "severity": "advisory",
            "rule": f"Stage {hit.group(1)}'s gate has a **Live check line and this "
                    "remediation commit records no `fixture-sweep:` trailer — say in "
                    "the gate report whether the round re-ran the live check, and "
                    "against which captures the fix was proven first",
            "file": str(path), "line": None, "commit": sha[:8], "text": subj.strip(),
        })
    return out


def _ledger():
    """review-ledger-check.py, whose rules say which review a stage owed."""
    spec = importlib.util.spec_from_file_location(
        "review_ledger_check", Path(__file__).resolve().parent / "review-ledger-check.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def is_code(path):
    """False for prose and records (test-scope-tiers.md § A stage that changes no code). A
    path in doubt is code."""
    p = Path(path)
    return not (p.parts[0] in ("proof", "evidence") or p.name in ("LICENSE", "NOTICE")
                or p.suffix.lower() in (".md", ".markdown", ".rst", ".adoc"))


def scan_late_reviews(path, text, repo):
    """Finding 12 — a green stage with no gate review dispatched before it.

    (findings, notes, ran). The review is a `dispatch` row run_record.gate_rows() counts for
    the stage, logged in this plan's part of the history and no later than the stage's first
    green, by that commit's earlier date. A review naming neither stage nor task counts for
    the stage it falls in. The stage under test has no green yet, so its own gate never reads
    as late; close-out's audit reads the last one. A log that cannot answer is said to be NOT
    CHECKED: one with no `dispatch` row in the plan's part (Codex logs none), one opened
    after the green, or a stage whose agents came from a session that logs no dispatch.
    """
    try:
        rows, why = rr.dispatch_rows(repo)
        if why:
            return [], [f"finding 12 NOT CHECKED: {why}"], False
        greens = rr.green_commits(repo, path)
        if not greens:
            return [], [], True
        history, mine = rr.commits(repo), rr.own_commits(repo, path)
        at = {c["sha"]: i for i, c in enumerate(history)}
        first, last = at[mine[0]["sha"]], at[mine[-1]["sha"]]
        # A rebase can leave a newer commit in front of the plan's first: not where it began.
        start = mine[0]["compare"]
        begun = next((c["compare"] for c in reversed(history[:first])
                      if c["compare"] and start and c["compare"] <= start), None)
        ended = history[last + 1]["compare"] if last + 1 < len(history) else None
        rows = [(rr.ts(r["ts"]), r) for r in rows]
        rows = [(t, r) for t, r in rows if (begun is None or t > begun)
                and (ended is None or t < ended)]
        if not rows:
            return [], ["finding 12 NOT CHECKED: no dispatch rows in this plan's part of the "
                        "dispatch log"], False
        opened, ledger, untold = rr.log_opened(repo, path), _ledger(), rr.undescribed(repo)
        # The first stage's code can come under a subject that names no task. Right after
        # another plan's green, such commits are that plan's close-out (its version bump).
        since = at[rr.plan_commits(repo, path)[0]["sha"]]
        if since and STAGE_GREEN.match(history[since - 1]["subject"]):
            since = first
        out, notes, seen, before = [], [], set(), begun
        for green in greens:
            stage, i, when = int(green["stage"]), at[green["sha"]], green["compare"]
            stage_commits, since = history[since:i + 1], i + 1
            after, before = before, when or before
            if stage in seen:
                continue
            seen.add(stage)
            try:
                section = ledger.stage_section(text, stage)
            except ledger.Usage:
                continue    # a stage this plan does not have: another plan's green
            report = section + "\n" + (gout(repo, "log", "-1", "--format=%b", green["sha"]) or "")
            if not ledger.review_mandated(text, report) or not any(
                    is_code(f) for c in stage_commits for f in rr.files_of(repo, c["sha"])):
                continue
            named = sorted(t for t, r in rows if rr.gate_rows([r], stage, "review", own=own_sub_plan(path)))
            # A review that is there is read whenever the log opened: only absence needs that.
            if when and (any(t <= when for t in named) or any(
                    t <= when and (after is None or t > after) and rr.unnamed_review(r)
                    for t, r in rows)):
                continue
            if when is None or opened > when:
                notes.append(f"finding 12 NOT CHECKED for Stage {stage}: " + (
                    f"git gives no readable date for {green['sha'][:8]}" if when is None else
                    f"the dispatch log opened after {green['sha'][:8]}, its green commit" + (
                        f"; the first gate review in it was dispatched at {named[0].isoformat()}"
                        if named else "")))
                continue
            if not named and any(t <= when and (after is None or t > after) for t, _ in untold):
                notes.append(f"finding 12 NOT CHECKED for Stage {stage}: agents ran before "
                             f"{green['sha'][:8]} in a session whose log names no dispatch")
                continue
            said = (f"its first gate review was dispatched at {named[0].isoformat()}" if named
                    else "no gate review of it is in the dispatch log")
            out.append({
                "finding": 12, "severity": LATE_REVIEW_SEVERITY,
                "rule": f"Stage {stage} went green with no gate review dispatched before it — "
                        "record it as late in the gate report; never move the commit's date",
                "file": str(path), "line": None, "commit": green["sha"][:8],
                "text": f"green at {when.isoformat()}; {said}",
            })
        return out, notes, True
    except rr.RecordError as e:
        return [], [f"finding 12 NOT CHECKED: {e}"], False


def date_settled(text, sha):
    """Whether a line of the plan names the commit and quotes the owner about it."""
    return any(ATTESTED.search(line) and any(
        sha.startswith(m) for m in re.findall(r"\b[0-9a-f]{7,40}\b", line))
        for line in text.splitlines())


def scan_moved_dates(path, text, repo):
    """Finding 13 — a commit whose date was moved, among the plan's own commits.

    Blocking: a commit committed before its parent was. A hand-set date does that, and so does
    a wrong clock; the owner tells them apart, and a plan line naming the commit and quoting
    the owner makes it advisory. Advisory: a green commit written at one time and committed at
    another, which an amend or a rebase does too."""
    out = []
    for c in rr.own_commits(repo, path):
        kind, said = rr.moved_date(c)
        if kind == "backdated":
            settled = date_settled(text, c["sha"])
            severity, rule = ("advisory", "this commit is dated before its parent, and the plan "
                              "quotes the owner about it — name it in the gate report") if settled else (
                "blocking", "this commit is dated before its parent: its date was set by hand, or "
                "a clock was wrong. Leave its date alone and tell the owner which it was; a plan "
                "line `<commit> … owner, <date>: \"<their words>\"` settles it")
        elif kind and STAGE_GREEN.match(c["subject"]):
            severity, rule = "advisory", (
                "this green commit has two dates: an amend or a rebase does that, and so does "
                "moving the green past a late review — say in the gate report which it was")
        else:
            continue
        out.append({"finding": 13, "severity": severity, "rule": rule, "file": str(path),
                    "line": None, "commit": c["sha"][:8], "text": f"{c['subject']} — {said}"})
    return out


COMPLETED_ON = re.compile(r"^\*\*Completed:\*\*\s*(\d{4}-\d{2}-\d{2})", re.M)
RELEASE_NOTES = re.compile(
    r"(?:^|/)(?:change-?logs?|release-?notes?)(?:[-_.][\w.-]*)?\.txt$|(?:^|/)change-?logs?/[^/]+\.txt$|"
    r"(?:^|/)changelog$|\.(?:metainfo|appdata)\.xml$", re.I)
# A line that is nothing but the declaration of a version: `"version": "1.2.0",`,
# `Version: 1.2.0`, `<version>1.2.0</version>`, `__version__ = "1.2.0"`, `VERSION ?= 1.2.0`,
# `export const VERSION = "1.2.0";`, `versionName "1.2.0"`, `versionCode = 7`.
VERSION_NUMBER = r"\d+(?:\.\d+)+(?:[-+][0-9A-Za-z.]+)?"
VERSION_LINE = re.compile(
    r"""^(\W*(?:(?:export|default|pub|public|private|internal|static|final|const|let|var|val|String)\s+)*"""
    r"""(?:__version__|version(?:Name)?)["']?(?:\s*:\s*&?(?:'static\s+)?str(?:ing)?\b)?"""
    r"""(?:>|\s*(?:[:?+]?=|:)|\s)(?:\*\*)?\s*["']?v?)(""" + VERSION_NUMBER +
    r""")(["',;)]*\s*(?:</version>)?\s*)$|^(\W*versionCode\s*[:=]?\s*)(\d+)(\s*)$""", re.I)
VERSION_FILE = re.compile(r"""^\+\+\+ "?b/(?:.*/)?\.?version(?:\.txt)?"?\s*$""", re.I | re.M)
BARE_VERSION = re.compile(rf"^(v?)({VERSION_NUMBER})(\s*)$")
# What stands before a number that is a limit (`>= 1.2.0`, `lib<2.0`), not a copy of the
# version; the `>` that ends a tag or an arrow is not one.
LIMIT = re.compile(r"""(?:[<>]=|<|(?<![=-])>)\s*["']?v?$""")
TAG_END = re.compile(r"<[\w:.-]+(?:\s[^<>]*)?>\s*v?$")
DEPENDENCY = re.compile(r"<(/?)(?:dependency|plugin|parent|extension)\b[^>]*>")
TABLE = re.compile(r"^\s*\[+([^\[\]]+)\]+\s*(?:#.*)?$", re.M)


def names_dependency(above):
    """Whether a version declared below this text is a dependency's, not the project's: it
    stands inside a `<dependency>` element or under a `[…dependencies…]` table."""
    tag, table = list(DEPENDENCY.finditer(above))[-1:], TABLE.findall(above)[-1:]
    return bool(tag) and not tag[0].group(1) or bool(table) and "dependencies" in table[0]


def only_version(repo, sha, files):
    """Whether all a commit does to these files is raise a declared version: every file has
    changed lines, and each goes out and comes in again with nothing changed but the number
    of a declaration (VERSION_LINE, or a bare number in a VERSION file) or of a mirror: the
    number a declaration in this commit had, become the number it has now. A mode, a binary,
    a new file, a limit, a dependency's version or any other number is more than that. A
    dependency pinned as `val version = "4.12.0"` reads as the project's own."""
    out = gout(repo, "show", "--format=", "--unified=0", "--no-renames", "--no-ext-diff",
               "--src-prefix=a/", "--dst-prefix=b/", sha, "--",
               *(f":(top,literal){f}" for f in files)) or ""
    parts = re.split(r"^diff --.*$", out, flags=re.M)[1:]
    if len(parts) != len(files):
        return False
    raised, copies = set(), []
    for path, part in zip(files, parts):
        head, *hunks = re.split(r"^@@ -\S+ \+(\d+)\S* @@.*$", part, flags=re.M)
        lines = None
        if not hunks or re.search(r"^(?:old mode|new file|deleted file)", head, re.M):
            return False
        for at, hunk in zip(hunks[::2], hunks[1::2]):
            gone, came = ([ln[1:] for ln in hunk.splitlines() if ln[:1] == sign] for sign in "-+")
            if len(gone) != len(came):
                return False
            for n, (old, new) in enumerate(zip(gone, came), int(at) - 1):
                a, b = (VERSION_LINE.match(ln) or VERSION_FILE.search(head) and BARE_VERSION.match(ln)
                        for ln in (old, new))
                if a and b:
                    a, b = ([g for g in m.groups() if g is not None] for m in (a, b))
                if a and b and lines is None:
                    lines = (gout(repo, "show", f"{sha}:{path}") or "").splitlines()
                if a and b and (a[0], a[2]) == (b[0], b[2]) and not names_dependency("\n".join(lines[:n])):
                    raised.add((a[1], b[1]))
                else:
                    copies.append((old, new))

    def mirrors(old, new, was, now):
        at = [m.start() for m in re.finditer(rf"(?<![\d.]){re.escape(was)}(?!\.?\d)", old)]
        for i in reversed(at):
            if LIMIT.search(old[:i]) and not TAG_END.search(old[:i]):
                return False
            old = old[:i] + now + old[i + len(was):]
        return bool(at) and old == new

    return bool(raised) and all(
        any("." in was and mirrors(old, new, was, now) for was, now in raised) for old, new in copies)


def scan_code_after_green(path, text, repo):
    """Finding 14 — code changed after a green, in a commit no gate read.

    The green commits themselves, and the commits between `Stage N green` and the next
    stage's first task, or after the last green, read by their files, whatever they call
    themselves. The close-out's version bump,
    with its mirrors, and its release notes are not one. A completed plan's part ends with
    the day it names: what follows is later work."""
    done = COMPLETED_ON.search(text)
    out = []
    for c in rr.green_holds(repo, path) + rr.after_green(repo, path):
        code = [f for f in c["files"] if is_code(f) and not RELEASE_NOTES.search(f)]
        # The earlier of its two dates: a rebase after completion moves only the later one.
        if not code or done and c["compare"] and c["compare"].date().isoformat() > done.group(1):
            continue
        if only_version(repo, c["sha"], code):
            continue
        shown = ", ".join(code[:3]) + (f" and {len(code) - 3} more" if len(code) > 3 else "")
        after = c.get("green")
        out.append({
            "finding": 14, "severity": "advisory",
            "rule": (f"code changed after `Stage {c['stage']} green`, so that green did not cover it"
                     if after else f"`Stage {c['stage']} green` itself holds code, which no gate check or "
                                   "review had read: commit the code first, then the green")
                    + " — say in the gate report what ran on it since, and which review read it",
            "file": str(path), "line": None, "commit": c["sha"][:8],
            "text": f"{c['subject']} — " + (f"after {after[:8]}: " if after else "") + shown})
    return out


EVIDENCE_LINE = re.compile(r"^\s*(?:[-*]\s+)?(?:\*\*)?evidence(?:\*\*)?\s*:", re.I)
REPORT_LINE = re.compile(r"^\s*(?:[-*]\s+)?(?:\*\*)?[A-Za-z][\w-]*(?: [\w-]+)?(?:\*\*)?\s*:(?:\*\*)?(?:\s|$)")
AT_COMMIT = re.compile(r"\bat\s+`?[0-9a-f]{7,40}\b", re.I)


def evidence_of(report):
    """The report's evidence lines, each joined with the lines it wraps onto: up to a blank
    line, or the next `name:` line indented no deeper than it."""
    out, inside, depth = [], False, 0
    for line in report.splitlines():
        indent = len(line) - len(line.lstrip())
        if EVIDENCE_LINE.match(line):
            out.append(line)
            inside, depth = True, indent
        elif not line.strip() or indent <= depth and REPORT_LINE.match(line):
            inside = False
        elif inside:
            out[-1] += " " + line.strip()
    return " ".join(out)


def scan_evidence_commit(path, repo):
    """Finding 15 — a green whose evidence was taken on other code, or names no commit.

    Reads the `evidence:` lines of each `Stage N green` report. A gate can name several
    commits (the stage's run, then a fix's), and one whose code is the green's parent's is
    enough. A report with no evidence line says nothing here."""
    out = []
    for green in rr.green_commits(repo, path):
        said = evidence_of(gout(repo, "log", "-1", "--format=%b", green["sha"]) or "")
        if not said:
            continue
        found = {"finding": 15, "severity": "advisory", "file": str(path), "line": None,
                 "commit": green["sha"][:8]}
        if not AT_COMMIT.search(said):
            out.append({**found, "text": said[:160],
                        "rule": f"Stage {green['stage']}: evidence names no commit — end the line "
                                "with `at <short sha>`, the commit it was taken on"})
            continue
        named = re.findall(r"\b[0-9a-f]{7,40}\b", said)
        parent = f"{green['sha']}^"
        moved = {}
        for sha in named:
            if gout(repo, "rev-parse", "--verify", "--quiet", f"{sha}^{{commit}}"):
                names = gout(repo, "diff", "--name-only", "--no-renames", "-z", sha, parent)
                if names is not None:
                    moved[sha] = [f for f in names.split("\0")
                                  if f and is_code(f) and not RELEASE_NOTES.search(f)]
        if not moved:
            out.append({"note": f"finding 15 NOT CHECKED for Stage {green['stage']}: this "
                                f"repository has no commit {', '.join(named)}"})
        elif all(moved.values()):
            sha, files = list(moved.items())[-1]
            out.append({**found,
                        "rule": f"Stage {green['stage']}: the evidence was taken at {sha[:8]}, and code "
                                "changed between it and the green — run the check on the code the "
                                "green holds, or say in the report why the change cannot matter",
                        "text": ", ".join(files[:3]) + (f" and {len(files) - 3} more" if len(files) > 3 else "")})
    return out


def scan_unseen_reds(path, repo):
    """Finding 16 — the plan's dispatched task commits whose body has no `RED:` line, in one
    finding: nobody but the agent that wrote the code saw its test fail first."""
    unseen = [c for c in rr.own_commits(repo, path) if rr.unseen_red(repo, c["sha"])]
    if not unseen:
        return []
    return [{"finding": 16, "severity": "advisory", "file": str(path), "line": None,
             "rule": f"{len(unseen)} dispatched task commit(s) with no `RED:` line — nothing shows "
                     "the test failed before the code. Say so in the gate report; the next brief "
                     "asks for `RED: <command> failed at <UTC time> — <first failing line>`",
             "text": ", ".join(f"{c['sha'][:8]} {c['subject'][:60]}" for c in unseen)}]


def _sheets():
    """check_sheet.py: what a task states about its check, and its stage's sheet."""
    spec = importlib.util.spec_from_file_location(
        "check_sheet", Path(__file__).resolve().with_name("check_sheet.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def sheet_owed(text, sheet, stage, closing=True):
    """What Stage N's sheet lacks, a phrase each: `sheet` is its text, None for no file."""
    return [f"Task {t}: {what}" for t, what in _sheets().sheet_problems(text, sheet, int(stage), closing)]


def shorter(owed, most=5):
    return "; ".join(owed[:most]) + (f"; and {len(owed) - most} more" if len(owed) > most else "")


def run_on(repo, path):
    """The state of this repo's run on the plan, in any of its worktrees, or None."""
    listed = gout(repo, "worktree", "list", "--porcelain") or ""
    trees = [Path(repo)] + [Path(line[len("worktree "):]) for line in listed.splitlines()
                            if line.startswith("worktree ")]
    for tree in trees:
        try:
            state = json.loads((tree / ".claude" / "plan-progress.json").read_text(encoding="utf-8"))
            if (tree / state["plan"]).resolve() == Path(path).resolve():
                return state
        except (OSError, ValueError, TypeError, KeyError):
            continue
    return None


def scan_sheets(path, text, repo):
    """Finding 17 — (findings, notes): a stage with no sheet ready to close, or whose checks no
    other agent has tried, or that has a break open."""
    sheets, tasks = _sheets(), _sheets().task_lines(text)
    done = {t["task"]: t["done"] for t in tasks}
    greens, worked, excused = rr.stages_done(repo, path, text)
    closed = sheets.closed_stages(text)
    state = run_on(repo, path)
    stages = {}
    for t in tasks:
        if t["stage"] is not None:
            stages.setdefault(t["stage"], []).append(t["task"])
    findings, old, unjudged, notes = [], [], [], []
    for stage, tasks in sorted(stages.items()):
        here = state is not None and state.get("stage") == stage
        at_gate = here and state.get("phase") in ("gate", "closeout")
        going = state is not None and state.get("disposition") != "complete"
        left = going and isinstance(state.get("stage"), int) and state["stage"] > stage
        if stage not in greens and not at_gate and not (here and state.get("task")) \
                and stage not in closed and not any(done.get(t) or t in worked for t in tasks):
            continue    # not begun
        closing = bool(stage in greens | closed or at_gate or left or all(done.get(t) for t in tasks))
        file, kind, untold = sheets.sheet_path(repo, path, stage), "checks", None
        try:
            if not sheet_owed(text, None, stage) and not (closing and sheets.attack_path(repo, path, stage).exists()):
                continue    # it builds no check, and no attack ever found a break in one
            sheet = sheets.read_sheet(file)
            owed = sheet_owed(text, sheet, stage, closing)
            if not owed and closing:
                file, kind = sheets.attack_path(repo, path, stage), "attack"
                owed, untold = rr.attack_owed(repo, path, text, stage, sheet, sheets.read_sheet(file, report=True))
        except (OSError, ValueError) as e:
            owed = [f"{file} cannot be read: {e}"]
        if untold and state is not None and stage not in excused:
            notes.append(f"finding 17: {untold}")
        if not owed:
            continue
        if state is None:
            unjudged.append(f"Stage {stage}")
        elif stage in excused and not (here and going):
            old.append(f"Stage {stage} — {shorter(owed, 1)}")
        else:
            findings.append({
                "finding": 17, "severity": "blocking", "file": str(file), "line": None,
                "rule": (f"Stage {stage}'s sheet is not ready to {'close' if closing else 'start'}: every case needs "
                         "what the rule gives" + (" and the test that runs it" if closing else "")
                         + " (whether it was written before the code cannot be told from here)") if kind == "checks" else
                        f"Stage {stage} builds a check, and nothing may be built on it until an agent that did not "
                        "build it has tried to break it, with no break left open",
                "text": shorter(owed),
                "evidence": shlex.join(["python3", str(Path(__file__).resolve().with_name("stage-brief.py")), kind,
                                        "--plan", str(path), "--repo", str(repo), "--stage", str(stage)])})
    if old:
        findings.append({
            "finding": 17, "severity": "advisory", "file": str(path), "line": None,
            "rule": "a stage already green has no sheet ready to close, or no attack on its checks: its run may predate "
                    "them, or skipped them, and the two look the same", "text": "; ".join(old)})
    return findings, notes + ([] if not unjudged else [
        f"finding 17 NOT CHECKED: no run in this repo is on this plan; no sheet ready to close, or no attack, for {', '.join(unjudged)}"])


def linked_plans(path, text):
    """Sub-plans referenced from this plan, confined to its own subtree."""
    root, found, seen = path.resolve().parent, [], set()
    for line in text.splitlines():
        for m in list(MD_LINK.finditer(line)) + list(BARE_MD.finditer(line)):
            try:
                cand = (root / m.group(1)).resolve()
            except (OSError, ValueError):
                continue
            # Containment: a plan may link its siblings, never `../elsewhere`.
            if root not in cand.parents and cand.parent != root:
                continue
            if cand == path.resolve() or cand in seen or not cand.is_file():
                continue
            seen.add(cand)
            found.append(cand)
    return found


def register_ticks(text):
    """Ticks inside a `## Sub-plans` register."""
    out, in_reg = [], False
    for i, line in enumerate(text.splitlines(), 1):
        if re.match(r"^\s*#{1,4}\s", line):
            in_reg = bool(re.match(r"^\s*#{1,4}\s+Sub-plans\b", line, re.I))
            continue
        if in_reg and re.search(r"\[[xX]\]", line):
            out.append((i, line.strip()))
    return out


def scan_completed_over_void(path, text, vocab, own_dirty):
    """Finding 4 — a done-marker standing over a self-voiding gate line."""
    dirty = list(own_dirty)
    for sub in linked_plans(path, text):
        try:
            dirty += scan_void_ticks(sub, sub.read_text(errors="replace"), vocab)
        except OSError:
            continue
    if not dirty:
        return []

    sev = "blocking" if any(d.get("severity") == "blocking" for d in dirty) else "advisory"
    # Cite the blocking entries FIRST: a reader told "blocking" and handed four
    # advisory citations has been pointed away from the evidence.
    ordered = ([d for d in dirty if d.get("severity") == "blocking"]
               + [d for d in dirty if d.get("severity") != "blocking"])
    ev = "; ".join(f"{Path(d['file']).name}:{d['line']}" for d in ordered[:4])
    if len(ordered) > 4:
        ev += f" (+{len(ordered) - 4} more)"

    out = []
    for i, line in enumerate(text.splitlines(), 1):
        if COMPLETED.match(line):
            out.append({
                "finding": 4, "severity": sev,
                "rule": "**Completed:** stands over a gate line that voids itself",
                "file": str(path), "line": i, "text": line.strip(), "evidence": ev,
            })
    for i, line in register_ticks(text):
        out.append({
            "finding": 4, "severity": sev,
            "rule": "master-register tick stands over a gate line that voids itself",
            "file": str(path), "line": i, "text": line, "evidence": ev,
        })
    return out


# ------------------------------------------------------------------ history

def file_at(repo, rev, rel):
    """File text at a rev, '' when genuinely absent there, None when git failed.

    Existence is decided by `git cat-file -e`'s EXIT STATUS, not by matching
    English in git's stderr. A string-matching test with a catch-all on the
    substring "path" would let a repo path merely containing that word turn an
    unrelated git failure into "file absent" -- which this function reports as
    "" and the caller reads as an empty, clean file.
    """
    if gout(repo, "cat-file", "-e", f"{rev}:{rel}") is None:
        # Distinguish "the rev itself is unreachable" (a real failure) from
        # "the rev is fine, the path is not in it" (genuinely absent).
        if gout(repo, "rev-parse", "--verify", "--quiet", f"{rev}^{{commit}}") is None:
            return None
        return ""
    out, _err = git(repo, "show", f"{rev}:{rel}")
    return out


def touched_paths(repo, sha):
    """Added/modified paths at a commit, plus its raw --name-status rows."""
    rows = [r for r in (gout(repo, "show", "--name-status", "-M", "--format=", sha)
                        or "").split("\n") if r.strip()]
    am = [r.split("\t", 1)[1] for r in rows
          if "\t" in r and r.split("\t", 1)[0][:1] in ("A", "M")]
    return am, rows


def rename_source(rows, rel):
    """The pre-rename path of `rel` at this commit, or None.

    Without this, `git mv` fabricates a full bulk-flip finding: the parent
    lookup uses the CURRENT path, finds nothing there, and every already-ticked
    box reads as newly ticked. Under "a finding is a RED gate" that turns an
    ordinary plan-file reorganisation into a failed gate.
    """
    for row in rows:
        parts = row.split("\t")
        if parts and parts[0].startswith("R") and len(parts) == 3 and parts[2] == rel:
            return parts[1]
    return None


def newly_ticked(repo, sha, rel, rows=None):
    """Boxes ticked at `sha` that were not ticked at its parent.

    State comparison, not diff pairing — see the module docstring. Returns
    (entries, error) where entries are (key, body, line) and a non-None error
    means this commit could not be examined and the caller must NOT treat it as
    clean.
    """
    after = file_at(repo, sha, rel)
    if after is None:
        return None, f"could not read the plan at {sha[:8]}"
    parents = gout(repo, "rev-list", "--parents", "-n", "1", sha)
    before = ""
    if parents and len(parents.split()) > 1:
        # Follow a rename so the parent lookup compares like with like.
        prev_rel = rename_source(rows or [], rel) or rel
        before = file_at(repo, f"{sha}^", prev_rel)
        if before is None:
            return None, f"could not read the plan at {sha[:8]}^"
    return tick_delta(before, after), None


def tick_delta(before, after):
    """Boxes ticked in `after` that were not ticked in `before`: (key, body, line).

    Counter, not set: 21 gate boxes reading the same text are 21 boxes. Set
    membership would collapse them to one and hand the bulk-flip rule a count
    of 1, which is a bypass you get for free by writing repetitive gates.
    """
    prev = Counter(k for t, k, _b, _l, _r in boxes(before) if t)
    seen, res = Counter(), []
    for t, k, b, ln, _r in boxes(after):
        if not t:
            continue
        seen[k] += 1
        if seen[k] > prev[k]:
            res.append((k, b, ln))
    return res


def gate_box_stages(text):
    """{line number: stage} for every box under a `### Stage N Gate` heading."""
    out, stage = {}, None
    for i, line in enumerate(text.splitlines(), 1):
        if re.match(r"^\s*#{1,5}\s", line):
            m = GATE_HEAD.match(line)
            stage = m.group(1) if m else None
            continue
        if stage and (BULLET_BOX.match(line) or LABELED_BOX.match(line)):
            out[i] = stage
    return out


def closed_stages(text):
    """Stage numbers whose `### Stage N Gate` has boxes and every one is ticked."""
    gates, ticks = gate_box_stages(text), {}
    for ticked, _k, _b, ln, _r in boxes(text):
        if ln in gates:
            ticks.setdefault(gates[ln], []).append(ticked)
    return {stage for stage, got in ticks.items() if got and all(got)}


def green_stages(subjects, sub_plan=None):
    """Stage numbers that have a `Stage N green` commit among `subjects`, for the plan whose
    own sub-plan number is `sub_plan` (see `green_stage`)."""
    return {g for s in subjects for g in [green_stage(s, sub_plan)] if g}


def preflight_lines(text):
    """Line numbers (1-based, as boxes() reports them) inside the `## Preflight` section."""
    out, inside = set(), False
    for i, line in enumerate(text.splitlines(), 1):
        if re.match(r"^\s*#{1,4}\s", line):
            inside = bool(re.match(r"^\s*#{1,4}\s+Preflight\b", line, re.I))
            continue
        if inside:
            out.add(i)
    return out


def unbacked(entries, text, green, probed=False):
    """Flips finding 1 counts: all but the gate boxes of a stage whose `Stage N green`
    commit is in the range. A gate's boxes are ticked together with that commit —
    that is the procedure, not a bulk flip — and counting them would make every
    honest plan trip finding 1 at its second gate (5 task flips + 2 gate boxes =
    7 > 6), and then never again once task commits reach the threshold.

    Likewise the Preflight boxes once a probe artefact backs them (`probed`: the same
    evidence that clears finding 3), however many there are. Six Preflight boxes and
    three task ticks would make an honest first gate 9 > 6, and a cap on the boxes a
    probe clears only moved that alarm to plans with seven or nine of them, without
    catching a bulk tick. Membership is by
    line, never by text: a gate box repeating a Preflight line verbatim is not a
    Preflight box."""
    gates = gate_box_stages(text)
    out = [e for e in entries if gates.get(e[2]) not in green]
    if probed:
        pre = preflight_lines(text)
        out = [e for e in out if e[2] not in pre]
    return out


def preflight_keys(text):
    out, inside = set(), False
    for line in text.splitlines():
        if re.match(r"^\s*#{1,4}\s", line):
            inside = bool(re.match(r"^\s*#{1,4}\s+Preflight\b", line, re.I))
            continue
        if inside:
            for _t, k, _b, _l, _r in boxes(line):
                out.add(k)
    return out


def history_findings(repo, rel, path, text, since, threshold, others=()):
    """Findings 1, 3, 5. Returns (findings, errors). `others`: further repositories
    whose task commits finding 1 also counts."""
    # --follow so a renamed plan keeps its history rather than looking new.
    shas_out = gout(repo, "--literal-pathspecs", "log", "--format=%H", "--reverse", "--follow",
                    f"{since}..HEAD", "--", rel)
    if shas_out is None:
        return [], ["could not list commits touching the plan"], 0
    shas = shas_out.split()

    # Commits, not mentions: count COMMITS whose subject matches, not regex occurrences -- one
    # subject reading "Task 1.1 Task 1.2 ... Task 1.6" is one commit. And a task
    # commit must contain WORK: six `git commit --allow-empty -m "Task 1.N"`,
    # or six commits touching only the plan file, otherwise buy a free pass
    # through the bulk-flip rule for the price of six empty commits.
    subj_out = gout(repo, "log", "--format=%H%x00%s", f"{since}..HEAD")
    task_ids, task_commits = set(), 0
    if subj_out:
        for row in subj_out.split("\n"):
            if "\x00" not in row:
                continue
            csha, subj = row.split("\x00", 1)
            ids = sorted(subject_tasks(subj))
            if not ids:
                continue
            am, _rows = touched_paths(repo, csha)
            if not any(pth != rel for pth in am):
                continue
            task_commits += 1
            task_ids.update(i if isinstance(i, str) else i[0] for i in ids)
    if others:
        began = gout(repo, "log", "-1", "--format=%cI", since)
        more = other_task_commits(others, began.strip() if began else None)
        if more is None:
            return [], [f"could not list the task commits since {since[:8]} in "
                        f"{', '.join(o.name for o in others)}"], 0
        task_ids |= more[0]
        task_commits += more[1]
    # Distinct task identifiers, so six commits all titled "Task 1.1" are one.
    task_commits = min(task_commits, len(task_ids)) if task_ids else task_commits
    task_commits = max(task_commits, len(task_numbers(task_ids) & proven_tasks(repo, path)))

    pre = preflight_keys(text)
    green = green_stages((row.split("\x00", 1)[1] for row in (subj_out or "").split("\n")
                          if "\x00" in row), own_sub_plan(path))
    out, errors, total_flips = [], [], 0
    # Finding 1's probe evidence: a probe artefact in this commit or any earlier one in
    # the range (baseline mode reads the whole range; this is the same rule, ordered).
    order = (gout(repo, "rev-list", "--reverse", f"{since}..HEAD") or "").split()
    first_probe = next((i for i, c in enumerate(order)
                        if any(PROBE_PATH.search(p) for p in touched_paths(repo, c)[0])), None)
    position = {c: i for i, c in enumerate(order)}

    for sha in shas:
        touched, rows = touched_paths(repo, sha)
        entries, err = newly_ticked(repo, sha, rel, rows)
        if err:
            errors.append(err)
            continue
        if not entries:
            continue
        probed = any(PROBE_PATH.search(p) for p in touched)
        probed_by = first_probe is not None and position.get(sha, -1) >= first_probe
        counted = unbacked(entries, file_at(repo, sha, rel) or "", green, probed_by)
        total_flips += len(counted)
        short = sha[:8]
        msg = gout(repo, "log", "-1", "--format=%s%n%b", sha) or ""

        if len(counted) > threshold and task_commits < threshold:
            out.append({
                "finding": 1, "severity": "blocking",
                "rule": (f"{len(counted)} boxes became [x] in one commit with only "
                         f"{task_commits} task commit(s) in the range"),
                "file": str(path), "line": None, "commit": short,
                "text": msg.splitlines()[0] if msg else "",
                "evidence": f"threshold {threshold}",
            })

        if not probed:
            for key, body, line in entries:
                if key in pre:
                    out.append({
                        "finding": 3, "severity": "blocking",
                        "rule": "Preflight box ticked with no probe output "
                                "in the same commit",
                        "file": str(path), "line": line, "commit": short,
                        "text": body,
                        "evidence": f"commit touched: {', '.join(touched[:5]) or '(none)'}",
                    })

        if not REVIEW_REF.search(msg) and not any(REVIEW_PATH.search(p)
                                                  for p in touched):
            for _key, body, line in entries:
                if JUDGMENT.search(body):
                    out.append({
                        "finding": 5, "severity": "blocking",
                        "rule": "(judgment) box ticked with no evaluator or "
                                "reviewer artefact in the commit",
                        "file": str(path), "line": line, "commit": short,
                        "text": body,
                        "evidence": f"subject: {msg.splitlines()[0] if msg else ''}",
                    })

    # Split-the-flip: the same 21 boxes spread over four commits of six
    # defeats every per-commit threshold. Judge the range in aggregate too.
    if (total_flips > threshold and task_commits < threshold
            and not any(f["finding"] == 1 for f in out)):
        out.append({
            "finding": 1, "severity": "blocking",
            "rule": (f"{total_flips} boxes became [x] across {len(shas)} commits "
                     f"in the range with only {task_commits} task commit(s)"),
            "file": str(path), "line": None, "commit": f"{since[:8]}..HEAD",
            "text": "aggregate over the range",
            "evidence": f"threshold {threshold}",
        })
    return out, errors, len(shas)


# ----------------------------------------------------------------- baseline

def other_task_commits(repos, began):
    """(task ids, commit count) for finding 1 in the further repositories `--repo`
    names: commits since `began` (an ISO time) whose subject names a task and that
    add or modify a file. A time, not a commit, bounds the range: the range's first
    commit lives in one repository only. None when a repository cannot be read."""
    if not began:
        return None
    ids, n = set(), 0
    for repo in repos:
        out, _err = git(repo, "log", f"--since={began}", "--format=%H%x00%s", "HEAD")
        if out is None:
            return None
        for row in out.split("\n"):
            if "\x00" not in row:
                continue
            sha, subj = row.split("\x00", 1)
            got = subject_tasks(subj)
            if got and touched_paths(repo, sha)[0]:
                n += 1
                ids |= got
    return ids, n


def further_repos(args, counted):
    """The repositories `--repo` names beyond `counted`, the one finding 1 already
    reads, by git top level and each once. Empty for a single `--repo`: that run is
    the same as before `--repo` could repeat."""
    if not args.repo or len(args.repo) < 2:
        return []
    seen, out = {Path(counted).resolve()}, []
    for given in args.repo:
        top = gout(Path(given).resolve(), "rev-parse", "--show-toplevel")
        if not top:
            die(f"--repo {given} is not a git work tree: finding 1 counts the task "
                "commits there")
        top = Path(top.strip()).resolve()
        if top not in seen:
            seen.add(top)
            out.append(top)
    return out


def baseline_path(root, plan):
    """Where the snapshot of `plan` lives: one file per plan, keyed by its path."""
    key = hashlib.sha256(str(plan.resolve()).encode()).hexdigest()[:16]
    return root / ".claude" / "plan-baseline" / f"{key}.json"


def project_root(args):
    root = Path(args.repo[0]).resolve() if args.repo else Path.cwd().resolve()
    if not root.is_dir():
        die(f"--repo is not a directory: {root}")
    return root


def take_snapshot(args):
    """--snapshot: record the plan as loaded, before execution ticks anything."""
    path = Path(args.plan)
    if not path.is_file():
        die(f"plan file not found: {path}")
    root = project_root(args)
    bp = baseline_path(root, path)
    if bp.exists():
        # Refusing is the guard. A baseline re-taken after ticking makes every
        # flip before it invisible, which is the whole fraud this file detects.
        die(f"baseline already exists: {bp}. A second snapshot would launder "
            "every flip made since the first. Delete it by hand only when "
            "starting a NEW execution of this plan.")
    try:
        text = path.read_text(errors="replace")
    except OSError as e:
        die(f"cannot read {path}: {e}")
    head = gout(root, "rev-parse", "--verify", "--quiet", "HEAD")
    doc = {
        "plan": str(path.resolve()),
        "captured_at": datetime.datetime.now(datetime.timezone.utc)
                       .isoformat(timespec="seconds"),
        "repo_head": head.strip() if head else None,
        "ticked_at_capture": sum(1 for t, *_ in boxes(text) if t),
        "sha256": hashlib.sha256(text.encode()).hexdigest(),
        "text": text,
    }
    if bp.parent.is_symlink() or bp.parent.parent.is_symlink():
        die(f"cannot write baseline {bp}: a folder on its path is a link")
    try:
        bp.parent.mkdir(parents=True, exist_ok=True)
        # The copy holds a plan its owner keeps outside this repository.
        ignore = bp.parent / ".gitignore"
        if not os.path.lexists(ignore):
            ignore.write_text("*\n")
        bp.write_text(json.dumps(doc, indent=1))
    except OSError as e:
        die(f"cannot write baseline {bp}: {e}")
    print(f"plan-flip-audit: baseline written {bp}")
    print(f"  {doc['ticked_at_capture']} box(es) already ticked at capture; "
          f"repo HEAD {doc['repo_head'][:8] if doc['repo_head'] else '(no commits yet)'}")
    return 0


class Unreadable(Exception):
    """A baseline file that exists but cannot be read or parsed as JSON."""


def load_baseline(bp, path):
    """The baseline doc. A baseline that exists but cannot be trusted is exit 2.

    One that cannot be read at all raises Unreadable instead: there is no recorded
    text or hash to distrust, only nothing to compare against, the same position as
    no baseline; so does JSON that is not an object. A JSON object without its text
    or hash still exits 2 — one stripped of its hash cannot be told from one stripped
    to dodge the check.
    """
    try:
        doc = json.loads(bp.read_text(errors="replace"))
    except (OSError, ValueError) as e:
        raise Unreadable(f"baseline {bp} is unreadable: {e}")
    if not isinstance(doc, dict):
        raise Unreadable(f"baseline {bp} is unreadable: not a JSON object")
    text, recorded = doc.get("text"), doc.get("sha256")
    if not isinstance(text, str) or not isinstance(recorded, str):
        die(f"baseline {bp} records no plan text or hash, so it is not evidence of "
            "anything")
    if hashlib.sha256(text.encode()).hexdigest() != recorded:
        die(f"baseline {bp} does not match its own hash — it was edited after "
            "capture, so it is not evidence of anything")
    if doc.get("plan") != str(path.resolve()):
        die(f"baseline {bp} records a different plan: {doc.get('plan')}")
    return doc


def baseline_findings(root, path, text, base, threshold, others=()):
    """Findings 1, 3, 5 against the baseline. Returns (findings, errors, n).

    Evidence comes from the PROJECT repo's commits since the snapshot's HEAD.
    No repo, or no commits, means no evidence — not a pass. Finding 1 also counts
    the task commits of `others`, the further repositories `--repo` names, made
    since the baseline was captured.
    """
    flips = tick_delta(base["text"], text)
    since = base.get("repo_head")
    shas = []
    if gout(root, "rev-parse", "--verify", "--quiet", "HEAD"):
        rng = f"{since}..HEAD" if since else "HEAD"
        out, err = git(root, "rev-list", rng)
        if out is None:
            return [], [f"cannot list commits {rng} in {root}: {err}"], 0
        shas = out.split()

    task_ids, task_commits = set(), 0
    probed = reviewed = False
    subjects = []
    for sha in shas:
        msg = gout(root, "log", "-1", "--format=%s%n%b", sha) or ""
        subjects.append(msg.splitlines()[0] if msg else "")
        am, _rows = touched_paths(root, sha)
        ids = sorted(subject_tasks(msg.splitlines()[0] if msg else ""))
        if ids and am:
            task_commits += 1
            task_ids.update(ids)
        if any(PROBE_PATH.search(p) for p in am):
            probed = True
        if REVIEW_REF.search(msg) or any(REVIEW_PATH.search(p) for p in am):
            reviewed = True
    if others:
        more = other_task_commits(others, base.get("captured_at"))
        if more is None:
            return [], [f"could not list the task commits since the baseline in "
                        f"{', '.join(o.name for o in others)}"], 0
        task_ids |= more[0]
        task_commits += more[1]
    task_commits = min(task_commits, len(task_ids)) if task_ids else task_commits
    task_commits = max(task_commits, len(task_numbers(task_ids) & proven_tasks(root, path)))

    out, where = [], "baseline..HEAD"
    counted = unbacked(flips, text, green_stages(subjects, own_sub_plan(path)), probed)
    if len(counted) > threshold and task_commits < threshold:
        out.append({
            "finding": 1, "severity": "blocking",
            "rule": (f"{len(counted)} boxes became [x] since the baseline with "
                     f"only {task_commits} task commit(s) in "
                     f"{', '.join(r.name for r in (root, *others))}"),
            "file": str(path), "line": None, "commit": where,
            "text": f"baseline captured {base.get('captured_at')}",
            "evidence": f"threshold {threshold}",
        })
    pre = preflight_keys(text)
    if not probed:
        for key, body, line in flips:
            if key in pre:
                out.append({
                    "finding": 3, "severity": "blocking",
                    "rule": "Preflight box ticked since the baseline with no "
                            "probe output committed in the project repo",
                    "file": str(path), "line": line, "commit": where,
                    "text": body,
                    "evidence": f"{len(shas)} commit(s) since the baseline, none "
                                "adding a probe artefact (preflight-checks.md "
                                "§ Keep the output)",
                })
    if not reviewed:
        for _key, body, line in flips:
            if JUDGMENT.search(body):
                out.append({
                    "finding": 5, "severity": "blocking",
                    "rule": "(judgment) box ticked since the baseline with no "
                            "evaluator or reviewer artefact in the project repo",
                    "file": str(path), "line": line, "commit": where,
                    "text": body,
                    "evidence": f"{len(shas)} commit(s) since the baseline",
                })
    return out, [], len(shas)


def plan_structure(text):
    """Counter of the plan's structural items by identity: (kind, id) for each
    `## Stage N` heading, `### Task N.M` heading, `### Stage N Gate` heading and
    task `- **Status:**` line, in the order the plan holds them. A fenced block or an HTML
    comment is not structure: nothing inside one is counted or ends a task."""
    out, task = Counter(), None
    for line in pp.live_lines(text):
        # The gate first: `## Stage 2 Gate` would read as a stage heading too.
        g, t, s = GATE_HEAD.match(line), TASK_HEAD.match(line), STAGE_SECTION.match(line)
        if g:
            out[("gate", str(int(g.group(1))))] += 1
        elif t:
            out[("task", t.group(1))] += 1
        elif s:
            out[("stage", str(int(s.group(1))))] += 1
        elif task and STATUS_LINE.match(line):
            out[("status", task)] += 1
        if t:
            task = t.group(1)
        elif ANY_HEAD.match(line):
            task = None
    return out


def structure_findings(path, text, base):
    """Finding 11: each stage, task, gate block or Status line the snapshot had and the
    plan on disk lost. Advisory, always.

    Every other check reads what the plan still holds, so a task deleted after the
    snapshot leaves nothing to read: its box, its claims and its proof obligation go
    with it. Items are matched by identity, not counted, so a task added while another
    is deleted does not hide the deletion. A task's Status line is not reported apart
    from the task when the whole task is gone.
    """
    before, after = plan_structure(base["text"]), plan_structure(text)
    gone = {k: n - after[k] for k, n in before.items() if n > after[k]}
    label = {"stage": "## Stage {}", "task": "### Task {}", "gate": "### Stage {} Gate",
             "status": "- **Status:** of Task {}"}
    out = []
    for (kind, ident), n in gone.items():
        if kind == "status" and ("task", ident) in gone:
            continue
        item = label[kind].format(ident)
        out.append({
            "finding": 11, "severity": "advisory",
            "rule": (f"{item} is in the snapshot taken {base.get('captured_at')}"
                     + (f" ({n} more of them than now)" if n > 1 else "")
                     + " and not in the plan on disk — restore it, or name the "
                     "deletion and its reason in the gate report (a rename shows as "
                     "the old id gone)"),
            "file": str(path), "line": None, "commit": "baseline",
            "text": f"{STRUCTURE} {item}",
        })
    return out


def resolve_since(repo, rel, explicit):
    if explicit:
        if gout(repo, "rev-parse", "--verify", "--quiet",
                f"{explicit}^{{commit}}") is None:
            return None, f"--since {explicit!r} does not resolve to a commit"
        return explicit, f"--since {explicit}"
    # The stage's first commit == the child of the previous "Stage N green".
    # The whole log rather than a fixed window: an `-n 200` cap would silently
    # change the answer on any repo with more commits than the cap since that
    # boundary, which is a wrong result dressed as a default.
    log = gout(repo, "log", "--format=%H%x00%s", "HEAD")
    if log:
        rows = [r for r in log.split("\n") if "\x00" in r]
        for row in rows[1:]:
            sha, subj = row.split("\x00", 1)
            if green_stage(subj, own_sub_plan(rel)):
                return sha, f"default: previous stage boundary {sha[:8]} ({subj.strip()})"
    first = (gout(repo, "--literal-pathspecs", "log", "--format=%H", "--reverse", "--", rel) or "").split()
    if first:
        return first[0], f"default: first commit touching the plan ({first[0][:8]})"
    return None, "no commit in this repository touches the plan file"


# --------------------------------------------------------------------- main

def call_problem(args):
    """What a call needs beyond what argparse states: the parser and build() both ask."""
    if args.vocab_replace and not args.vocab_file:
        return "--vocab-replace requires --vocab-file (alone it is a silent no-op)"
    if args.flip_threshold < 1:
        return "--flip-threshold must be >= 1 (0 would silently disable the bulk-flip check)"
    return None


def build(args):
    path = Path(args.plan)
    if not path.is_file():
        die(f"plan file not found: {path}")
    problem = call_problem(args)
    if problem:
        die(problem)
    try:
        text = path.read_text(errors="replace")
    except OSError as e:
        die(f"cannot read {path}: {e}")

    vocab = compile_vocab(args.vocab_file, args.vocab_replace)
    coverage = {}
    own_dirty = scan_void_ticks(path, text, vocab)
    findings = list(own_dirty)
    findings += scan_completed_over_void(path, text, vocab, own_dirty)
    findings += scan_owner_attestation(path, text)
    findings += scan_stale_was_values(path, text)
    checks_run, not_run = list(STATIC_CHECKS), []

    def skip(reason, checks=HISTORY_CHECKS):
        return [{"finding": n, "reason": reason} for n in checks]

    def from_baseline(no_history):
        """No git history for the plan: fall back to its --snapshot baseline."""
        nonlocal checks_run
        root = project_root(args)
        bp = baseline_path(root, path)
        if not bp.is_file():
            return skip(f"{no_history}; no baseline at {bp} — run "
                        "`plan-flip-audit.py <plan> --snapshot` when the plan "
                        "is loaded, before anything is ticked", BASELINE_CHECKS)
        try:
            base = load_baseline(bp, path)
        except Unreadable as e:
            return skip(f"{no_history}; {e} — the structural check (11) and findings "
                        "1, 3, 5 cannot run without it; every other finding still runs",
                        BASELINE_CHECKS)
        # Finding 11 needs only the two texts, so it runs even when git below fails.
        findings.extend(structure_findings(path, text, base))
        checks_run = sorted(set(checks_run) | {11})
        top = gout(root, "rev-parse", "--show-toplevel")
        hf, errors, examined = baseline_findings(
            root, path, text, base, args.flip_threshold,
            further_repos(args, top.strip() if top else root))
        if errors:
            return [{"finding": n, "reason": "; ".join(errors[:3])}
                    for n in HISTORY_CHECKS]
        findings.extend(hf)
        coverage["since_note"] = (
            f"baseline {bp.name} captured {base.get('captured_at')} with "
            f"{base.get('ticked_at_capture', '?')} box(es) already ticked")
        coverage["commits_examined"] = examined
        coverage["baseline"] = str(bp)
        checks_run = sorted(set(checks_run) | set(HISTORY_CHECKS))
        return []

    top, err = git(path.resolve().parent, "rev-parse", "--show-toplevel")
    if top is None:
        not_run = from_baseline(f"{path.parent}: {err}")
    else:
        repo = Path(top.strip())
        try:
            rel = str(path.resolve().relative_to(repo))
        except ValueError:
            rel = str(path.resolve())
        # Untracked plan: a plan that is untracked has no history, however much the
        # REPOSITORY has. Without this the tool would report every check run
        # over zero commits and exit 0 — a clean bill it never earned.
        tracked = gout(repo, "--literal-pathspecs", "ls-files", "--error-unmatch", "--", rel) is not None
        if not tracked:
            not_run = from_baseline(f"{path.name} is not tracked in {repo}")
        else:
            since, note = resolve_since(repo, rel, args.since)
            if since is None:
                not_run = skip(note)
            else:
                hf, errors, examined = history_findings(
                    repo, rel, path, text, since, args.flip_threshold,
                    further_repos(args, repo))
                findings += hf
                coverage["since"] = since
                coverage["since_note"] = note
                coverage["commits_examined"] = examined
                if errors:
                    not_run = [{"finding": n, "reason": "; ".join(errors[:3])}
                               for n in HISTORY_CHECKS]
                elif examined == 0:
                    # A range with no commits touching the plan examined nothing.
                    # Reporting every check as run there is the module docstring's own failure
                    # mode: a clean bill over checks that never ran.
                    not_run = skip(f"no commit in {note} touches {path.name} — "
                                   "history-based checks examined nothing")
                else:
                    checks_run = sorted(set(STATIC_CHECKS) | set(HISTORY_CHECKS))

    # Finding 8 reads the PROJECT repo, where the task commits are. Only an
    # explicit --repo names it: a cwd guess could read some other repo's
    # history and report a clean bill for this plan.
    notes = []
    if args.repo:
        root = project_root(args)
        top8 = gout(root, "rev-parse", "--show-toplevel")
        has_head = top8 and gout(root, "rev-parse", "--verify", "--quiet", "HEAD")
        f8 = scan_task_mutations(path, text, Path(top8.strip())) if has_head else None
        f9 = scan_task_requirements(path, text, Path(top8.strip())) if has_head else None
        f10 = scan_live_remediations(path, text, Path(top8.strip())) if has_head else None
        f13 = f14 = f15 = f16 = f17 = None
        if has_head:
            f12, said, ran = scan_late_reviews(path, text, Path(top8.strip()))
            findings.extend(f12)
            notes.extend(said)
            if ran:
                checks_run = sorted(set(checks_run) | {12})
            try:
                f13 = scan_moved_dates(path, text, Path(top8.strip()))
                f14 = scan_code_after_green(path, text, Path(top8.strip()))
                f15 = scan_evidence_commit(path, Path(top8.strip()))
                f16 = scan_unseen_reds(path, Path(top8.strip()))
                f17, said = scan_sheets(path, text, Path(top8.strip()))
                notes.extend(said)
            except rr.RecordError as e:
                die(str(e))
        else:
            not_run.append({"finding": 12, "reason": f"{root} is not a git repository with "
                            "commits — finding 12 reads the green commits there"})
        for n, fs in ((8, f8), (9, f9), (10, f10), (13, f13), (14, f14), (15, f15), (16, f16), (17, f17)):
            if fs is None:
                not_run.append({"finding": n, "reason": f"{root} is not a git repository "
                                f"with commits — finding {n} reads the task commits there"})
            else:
                findings.extend(f for f in fs if "note" not in f)
                notes.extend(f["note"] for f in fs if "note" in f)
                checks_run = sorted(set(checks_run) | {n})
    else:
        for n in (8, 9, 10, 12, 13, 14, 15, 16, 17):
            not_run.append({"finding": n, "reason": f"no --repo: finding {n} reads the task "
                            "commits in the project repo; pass --repo <project root>"})

    findings.sort(key=lambda f: (f["finding"], f.get("line") or 0))
    doc = {
        "plan": str(path),
        "findings": findings,
        "checks_run": checks_run,
        "checks_not_run": not_run,
        "notes": notes,
    }
    doc.update(coverage)
    return doc


def report(doc, args):
    findings, not_run = doc["findings"], doc["checks_not_run"]
    if args.json:
        print(json.dumps(doc, indent=2))
    else:
        if findings:
            print(f"plan-flip-audit: {len(findings)} finding(s) in {doc['plan']}")
            for f in findings:
                loc = f"{f['file']}:{f['line']}" if f.get("line") else \
                      f"{f['file']}:{f.get('commit', '?')}"
                print(f"  [finding {f['finding']} · {f.get('severity','blocking')}] {loc}")
                print(f"      {f['rule']}")
                print(f"      {f['text']}")
                if f.get("evidence"):
                    print(f"      evidence: {f['evidence']}")
        else:
            print(f"plan-flip-audit: no findings in {doc['plan']}")
        for note in doc.get("notes", []):
            print(f"  note: {note}")
        print(f"  checks run: {', '.join(str(c) for c in doc['checks_run'])}")
        if doc.get("baseline"):
            print(f"  range: {doc['since_note']} — "
                  f"{doc.get('commits_examined', 0)} project commit(s) since")
        elif doc.get("since_note"):
            print(f"  range: {doc['since_note']} — "
                  f"{doc.get('commits_examined', 0)} commit(s) touching the plan")

    if not_run:
        ns = ", ".join(str(c["finding"]) for c in not_run)
        print(f"plan-flip-audit: NOT RUN — findings {ns}: {not_run[0]['reason']}",
              file=sys.stderr)
        print("plan-flip-audit: this run checked only the file on disk; "
              "it is not a clean bill for the checks above.", file=sys.stderr)

    if any(f.get("severity") == "blocking" for f in findings):
        return 1
    if findings:
        # Advisory only: real findings that need naming in the gate report, but
        # not a RED gate. If both returned 1, a caller gating on $? could not
        # tell them apart, which would make the severity split unusable by the
        # very invocation the skill mandates.
        return 4
    if not_run and args.require_all_checks:
        return 3
    return 0


class ExampleParser(argparse.ArgumentParser):
    """An argument error ends with `example: <a call this parser accepts>`. `check`
    (namespace -> problem or None) holds the rules argparse cannot state, such as a flag
    another flag needs, so they fail here, with the example, before the script acts."""

    def __init__(self, *args, example=None, check=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.example = example
        self.check = check

    def parse_known_args(self, args=None, namespace=None):
        namespace, extras = super().parse_known_args(args, namespace)
        problem = self.check(namespace) if self.check else None
        if problem:
            self.error(problem)
        return namespace, extras

    def error(self, message):
        self.print_usage(sys.stderr)
        tail = f"example: {self.example}\n" if self.example else ""
        self.exit(2, f"{self.prog}: error: {message}\n{tail}")


def main():
    _warn_if_stale()
    ap = ExampleParser(add_help=True, example=(
        'python3 <planning-plugin>/skills/executing-plans/scripts/plan-flip-audit.py <plan> --repo <repo> --require-all-checks'),
        check=call_problem)
    ap.add_argument("plan")
    ap.add_argument("--since")
    ap.add_argument("--flip-threshold", type=int, default=6)
    ap.add_argument("--vocab-file",
                    help="file of extra regex patterns, one per line; EXTENDS the "
                         "built-in vocabulary unless --vocab-replace is given")
    ap.add_argument("--vocab-replace", action="store_true",
                    help="use --vocab-file INSTEAD of the built-in vocabulary "
                         "(disables all built-in patterns)")
    ap.add_argument("--require-all-checks", action="store_true",
                    help="exit 3 when a check could not run at all and nothing was found; a check that "
                         "ran and could not judge one stage says so in a `note:` line, which sets no exit code")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--snapshot", action="store_true",
                    help="record the plan as loaded into <repo>/.claude/plan-baseline/ "
                         "and exit; refuses if a baseline already exists")
    ap.add_argument("--repo", action="append",
                    help="the project repo the plan is executed in (default: cwd); "
                         "holds the baseline and supplies the evidence commits. "
                         "Repeat it for each further repository the plan's tasks "
                         "commit in: finding 1 counts their task commits too")
    args = ap.parse_args()
    if args.snapshot:
        sys.exit(take_snapshot(args))
    sys.exit(report(build(args), args))


if __name__ == "__main__":
    try:
        main()
    except Bail as e:
        print(f"plan-flip-audit: {e}", file=sys.stderr)
        sys.exit(2)
    except SystemExit:
        raise
    except Exception as e:  # never let a crash exit 1 and read as "findings"
        print(f"plan-flip-audit: internal error: {e.__class__.__name__}: {e}",
              file=sys.stderr)
        sys.exit(2)
