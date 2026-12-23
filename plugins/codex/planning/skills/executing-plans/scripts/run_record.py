"""run_record.py — one reading of what a plan's run left behind: its commits and its
dispatch log. A library; it has no command line.

review-ledger-check.py reads both records through it. plan-flip-audit.py and, through it,
hooks/commit_check.py take from it which subject is a green commit and which tasks a subject
names, so those three agree on it.

  plan_commits(repo, plan)    the commits of this plan's range, oldest first
  green_commits(repo, plan)   its `Stage N green` commits, with the time to compare a review with
  green_holds(repo, plan)     the first green of each stage, with the files it changes itself
  after_green(repo, plan)     what landed between a green and the next stage's first task
  dispatch_rows(repo)         the dispatch log's `dispatch` rows, or why there are none
  log_opened(repo, plan)      since when a row that is missing from the log was never written
  gate_rows(rows, N, role)    the ones that count for Stage N's gate review or evaluator
  attack_seen(repo, plan, N, sha)  whether an attack on Stage N's checks was dispatched
  attack_owed(repo, plan, text, N, sheet, report)  what a stage still owes of its attack

THE PLAN'S RANGE. A branch can hold several plans, and each has a `Stage 1 green`. The history
is cut into parts, one per plan: after a master's `Sub-plan K green`, unless the commits after
it go on with a stage this plan holds and the run had not greened, and after the last green
before a new plan's first task, a subject of the form `Task 1.1: <title>`, `Stage 1 Task 1.1:
<title>` or `Stage 1 Task 3.1` for a task this plan does not hold, that a `Stage 1 green` follows. A stage repaired and greened again is no cut:
`Task 1.1 follow-up` and `Stage 1 gate fix: Task 1.1 …` are not that form.
This plan's part is the first of these that can be read:
  1. for a sub-plan, the part its own `Sub-plan K green` closes, and never one a sibling's ends.
     Two masters can each close a sub-plan K after this plan's date, and one can end without
     its close: of those parts and the unclosed ones, it is the one with most of the commits
     its `**Completed:**` line names, else of those that wrote its proof records, else the
     first closed one. A sha the line starts from (`<base>..<tip>`, `base <sha>`) is not its own;
  2. the part that starts at the HEAD the audit's snapshot recorded (a plan kept outside git),
     or that holds that HEAD, when a task was already ticked and so the run had begun;
  3. for a plan kept in this repo, the part that holds the first commit that changes the plan
     by ticking a box in it;
  4. of the parts since the plan's own date, the one with most of the commits its
     `**Completed:**` line names, else of those that wrote its proof records with other files,
     else the last: a guess.
Where a cut is in doubt it is not made, so another plan's commits can be read as this one's.
NOT COVERED: a `Sub-plan K green` made too early, while nothing after it tells whose run it
stood in; a next plan with no task commit in its Stage 1, right after a sub-plan of fewer
stages than this plan, which reads as that one going on; a next plan whose first task commit has another form; from a snapshot, a
one-stage plan with another plan after it; a repair committed as `Task 1.1: <title>`, which
reads as a new plan; and under 1, with no snapshot, no Completed line and no committed
record, an older master's sub-plan of the same number that ran on or after this plan's date.
From a snapshot the part is the first of its number, or the first unclosed one, and what the
Completed line names is not read: a sub-plan never closed can then be taken for a later one's.

A MISSING ROW. A row in the log proves its dispatch. A row that is not there proves that nothing
was dispatched only when the log was open by then (log_opened), holds a dispatch at all, and no
agent of a session that names none ran meanwhile (undescribed). Every check that reads absence
asks these three; else it says NOT CHECKED. The opening row `plan-state.py init` writes is what
shows the log open before its first dispatch. It is in the log, so a log that is lost takes it
along. It is no agent's row: read_log leaves it out, and a log of nothing else reads as no log.
NOT COVERED: a log with no dispatch at all, whose hook may not be running; a hook that started
later than its run, whose first part then reads as never dispatched; a commit made in the second
the log opened, before it did; the time between two runs of one plan, when the hook writes
nothing; and a run started before 5.5.0, which has no opening row and is read from the log's
first row.

THE COMPARE TIME is the earlier of a commit's author and committer times. A committer time
alone moves when a commit is amended or rebased, so a review made after the green would read
as made before it; an author time alone can be set later than the commit. Neither is proof:
both are written by whoever commits. A time git cannot give is None, and the other one is used.
"""
import datetime
import fnmatch
import hashlib
import importlib.util
import json
import re
import subprocess
from pathlib import Path

LOG = Path(".claude") / "dispatch-log.jsonl"
OPENING = "open"    # the event of the row `plan-state.py init` writes as the log opens
# A master plan's sub-plans name the same commit `Sub-plan N Stage M green`; any other
# prefix is not a green commit.
STAGE_GREEN = re.compile(r"^(?:Sub-plan\s+(\d+)\s+)?Stage\s+(\d+)\s+green\b", re.I)
# A sub-plan's own number, from the master format's file name `<date>-<topic>-sub-NN-<slug>-plan.md`.
SUB_PLAN_FILE = re.compile(r"-sub-0*(\d+)(?:-|$)")


def own_sub_plan(plan):
    """The plan's own sub-plan number, read from its file name, or None for a plan that is
    not a sub-plan (or whose number cannot be read)."""
    # The last match: the number follows the topic, which may itself hold a `-sub-N-`.
    found = SUB_PLAN_FILE.findall(Path(str(plan)).stem)
    return int(found[-1]) if found else None


def green_stage(subject, sub_plan=None):
    """The stage a `Stage N green` subject closes for this plan, or None.

    A bare `Stage N green` counts as before. A master's `Sub-plan K Stage N green` counts
    only for the plan that is sub-plan K: on a branch several sub-plans share, sub-plan 3's
    `Sub-plan 3 Stage 1 green` must not back sub-plan 4's Stage 1 boxes. A plan whose own
    number cannot be read takes the bare form only."""
    m = STAGE_GREEN.match(subject.strip())
    if not m:
        return None
    if m.group(1) is None:
        return m.group(2)
    return m.group(2) if sub_plan is not None and int(m.group(1)) == sub_plan else None


