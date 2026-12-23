#!/usr/bin/env python3
"""commit_check.py — the after-command check that a plan's commits carry their proof.

Run by hooks/commit-check.sh, a PLUGIN hook that each host runs after a shell command
(Claude Code and Codex PostToolUse, Grok PostToolUse, OpenCode execute.after). Nothing is
installed in a project: the host finds this file in the plugin copy it has loaded, so a
plugin update never leaves a project pointing at a copy that is gone. (Up to 4.0.0 this was
a git reference-transaction hook written into each repo, naming one plugin copy by path.)

WHEN IT ACTS. Only in a repo with a plan in flight (.claude/plan-progress.json, read by
plan_continue_classify.read_state), plus one case without one: a `git commit` that just
made a `Stage N green` commit while no execution state exists.

HOW IT FINDS NEW COMMITS. It parses no commit command. It compares HEAD with the last HEAD
it judged good, kept in `<git dir>/planning-commit-check.json` (one per worktree), so a
commit made by a script, an amend, a cherry-pick or plumbing is seen at the next command
that mentions git. A run seen for the first time is judged from that moment, never its
history. A commit also on a remote-tracking ref is judged only when this repo's own
committer made it, so `commit && push` is checked and a colleague's pulled work is not.

WHAT IT DOES. For each new commit whose SUBJECT names a task of the plan, or that closes a
stage (subject `Stage N green`, or a newly ticked box under `### Stage N Gate`), it reads
that commit's proof records and stage reports and validates them against that commit's tree
and the plan's wording. It owes what plan-flip-audit owes (pfa.owed_claims). A commit that
fails there is judged again on HEAD, then on the commits between: proof added by a LATER
commit counts, on the tree it was proven on, so nothing that was pushed has to be rewritten
and code that moves on does not undo it. What is still missing is handed to the agent as
additionalContext, once per HEAD, and again when HEAD moves until it is proven.

IT SAYS A NOTE ONCE. The notes a reader (a session, or one agent in it) was told in a run are
kept, as hashes, in SHOWN beside the run's plan-progress.json. A note told before is counted
in one line instead of repeated. A NOT PROVEN finding is never shortened that way: it comes
first, at every new HEAD, until it is proven. A note that cannot be remembered is repeated.

IT CANNOT REFUSE a commit: it runs after the command. plan-flip-audit.py, which every stage
gate runs, is what fails the gate on a missing record. This check is the early warning.

IT FAILS OPEN on its own errors and names them. A record it cannot read is a problem with
the record, not an error of the check: it is reported.
"""
import hashlib
import importlib.util
import json
import os
import re
import shlex
import subprocess
import sys
import tempfile
import time
from pathlib import Path

HOOKS = Path(__file__).resolve().parent
SCRIPTS = HOOKS.parent / "skills" / "executing-plans" / "scripts"
MARKER = "planning-commit-check.json"
FRESH = 120     # seconds: with no run, how new a commit must be to be this command's
GOOD_MAX = 50   # heads remembered as judged good
SHOWN = "commit-check-shown.json"
SHOWN_MAX = 2000    # notes remembered as shown
TEXT_MAX = 9500     # characters handed to the agent
LATER_SECONDS = 5   # for reading the commits after a finding; the hosts stop the hook at 30


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class Verdict(BaseException):
    """How judging one repo ended. A BaseException, so no `except Exception` around a
    record or report swallows it. kind: good | bad | skip (nothing to judge, or the
    check's own failure). missing: what a `bad` one found, a line each; tail: what to do
    about it; notes: [(heading or None, [line])]. shown_in: (the run's state folder, the run),
    or None with no run."""

    def __init__(self, kind, missing=(), tail="", notes=(), plan=""):
        super().__init__(kind)
        self.kind, self.missing, self.tail = kind, list(missing), tail
        self.notes, self.plan, self.shown_in = list(notes), plan, None

    def says(self):
        return bool(self.missing or self.tail or self.notes)


def allow(note=None):
    raise Verdict("skip", notes=[(None, [note])] if note else [])


def refuse(text):
    raise Verdict("bad", tail=text.rstrip())


class Marker:
    """The last HEADs judged good for the run in flight, in this worktree's git dir."""

    def __init__(self, path):
        self.path, self.data, self.shown_in = path, {}, None
        try:
            data = json.loads(path.read_text())
            good = data.get("good")
            if isinstance(good, list) and all(isinstance(g, str) for g in good):
                self.data = data
        except (OSError, ValueError, AttributeError, RecursionError):
            pass

    def save(self):
        try:
            fd, tmp = tempfile.mkstemp(dir=self.path.parent, prefix=f".{MARKER}-")
            with os.fdopen(fd, "w") as fh:
                json.dump(self.data, fh)
            os.replace(tmp, self.path)
        except OSError:
            pass    # unwritable: the next command judges the same commits again