SUB_PLAN_GREEN = re.compile(r"^Sub-plan\s+(\d+)\s+green\b", re.I)
# The first task commit of a plan, and a line a diff adds with a ticked box in it.
FIRST_TASK = re.compile(r"^(?:Sub-plan\s+\d+\s+)?(?:Stage\s+1\s+)?Task\s+1\.1\s*:", re.I)
TICKED = re.compile(r"^\+.*\[[xX]\]", re.M)
TASK_DONE = re.compile(r"^\s*[-*+]\s*\*\*Status:\*\*\s*\[[xX]\]", re.M)
PLAN_DATE = re.compile(r"^(\d{4}-\d{2}-\d{2})-")

# The tasks a commit SUBJECT names. One reader for the audit and the git ref hook
# (hooks/commit_check.py), so they cannot disagree about which commit is whose:
# case-insensitive, "Task 2.1", "task-2.1", "Task #2.1", "Tasks 2.1 and 2.2",
# "Task 1.1 + Task 1.2", and ranges within a stage, "Tasks 2.4-2.7".
TASK_LIST = re.compile(
    r"\btasks?\b\s*[:#-]?\s*(\d+\.\d+(?:\s*(?:,|&|\+|/|\band\b|\bto\b|-|\u2013|\u2014)\s*"
    r"(?:tasks?\b\s*[:#-]?\s*)?\d+\.\d+)*)", re.I)
TASK_RANGE_SEP = re.compile(r"^\s*(?:-|\u2013|\u2014|\bto\b)\s*$", re.I)


def subject_tasks(subject):
    """{'2.1', ...}: every task id the subject line names, ranges expanded."""
    out = set()
    for m in TASK_LIST.finditer(subject or ""):
        span = m.group(1)
        ids = list(re.finditer(r"\d+\.\d+", span))
        for i, cur in enumerate(ids):
            out.add(cur.group(0))
            if i == 0:
                continue
            prev = ids[i - 1]
            sep = re.sub(r"(?i)tasks?\b\s*[:#-]?", "", span[prev.end():cur.start()])
            (a_major, a_minor), (b_major, b_minor) = (
                map(int, prev.group(0).split(".")), map(int, cur.group(0).split(".")))
            if TASK_RANGE_SEP.match(sep) and a_major == b_major and a_minor < b_minor <= a_minor + 50:
                out.update(f"{a_major}.{n}" for n in range(a_minor + 1, b_minor))
    return out


# A dispatch counts toward a stage's claim only when its description names that stage and
# the claim's role; one naming a task (`Task 2.1`) is per-task work, never the stage's pass.
ROLE = {"review": re.compile(r"\breview|\bpass\b", re.I),
        "evaluator": re.compile(r"evaluat", re.I),
        "attack": re.compile(r"^(?!.*\breview).*(?:\battack|\bbreak\b)", re.I)}
GATE_REVIEW = re.compile(r"\bTier[- ]?2\b.*(?:review|pass)|\bwhole[- ](?:plan|diff)\b.*review", re.I)
NAMES_STAGE = re.compile(r"(?:Sub-plan\s+\d+\s+)?Stage\s+(\d+)\b", re.I)
NOT_UNNAMED = re.compile(r"\b(?:Stage|Task)s?\s*\d|\bTier[- ]?1\b|"
                         r"^\s*(?:fix(?:e[sd]|ing)?|appl(?:y|ie[sd]|ying)|(?:address|implement|repair)(?:e?s|ed|ing)?|"
                         r"(?:resolv|triag|remediat)(?:e[sd]?|ing|ion))\b", re.I)
# Which stages a description says were reviewed. It is not matched against wordings that count:
# there is always one more. What is only mentioned is taken out (`before Stage 3 starts`, `then
# Stage 3`, `Stage 3 waits`), a repair and a review of something else are no gate review, and of
# what is left the first stages named are the ones reviewed. Read off every such row in one
# owner's logs (2026-12-23: 151 rows of 65 shapes). It cannot tell a second list of stages
# from a mention, so `the Stage 2 diff and the Stage 3 diff` counts for Stage 2 alone.
_NEXT = r"(?:(?:\s*,)?\s*(?:&|\band\b|\bto\b|\bthrough\b)\s*(?:Stages?\s*)?|\s*,\s*Stages?\s*|[-\u2013](?=\d)(?:Stages?\s*)?)"
_NEXT_OF_MANY = r"(?:\s*(?:,\s*and\b|,|&|\band\b|\bto\b|\bthrough\b|-|\u2013)\s*(?:Stages?\s*)?)"
_FIRST = r"\d+(?!\w|\.\d)"
# `Stages 1-2, 6 files changed`: a count of something is no stage.
_NUMBER = _FIRST + r"(?!\s+(?:\w+\s+)?(?:files?|commits?|lines?|tests?|findings?|issues?)\b)"
STAGE_LIST = re.compile(rf"(?:\b|(?<=\d))(?:Stages\s*{_FIRST}(?:{_NEXT_OF_MANY}{_NUMBER})*"
                        rf"|Stage\s*{_FIRST}(?:{_NEXT}{_NUMBER})*)", re.I)
MENTION = re.compile(r"\b(?:before|after|until|then|while|when|once|since|so that|ahead of|blocks|waits? for)\b[^,;()]*"
                     r"|\bStages?\s*\d+\s+(?:waits?|starts?|begins?|opens?|needs?|is|can|will)\b[^,;()]*", re.I)
ACT = {"review": re.compile(r"\b(?:re-?)?review(?:s|ing)?\b|\b(?:second|independent|adversarial|deep|review|Tier[- ]?2)"
                            r"\b[\w\s-]{0,40}\bpass\b", re.I),
       "evaluator": re.compile(r"\bevaluat\w*", re.I),
       "attack": re.compile(r"\battack(?:s|ing)?\b(?![\s-]*(?:brief|report|form|trial)\b)|\bbreak\b", re.I)}
OTHER_THING = re.compile(r"(?<!sub-)(?<!sub )(?<!whole-)(?<!whole )\bplan\b(?!-|\s+diff\b)|\bpremises?\b", re.I)
REPAIR_OF = re.compile(r"\b(?:review|pass|evaluation|evaluator|attack)\b[\s:-]*(?:fix(?:es|ed|ing)?|findings|notes|comments)\b"
                       r"|\bStages?\s*[\d,\s&-]+(?:findings|comments)\b|\bfix(?:es|ing)?\s+(?:the\s+)?Stages?\b", re.I)
REPAIR = re.compile(r"^\s*(?:fix(?:e[sd]|ing)?|appl(?:y|ie[sd]|ying)|(?:address|implement|repair)(?:e?s|ed|ing)?|"
                    r"(?:resolv|triag|remediat)(?:e[sd]?|ing|ion))\b", re.I)
NAMES_SUB_PLAN = re.compile(r"\bSub(?:-plan)?[- ]*(\d+)\b", re.I)
TASK_REF = re.compile(r"\bTask\s+\d+\.\d+\b", re.I)
TASK_ID = re.compile(r"\bTask\s+(\d+)\.(\d+)\b", re.I)


class RecordError(Exception):
    """A history or a log that is there and cannot be read: never the same as an empty one."""


def ts(s):
    t = datetime.datetime.fromisoformat(str(s).replace("Z", "+00:00"))
    return t if t.tzinfo else t.replace(tzinfo=datetime.timezone.utc)


def _time(s):
    """ts(), or None for a time git could not format."""
    try:
        return ts(s)
    except ValueError:
        return None


# ---------------------------------------------------------------- commits

def _git(repo, *args):
    try:
        r = subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True,
                           errors="replace")
    except OSError as e:
        raise RecordError(f"cannot run git: {e}")
    return (r.stdout, None) if r.returncode == 0 else (None, r.stderr.strip() or "git failed")


def commits(repo):
    """Every commit HEAD holds, oldest first: sha, subject, author and committer time, the
    latest committer time among its parents (None for a root), and `compare`. A history can
    hold a commit whose date is malformed: that time is None, and the commit is kept."""
    out, err = _git(repo, "log", "--topo-order", "--reverse",
                    "--format=%H%x00%P%x00%aI%x00%cI%x00%s", "HEAD")
    if out is None:
        raise RecordError(f"git log failed in {repo}: {err}")
    when, rows = {}, []
    for line in out.split("\n"):
        parts = line.split("\x00", 4)
        if len(parts) != 5:
            continue
        sha, parents, author, committer, subject = parts
        author, committer = _time(author), _time(committer)
        when[sha] = committer
        rows.append({"sha": sha, "subject": subject, "author": author, "committer": committer,
                     "parent_committer": max((when[p] for p in parents.split() if when.get(p)),
                                             default=None),
                     "compare": min((t for t in (author, committer) if t), default=None)})
    return rows


def _snapshot_start(repo, plan, rows):
    """(start, anchor) from the audit's snapshot: the index this plan's range starts at, or,
    for a snapshot taken after a task was ticked, the sha of a commit inside the range."""
    key = hashlib.sha256(str(Path(plan).resolve()).encode()).hexdigest()[:16]
    try:
        doc = json.loads((Path(repo) / ".claude" / "plan-baseline" / f"{key}.json").read_text())
    except (OSError, ValueError):
        return None, None
    if not isinstance(doc, dict) or "repo_head" not in doc:
        return None, None
    if TASK_DONE.search(str(doc.get("text") or "")):
        return None, doc["repo_head"]
    if doc["repo_head"] is None:
        return 0, None  # taken before the repo's first commit
    return next((i + 1 for i, c in enumerate(rows) if c["sha"] == doc["repo_head"]), None), None


def _tracked(repo, plan, rows):
    """(added, anchor) for a plan kept in this repo: the index of the first commit that holds
    it, and the sha of the first one that is its run's (see THE PLAN'S RANGE, 3)."""
    top, _ = _git(repo, "rev-parse", "--show-toplevel")
    try:
        rel = Path(plan).resolve().relative_to(Path((top or "").strip() or "/nowhere").resolve())
    except ValueError:
        return None, None
    # -p and --follow: each entry shows this file alone, under the name it had. --follow also
    # crosses a copy, into another plan's history: the entry that made the copy is the last read.
    out, _ = _git(repo, "--literal-pathspecs", "log", "--follow", "-p", "--format=%x1e%H",
                  "HEAD", "--", str(rel))
    touched, ticks = set(), set()
    for entry in (out or "").split("\x1e")[1:]:
        sha = entry.split("\n", 1)[0].strip()
        touched.add(sha)
        if TICKED.search(entry):
            ticks.add(sha)
        if "\ncopy from " in entry:
            break
    return (next((i for i, c in enumerate(rows) if c["sha"] in touched), None),
            next((c["sha"] for c in rows if c["sha"] in ticks), None))


COMPLETED_NOTE = re.compile(r"^\*\*Completed:\*\*.*(?:\n(?!\s*$|\*\*|#).*)*", re.M)  # with the lines it wraps onto


# A sha a Completed line starts from, `<base>..<tip>` or `base <base>`: the plan before's last.
STARTS_FROM = re.compile(r"\b(?:base(?:\s+commit)?|over|from|since|onto|on top of|after)\b[\s:(`*]*$", re.I)


def completed_shas(plan):
    """The commits the plan's `**Completed:**` line names as its own, as a tuple of prefixes."""
    try:
        said = COMPLETED_NOTE.search(Path(plan).read_text(errors="replace"))
    except OSError:
        return ()
    text = said.group(0) if said else ""
    return tuple(m.group(0) for m in re.finditer(r"\b[0-9a-f]{7,40}\b(?!`?\s*\.\.)", text)
                 if not STARTS_FROM.search(text[:m.start()]))


def _shown(repo, plan, rows, closed, still_open, default):
    """The part that shows it is this plan's; `default` when none does, or no better than it.
    What one plan commits after its last green stands in the next plan's part, unless a
    `Sub-plan K green` ends its own. So in a `still_open` part nothing before its first task
    counts, nor a commit of records alone."""
    at = {c["sha"]: i for i, c in enumerate(rows)}

    def ended(part):    # a part's commits and the green that closed it
        end = at[part[-1]["sha"]] + 1 if part else len(rows)
        return [c["sha"] for c in part] + [c["sha"] for c in rows[end:end + 1]]

    def begun(part):
        first = next((i for i, c in enumerate(part) if FIRST_TASK.match(c["subject"])), len(part))
        return [c["sha"] for c in part[first:]]
    named = completed_shas(plan)
    folder = f"proof/{Path(plan).stem}/"
    out, _ = _git(repo, "--literal-pathspecs", "log", "--format=%H", "HEAD", "--", folder)
    wrote = set((out or "").split())
    with_code = {s for s in wrote if any(not f.startswith("proof/") for f in files_of(repo, s))}

    def shows(shas, records):
        return (sum(s.startswith(named) for s in shas), sum(s in records for s in shas))
    counts = [(shows(ended(p), wrote), p is default, p) for p in closed] + [
        (shows(begun(p), with_code), p is default, p) for p in still_open]
    return max(counts, key=lambda c: c[:2])[2] if counts else default