def judge(repo, pcc, committed):
    """Raises a Verdict, or returns nothing when there is nothing to judge. `committed`:
    the command names `git` and `commit`."""

    def git(*args):
        return subprocess.run(["git", "-C", str(repo), *args], capture_output=True,
                              text=True, errors="replace", timeout=20)

    r = git("rev-parse", "--verify", "-q", "HEAD^{commit}")
    head = r.stdout.strip()
    if r.returncode != 0 or not head:
        return
    path = git("rev-parse", "--git-path", MARKER).stdout.strip()
    marker = Marker(Path(path) if os.path.isabs(path) else repo / path)
    outcome = None
    try:
        _judge(repo, pcc, committed, git, head, marker)
    except Verdict as v:
        outcome = v
    except Exception as e:  # noqa: BLE001 — the check's own failure never reads as a finding
        outcome = Verdict("skip", notes=[
            (None, [f"internal error ({e.__class__.__name__}: {e}); not checked"])])
    if outcome is None:
        return
    outcome.shown_in = marker.shown_in
    if outcome.kind == "good":
        marker.data["good"] = ([head] + [g for g in marker.data.get("good", []) if g != head])[:GOOD_MAX]
        marker.data["reported"] = None
        marker.save()
    elif outcome.says():
        if marker.data.get("reported") == head:
            return
        marker.data.setdefault("good", [])
        marker.data["reported"] = head
        marker.save()
    raise outcome