def _starts_plan(subject, held):
    """Whether a subject is the form a new plan's first task commit has: `Task 1.1: <title>`,
    or `Stage 1 Task 3.1…` for a task this plan does not hold."""
    if FIRST_TASK.match(subject):
        return True
    m = OPENS_AS_TASK.match(subject)
    return m is not None and m.group(2) == "1" and held is not None and not any(
        t in held[1] for t in own_tasks(subject))


def _runs_on(later, done, own, held, ours):
    """Whether a run goes on past a `Sub-plan K green`: a commit of `later`, those after it,
    opens or greens a stage past the first that the plan holds and the run has not greened
    (`done`). A task of Stage 1 and then its green is a new plan's start, and ends the search.
    With none of these there, `ours` decides: whether the run is known to be this plan's, and
    one no such green closes."""
    if not done or held is not None and held[0] <= done:
        return False
    started = regreened = False
    for c in later:
        stage, opened = _green(c, own), opened_stages(c["subject"], own, held)
        if stage is None:
            if opened - done - {1}:
                return True
            task = OPENS_AS_TASK.match(c["subject"])    # `Stage 1 Task 3.1`: a later sub-plan's
            started = (started or 1 in opened or task is not None and task.group(2) == "1"
                       or FIRST_TASK.match(c["subject"]) is not None)
        elif stage == 1:
            if started:
                return False
            regreened = True
        elif stage not in done and (held is None or stage in held[0]):
            return not regreened
    return ours and not started


def _parts(rows, own, known, held):
    """[(K, commits)]: the history cut into plans, K the sub-plan whose green closes the part,
    or None. `known`: the first commit is the start of a run, so a second `Stage 1 green`
    right after the first may be that run's own and is no cut. `held`: plan_holds()."""
    parts, begin, green, stages, fresh = [], 0, None, [], False
    for i, c in enumerate(rows):
        closed = SUB_PLAN_GREEN.match(c["subject"])
        if closed and _runs_on(rows[i + 1:], set(map(int, stages)), own, held,
                               known and own is None and not parts):
            continue
        if closed:
            parts.append((int(closed.group(1)), rows[begin:i]))
            begin, green, stages, fresh = i + 1, None, [], False
            continue
        stage = green_stage(c["subject"], own)
        if stage is None:
            fresh = fresh or _starts_plan(c["subject"], held)
            continue
        if stage == "1" and fresh and "1" in stages and not (known and stages[-1] == "1"):
            parts.append((None, rows[begin:green + 1]))
            begin, stages = green + 1, []
        green, fresh = i, False
        stages.append(stage)
    return parts + [(None, rows[begin:])]


def plan_commits(repo, plan):
    """This plan's commits on HEAD, oldest first (see THE PLAN'S RANGE)."""
    rows, own = commits(repo), own_sub_plan(plan)
    start, anchor = _snapshot_start(repo, plan, rows)
    if start is not None:
        parts = _parts(rows[start:], own, True, plan_holds(plan))
        if own is None:
            return parts[0][1]
        return next((p for k, p in parts if k == own),
                    next((p for k, p in parts if k is None), []))
    added = None
    if anchor is None:
        added, anchor = _tracked(repo, plan, rows)
    m = PLAN_DATE.match(Path(plan).name)
    if added is not None:
        rows = rows[added:]
    elif m:
        day = datetime.date.fromisoformat(m.group(1))
        rows = rows[next((i for i, c in enumerate(rows)
                          if (c["author"] or c["committer"] or ts("0001-01-01")).date() >= day),
                         len(rows)):]
    parts = _parts(rows, own, False, plan_holds(plan))
    mine = [p for k, p in parts if own is not None and k == own]
    unclosed = [p for k, p in parts if k is None]
    if mine:
        return _shown(repo, plan, rows, mine, unclosed, mine[0])
    parts = [p for k, p in parts if own is None or k is None]
    held = next((p for p in parts if any(c["sha"] == anchor for c in p)), None)
    return held if held is not None else _shown(repo, plan, rows, [], parts, parts[-1])


def _green(commit, own):
    stage = green_stage(commit["subject"], own)
    return int(stage) if stage is not None else None


def green_commits(repo, plan):
    """The plan's `Stage N green` commits, oldest first, each with its `stage`."""
    own = own_sub_plan(plan)
    return [{**c, "stage": _green(c, own)} for c in plan_commits(repo, plan)
            if _green(c, own) is not None]


def files_of(repo, sha):
    """The paths a commit adds, changes or deletes. For a merge, those it holds otherwise
    than every parent: files both sides changed, and what was edited while resolving."""
    out, err = _git(repo, "diff-tree", "--root", "--cc", "--no-commit-id", "--name-only", "-r",
                    "-z", sha)
    if out is None:
        raise RecordError(f"cannot read {sha[:8]} in {repo}: {err}")
    return [p for p in out.split("\0") if p]


# `RED: <command> failed at <UTC time> — <first failing line>` (dispatch.md), which a commit
# body may wrap. The time is what makes it a run and not a claim; it is not judged.
RED_LINE = re.compile(r"^\s*(?:[-*]\s+)?[`*]*RED[`*]*:(?:(?!\n\s*\n).)*?\bfailed\s+at\b(?:(?!\n\s*\n).){1,30}?"
                      r"(?<!\d)\d{1,2}:\d{2}", re.M | re.S)


def unseen_red(repo, sha):
    """Whether a task commit's trailer says a subagent did the work and its body does not show
    the test red first. This session watched an inline task's red run; a subagent's is seen
    only in what it reports. A commit that changes nothing outside proof/ ran no task."""
    out, err = _git(repo, "log", "-1", "--format=%s%x00%(trailers:key=Executor,valueonly,unfold)%x00%b", sha)
    if out is None:
        raise RecordError(f"cannot read {sha[:8]} in {repo}: {err}")
    subject, trailer, body = out.split("\x00", 2)
    if not subject_tasks(subject) or RED_LINE.search(body) or not any(
            v.strip().startswith("dispatched") for v in trailer.splitlines()):
        return False
    return any(not f.startswith("proof/") for f in files_of(repo, sha))


def own_tasks(subject):
    """The tasks a commit's subject says it is for, not those it only mentions: the ones
    before the first colon, else those of the stage it opens with, else all it names.
    `Stage 1 gate fix: refuse it until Task 3.2` is not Task 3.2's."""
    ids = subject_tasks(subject)
    head, stage = subject_tasks(subject.split(":")[0]), NAMES_STAGE.match(subject.strip())
    if head:
        return head
    if stage:
        return [t for t in ids if t.split(".")[0] == stage.group(1)]
    return ids


PLAN_HEADING = re.compile(r"^\s*(?:#{1,5}\s+Stage\s+(\d+)\b|#{2,5}\s+Task\s+(\d+)\.(\d+))", re.I | re.M)


def plan_holds(plan):
    """({stage}, {task id: its stage}) by the plan's headings, or None for one that lists no
    `Task N.M` (a master, a cut fixture): it says nothing of what is not in it. A task's stage
    is the heading it stands under, not its first number: a sub-plan's Stage 1 can hold Task
    3.1. A task under no stage heading goes by its number."""
    try:
        text = Path(plan).read_text(errors="replace")
    except OSError:
        return None
    stages, tasks, now = set(), {}, None
    for stage, major, minor in PLAN_HEADING.findall(text):
        if stage:
            now = int(stage)
            stages.add(now)
        else:
            tasks.setdefault(f"{int(major)}.{int(minor)}", int(major) if now is None else now)
    return (stages | set(tasks.values()), tasks) if tasks else None


def green_holds(repo, plan):
    """The first `Stage N green` of each stage the plan holds, with the `files` it changes
    itself: no check and no review ran on them. Any other is in after_green()."""
    first, held = {}, plan_holds(plan)
    for c in green_commits(repo, plan):
        if held is None or c["stage"] in held[0]:
            first.setdefault(c["stage"], c)
    return [{**c, "files": files_of(repo, c["sha"])} for c in first.values()]


OF_SUB_PLAN = re.compile(r"\s*Sub-plan\s+(\d+)\s+(?:Stage|Tasks?)\s+\d", re.I)
OPENS_AS_TASK = re.compile(r"\s*(?:Sub-plan\s+(\d+)\s+)?(?:Stage\s+(\d+)\s+)?Tasks?\s+\d+\.\d+(?![.\w])", re.I)


def opened_stages(subject, own, held):
    """The stages whose work a commit's subject says it is: it opens as a task the plan
    holds, `[Stage 2 ]Task 2.1…`, of this sub-plan and under the stage it names. A subject that
    only mentions one (`Refactor ahead of Task 2.1`, a proof made again) opens none. For a
    plan that lists no task (`held` None), every task it is for counts."""
    tasks = own_tasks(subject)
    if held is None:
        return {int(t.split(".")[0]) for t in tasks}
    m = OPENS_AS_TASK.match(subject)
    if m is None or m.group(1) and int(m.group(1)) != own:
        return set()
    stages = {held[1][t] for t in tasks if t in held[1]}
    return stages if m.group(2) is None else stages & {int(m.group(2))}


def after_green(repo, plan):
    """The commits between each `Stage N green` and the next stage's first task commit, or
    after the last green: sha, subject, times, `stage` (N), `green` (its sha) and `files`.
    A subject is not taken at its word: only the next stage's own task ends the stretch
    (opened_stages), or a slip in a name would hide all that follows. Stages may run out of
    number order, so `next` is the stage whose green comes next; while none has come, the
    lowest one with a task commit. A stage that went green with no commit for a task of it
    begins at the first commit naming the stage. A green commit is no exception: one more
    green of a stage already green, and the `Sub-plan K green` that ends the plan, are here
    too, after the green before them. Once every stage is green, a commit of another sub-plan
    (`Sub-plan 3 Stage 1 …`) ends the list.
    NOT SEEN: a late fix committed as a real task of the next stage."""
    own, out, green, done, held = own_sub_plan(plan), [], None, {}, plan_holds(plan)

    def green_of(c):
        stage = _green(c, own)
        return stage if held is None or stage in held[0] else None
    commits_ = plan_commits(repo, plan)
    if own is not None and commits_:
        rows = commits(repo)
        end = next(i for i, c in enumerate(rows) if c["sha"] == commits_[-1]["sha"]) + 1
        shut = SUB_PLAN_GREEN.match(rows[end]["subject"]) if end < len(rows) else None
        commits_ = commits_ + (rows[end:end + 1] if shut and int(shut.group(1)) == own else [])
    opens = [opened_stages(c["subject"], own, held) for c in commits_]
    greens = [green_of(c) for c in commits_]
    whole = set(greens) - set().union(*opens) - {None}
    for i, c in enumerate(commits_):
        theirs = OF_SUB_PLAN.match(c["subject"])
        if held is not None and held[0] <= set(done) and theirs and int(theirs.group(1)) != own:
            break   # every stage of this plan is green: another sub-plan's run
        named = NAMES_STAGE.match(c["subject"])
        begun = (opens[i] | ({int(named.group(1))} & whole if named else set())) - set(done)
        if held is not None:
            to_come = [s for s in greens[i:] if s is not None and s not in done]
            begun &= set(to_come[:1] or sorted(set().union(*opens) - set(done))[:1])
        stage = greens[i]
        if stage is not None:
            if stage in done:
                out.append({**c, "stage": stage, "green": done[stage], "files": files_of(repo, c["sha"])})
            green = (stage, c["sha"])
            done[stage] = c["sha"]
        elif green and begun:
            green = None
        elif green:
            out.append({**c, "stage": green[0], "green": green[1],
                        "files": files_of(repo, c["sha"])})
    return out


# ----------------------------------------------------------- the dispatch log