def _judge(repo, pcc, committed, git, head, marker):
    notes, scripts = [], SCRIPTS

    def fresh_head():
        """HEAD, when the command that just ran committed it. Used where no run says
        which commits are the plan's."""
        if not committed:
            return []
        when = git("log", "-1", "--format=%ct", head).stdout.strip()
        return [head] if when.isdigit() and time.time() - int(when) <= FRESH else []

    def added_commits(run):
        """The commits HEAD holds that this run has not had judged good."""
        data = marker.data
        if data.get("run") != run:
            # First seen: the run is judged from now on. A command that itself commits is
            # given the minute it may have taken.
            marker.data = data = {"run": run, "since": int(time.time()) - (60 if committed else 0),
                                  "good": [], "reported": None}
            marker.save()
        if head in data["good"]:
            if data.get("reported"):
                raise Verdict("good")   # back on a judged HEAD: a later bad one is news again
            return []
        since = data.get("since") if isinstance(data.get("since"), int) else int(time.time())
        r = git("log", "--max-count=200", "--format=%H %ct %ce", "--ignore-missing", head,
                "--not", *data["good"])
        rows = [ln.split(" ", 2) for ln in r.stdout.splitlines()]
        if len(rows) >= 200:
            notes.append((None, ["over 200 new commits; only the newest 200 checked"]))
        unpushed = set(git("rev-list", "--max-count=400", head, "--not", "--remotes").stdout.split())
        ident = re.search(r"<([^>]*)>", git("var", "GIT_COMMITTER_IDENT").stdout)
        me = ident.group(1) if ident else None
        mine = [row for row in rows if len(row) == 3 and (row[0] in unpushed or row[2] == me)]
        new = [row[0] for row in mine if int(row[1]) >= since]
        # A commit just made on a HEAD judged good is this run's, whatever date it carries:
        # backdated past `since`, it would otherwise go unjudged. One followed by another in
        # the same command is left to the gate's audit.
        if (committed and head not in new and head in [row[0] for row in mine]
                and git("rev-parse", f"{head}^").stdout.strip() in data["good"]):
            new.insert(0, head)
        return new

    def unstated(note=None):
        """No execution state names a plan here. A `Stage N green` commit closes a stage of
        the plan convention, and a stage closed with no state could never be checked: a
        session that skipped the state would pass unchecked. So it is reported. Every other
        commit is not this check's to judge without a plan. The pattern is the audit's own
        (plan-flip-audit.py STAGE_GREEN); if that cannot load, nothing is judged."""
        try:
            spec = importlib.util.spec_from_file_location("plan_flip_audit",
                                                          scripts / "plan-flip-audit.py")
            audit = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(audit)
        except Exception as e:
            allow(f"cannot load plan-flip-audit.py ({e}); not checked")
        for sha in fresh_head():
            subject = git("log", "-1", "--format=%s", sha).stdout.strip()
            if audit.STAGE_GREEN.match(subject):
                refuse(f"{sha[:7]} \"{subject}\" closes a stage, but no "
                       "execution state names a plan in flight in this repo"
                       f"{f' ({note})' if note else ''}. Record the run first — "
                       "`python3 <planning>/skills/executing-plans/scripts/plan-state.py init` "
                       "(executing-plans § Progress state file); if this commit closes no plan's "
                       "stage, reword its subject.")
        allow(note)


    def ambiguous(runs):
        """Two or more other worktrees hold runs and this one holds none. A commit naming a task
        or closing a stage is reported, by the audit's own patterns; if those cannot load,
        nothing is judged. Any other commit is not this check's to judge without a plan, so one
        that ticks a gate box under a neutral subject passes: only a plan could show the tick."""
        try:
            spec = importlib.util.spec_from_file_location("plan_flip_audit",
                                                          scripts / "plan-flip-audit.py")
            audit = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(audit)
        except Exception as e:
            allow(f"cannot load plan-flip-audit.py ({e}); not checked")
        for sha in fresh_head():
            subject = git("log", "-1", "--format=%s", sha).stdout.strip()
            if audit.STAGE_GREEN.match(subject) or audit.subject_tasks(subject):
                refuse(f"{sha[:7]} \"{subject}\" names a task or stage, but "
                       f"{len(runs)} other worktrees hold runs in flight ("
                       + ", ".join(str(wt) for wt, _ in runs)
                       + ") and this one holds none, so none can judge it. Commit from the worktree "
                       "whose run this is; if this commit is no run's, reword its subject. A stale "
                       "run keeps counting until it is finished or cleared: `plan-state.py release` "
                       "in that worktree clears it, or names the command that does.")
        allow()


    def resolve_run_root(state):
        """The worktree whose run judges these commits, and its state. .claude/plan-progress.json
        is git-ignored, so each worktree has its own: this worktree's run first, and only when it
        has none in flight (no state, or a finished run) the one in flight among the others
        (pcc.other_runs). Two or more cannot be told apart (ambiguous). With none, another
        worktree's state present but unreadable or untrusted allows, with a note naming it, as
        this worktree's own state_error does: the check cannot tell what that run would judge. A
        worktree left detached reads that way for good, so it must not hide a readable run."""
        if state is not None and not pcc.finished(state, repo):
            return repo, state
        runs, unreadable = pcc.other_runs(repo)
        if len(runs) > 1:
            ambiguous(runs)
        if runs:
            return runs[0]  # a readable run outranks another worktree's unreadable state
        if unreadable:
            allow(", ".join(unreadable) + " present but unreadable or untrusted; not checked")
        return repo, state


    state = pcc.read_state(repo)
    if isinstance(state, dict) and state.get("state_status") == "state_error":
        allow("state_error; execution snapshot cannot establish a plan; not checked")
    root, state = resolve_run_root(state)
    run = state.get("run_id") or f"plan:{state.get('plan')}" if isinstance(state, dict) else None
    if run:
        marker.shown_in = (root / ".claude", run)
    if pcc.finished(state, root):
        # Retained terminal evidence over a plan with no open task owns no new commits. The
        # command that finished the run may also have made its last commit: judged once.
        if marker.data.get("run") != run or marker.data.get("closed"):
            allow()
        marker.data["closed"] = True
        marker.save()
    if state is None:
        unstated()  # no plan in flight, or a state file we do not trust
    plan = state.get("plan") if isinstance(state, dict) else None
    if not isinstance(plan, str) or not plan:
        unstated("no plan named in plan-progress.json")
    plan_path = Path(plan) if os.path.isabs(plan) else root / plan
    if not plan_path.is_file():
        unstated(f"plan {plan_path} not found")

    added = added_commits(run)
    if not added:
        if head not in marker.data["good"]:
            raise Verdict("good")   # moved, with nothing of this run's to judge
        allow()

    # ---- the tools
    try:
        spec = importlib.util.spec_from_file_location("prove_claim", scripts / "prove-claim.py")
        pc = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(pc)
        pfa = pc.PFA
        plan_text = plan_path.read_text(errors="replace")
        blocks = {b["id"]: b for b in pfa.task_blocks(plan_text)}
    except Exception as e:
        allow(f"cannot load prove-claim.py or read the plan ({e}); not checked")
    stem = plan_path.stem


    # A repo that gitignores proof/ keeps its records local: each is read from disk instead
    # of from the commit's tree, and validate() still binds it to THIS commit's tree (the blobs
    # of the files it proved, or for an older record the whole-tree fingerprint), so a record
    # written for code this commit no longer holds proves nothing here (plan-flip-audit reads
    # local records the same way).
    local = git("-C", str(repo), "check-ignore", "-q", "--no-index",
                f"{pc.PROOF_DIR}/{stem}/x").returncode == 0


    class Unreadable(Exception):
        """Evidence that is present but cannot be read. It refuses the commit: let through to
        the fail-open excepthook, an unreadable record or report would ALLOW it."""


    def read_evidence(sha, rel):
        """A proof file's text from the commit's own tree (or, with proof/ local, from disk):
        None when absent; raises Unreadable when present but unreadable."""
        try:
            if local:
                # The worktree being committed, where prove-claim.py and stage-brief.py wrote
                # them; the run's root may be the main worktree.
                path = repo / rel
                if path.is_symlink() or not path.is_file():
                    return None
                return path.read_text(errors="replace")
            r = git("show", f"{sha}:{rel}")
            return r.stdout if r.returncode == 0 else None
        except (OSError, subprocess.SubprocessError) as e:
            raise Unreadable(e.__class__.__name__) from None


    def sheet_text(sha, rel, report=False):
        """A stage's sheet as every reader reads it (check_sheet.read_sheet), from the commit's
        own tree or, with proof/ local, from disk."""
        sheets = pfa._sheets()
        if local:
            return sheets.read_sheet(repo / rel, report)
        entry = git("ls-tree", sha, "--", rel).stdout
        if not entry:
            return None
        if entry.startswith("120000"):
            raise OSError("it is a symlink, not the stage's own file")
        return sheets.decoded(subprocess.run(["git", "-C", str(repo), "show", f"{sha}:{rel}"],
                                             capture_output=True, check=True, timeout=20).stdout, report)


    def record(sha, rel):
        """A record from the commit's own tree (or, with proof/ local, from disk): None when
        absent, a dict — or the value it holds, which validate() then rejects — when present."""
        try:
            text = read_evidence(sha, rel)
        except Unreadable as e:
            return {"_unreadable": str(e)}
        if text is None:
            return None
        try:
            return json.loads(text)
        except (ValueError, RecursionError):
            # RecursionError: deep nesting. Uncaught, the fail-open excepthook would
            # read a hostile record as the hook's own error and allow the commit.
            return {"_unreadable": "not JSON"}


    def first_copy(sha, rel):
        """The report as the commit that first added it holds it, in `sha`'s history — the
        baseline a later edit cannot move. None when proof/ is local (it has no history) or
        the history cannot say."""
        if local:
            return None
        try:
            r = git("--literal-pathspecs", "log", "--diff-filter=A", "--format=%H", sha, "--", rel)
            first = r.stdout.split()[-1] if r.returncode == 0 and r.stdout.split() else None
            if first is None:
                return None
            r = git("show", f"{first}:{rel}")
            return r.stdout if r.returncode == 0 else None
        except (OSError, subprocess.SubprocessError) as e:
            raise Unreadable(e.__class__.__name__) from None


    def problems_of(rec, fp, expect, blobs=None):
        try:
            return pc.validate(rec, fp, expect, blobs=blobs)
        except Exception as e:  # noqa: BLE001 — a record that crashes the validator is not valid
            return [f"malformed record ({e.__class__.__name__})"]


    def why_of(rec):
        return str(rec.get("why", "") if isinstance(rec, dict) else "")[:200]


    # The plan's path in the commits, when it lives in the repo. A plan outside it is in no
    # commit, so there the subject is the only stage close this check can see.
    try:
        plan_rel = plan_path.resolve().relative_to(root.resolve()).as_posix()
    except ValueError:
        plan_rel = None


    def ticked_gates(sha):
        """(stages whose `### Stage N Gate` box `sha` newly ticks in the plan, error)."""
        if plan_rel is None:
            return [], None
        entries, error = pfa.newly_ticked(repo, sha, plan_rel)
        if error:
            return [], error
        gates = pfa.gate_box_stages(pfa.file_at(repo, sha, plan_rel) or "")
        return sorted({gates[ln] for _k, _b, ln in entries if ln in gates}), None


    def examine(sha, short, tasks, closes):
        """(missing, deviations, advisory, named) of the tasks and stages `short` names, judged
        on commit `sha`: its tree, its records, its reports."""
        missing, deviations, advisory, named = [], [], [], []
        try:
            fp, blobs = pc.commit_tree(repo, sha)
        except Exception as e:
            allow(f"cannot fingerprint {short} ({e}); not checked")
        # proof/ is outside every fingerprint: anything but a record there is bound to nothing.
        # Named, not a failure: a note beside the records proves nothing false.
        ls = git("ls-tree", "-r", "-z", "--name-only", sha, "--", pc.PROOF_DIR).stdout
        for p in ls.split("\0"):
            if p and not pc.RECORD_PATH.match(p):
                named.append(f"{short}: {p}: not a proof record — bound to nothing")
        # A stage with Outcomes is judged on its premise worksheet (Step 3.0); the plan's last
        # stage also on the demo evaluator's report, whose sections must quote every stage's
        # Outcomes word for word, hold or be `not shown here`, and carry evidence. The word-for-word quote is what stops a report
        # from paraphrasing an Outcome away. The hook cannot tell who wrote a report, and a
        # report is not bound to the tree the way a proof record is.
        for close in closes:
            n = close[:12]
            # Every failure in here is reported: it is evidence that could not be judged, and
            # judge() would read it as the check's own error and pass the commit.
            try:
                n = str(int(close))
                base = f"{pc.PROOF_DIR}/{stem}/stage-{n}"
                outcomes = pfa.stage_outcomes(plan_text, n)
                texts = {}
                for kind in ("premise", "demo"):
                    try:
                        texts[kind] = read_evidence(sha, f"{base}/{kind}.md")
                    except Unreadable as e:
                        texts[kind] = Unreadable(str(e))
                prem = texts["premise"] if isinstance(texts["premise"], str) else None
                # The worksheet as first committed: deleting it, or its Outcomes, in a later
                # commit does not take the stage out of judgment.
                first = first_copy(sha, f"{base}/premise.md")
                # A worksheet that recorded Outcomes keeps the stage judged even when the
                # plan no longer lists any: the drift check below is what catches the drop.
                recorded = pfa.premise_outcomes(prem) + pfa.premise_outcomes(first)
                stray = pfa.outcomes_stray(plan_text, n)
                if stray:
                    missing.append(f"{short} Stage {n} outcomes: a line under **Outcomes:** is not a "
                                   f"bullet ({stray[:60]!r}) — indent a wrapped line, or make it a bullet")
                elif pfa.has_outcomes_field(plan_text, n) and not outcomes:
                    missing.append(f"{short} Stage {n} outcomes: the **Outcomes:** field has no "
                                   "bullet the check can read — write one `- ` line per Outcome")
                elif outcomes or recorded or pfa.demo_owed(plan_text, n):
                    # A stage with Outcomes owes its premise worksheet. The demo is the plan's
                    # one gate evaluator: owed at the last stage only, of every stage's
                    # Outcomes, at `standard` and `high` (pfa.demo_owed); an owner's evidenced
                    # opt-out stands in.
                    kinds = [("premise", pfa.premise_problems)] if (outcomes or recorded) else []
                    demo_text = texts["demo"]
                    if pfa.demo_owed(plan_text, n) and not (
                            isinstance(demo_text, str) and pfa.demo_opted_out(demo_text)):
                        every = pfa.plan_outcomes(plan_text)
                        kinds.append(("demo", lambda r: pfa.demo_problems(r, every, plan_text, n)))
                    for kind, check in kinds:
                        text = texts[kind]
                        if isinstance(text, Unreadable):
                            missing.append(f"{short} Stage {n} {kind}: unreadable ({text})")
                            continue
                        if text is None:
                            missing.append(f"{short} Stage {n} {kind}: no {base}/{kind}.md — "
                                           f"python3 <scripts>/stage-brief.py {kind} --stage {n}")
                            continue
                        missing.extend(f"{short} Stage {n} {kind}: {p}" for p in check(text))
                    # A skip's commit is the tree this stage ends on: a command green on an
                    # older tree says nothing about what this commit ships.
                    if any(k == "demo" for k, _ in kinds) and isinstance(demo_text, str):
                        for at in pfa.demo_skip_shas(demo_text):
                            if git("merge-base", "--is-ancestor", f"{at}^{{commit}}",
                                   sha).returncode != 0:
                                missing.append(f"{short} Stage {n} demo: the skip names {at}, "
                                               "no commit this one holds")
                                continue
                            spec = [":(top)", ":(top,exclude)" + pc.PROOF_DIR]
                            if plan_rel is not None:
                                spec.append(":(top,exclude)" + plan_rel)
                            moved = git("diff", "--name-only", at, sha, "--", *spec).stdout.split()
                            if moved:
                                missing.append(f"{short} Stage {n} demo: {at} is not the tree this "
                                               f"stage ends on: {', '.join(moved[:5])} changed after "
                                               "it, so run the command on the last commit and name that")
                    # The worksheet holds the Outcomes as they stood at Step 3.0, as it was
                    # first committed; changing them since is the owner's call.
                    for text in dict.fromkeys(t for t in (first, prem) if t):
                        missing.extend(f"{short} Stage {n} outcomes: {p}"
                                       for p in pfa.outcome_drift_problems(text, plan_text, n))
            except Exception as e:  # noqa: BLE001 — evidence that crashes the check is not valid
                missing.append(f"{short} Stage {n} reports: unreadable ({e.__class__.__name__})")
        for close in closes:
            # The stage's sheet (audit finding 17): each case has its expected result and its test.
            # Whether it was written before the code cannot be told from here.
            try:
                n = str(int(close))
                rel, kind = f"{pc.PROOF_DIR}/{stem}/stage-{n}/checks.md", "checks"
                owed, untold = pfa.sheet_owed(plan_text, None, n), None
                # one that builds no check is asked for the breaks an attack left on record
                if owed or sheet_text(sha, rel.replace("checks.md", "attack.md"), True) is not None:
                    try:
                        held = sheet_text(sha, rel)
                        owed = pfa.sheet_owed(plan_text, held, n)
                        if not owed:    # and somebody else tried its checks, with no break open
                            sheet, rel, kind = held, rel.replace("checks.md", "attack.md"), "attack"
                            held = sheet_text(sha, rel, True)
                            owed, untold = pfa.rr.attack_owed(root, plan_path, plan_text, n, sheet, held)
                        if held is None and not local and (repo / rel).is_file():
                            owed = ["it is on disk and not in the commit: git add it"]
                    except (OSError, ValueError) as e:
                        owed = [f"it cannot be read: {e}"]
                if untold:
                    named.append(f"{short} Stage {n} attack: {untold}")
                if owed:
                    said = (f"{short} Stage {n} {'sheet' if kind == 'checks' else 'attack'}: {rel} is not ready to close: {pfa.shorter(owed)} — "
                            + shlex.join(["python3", str(scripts / "stage-brief.py"), kind, "--plan",
                                          str(plan_path), "--repo", str(repo), "--stage", n]))
                    (named if int(n) in old_greens else missing).append(said)
            except Exception as e:  # noqa: BLE001 — a sheet that crashes the check is not ready
                missing.append(f"{short} Stage {close[:12]} sheet or attack: unreadable ({e.__class__.__name__})")
        for close in closes:
            # Drift: a record of stage N whose bound file (one its break touched or its test
            # runs) this commit holds at another blob.
            # Its task commit was judged; a later commit of the stage changed the code it proves.
            # Named, never a failure: drift is advisory (plan-flip-audit finding 8). A record without touched_blobs binds the whole
            # tree and was judged at its task commit by that rule. A covered req is checked
            # below to carry exactly the blob maps of the claim it cites.
            try:
                stage = str(int(close))
                for t in sorted(t for t in blocks if t.split(".")[0] == stage):
                    b = blocks[t]
                    for kind, n_items in (("claim", len(pfa.claim_clauses(b["test"]))),
                                          ("req", len(pfa.requirement_clauses(b["desc"])))):
                        for k in range(1, n_items + 1):
                            rel = f"{pc.PROOF_DIR}/{stem}/{t}/{kind}-{k}.json"
                            moved = pc.blob_drift(record(sha, rel), blobs)
                            if moved:
                                named.append(f"{short} Stage {stage}: proof drift — "
                                             f"{', '.join(moved[:5])}"
                                             f"{f' and {len(moved) - 5} more' if len(moved) > 5 else ''} changed since {rel} was "
                                             f"proven (Task {t} {kind} {k})")
            except Exception as e:  # noqa: BLE001 — a crash here is named; the task commit validated the record
                named.append(f"{short} Stage {close[:12]} proof drift: unreadable "
                             f"({e.__class__.__name__})")
        for t in tasks:
            b = blocks[t]
            required = set(pfa.owed_claims(b))
            proven = {}  # claim k -> its record, only for a valid kind "claim" record
            for k, c in enumerate(pfa.claim_clauses(b["test"]), 1):
                rec = record(sha, f"{pc.PROOF_DIR}/{stem}/{t}/claim-{k}.json")
                if rec is None:
                    if k in required:
                        missing.append(f"{short} Task {t} claim {k}: no record")
                    continue
                probs = problems_of(rec, fp, ("claim", t, k, c), blobs)
                if probs:
                    missing.append(f"{short} Task {t} claim {k}: {probs[0]}")
                elif rec.get("kind") == "claim-deviation":
                    deviations.append(f"Task {t} claim {k}: {why_of(rec)}")
                else:
                    proven[k] = rec
            clauses = pfa.requirement_clauses(b["desc"])
            for k, c in enumerate(clauses, 1):
                recs = {kind: record(sha, f"{pc.PROOF_DIR}/{stem}/{t}/{kind}-{k}.json")
                        for kind in ("req", "deviation")}
                expect = {kind: (kind, t, k, c) for kind in recs}
                for kind, r in list(recs.items()):
                    if isinstance(r, dict) and pfa.clause_key(r.get("text")) == pfa.clause_key(c):
                        continue
                    if isinstance(r, dict) and pfa.renumbered(r, clauses) not in (None, k):
                        recs[kind] = r = None  # another clause's record, under its old number
                    # A record proves the clause its text names: when the clause split renumbered
                    # clauses, this clause's record sits under its old number.
                    for j in range(1, len(clauses) + 1):
                        rj = record(sha, f"{pc.PROOF_DIR}/{stem}/{t}/{kind}-{j}.json") if j != k else None
                        if isinstance(rj, dict) and pfa.renumbered(rj, clauses) == k:
                            recs[kind], expect[kind] = rj, (kind, t, j, rj["text"])
                            break
                probs = {kind: problems_of(r, fp, expect[kind], blobs)
                         for kind, r in recs.items() if r is not None}
                req_rec = recs.get("req")
                cites = req_rec.get("covered_by_claim") if isinstance(req_rec, dict) else None
                if probs.get("req") == [] and cites is not None and not proven.get(cites):
                    # A req "covered by claim J" is only as good as claim J's PROOF; a
                    # claim deviation discloses, it proves nothing.
                    probs["req"] = [f"cites claim {cites}, which is missing or not a valid proof"]
                elif probs.get("req") == [] and cites is not None and any(
                        key in req_rec and req_rec.get(key) != proven[cites].get(key)
                        for key in pc.BLOB_MAPS):
                    # A covered req carries its claim's blob maps; any other binding is not
                    # the code that claim proves.
                    probs["req"] = [f"binds other files than claim {cites}, which it cites"]
                if not probs:
                    advisory.append(f"Task {t} requirement {k}: no req or deviation record")
                elif probs.get("req") == []:
                    continue
                elif probs.get("deviation") == []:
                    deviations.append(f"Task {t} requirement {k}: {why_of(recs['deviation'])}")
                else:
                    missing.append(f"{short} Task {t} requirement {k}: {next(iter(probs.values()))[0]}")
        return missing, deviations, advisory, named


    def settled_later(sha, short, tasks, closes, missing):
        """(the findings of `sha` no later commit settles, the deviations that settled some).
        Each later commit that may hold new proof is judged on its own tree. A finding is known
        by what it is about, its text up to the first ": "; what is wrong with it may differ."""
        def about(m):
            return m.split(": ", 1)[0]

        # Local records are in no commit, so there any later tree may be the proven one.
        path = [] if local else ["--", f"{pc.PROOF_DIR}/{stem}"]
        later = git("rev-list", "--reverse", "--ancestry-path", f"{sha}..{head}", *path)
        deviations = []
        for c in later.stdout.split() if later.returncode == 0 else []:
            if not missing or time.monotonic() > give_up:
                break
            found = examine(c, short, tasks, closes)
            open_ = {about(m) for m in found[0]}
            if any(a.endswith(" reports") for a in open_):
                continue    # its reports could not be judged: that settles nothing
            if any(about(m) not in open_ for m in missing):
                missing = [m for m in missing if about(m) in open_]
                deviations += found[1]
        return missing, deviations


    def moved_date(sha, subject):
        """(kind, note) of a green commit whose date was moved, else (None, None)."""
        try:
            c = next(c for c in pfa.rr.commits(repo) if c["sha"] == sha)
        except (pfa.rr.RecordError, StopIteration):
            return None, None
        kind, said = pfa.rr.moved_date(c)
        return kind, f"{sha[:10]} \"{subject}\": {said}"


    # A stage that went green before the commits judged now, with no work on its tasks since, may
    # predate the sheet: named, not refused. A green among these commits is under test, whichever of them comes first.
    try:
        old_greens = pfa.rr.stages_done(repo, plan_path, plan_text, skip=added)[2]
    except (pfa.rr.RecordError, ValueError):    # ValueError: a stage number too long to read
        old_greens = set()
    missing, deviations, advisory, named, dated, backdated, unseen = [], [], [], [], [], [], []
    give_up = time.monotonic() + LATER_SECONDS
    for sha in added:
        subject = git("log", "-1", "--format=%s", sha).stdout.strip()
        tasks = sorted(t for t in pfa.subject_tasks(subject) if t in blocks)
        green = pfa.STAGE_GREEN.match(subject)
        # Group 2 is the stage; group 1 is a master's optional `Sub-plan K`. This stays strict:
        # any `[Sub-plan K ]Stage N green` closes stage N here, whichever sub-plan K names.
        closes = [green.group(2)] if green else []
        if green:
            kind, line = moved_date(sha, subject)
            if kind:
                (backdated if kind == "backdated" else dated).append(line)
        try:
            if tasks and pfa.rr.unseen_red(repo, sha):
                unseen.append(f"{sha[:10]} \"{subject}\"")
        except pfa.rr.RecordError:
            pass    # an advisory that cannot be read is not worth a word
        ticked, error = ticked_gates(sha)
        if error:
            # A commit whose plan cannot be read may be closing a stage: reported.
            missing.append(f"{sha[:10]}: {error} — cannot tell whether it closes a stage")
            continue
        closes += [g for g in ticked if g.lstrip("0") not in {c.lstrip("0") for c in closes}]
        if not tasks and not closes:
            continue
        found = examine(sha, sha[:10], tasks, closes)
        if found[0] and sha != head:
            # Proof added by a later commit counts, judged on the tree it was proven on.
            later = examine(head, sha[:10], tasks, closes)
            if not later[0]:
                found = later
            else:
                still, settled_by = settled_later(sha, sha[:10], tasks, closes, found[0])
                found = (still, found[1] + settled_by, *found[2:])
        for into, new in zip((missing, deviations, advisory, named), found):
            into.extend(new)

    if backdated:
        notes.append(("a green commit dated before its parent — the audit blocks the next gate on "
                      "it (finding 13) until the plan quotes the owner about it. Leave the date "
                      "alone and tell the owner whether a clock was wrong or it was set by hand:",
                      backdated))
    if dated:
        notes.append(("a green commit with two dates (audit finding 13, not blocking) — say in the "
                      "gate report why; a late review is recorded as late, never dated around:",
                      dated))
    if unseen:
        notes.append(("a dispatched task with no `RED:` line in its commit body (audit finding "
                      "16, not blocking) — ask the agent which command failed first, and when; "
                      "say in the gate report if nobody saw it fail:", unseen))
    if named:
        notes.append(("named, not a failure — proof drift, files under proof/ that are not "
                      "records, an earlier green's sheet, and what an attack leaves unchecked:", list(dict.fromkeys(named))))
    if not missing:
        if deviations:
            notes.append(("recorded as deviations — name each in the gate report:",
                          list(dict.fromkeys(deviations))))
        if advisory:
            notes.append(("advisory — requirements with no record (finding 9, not blocking):",
                          list(dict.fromkeys(advisory))))
        raise Verdict("good", notes=notes)

    raise Verdict("bad", missing, notes=notes, plan=plan_path.name, tail=(
        "Fix this before any other work, and do not push. A task the plan marks `Proof: required` "
        "must prove its first claim and every claim that names its break (red if …). Run "
        "prove-claim.py claim for each on the committed code (a claim no repo patch can break: "
        "prove-claim.py deviation --claim K --why …), `git add proof/`, and commit the records: a "
        "new commit is enough, no history needs rewriting. A record that is present is validated "
        "whether or not it is owed: one proven before the last code change is stale, so re-prove "
        "it. If the commit's subject names a task or stage it does not belong to, amend the "
        "subject, unless it is pushed. If that plan is no longer being run, tell the user: its "
        "state in .claude/plan-progress.json is left over."))


class Shown:
    """The notes one reader (a session, or one agent in it) has been told in one run, as
    hashes. With no run, or a file that cannot be read, nothing counts as told."""

    def __init__(self, shown_in, reader):
        self.path, self.run, self.reader, self.keys = None, None, reader, []
        if shown_in is None or shown_in[0].is_symlink():
            return
        folder, self.run = shown_in
        self.path = folder / SHOWN
        try:
            if self.path.is_file():     # a FIFO would hang the read
                data = json.loads(self.path.read_text())
                if data.get("run") == self.run and isinstance(data.get("shown"), list):
                    self.keys = [k for k in data["shown"] if isinstance(k, str)]
        except (OSError, ValueError, AttributeError, RecursionError):
            pass

    def key(self, line):
        """Drift and stray-file lines open with the commit they were read at. The next commit
        raises the same note, so that id is not part of it."""
        line = re.sub(r"^[0-9a-f]{10}:? ", "", line)
        return hashlib.sha256(f"{self.reader}\n{line}".encode("utf-8", "surrogatepass")).hexdigest()[:16]

    def has(self, line):
        return self.key(line) in self.keys

    def add(self, lines):
        if self.path is None or not lines:
            return
        self.keys = (self.keys + [self.key(ln) for ln in lines])[-SHOWN_MAX:]
        try:
            fd, tmp = tempfile.mkstemp(dir=self.path.parent, prefix=f".{SHOWN}-")
        except OSError:
            return      # not remembered: these notes are given in full again
        try:
            with os.fdopen(fd, "w") as fh:
                json.dump({"run": self.run, "shown": self.keys}, fh)
            os.replace(tmp, self.path)
        except OSError:
            Path(tmp).unlink(missing_ok=True)