def read_log(repo):
    """The rows the hook wrote, or None when there is no log or it holds an opening row and
    nothing else. OSError for a log that is there and cannot be read."""
    rows = _log_rows(repo)
    if not rows:
        return rows
    return [r for r in rows if r["event"] != OPENING] or None


def log_opened(repo, plan):
    """The time from which the log is known to have been open for this plan, or None: its own
    opening row, else the log's first row, which an earlier run may have written."""
    own, every = [], []
    for row in _log_rows(repo) or []:
        try:
            when = ts(row.get("ts"))
        except (TypeError, ValueError):
            continue
        every.append(when)
        if row["event"] == OPENING and Path(str(row.get("plan"))).name == Path(plan).name:
            own.append(when)
    return min(own or every, default=None)


def _log_rows(repo):
    """Every row of the log, or None when there is no log. A row that is not JSON is skipped."""
    path = Path(repo) / LOG
    if not path.exists():
        return None
    rows = []
    for line in path.read_text(errors="replace").splitlines():
        try:
            row = json.loads(line)
        except ValueError:
            continue
        if isinstance(row, dict) and row.get("event"):
            rows.append(row)
    return rows


def dispatch_rows(repo):
    """(rows, why): the `dispatch` rows with a readable time, and why there are none — `no
    dispatch log`, `no readable row in the dispatch log` or `no dispatch rows` — or None.
    RecordError for a log that cannot be read. Codex's hooks see no dispatch, so its log
    holds `start` and `stop` rows alone: that is a log that cannot answer, never `no review
    was dispatched`."""
    try:
        rows = read_log(repo)
    except OSError as e:
        raise RecordError(f"cannot read the dispatch log: {e}")
    if rows is None:
        return [], ("no agent's row in the dispatch log" if (Path(repo) / LOG).exists()
                    else "no dispatch log")
    if not rows and (Path(repo) / LOG).stat().st_size:
        return [], "no readable row in the dispatch log"
    out = []
    for row in rows:
        if row.get("event") != "dispatch":
            continue
        try:
            ts(row.get("ts"))
        except (TypeError, ValueError):
            continue
        out.append(row)
    return out, None if out else "no dispatch rows"


def stages_of(description, role):
    """The stages a dispatch reviewed (or evaluated), by its description; a range is all of it."""
    d = MENTION.sub(" ", " ".join(description.split()))
    m = STAGE_LIST.search(d)
    # An attack is on the checks of tasks, and may name them; a review that names one is that task's.
    if (m is None or REPAIR.match(d) or role != "attack" and TASK_REF.search(description) or not ACT[role].search(d)
            or OTHER_THING.search(d) or REPAIR_OF.search(d)):
        return set()
    out, last = set(), None
    for sep, number in re.findall(r"(\bto\b|\bthrough\b|-|\u2013)?\s*(?:Stages?\s*)?(\d+)", m.group(0), re.I):
        n = int(number)
        out |= set(range(last, n + 1)) if sep and last is not None and 0 <= n - last < 30 else {n}
        last = n
    return out


def counts_for(row, stage, role, task=None, own=None):
    """A stage claim takes a dispatch that reviewed Stage N (stages_of), not one that mentions
    it, and in sub-plan `own` none that names another sub-plan. A per-task
    (Tier-1) claim, `task` = (N, M), takes one naming that `Task N.M` and the role: the
    task's own number carries its stage, so N must be this gate's."""
    d = row.get("description") or ""
    sub = NAMES_SUB_PLAN.search(d)
    if ROLE[role].search(d) is None or sub and own is not None and int(sub.group(1)) != own:
        return False
    if role == "attack" and sub and own is None:    # another plan's: this one has no sub-plans
        return False
    if task is not None:
        named = [(int(a), int(b)) for a, b in TASK_ID.findall(d)]
        return task[0] == stage and named == [task]
    return stage in stages_of(d, role)


def gate_rows(rows, stage, role, own=None):
    """The dispatch rows that count for Stage N's gate in that role, as logged."""
    return [r for r in rows if counts_for(r, stage, role, own=own)]


def stages_done(repo, plan, text, skip=()):
    """(stages with a green of their own, tasks its commits name, stages excused from the attack).
    A `Stage N green` is this plan's when a commit naming a task of that stage stands before it: one
    of another plan's can stand after this plan's file and before its work. Where no commit before it
    names a task of the stage, the plan's own ticked gate says whose it is.
    A stage is excused when git holds its green and no later commit names a task of it: it may have
    closed before anybody asked for an attack, or skipped it, and the two look the same. Nothing else
    excuses one, not a tick, a date or a log. A later commit that names no task cannot be told.
    The one answer of the state tool, the audit and the commit check. A green among the commits `skip`
    is not counted."""
    if _git(repo, "rev-parse", "--verify", "--quiet", "HEAD^{commit}")[0] is None and _git(repo, "rev-parse", "--git-dir")[0] is not None:
        return set(), set(), set()      # no commit yet
    cs = _sheets()
    own, tasks = own_sub_plan(plan), {t["task"]: t["stage"] for t in cs.task_lines(text)}
    greens, closed = {g["sha"]: int(g["stage"]) for g in green_commits(repo, plan)}, cs.closed_stages(text)
    done, worked, unsure, again = set(), set(), set(), set()
    for c in plan_commits(repo, plan):
        sub = OF_SUB_PLAN.match(c["subject"])
        if c["sha"] in greens:
            stage = greens[c["sha"]]
            if c["sha"] not in skip:
                (done if any(tasks.get(t) == stage for t in worked) else unsure).add(stage)
                again.discard(stage)
        elif sub is None or int(sub.group(1)) == own:
            named = set(own_tasks(c["subject"]))
            worked |= named
            again |= {tasks.get(t) for t in named}
    greens = done | (unsure & closed)
    return greens, worked, greens - again


def attackers(repo, plan, stage, commit):
    """The types of the agents the log says attacked Stage N's checks after `commit`; empty when a
    row of theirs names no type."""
    when = _time((_git(repo, "log", "-1", "--format=%cI", f"{commit}^{{commit}}")[0] or "").strip())
    rows = gate_rows([r for r in dispatch_rows(repo)[0] if ts(r["ts"]) >= when], stage, "attack", own=own_sub_plan(plan))
    kinds = {str(r.get("subagent_type") or r.get("agent_type") or r.get("agent_name") or "") for r in rows}
    return set() if "" in kinds else kinds