def told(v, repo, reader, limit, several=False):
    """What to tell `reader` of one verdict, at most `limit` characters, "" for nothing. A
    finding is never shortened to the one line: until it is proven it is owed, and whoever
    was told before may be gone. A note given in full is remembered; one the limit cut is not."""
    shown, parts, before, fresh = Shown(v.shown_in, reader), [], [], []
    for heading, lines in v.notes:
        # The same note raised by several commits is one note; the newest names it.
        lines = list({shown.key(ln): ln for ln in reversed(lines)}.values())[::-1]
        first = [ln for ln in lines if not shown.has(ln)]
        before += [ln for ln in lines if shown.has(ln)]
        fresh += first
        if first:
            parts.append(f"{heading}\n" + "\n".join(f"  - {ln}" for ln in first) if heading
                         else "\n".join(first))
    same = ""
    if before:
        words = " ".join(before[0].split())
        same = (f"commit check{f' ({repo})' if several else ''}: same {len(before)} note(s) as before "
                f"({words[:80].rstrip()}{'…' if len(words) > 80 else ''})")
    opening = f"commit check{': NOT PROVEN' if v.kind == 'bad' else ''} ({repo}): "
    if v.tail:
        parts.insert(0, v.tail)
    if v.missing:
        intro = (f"{len(v.missing)} proof record(s) or stage report(s) missing or stale in the "
                 f"commit(s) just made, judged by the plan in flight, {v.plan}:")
        # As many as fit with what to do about them; the notes take what is left.
        room = limit - len(same) - len(opening) - len(intro) - len(v.tail) - 30
        listed = []
        for m in v.missing:
            room -= len(m) + 5
            if listed and room < 0:
                break
            listed.append(f"  - {m}")
        if len(listed) < len(v.missing):
            listed.append(f"  (+{len(v.missing) - len(listed)} more)")
        parts.insert(0, "\n".join([intro, *listed]) + "\n")
    text = (opening + "\n".join(parts))[:max(0, limit - len(same) - 1)] if parts else ""
    shown.add([ln for ln in fresh if ln in text])
    return "\n".join(p for p in (text, same) if p)


def say_all(verdicts, reader):
    """What to tell `reader` of each (repo, verdict), in their order, TEXT_MAX in all. An equal
    share each, the shortest first: what it leaves goes to the others."""
    def size(v):
        return sum(map(len, [v.tail, *v.missing, *(ln for _, lines in v.notes for ln in lines)]))

    said, left = {}, TEXT_MAX
    order = sorted(range(len(verdicts)), key=lambda i: size(verdicts[i][1]))
    for n, i in enumerate(order):
        repo, v = verdicts[i]
        try:
            text = told(v, repo, reader, left // (len(order) - n) - 2, len(order) > 1)
        except Exception as e:  # noqa: BLE001 — one repo's trouble never silences another
            sys.stderr.write(f"commit check: {repo}: {e.__class__.__name__}: {e}\n")
            continue
        if text:
            said[i] = text
            left -= len(text) + 2
    return [said[i] for i in sorted(said)]


def reached(command, cwd):
    """Every repo the command can have committed in: the cwd, each `cd <dir>`, each
    `git -C <dir>` and each `--repo <dir>` (plan-state.py starting a run from elsewhere).
    Over-inclusive on purpose: a repo with nothing new costs one look."""
    starts = [m.strip("\"'") for m in re.findall(r"\bgit\s+-C\s+(\"[^\"]+\"|'[^']+'|\S+)", command)]
    starts += [m.strip("\"'") for m in re.findall(r"\bcd\s+(\"[^\"]+\"|'[^']+'|[^\s;&|)]+)", command)]
    starts += [m.strip("\"'") for m in re.findall(r"--repo[ =](\"[^\"]+\"|'[^']+'|[^\s;&|)]+)", command)]
    starts += [cwd] if cwd else []
    repos = []
    for s in starts:
        p = Path(os.path.expanduser(s))
        if not p.is_absolute() and cwd:
            p = Path(cwd) / p
        try:
            r = subprocess.run(["git", "-C", str(p), "rev-parse", "--show-toplevel"],
                               capture_output=True, text=True, timeout=10)
        except ValueError:
            continue
        except (OSError, subprocess.SubprocessError) as e:
            sys.stderr.write(f"commit check: {p}: {e.__class__.__name__}: {e}\n")
            continue
        top = Path(r.stdout.strip()) if r.returncode == 0 and r.stdout.strip() else None
        if top and top not in repos:
            repos.append(top)
    return repos


def main():
    try:
        payload = json.loads(sys.stdin.buffer.read().decode("utf-8", "replace") or "")
    except (ValueError, RecursionError):
        return
    # cursor-agent runs a Claude Code plugin's hooks too; this build was written for
    # Claude Code's payload, so a Cursor one gets no answer.
    if not isinstance(payload, dict) or "cursor_version" in payload:
        return
    ti = payload.get("tool_input")
    command = ti.get("command") if isinstance(ti, dict) else None
    if not isinstance(command, str):
        return
    cwd = payload.get("cwd") if isinstance(payload.get("cwd"), str) else None
    pcc = load("plan_continue_classify", HOOKS / "plan_continue_classify.py")
    # A subagent's tool call carries its agent_id: what it was told, its caller was not.
    reader = "\n".join(str(payload.get(k) or "") for k in ("session_id", "agent_id"))
    verdicts = []
    for repo in reached(command, cwd):
        try:
            judge(repo, pcc, pcc.mentions_git_commit(command))
        except Verdict as v:
            if v.says():
                verdicts.append((repo, v))
        except Exception as e:  # noqa: BLE001 — a hook that fails says so and decides nothing
            sys.stderr.write(f"commit check: {repo}: {e.__class__.__name__}: {e}\n")
    said = say_all(verdicts, reader)
    if said:
        event = str(payload.get("hook_event_name") or "")
        event = "PostToolUseFailure" if "failure" in event.lower() else "PostToolUse"
        print(json.dumps({"hookSpecificOutput": {
            "hookEventName": event, "additionalContext": "\n\n".join(said)}}))


if __name__ == "__main__":
    try:
        main()
    except Exception as e:  # noqa: BLE001 — never a non-zero exit from an advisory hook
        sys.stderr.write(f"commit check: {e.__class__.__name__}: {e}\n")
    sys.exit(0)