def attack_seen(repo, plan, stage, commit):
    """(True, None) when the log holds a dispatch of an attack on Stage N's checks made after
    `commit`, the one the report says was attacked; (False, None) when it can tell that there was
    none; (None, why) when it cannot: no such commit here, a log that names no dispatch, one not
    known to have been open by then, or agents of a session that names none."""
    out, _ = _git(repo, "log", "-1", "--format=%cI", f"{commit}^{{commit}}")
    when = _time((out or "").strip())
    if when is None:
        return None, f"this repository has no commit {commit}"
    try:
        rows, why = dispatch_rows(repo)
        if why:
            return None, why
        if gate_rows([r for r in rows if ts(r["ts"]) >= when], stage, "attack", own=own_sub_plan(plan)):
            return True, None
        opened = log_opened(repo, plan)
        if opened is None or opened > when:
            return None, f"the dispatch log is not known to have been open at {commit}, the commit attacked"
        if any(t >= when for t, _ in undescribed(repo)):
            return None, f"agents ran after {commit} in a session whose log names no dispatch"
    except (RecordError, OSError) as e:
        return None, str(e)
    return False, None


def _sheets():
    spec = importlib.util.spec_from_file_location("check_sheet", Path(__file__).resolve().with_name("check_sheet.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _in(repo, old, new):
    """Whether commit `new` holds commit `old`."""
    return _git(repo, "merge-base", "--is-ancestor", old, new)[0] is not None


def _holds(repo, old, new):
    """Whether commit `new` holds commit `old`, or the one a rebase or an amend made of it: a commit
    of the same author time and title. What an amend changed is not compared here."""
    if _in(repo, old, new):
        return True
    mark = _git(repo, "log", "-1", "--format=%at %s", old)[0]
    return bool(mark) and mark.strip() in (_git(repo, "log", "--format=%at %s", new)[0] or "").splitlines()


def _changed(repo, old, new, plan):
    """The files that differ between two commits, the stage's records and the plan itself left out."""
    out, err = _git(repo, "diff", "--name-only", "-z", old, new)
    if out is None:
        raise RecordError(err)
    return [f for f in out.split("\0") if f and not f.startswith("proof/") and Path(f).name != Path(plan).name]


def _no_fix(repo, plan, broke, held):
    """Why the commit a break is said to hold on cannot hold its fix, or None."""
    if _git(repo, "rev-parse", "--verify", "--quiet", f"{held}^{{commit}}")[0] is None:
        return f"this repository has no commit {held}"
    if _git(repo, "rev-parse", "--verify", "--quiet", f"{broke}^{{commit}}")[0] is None:
        return None     # rewritten since: which came first cannot be told
    if _in(repo, held, broke):
        return f"{held} is not later than {broke}, where it broke"
    tree = _git(repo, "rev-parse", f"{held}^{{tree}}")[0]
    if not _holds(repo, held, "HEAD") and tree.strip() not in (_git(repo, "log", "--format=%T")[0] or "").split():
        return f"{held} is not in this branch"      # nor one with the same files, as an amended title leaves
    return None if _changed(repo, broke, held, plan) else f"nothing but the plan and its records changed between {broke} and {held}"


def not_fixed(repo, plan, report):
    """[(the case, the round it broke in, why)]: the breaks a report closes on commits none of which
    can hold the fix. The owner's words beside the agent stand for that round."""
    cs, out = _sheets(), []
    for case, broke, rounds in cs.closed_breaks(report):
        whys = [None if cs.OWNER_SAID.search(r["agent"] or "") else _no_fix(repo, plan, broke["commit"], r["commit"]) for r in rounds]
        if all(whys):
            out.append((case, broke, whys[-1]))
    return out


def _since_tried(repo, plan, text, cs, task, on, rounds):
    """(what the attack on one check owes because of when the check was built, what cannot be told of
    a change made since). `on`: the rounds that tried it on a case of its own, as check_sheet.tried gives
    them; of all `rounds`, the last one that tried it on anything says since when."""
    here = [c for c in (r["commit"] for r, _ in on) if c and _git(repo, "rev-parse", "--verify", "--quiet", f"{c}^{{commit}}")[0] is not None]
    if not here:
        return None, None
    built = next((c["sha"] for c in plan_commits(repo, plan) if task in own_tasks(c["subject"])), None)
    if built and not any(_holds(repo, built, c) for c in here) and not any(cs.OWNER_SAID.search(r["agent"] or "") for r, _ in on):
        return (f"Task {task}: an attack on a commit that holds its check: the first commit of the task is {built[:12]}, "
                f"which {here[-1]} does not hold"), None
    last = [r["commit"] for r in rounds if r["commit"] and not cs.INLINE.match(r["agent"] or "") and any(c["task"] == task and c["verdict"] and c["came"] for c in r["cases"])]
    here = [c for c in last if _git(repo, "rev-parse", "--verify", "--quiet", f"{c}^{{commit}}")[0] is not None] or here
    files, named = _changed(repo, here[-1], "HEAD", plan), cs.program_files(text, task)
    if named:
        files = [f for f in files if any(f == n or f.endswith("/" + n) or f.startswith(n.rstrip("/") + "/") or fnmatch.fnmatch(f, n)
                                         for n in named)]
    return None, files and (f"whether Task {task}'s check still holds: NOT CHECKED, it was last tried at {here[-1]} and "
                            f"{', '.join(files[:3])}{f' and {len(files) - 3} more' if len(files) > 3 else ''} changed since")


def attack_owed(repo, plan, text, stage, sheet, report):
    """(what Stage N still owes of its attack, a phrase each; what could not be told, or None).
    The one answer of the state tool, the audit and the commit check. `text`, `sheet` and `report`
    are the files' text, `report` None where there is none; `repo` holds the run's dispatch log.
    Beside what the report says of itself (check_sheet.attack_problems), git says whether a break was
    tried again on a later commit that changes something, and whether each check was there when it
    was attacked; the log says who ran it. An `Agent:` line that quotes the owner is taken at the
    owner's word: a retry's for the breaks it closes, an attack's for the checks it tried and for
    who ran it. A commit that is gone cannot be compared, and then nothing is owed for it.
    It cannot tell whether a change made after an attack alters what was tried: it names the files."""
    cs, stage = _sheets(), int(stage)
    own = cs.sheet_path(repo, plan, stage).relative_to(repo) if Path(repo) in cs.sheet_path(repo, plan, stage).parents else None
    then = lambda commit: own and _git(repo, "show", f"{commit}:{own.as_posix()}")[0]     # None with proof/ out of git
    owed = cs.attack_problems(text, sheet, report, stage, then)
    if report is None:
        return owed, None
    untold = []
    for case, _, why in not_fixed(repo, plan, report):
        task = f"Task {case['task']}: " if case["task"] else ""
        owed.append(f"{task}`{case['words']}` tried again on a commit that can hold its fix: {why}")
    if not cs.attacked(text, sheet, stage):
        return owed, None
    rounds = [r for r in cs.read_attack(report) if r["agent"] and not r["blank"]]
    rounds = [r for r in rounds if r["kind"] == "Attack"] or rounds     # a report of retries alone is asked who ran it too
    vouched = any(cs.OWNER_SAID.search(r["agent"]) for r in rounds)
    for task, on in cs.tried(text, sheet, stage, report, then).items():
        late, since = _since_tried(repo, plan, text, cs, task, on, cs.read_attack(report))
        owed += [late] if late else []
        untold += [since] if since else []
        if on and not any(known for _, known in on):
            untold += [f"whether Task {task}'s check met a case its sheet did not list: NOT CHECKED, the sheet lists it now "
                       "and git holds none from the time"]
    if owed:
        return owed, None
    others = [r for r in rounds if not cs.INLINE.match(r["agent"])]
    if not vouched and others:      # one of the attacks the log shows is enough: a second one adds to it
        seen = {r["commit"]: attack_seen(repo, plan, stage, r["commit"]) for r in others}
        shown = [r for r in others if seen[r["commit"]][0]]
        whys = [why for got, why in seen.values() if got is None]
        if not shown and not whys:
            return [f"a dispatch of the attack: the log was open and names none after {others[0]['commit']}. Its description is "
                    f"`Stage {stage} attack`; one that ran under another name is the owner's to vouch for, quoted after `Agent:`"], None
        kinds = set().union(*(attackers(repo, plan, stage, r["commit"]) or {""} for r in shown))
        if shown and "" not in kinds and not any(k.lower().split(":")[-1] in r["agent"].lower() for r in others for k in kinds):
            return [f"the agent that ran the attack, after `Agent:`: the log says {' or '.join(sorted(kinds))}, "
                    f"the report `{others[0]['agent']}`"], None
        untold += [f"who ran the attack on Stage {stage}: NOT CHECKED, {whys[0]}"] if not shown else []
    return [], "; ".join(untold) or None


def unnamed_review(row):
    """Whether a dispatch is a gate review that names no stage and no task ("Tier-2 review,
    whole plan diff"): only its time says which stage it read. The word review is not enough
    ("review existing parser"): a reviewer agent ran it, or it says which gate review it is.
    One that names a stage is that stage's alone, and a repair ("Fix Tier-2 review findings")
    is no review."""
    d = row.get("description") or ""
    agent = str(row.get("subagent_type") or row.get("agent_name") or "")
    if NOT_UNNAMED.search(d) or ROLE["evaluator"].search(d) or not ROLE["review"].search(d):
        return False
    return "review" in agent.lower() or GATE_REVIEW.search(d) is not None


TASK_OPENS = re.compile(r"^\s*(?:Sub-plan\s+\d+\s+)?(?:Stage\s+\d+\s+)?Task\s+\d+\.\d+\s*:", re.I)
CHECKS_WORK = re.compile(r"\b(?:re-?)?reviews?\b(?!-)|\bTier[- ]?\d|\bsecond pass\b|\bevaluat|\bverif|"
                         r"\bprov(?:e|es|ing)\b|\battack(?:s|ing)?\b", re.I)


def does_task(row, task, own=None):
    """Whether a dispatch is the work of Task N.M (`task`, a string), in sub-plan `own`. Its
    description names the task, best as `Stage N Task N.M: …` (dispatch.md), and is not a
    review or a proof of it: a reviewer or verifier agent ran no task, and a description that
    does not open with the task and a colon says so in words. A row naming another sub-plan
    is that one's."""
    d = str(row.get("description") or "")
    agent = str(row.get("subagent_type") or row.get("agent_name") or "")
    sub = re.search(r"\bSub-plan\s+(\d+)\b", d, re.I)
    if task not in own_tasks(d) or sub and own is not None and int(sub.group(1)) != own:
        return False
    if re.search(r"(?<![a-z])(?:review|verif|evaluat)", agent, re.I):
        return False
    return TASK_OPENS.match(d) is not None or CHECKS_WORK.search(d) is None


def undescribed(repo):
    """The `start` rows of sessions that logged no `dispatch` row: agents whose work the log
    cannot name (Codex's hooks see no dispatch), as (time, row)."""
    rows = read_log(repo) or []
    told = {r.get("session_id") for r in rows if r.get("event") == "dispatch"}
    out = []
    for r in rows:
        if r.get("event") != "start" or r.get("session_id") in told:
            continue
        try:
            out.append((ts(r.get("ts")), r))
        except (TypeError, ValueError):
            continue
    return out


def own_commits(repo, plan):
    """plan_commits() from the first commit that is the plan's own work: one that names a task,
    or closes a stage. The part before it can hold the close-out of the plan before."""
    own, rows = own_sub_plan(plan), plan_commits(repo, plan)
    first = next((i for i, c in enumerate(rows)
                  if subject_tasks(c["subject"]) or _green(c, own) is not None), len(rows))
    return rows[first:]


def moved_date(commit):
    """(kind, what to say) of a commit whose date was moved, else (None, None): `backdated`
    for one committed before its parent, `two dates` for one written at another time."""
    a, c, parent = commit["author"], commit["committer"], commit["parent_committer"]
    if c and parent and c < parent:
        return "backdated", f"committed {c.isoformat()}, before its parent {parent.isoformat()}"
    if a and c and a != c:
        return "two dates", f"two dates: written {a.isoformat()}, committed {c.isoformat()}"
    return None, None
