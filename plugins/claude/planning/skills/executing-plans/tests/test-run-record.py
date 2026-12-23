#!/usr/bin/env python3
"""Fixture suite for run_record.py — run directly (repo convention):

    python3 core/skills/executing-plans/tests/test-run-record.py

WHAT THIS SUITE IS REALLY GUARDING. The audit, the ledger check, the dispatch check and
the commit hook all read a run's commits and its dispatch log. Each reading them its own
way is how one accepted a green commit another could not see. run_record.py is the one
reading, so what it returns is pinned here: which commits are this plan's, the time a
review is compared with, which dispatches count for a gate, and what landed after a green.
"""
import importlib.util
import itertools
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
MODULE = HERE.parent / "scripts" / "run_record.py"

passed = failed = 0


def check(name, cond, detail=""):
    global passed, failed
    if cond:
        passed += 1
        print(f"  ok    {name}")
    else:
        failed += 1
        print(f"  FAIL  {name}")
        if detail:
            print(f"        | {str(detail)[:900]}")


if not MODULE.exists():
    print(f"FAIL: {MODULE} does not exist")
    sys.exit(1)
spec = importlib.util.spec_from_file_location("run_record", MODULE)
rr = importlib.util.module_from_spec(spec)
spec.loader.exec_module(rr)

GIT_ENV = {**os.environ, "GIT_CONFIG_GLOBAL": "/dev/null", "GIT_CONFIG_NOSYSTEM": "1",
           "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@t", "GIT_COMMITTER_NAME": "t",
           "GIT_COMMITTER_EMAIL": "t@t"}


def git(repo, *args, author=None, committer=None):
    env = dict(GIT_ENV)
    if author:
        env["GIT_AUTHOR_DATE"] = env["GIT_COMMITTER_DATE"] = author
    if committer:
        env["GIT_COMMITTER_DATE"] = committer
    return subprocess.run(["git", "-C", str(repo), *args], env=env, capture_output=True,
                          text=True, check=True).stdout.strip()


def mkrepo(root, name):
    repo = Path(root) / name
    repo.mkdir()
    git(repo, "init", "-q", "-b", "work", "--template=")
    (repo / ".claude").mkdir()
    (repo / ".gitignore").write_text(".claude/\n")
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", "base", author=at("08:00"))
    return repo


def at(hhmm, day="2026-12-19"):
    return f"{day}T{hhmm}:00+00:00"


def commit(repo, subject, hhmm, files=None, committer=None, body=None):
    for rel, text in (files or {}).items():
        (repo / rel).parent.mkdir(parents=True, exist_ok=True)
        (repo / rel).write_text(text)
    git(repo, "add", "-A")
    msg = subject + (f"\n\n{body}" if body else "")
    git(repo, "commit", "-q", "--allow-empty", "-m", msg, author=at(hhmm),
        committer=at(committer) if committer else None)
    return git(repo, "rev-parse", "HEAD")


def baseline(repo, plan):
    """The audit's own snapshot of the plan, taken as plan-state.py init takes it."""
    subprocess.run([sys.executable, str(HERE.parent / "scripts" / "plan-flip-audit.py"),
                    str(plan), "--snapshot", "--repo", str(repo)], check=True,
                   capture_output=True)


def write_log(repo, rows):
    (repo / ".claude" / "dispatch-log.jsonl").write_text(
        "".join(json.dumps(r) + "\n" for r in rows))


def dispatch(hhmm, description, stype="planning:code-reviewer"):
    return {"ts": at(hhmm), "event": "dispatch", "session_id": "s", "subagent_type": stype,
            "description": description}


print("run_record — one reading of a run's commits and dispatches")
print()

with tempfile.TemporaryDirectory() as t:
    plans = Path(t) / "records"
    plans.mkdir()
    plan = plans / "2026-12-19-fixture-plan.md"
    plan.write_text("# Project Plan: fixture\n")

    # ---- green commits
    repo = mkrepo(t, "greens")
    commit(repo, "Stage 1 green", "07:00")          # an earlier plan's, before the snapshot
    baseline(repo, plan)
    commit(repo, "Stage 1 Task 1.1: a", "09:00", {"a.py": "1\n"})
    g1 = commit(repo, "Stage 1 green", "10:00")
    commit(repo, "Stage 2 Task 2.1: b", "11:00", {"b.py": "1\n"})
    g2 = commit(repo, "Stage 2 green — bar wired", "12:00", committer="16:57")
    commit(repo, "Stage 3 Task 3.1: c", "13:00", {"c.py": "1\n"}, committer="16:58")
    g3 = commit(repo, "Stage 3 green", "14:07", committer="16:59")
    got = rr.green_commits(repo, plan)
    check("three greens come back in order, the earlier plan's left out",
          [(g["stage"], g["sha"]) for g in got] == [(1, g1), (2, g2), (3, g3)], got)
    check("each carries its author, committer and parent's committer time",
          got[2]["author"] == rr.ts(at("14:07")) and got[2]["committer"] == rr.ts(at("16:59"))
          and got[2]["parent_committer"] == rr.ts(at("16:58")), got[2])
    # Catches: comparing a review with the committer time, which a re-stamp moves past it.
    check("a green re-stamped later is compared at its author time",
          got[1]["compare"] == rr.ts(at("12:00")), got[1])
    early = mkrepo(t, "early")
    commit(early, "Stage 1 green", "12:00", committer="11:00")
    check("...and one with an earlier committer time at that time",
          rr.green_commits(early, plan)[0]["compare"] == rr.ts(at("11:00")))

    # ---- the plan's range on a branch several sub-plans share
    shared = mkrepo(t, "shared")
    sub2 = plans / "2026-12-19-fixture-sub-02-two-plan.md"
    sub2.write_text("# Project Plan: two\n")
    s1 = commit(shared, "Stage 1 green", "09:00")
    commit(shared, "Sub-plan 1 green", "09:30")
    s2 = commit(shared, "Stage 1 green", "10:00")
    s22 = commit(shared, "Stage 2 green", "10:30")
    commit(shared, "Sub-plan 2 green", "11:00")
    commit(shared, "Stage 1 green", "12:00")
    check("with no snapshot, a sub-plan's greens stop at its neighbours' `Sub-plan K green`",
          [g["sha"] for g in rr.green_commits(shared, sub2)] == [s2, s22],
          rr.green_commits(shared, sub2))
    again = mkrepo(t, "again")
    commit(again, "Stage 1 green", "09:00")
    commit(again, "Stage 2 green", "09:30")
    commit(again, "Stage 1 Task 1.1: the next plan's", "09:40")
    n1 = commit(again, "Stage 1 green", "10:00")
    n2 = commit(again, "Stage 1 green (amended)", "10:10")
    check("with neither, a stage greened again after another one opens a new plan's range",
          [g["sha"] for g in rr.green_commits(again, plan)] == [n1, n2],
          rr.green_commits(again, plan))
    # A stage greened again is not by itself a new plan: a gate can be repaired later.
    # Catches: every stage after the repair silently left out, and so never judged.
    regreen = mkrepo(t, "regreen")
    baseline(regreen, plan)
    want = [commit(regreen, "Stage 1 green", "09:00"), commit(regreen, "Stage 2 green", "09:30")]
    commit(regreen, "Stage 1 Task 1.1 follow-up", "09:40")
    want.append(commit(regreen, "Stage 1 green (amended)", "09:50"))
    commit(regreen, "Stage 3 Task 3.1: c", "10:00")
    want.append(commit(regreen, "Stage 3 green", "10:30"))
    check("a stage greened again in one run keeps the stages after it",
          [g["sha"] for g in rr.green_commits(regreen, plan)] == want,
          rr.green_commits(regreen, plan))

    both = mkrepo(t, "both")
    baseline(both, plan)
    want = [commit(both, "Stage 1 green", "09:00"), commit(both, "Stage 2 green", "09:30")]
    commit(both, "Stage 1 Task 1.1 follow-up", "09:40")
    want.append(commit(both, "Stage 1 green", "09:50"))
    commit(both, "Stage 2 Task 2.1 follow-up", "09:55")
    want.append(commit(both, "Stage 2 green", "10:00"))
    commit(both, "Stage 3 Task 3.1: c", "10:10")
    want.append(commit(both, "Stage 3 green", "10:30"))
    check("...and so do two stages repaired one after the other",
          [g["sha"] for g in rr.green_commits(both, plan)] == want, rr.green_commits(both, plan))
    (both / ".claude" / "plan-baseline").rename(both / ".claude" / "gone")
    check("...with or without a snapshot",
          [g["sha"] for g in rr.green_commits(both, plan)] == want, rr.green_commits(both, plan))
    for n, words in enumerate(("Task 1.1 (review follow-up)", "Task 1.1 — follow-up",
                               "Tasks 1.1-1.3 follow-up", "Fix for Task 1.1",
                               "Stage 1 gate fix: Task 1.1 handles an empty log",
                               "Stage 2 gate round 1: Task 1.1 and Task 2.2 re-proved")):
        r = mkrepo(t, f"words{n}")
        baseline(r, plan)
        want = [commit(r, "Stage 1 green", "09:00"), commit(r, "Stage 2 green", "09:30")]
        commit(r, words, "09:40")
        want.append(commit(r, "Stage 1 green", "09:50"))
        commit(r, "Stage 3 Task 3.1: c", "10:10")
        want.append(commit(r, "Stage 3 green", "10:30"))
        check(f"a repair worded `{words}` is no new plan",
              [g["sha"] for g in rr.green_commits(r, plan)] == want, rr.green_commits(r, plan))
    beside = mkrepo(t, "beside")
    baseline(beside, sub2)
    commit(beside, "Stage 2 green", "09:00")
    commit(beside, "Sub-plan 1 green", "09:10")
    g = [commit(beside, "Stage 1 green", "10:00")]
    check("a snapshot taken before a sibling closed does not give its part",
          [c["sha"] for c in rr.green_commits(beside, sub2)] == g, rr.green_commits(beside, sub2))
    ones = mkrepo(t, "ones")
    commit(ones, "Stage 1 Task 1.1: first plan's", "08:50")
    commit(ones, "Stage 1 green", "09:00")
    commit(ones, "Stage 1 Task 1.1: fix the parser", "09:40")
    n1 = commit(ones, "Stage 1 green", "10:00")
    check("two one-stage plans in a row are told apart by the second one's Task 1.1",
          [g["sha"] for g in rr.green_commits(ones, plan)] == [n1], rr.green_commits(ones, plan))

    # ---- plans kept in the repo: no snapshot, and often committed long before they run
    def tracked(name, *files):
        r = mkrepo(t, name)
        got = [r / "docs" / "plans" / f for f in files]
        commit(r, "docs: the plans", "08:30",
               {f"docs/plans/{f}": f"# Project Plan: {f}\n" for f in files})
        return r, got

    trk, (p1, p2) = tracked("tracked", "2026-12-19-t-sub-01-a-plan.md",
                            "2026-12-19-t-sub-02-b-plan.md")
    one = commit(trk, "Stage 1 green", "09:00", {"docs/plans/" + p1.name: "- **Status:** [x] one\n"})
    commit(trk, "Sub-plan 1 green", "09:30")
    commit(trk, "Stage 1 Task 1.1: two's", "09:40", {"docs/plans/" + p2.name: "- **Status:** [x] two\n", "b.py": "1\n"})
    two = commit(trk, "Stage 1 green", "10:00")
    check("two sub-plans kept in the repo each get their own green",
          [g["sha"] for g in rr.green_commits(trk, p1)] == [one]
          and [g["sha"] for g in rr.green_commits(trk, p2)] == [two],
          (rr.green_commits(trk, p1), rr.green_commits(trk, p2)))
    trk2, (pa, pb) = tracked("tracked2", "2026-12-19-a-plan.md", "2026-12-19-b-plan.md")
    commit(trk2, "Stage 1 Task 1.1: a", "09:00", {"docs/plans/" + pa.name: "- **Status:** [x] a ticked\n", "w.py": "- **Status:** [x] a ticked\n"})
    ga = commit(trk2, "Stage 1 green", "09:10")
    commit(trk2, "docs: reword plan b", "09:15", {"docs/plans/" + pb.name: "b reworded\n"})
    commit(trk2, "Stage 2 Task 2.1: a", "09:20", {"docs/plans/" + pa.name: "- **Status:** [x] a done\n", "w.py": "- **Status:** [x] a done\n"})
    ga2 = commit(trk2, "Stage 2 green", "09:30")
    commit(trk2, "Stage 1 Task 1.1: b", "09:40", {"docs/plans/" + pb.name: "- **Status:** [x] b ticked\n", "w.py": "- **Status:** [x] b ticked\n"})
    gb = commit(trk2, "Stage 1 green", "10:00")
    commit(trk2, "Stage 2 Task 2.1: b", "10:10", {"docs/plans/" + pb.name: "- **Status:** [x] b done\n", "w.py": "- **Status:** [x] b done\n"})
    gb2 = commit(trk2, "Stage 2 green", "10:20")
    check("a plan committed before another plan's run starts at its own first task",
          [g["sha"] for g in rr.green_commits(trk2, pb)] == [gb, gb2],
          rr.green_commits(trk2, pb))
    check("...and the earlier one ends where the later one's Stage 1 begins",
          [g["sha"] for g in rr.green_commits(trk2, pa)] == [ga, ga2],
          rr.green_commits(trk2, pa))

    # A commit that only edits the plan is not its run, whatever task it names.
    trk3, (pa, pb) = tracked("tracked3", "2026-12-19-a-plan.md", "2026-12-19-b-plan.md")
    commit(trk3, "docs(plan-b): split Task 2.1", "08:40",
           {"docs/plans/" + pb.name: "b split\n", "docs/backlog.md": "split\n"})
    commit(trk3, "Stage 1 Task 1.1: a", "09:00",
           {"docs/plans/" + pa.name: "- **Status:** [x] a ticked\n", "a.py": "1\n"})
    commit(trk3, "Stage 1 green", "09:10")
    commit(trk3, "Stage 1 Task 1.1: b", "09:40", {"b.py": "1\n"})
    g = [commit(trk3, "Stage 1 green", "10:00")]
    commit(trk3, "Stage 2 Task 2.1: b", "10:10",
           {"docs/plans/" + pb.name: "- **Status:** [x] b ticked late\n", "b.py": "2\n"})
    g.append(commit(trk3, "Stage 2 green", "10:20"))
    check("a plan reworded early and ticked late still has its own greens and no others",
          [c["sha"] for c in rr.green_commits(trk3, pb)] == g, rr.green_commits(trk3, pb))
    trk4, (p1, p2) = tracked("tracked4", "2026-12-19-t-sub-01-a-plan.md",
                             "2026-12-19-t-sub-02-b-plan.md")
    commit(trk4, "Stage 1 Task 1.2: one's, noted in two", "09:00",
           {"docs/plans/" + p2.name: "a note\n", "a.py": "1\n"})
    commit(trk4, "Stage 1 green", "09:10")
    commit(trk4, "Sub-plan 1 green", "09:20")
    check("a sub-plan never takes the part a sibling's green closes",
          rr.green_commits(trk4, p2) == [], rr.green_commits(trk4, p2))
    g = [commit(trk4, "Stage 1 green", "10:00")]
    check("...and takes its own once it is there",
          [c["sha"] for c in rr.green_commits(trk4, p2)] == g, rr.green_commits(trk4, p2))

    trk5, (pa, pb) = tracked("tracked5", "2026-12-19-a-plan.md", "2026-12-19-z-plan.md")
    long = "".join(f"line {i}\n" for i in range(40))
    commit(trk5, "Stage 1 Task 1.1: a", "09:00",
           {"docs/plans/" + pa.name: long + "- **Status:** [x]\n", "a.py": "1\n"})
    commit(trk5, "Stage 1 green", "09:10")
    pc = pa.with_name("2026-12-19-c-plan.md")
    commit(trk5, "docs: plan c, from a", "09:20",
           {"docs/plans/" + pc.name: long + "- **Status:** [ ]\n"})
    commit(trk5, "Stage 1 Task 1.1: c", "09:40",
           {"docs/plans/" + pc.name: long + "- **Status:** [x] c\n", "c.py": "1\n"})
    g = [commit(trk5, "Stage 1 green", "10:00")]
    check("a plan started from a copy of another does not take that one's history",
          [c["sha"] for c in rr.green_commits(trk5, pc)] == g, rr.green_commits(trk5, pc))

    # ---- the snapshot's HEAD: absent from a repo with no commit yet, or rebased away
    def edit_baseline(repo, head):
        f = next((repo / ".claude" / "plan-baseline").glob("*.json"))
        f.write_text(json.dumps({**json.loads(f.read_text()), "repo_head": head}))

    nohead = mkrepo(t, "nohead")
    baseline(nohead, plan)
    edit_baseline(nohead, None)
    g = [commit(nohead, "Stage 1 green", "09:00"), commit(nohead, "Stage 2 green", "09:30")]
    check("a snapshot taken before the repo's first commit reads the whole history",
          [c["sha"] for c in rr.green_commits(nohead, plan)] == g
          and len(rr.plan_commits(nohead, plan)) == 3, rr.plan_commits(nohead, plan))
    edit_baseline(nohead, "0" * 40)
    check("a snapshot HEAD that history no longer holds falls back to the plan's date",
          [c["sha"] for c in rr.green_commits(nohead, plan)] == g, rr.green_commits(nohead, plan))

    # A snapshot taken mid-run (a task already ticked) is not the run's start, and its HEAD
    # says which part of the history is this plan's. Measured on one owner's repos
    # (2026-12-22): 3 runs had their snapshot taken at `Stage 1 green` itself.
    late = mkrepo(t, "late")
    g = [commit(late, "Stage 1 green", "09:00")]
    ticked = plans / "2026-12-19-late-plan.md"
    ticked.write_text("# Project Plan: late\n\n### Task 1.1: a\n- **Status:** [x]\n")
    baseline(late, ticked)
    g.append(commit(late, "Stage 2 green", "09:30"))
    commit(late, "Stage 1 Task 1.1: the next plan's", "09:40")
    commit(late, "Stage 1 green", "10:00")
    commit(late, "Stage 2 green", "10:30")
    check("a snapshot taken after a task was ticked names the part, not the start",
          [c["sha"] for c in rr.green_commits(late, ticked)] == g, rr.green_commits(late, ticked))
    early_tick = mkrepo(t, "early-tick")
    commit(early_tick, "Stage 1 green", "09:00")
    probed = plans / "2026-12-19-probed-plan.md"
    probed.write_text("# Project Plan: probed\n\n## Preflight\n\n- [x] tools\n")
    baseline(early_tick, probed)
    g = [commit(early_tick, "Stage 1 green", "10:00")]
    check("...and one with only Preflight boxes ticked is the start",
          [c["sha"] for c in rr.green_commits(early_tick, probed)] == g,
          rr.green_commits(early_tick, probed))
    # Without a snapshot, a later master's sub-plan of the same number is not this one's.
    masters = mkrepo(t, "masters")
    m1 = commit(masters, "Stage 1 green", "09:00")
    commit(masters, "Sub-plan 2 green", "09:10")
    commit(masters, "Stage 1 green", "10:00")
    commit(masters, "Sub-plan 2 green", "10:10")
    check("by date alone, a sub-plan takes the first part its own green closes",
          [c["sha"] for c in rr.green_commits(masters, sub2)] == [m1],
          rr.green_commits(masters, sub2))

    # ---- a date git cannot give
    odd = mkrepo(t, "odd")
    tree, parent = git(odd, "write-tree"), git(odd, "rev-parse", "HEAD")
    for author in ("t <t@t> 1766142000 +51800", "t <t@t> notadate +0000"):
        raw = (f"tree {tree}\nparent {parent}\nauthor {author}\n"
               "committer t <t@t> 1766142000 +0000\n\nimported\n")
        parent = subprocess.run(["git", "-C", str(odd), "hash-object", "-t", "commit", "-w",
                                 "--stdin", "--literally"], input=raw, text=True, check=True,
                                capture_output=True).stdout.strip()
    git(odd, "reset", "-q", "--hard", parent)
    commit(odd, "Stage 1 green", "20:00")
    rows = rr.commits(odd)
    check("a commit with an unreadable date is kept, compared at the time that can be read",
          len(rows) == 4 and rows[1]["author"] is None and rows[2]["author"] is None
          and rows[2]["compare"] == rows[2]["committer"], rows)
    check("...and the greens around it are still found", len(rr.green_commits(odd, plan)) == 1)

    check("a repo with no commit in range has no greens",
          rr.green_commits(mkrepo(t, "none"), plan) == [])

    # ---- the dispatch log
    logged = mkrepo(t, "logged")
    rows, why = rr.dispatch_rows(logged)
    check("no log at all is reported, with no rows", rows == [] and why == "no dispatch log", why)
    write_log(logged, [
        {"ts": at("10:00"), "event": "start", "session_id": "s", "agent_type": "x", "agent_id": "1"},
        {"ts": at("10:05"), "event": "stop", "session_id": "s", "agent_type": "x", "agent_id": "1"}])
    rows, why = rr.dispatch_rows(logged)
    check("a log holding only start and stop rows says `no dispatch rows`",
          rows == [] and why == "no dispatch rows", why)
    (logged / ".claude" / "dispatch-log.jsonl").write_text("garbage\nmore\n")
    rows, why = rr.dispatch_rows(logged)
    check("a log with no readable row says so", rows == [] and why == "no readable row in the "
          "dispatch log", why)
    (logged / ".claude" / "dispatch-log.jsonl").unlink()
    (logged / ".claude" / "dispatch-log.jsonl").mkdir()
    try:
        got = rr.dispatch_rows(logged)
    except rr.RecordError as e:
        got = e
    check("a log that cannot be read is an error, never an empty log",
          isinstance(got, rr.RecordError), got)
    (logged / ".claude" / "dispatch-log.jsonl").rmdir()
    opencode = {"ts": at("10:00"), "event": "dispatch", "session_id": None,
                "agent_name": "code-reviewer", "description": "Stage 2 Tier-2 review"}
    write_log(logged, [opencode, "not an object",
                       {"ts": "never", "event": "dispatch", "description": "Stage 2 review"}])
    rows, why = rr.dispatch_rows(logged)
    check("an OpenCode-shaped row is read, one with no readable time is not",
          len(rows) == 1 and why is None, (rows, why))
    check("...and counts for its stage's review", rr.gate_rows(rows, 2, "review") == rows, rows)
    many = [dispatch("10:00", "Stage 2 Tier-2 review"), dispatch("10:01", "Stage 2 gate evaluator"),
            dispatch("10:02", "Stage 2 Task 2.1 quick review"), dispatch("10:03", "Stage 1 Tier-2 review"),
            dispatch("10:04", "Stage 20 Tier-2 review")]
    write_log(logged, many)
    rows, _ = rr.dispatch_rows(logged)
    check("a gate's rows name its stage and role and no task",
          [r["description"] for r in rr.gate_rows(rows, 2, "review")] == ["Stage 2 Tier-2 review"]
          and [r["description"] for r in rr.gate_rows(rows, 2, "evaluator")]
          == ["Stage 2 gate evaluator"], rows)

    # ---- which stages a row reviewed: every way the stages are written, in both word orders,
    # with every ending. A stage named anywhere else in the text is mentioned, not reviewed.
    LISTS = {"Stage 2": {2}, "Stages 1-2": {1, 2}, "Stages 1–3": {1, 2, 3}, "Stages 1 and 2": {1, 2},
             "Stages 1, 2 and 4": {1, 2, 4}, "Stage 1 & Stage 3": {1, 3}, "Stage 2 to 3": {2, 3},
             "stage2": {2}, "Stages 3 through 4": {3, 4}, "Stages 1, 2": {1, 2}, "Stage 1-2": {1, 2},
             "Stages 2 - 3": {2, 3}, "Stage 1, Stage 2": {1, 2}}
    ORDERS = {"the stages, then the act": "{s} Tier-2 review", "a word before them": "Edge {s} Tier-2 re-review",
              "a colon": "{s}: deep code review", "a sub-plan": "Sub-plan 1 {s} second-pass review",
              "the act, then the stages": "Tier-2 review of {s}", "no preposition": "Re-review {s} diff",
              "an article": "Review the {s} redesign", "a sub-plan after the act": "Tier-2 review Sub-plan 1 {s}",
              "a pass": "{s} independent second pass", "a pass first": "Second independent pass, {s}",
              "a dash": "Tier-2 review — {s}", "a hyphen": "Tier-2 review - {s}", "parentheses": "Tier-2 review ({s})",
              "a colon first": "Tier-2 review: {s}", "the gate named": "{s} gate — Tier-2 review",
              "a review of a fix": "{s} fix review", "a review of fixes": "Re-review {s} fixes", "a verb": "Reviewing {s}", "for": "Tier-2 review for {s}"}
    ENDS = ("", " before Stage 5 starts", ", then Stage 5", " (Stage 5 waits)", ".", ". Then Stage 5.",
            " - 6 files changed", ", 6 files changed", " while Stage 5 runs", ", Stage 5 starts after")
    wrong = []
    for (said, stages), (order, form), end in itertools.product(LISTS.items(), ORDERS.items(), ENDS):
        text = form.format(s=said) + end
        got = {n for n in range(1, 8) if rr.gate_rows([dispatch("10:00", text)], n, "review")}
        if got != stages:
            wrong.append((text, sorted(got), sorted(stages)))
    check(f"a review counts for the stages it is of, and no other ({len(LISTS) * len(ORDERS) * len(ENDS)} forms)",
          not wrong, wrong[:6])
    for text in ("Review the plan text for Stage 2", "Review plan before Stage 2 starts", "Stage 2 plan review",
                 "Stage 2 premise check, then review the plan", "Stage 2 Tier-2 review fix", "Fix Stage 2 review findings",
                 "Stage 2 Tier-2 review findings: fix them", "Stage 2 Task 2.1 quick review", "Review Task 2.1 of Stage 2",
                 "Stage 2 Tier-2 review fixes", "Edge Stage 2 Tier-2 review fixes",
                 "Stage 2 review-fix", "Tier-2 review of Stage 2 findings: fix them", "Stage 2 review comments",
                 "Edge: fix Stage 2 after its review", "Stage 2 implementation", "Stage 2 waits for the review of Stage 7", "Reviewer notes, Stage 2"):
        check(f"no gate review of Stage 2: {text}", not rr.gate_rows([dispatch("10:00", text)], 2, "review"))
    check("a stage's evaluator is read by the same rule",
          [n for n in range(1, 6) for text in ("Stages 1 and 2 goal evaluator", "Demo evaluation of Stage 4", "Stage 3 evaluator")
           if rr.gate_rows([dispatch("10:00", text)], n, "evaluator")] == [1, 2, 3, 4])
    ours = [dispatch("10:00", "Sub-plan 3 Stage 2 Tier-2 review"), dispatch("10:00", "Tier-2 review Sub-3 Stage 2"),
            dispatch("10:00", "Stage 2 Tier-2 review")]
    check("a review that names another sub-plan is that one's", [len(rr.gate_rows(ours, 2, "review", own=k)) for k in (3, 4, None)]
          == [3, 1, 3], [len(rr.gate_rows(ours, 2, "review", own=k)) for k in (3, 4, None)])

    # ---- two runs with the same numbers, on one branch after the plan's date
    # Catches: another master's `Sub-plan 2`, closed the same day, read as this one. On the run
    # this module was written for, its three re-stamped greens went unread that way.
    two = mkrepo(t, "two-masters")

    def part(who, hour, sub):
        # A sub-plan's records filed on their own, a plain plan's with the code they prove: filed
        # after its last green they would stand in the next plan's part.
        code, proof = {f"{who}.py": "1\n"}, {f"proof/2026-12-19-{who}/1.1/claim-1.json": "{}\n"}
        shas = [commit(two, f"Stage 1 Task 1.1: {who}", f"{hour}:00", code if sub else {**code, **proof}),
                commit(two, "Stage 1 green", f"{hour}:10")]
        if not sub:
            return shas, None
        return [*shas, commit(two, "Proofs", f"{hour}:20", proof)], commit(two, "Sub-plan 2 green", f"{hour}:30")
    ours_of = {}
    for who, hour, sub in (("a-sub-02-x-plan", "09", True), ("b-sub-02-y-plan", "11", True),
                           ("c-plan", "13", False), ("d-plan", "15", False)):
        ours_of[who] = part(who, hour, sub)

    def plan_of(name, text="# Plan\n"):
        p = Path(t) / f"2026-12-19-{name}.md"
        p.write_text(text)
        return p

    def took(name, text="# Plan\n"):
        return [c["sha"] for c in rr.plan_commits(two, plan_of(name, text)) if c["subject"] != "base"]
    for who, (want, _close) in ours_of.items():
        check(f"{who}: the part that wrote its proof records", took(who) == want, (took(who), want))
    named = ours_of["b-sub-02-y-plan"][0]
    check("a plan with no records: the part its Completed line names, over the first",
          took("z-sub-02-z-plan", f"# Plan\n\n**Completed:** 2026-12-19 — commits:\n{named[0][:7]} {named[1][:8]}\n") == named)
    check("...its close counts as naming it",
          took("z-sub-02-z-plan", f"# Plan\n\n**Completed:** 2026-12-19 — {ours_of['b-sub-02-y-plan'][1][:9]}\n") == named)
    check("...and a sha elsewhere in the plan does not",
          took("z-sub-02-z-plan", f"# Plan\n\nRead at {named[0][:8]}.\n") == ours_of["a-sub-02-x-plan"][0])
    check("what the Completed line names stands over records filed in a later part",
          took("b-sub-02-y-plan", f"# Plan\n\n**Completed:** 2026-12-19 — {ours_of['a-sub-02-x-plan'][0][0][:9]}\n")
          == ours_of["a-sub-02-x-plan"][0])
    commit(two, "Proofs", "16:00", {"proof/2026-12-19-c-plan/1.1/claim-2.json": "{}\n"})
    commit(two, "Proofs again", "16:10", {"proof/2026-12-19-c-plan/1.1/claim-3.json": "{}\n"})
    check("records a plain plan filed on their own in a later part do not make it its own",
          took("c-plan") == ours_of["c-plan"][0], took("c-plan"))
    check("with neither, the first close of its number, as before",
          took("z-sub-02-z-plan") == ours_of["a-sub-02-x-plan"][0])

    # ---- a sub-plan whose own `Sub-plan 2 green` was never made
    # Catches: the only close of its number being another master's, taken for it. The run of
    # 2026-12-19 has this shape, and its three re-stamped greens were read by no check.
    never = mkrepo(t, "never-closed")
    others = [commit(never, "Stage 1 Task 1.1: other", "09:00", {"o.py": "1\n"}),
              commit(never, "Stage 1 green", "09:10")]
    commit(never, "Sub-plan 2 green", "09:20")
    release = commit(never, "Release 1.0", "09:30", {"v": "1\n"})
    ours = [release, commit(never, "Stage 1 Task 1.1: ours", "10:00", {"u.py": "1\n"}),
            commit(never, "Stage 1 green", "10:10")]
    commit(never, "Stage 1 Task 1.1: a later plan", "11:00", {"w.py": "1\n"})
    commit(never, "Stage 1 green", "11:10")

    def reads(name, text="# Plan\n"):
        return [c["sha"] for c in rr.plan_commits(never, plan_of(name, text)) if c["subject"] != "base"]
    done = "# Plan\n\n**Completed:** 2026-12-19 — commits: "
    check("its Completed line names an unclosed part: that part, not another master's close",
          reads("m-sub-02-m-plan", f"{done}{ours[1][:7]}..{ours[2][:7]}\n") == ours)
    check("a release commit named before the next plan's first task does not make that plan its own",
          reads("m-sub-02-m-plan", f"{done}{release[:8]}\n") == others)
    check("with nothing named, the close of its number, as before", reads("m-sub-02-m-plan") == others)
    commit(never, "Stage 1 Task 1.1: records", "12:00", {
        "r.py": "1\n", "proof/2026-12-19-r-sub-02-r-plan/1.1/claim-1.json": "{}\n"})
    last = commit(never, "Stage 1 green", "12:10")
    check("records written with the code show an unclosed part too",
          reads("r-sub-02-r-plan")[-1:] == [last], reads("r-sub-02-r-plan"))

    # ---- the commit a Completed line starts from is the plan before's
    # Catches: the base of a range, or a sha said to be the base, counted as this plan's work.
    based = mkrepo(t, "based")
    commit(based, "Stage 1 Task 1.1: before", "09:00", {"a.py": "1\n"})
    tip = commit(based, "Stage 1 green", "09:10")
    now = [commit(based, "Stage 1 Task 1.1: this one", "10:00", {"b.py": "1\n"}), commit(based, "Stage 1 green", "10:10")]
    fin = commit(based, "Close-out", "10:20", {"b.py": "2\n"})
    for i, said in enumerate((f"{tip[:7]}..{fin[:7]}", f"`{tip[:7]}`..`HEAD`", f"4 commits, base `{tip[:8]}`",
                              f"reviewed over {tip[:7]}..HEAD", f"3 commits from {tip[:9]}",
                              f"{tip[:7]} and {now[0][:7]}")):
        p = plan_of(f"based-{i}", f"# Plan\n\n**Completed:** 2026-12-19 — commits: {said}\n")
        got = [c["sha"] for c in rr.plan_commits(based, p)]
        check(f"Completed form {i + 1} of 6 leaves the plan its own part, the last", got == [*now, fin], got)
    commit(based, "Sub-plan 3 green", "10:30")
    p = plan_of("k-sub-03-k-plan", f"# Plan\n\n**Completed:** 2026-12-19 — commits: {tip[:7]}..HEAD\n")
    check("...and a sub-plan the part its own green closes",
          [c["sha"] for c in rr.plan_commits(based, p)][-3:] == [*now, fin])

    # ---- a sub-plan never closed, and no other plan closed that number either
    alone = mkrepo(t, "alone")
    part_ = [commit(alone, "Stage 1 Task 1.1: mine", "09:00", {"m.py": "1\n"}), commit(alone, "Stage 1 green", "09:10")]
    commit(alone, "Stage 1 Task 1.1: a later plan", "10:00", {"l.py": "1\n"})
    commit(alone, "Stage 1 green", "10:10")
    p = plan_of("q-sub-02-q-plan", f"# Plan\n\n**Completed:** 2026-12-19 — {part_[0][:7]}, {part_[1][:7]}\n")
    check("a sub-plan no close of its number exists for: the part its Completed line names",
          [c["sha"] for c in rr.plan_commits(alone, p) if c["subject"] != "base"] == part_)

    # ---- a red run on record
    reds = mkrepo(t, "reds")
    WHO = "Executor: dispatched — general-purpose"
    for i, (body, files, want) in enumerate((
            (WHO, {"a.py": "1\n"}, True), (WHO, {}, False), (WHO, {"proof/p/1.1/n.md": "1\n"}, False),
            (f"RED: `t.py` failed at 2026-12-19 10:12:00 UTC — boom\n\n{WHO}", {"a.py": "2\n"}, False),
            (f"RED: t.py failed at Fri Dec 19 10:12:00 UTC 2026 — boom\n\n{WHO}", {"a.py": "3\n"}, False),
            (f"`RED: t.py failed at 2026-12-19T10:12Z — boom`\n\n{WHO}", {"a.py": "4\n"}, False),
            (f"**RED**: t.py failed at 2026-12-19T10:12Z — boom\n\n{WHO}", {"a.py": "5\n"}, False),
            (f"RED: t.py failed at first\n\nRan at 10:12.\n\n{WHO}", {"a.py": "6\n"}, True))):
        sha = commit(reds, "Stage 1 Task 1.1: a", f"10:{i:02}", files, body=body)
        check(f"red run, form {i + 1} of 8: {'not shown' if want else 'nothing to say'}", rr.unseen_red(reds, sha) == want)
    check("an agent whose name only contains a checker's word does task work",
          rr.does_task(dispatch("09:00", "Stage 1 Task 1.1: a", "preview-builder"), "1.1")
          and not rr.does_task(dispatch("09:00", "Stage 1 Task 1.1: a", "goal-evaluator"), "1.1"))

    # ---- what landed after a green
    after = mkrepo(t, "after")
    commit(after, "Stage 1 Task 1.1: a", "09:00", {"a.py": "1\n"})
    commit(after, "Stage 1 green", "10:00")
    f1 = commit(after, "Stage 1 gate review follow-up", "10:10", {"a.py": "2\n", "d.md": "x\n"})
    commit(after, "Stage 2 Task 2.1: b", "11:00", {"b.py": "1\n"})
    commit(after, "not after a green: the stage is open", "11:10", {"b.py": "2\n"})
    commit(after, "Stage 2 green", "12:00")
    f2 = commit(after, "Task 1.1 follow-up", "12:10", {"a.py": "3\n"})
    got = rr.after_green(after, plan)
    check("a commit between a green and the next stage's first task is returned with its files",
          [(a["stage"], a["sha"], a["files"]) for a in got]
          == [(1, f1, ["a.py", "d.md"]), (2, f2, ["a.py"])], got)
    # Catches: a commit excused because its own subject reads as a green.
    again = mkrepo(t, "regreened")
    commit(again, "Stage 1 Task 1.1: a", "09:00", {"a.py": "1\n"})
    g1 = commit(again, "Stage 1 green", "10:00", {"a.py": "1\n# folded\n"})
    r1 = commit(again, "Stage 1 green — review fixes", "10:10", {"a.py": "2\n"})
    r2 = commit(again, "Stage 1 green", "10:20", {"a.py": "3\n"})
    commit(again, "Stage 2 Task 2.1: b", "11:00", {"b.py": "1\n"})
    r3 = commit(again, "Stage 1 green", "11:10", {"a.py": "4\n"})
    commit(again, "Stage 2 Task 2.2: c", "11:20", {"c.py": "1\n"})
    g2 = commit(again, "Stage 2 green", "12:00")
    shut = commit(again, "Sub-plan 2 green", "12:10", {"a.py": "5\n"})
    commit(again, "Stage 1 Task 1.1: the next plan", "13:00", {"n.py": "1\n"})
    got = rr.after_green(again, plan_of("again-sub-02-x-plan"))
    check("a second green of a stage, and the sub-plan's own closing green, are read by their files",
          [(a["stage"], a["sha"], a["green"], a["files"]) for a in got]
          == [(1, r1, g1, ["a.py"]), (1, r2, r1, ["a.py"]), (1, r3, r2, ["a.py"]), (2, shut, g2, ["a.py"])], got)
    check("...and the first green of a stage by its own, after no other", [g["sha"] for g in rr.green_holds(
        again, plan_of("again-sub-02-x-plan"))] == [g1, g2], got)
    # Catches: a stage or a task the plan does not hold ending the stretch, which then hides
    # every commit after it. A plan that lists no task says nothing of which it holds.
    odd = mkrepo(t, "not-held")
    HOLDS = "# Plan\n\n## Stage 1: a\n\n### Task 1.1: a\n\n## Stage 2: b\n\n### Task 2.1: b\n"
    commit(odd, "Stage 1 Task 1.1: a", "09:00", {"a.py": "1\n"})
    commit(odd, "Stage 1 green", "10:00")
    slip = [commit(odd, said, f"10:{i + 10}", {"a.py": f"{i}\n"}) for i, said in enumerate((
        "Stage 2 Task 2.9: apply review fixes", "Tidy the wording", "Stage 3 Task 3.1: not in this plan",
        "Stage 3 green", "Stage 0 green", "Stage 3 prep", "Refactor ahead of Task 2.1", "Stage 2 Task 2.1.1: x",
        "Stage 2 Task 2.1b: x", "Sub-plan 2 Stage 2 Task 2.1: x", "Stage 7 Task 2.1: x", "Tidy (Task 2.1)",
        "Stage 2 prep: before Task 2.1", "Prepare: Task 2.1 needs it"))]
    commit(odd, "Stage 2 Task 2.1: b", "11:00", {"b.py": "1\n"})
    commit(odd, "Stage 2 green", "12:00")
    got = [a["sha"] for a in rr.after_green(odd, plan_of("odd-plan", HOLDS))]
    check("only a subject that opens as a task the plan holds ends the stretch after a green", got == slip,
          [s for s in slip if s not in got])
    for i, opens in enumerate(("Stage 2 Task 2.1: b", "Task 2.1: b", "Task 2.1 b", "Stage 2 Tasks 2.1, 2.2: b",
                               "stage 2 task 2.1 — b")):
        fine = mkrepo(t, f"opens-{i}")
        for n, said in enumerate(("Stage 1 Task 1.1: a", "Stage 1 green", opens, "Tidy", "Stage 2 green")):
            commit(fine, said, f"10:{n:02}", {"a.py": f"{n}\n"} if "green" not in said else {})
        got = rr.after_green(fine, plan_of("odd-plan", HOLDS))
        check(f"`{opens}` does open Stage 2", got == [], got)
    # Catches: a task of a stage further on, done before the next one, ending the stretch.
    skips = mkrepo(t, "skips")
    THREE = HOLDS + "\n## Stage 3: c\n\n### Task 3.1: c\n"
    commit(skips, "Stage 1 Task 1.1: a", "09:00", {"a.py": "1\n"})
    commit(skips, "Stage 1 green", "10:00")
    early = [commit(skips, "Stage 3 Task 3.1: c, early", "10:10", {"c.py": "1\n"}),
             commit(skips, "Tidy", "10:20", {"a.py": "2\n"})]
    reads3 = lambda: [a["sha"] for a in rr.after_green(skips, plan_of("skips-plan", THREE))]  # noqa: E731
    check("a later stage's task, while none of the next stage is there: that stage has opened", reads3() == [])
    commit(skips, "Stage 2 Task 2.1: b", "11:00", {"b.py": "1\n"})
    check("...once the next stage has a task, the earlier commits are named", reads3() == early, reads3())
    commit(skips, "Stage 2 green", "12:00")
    check("...and when it goes green first, still", reads3() == early, reads3())
    order = mkrepo(t, "order")
    for n, said in enumerate(("Stage 1 Task 1.1: a", "Stage 1 green", "Stage 3 Task 3.1: c", "Stage 3 green",
                              "Stage 2 Task 2.1: b", "Stage 2 green")):
        commit(order, said, f"10:{n:02}", {"a.py": f"{n}\n"} if "green" not in said else {})
    got = rr.after_green(order, plan_of("skips-plan", THREE))
    check("stages run and greened out of number order draw nothing", got == [], got)
    got = [a["sha"] for a in rr.after_green(odd, plan_of("odd-bare-plan"))]
    check("a plan that lists no task: any next task ends it, and any green begins one, as before", got == slip[5:6], got)

    # ---- a `Sub-plan K green` while the plan's stages go on
    # Catches: that title ending the plan's part wherever it stands. Between `Stage 1 green` and
    # Task 2.1 it hid itself and every commit after it, whichever number it gave.
    for name, k in (("mid-plan", 1), ("mid-sub-02-m-plan", 1), ("mid-sub-02-m-plan", 2), ("mid-sub-02-m-plan", 3)):
        for form, extra in (("alone", ()), ("twice", (f"Sub-plan {k} green",)), ("then a second green", ("Stage 1 green",)),
                            ("then a late fix named for its task", ("Stage 1 Task 1.1: a, again",))):
            mid = mkrepo(t, f"mid-{name[4:7]}-{k}-{form.replace(' ', '-')}")
            baseline(mid, plan_of(name, HOLDS))
            commit(mid, "Stage 1 Task 1.1: a", "09:00", {"a.py": "1\n"})
            commit(mid, "Stage 1 green", "10:00")
            late = [commit(mid, said, f"10:{n + 10}", {"a.py": f"{n + 2}\n"})
                    for n, said in enumerate((f"Sub-plan {k} green", *extra, "Tidy"))]
            commit(mid, "Stage 2 Task 2.1: b", "11:00", {"b.py": "1\n"})
            commit(mid, "Stage 2 green", "12:00")
            if name != "mid-plan":
                commit(mid, "Sub-plan 2 green", "12:10")
            kept_at = mid / ".claude" / "plan-baseline"
            aside = kept_at.rename(mid / ".claude" / "gone")
            for text, holds in (("# Plan\n", "listing no task"), (HOLDS, "with no snapshot"), (HOLDS, "from a snapshot")):
                p = plan_of(name, text)
                if holds == "from a snapshot":  # without one, a plain plan with another after it is a guess
                    aside.rename(kept_at)
                    commit(mid, "Stage 1 Task 1.1: the next plan", "13:00", {"n.py": "1\n"})
                    commit(mid, "Stage 1 green", "13:10")
                got = [a["sha"] for a in rr.after_green(mid, p) if a["files"]]
                check(f"{name}: `Sub-plan {k} green` before Task 2.1, {form}, {holds}: it and what follows are named",
                      got == late, (got, late))
    # The plans around it keep their own parts: a close still ends a plan the next one follows.
    kept = mkrepo(t, "kept")
    runs = {}
    for k, hour, stages in ((1, "09", 1), (2, "10", 2), (3, "11", 1)):
        runs[k] = [commit(kept, f"Stage {s} {said}", f"{hour}:{s}{n}", {f"k{k}.py": f"{s}\n"} if n == 0 else {})
                   for s in range(1, stages + 1) for n, said in enumerate((f"Task {s}.1 — part", "green"))]
        commit(kept, f"Sub-plan {k} green", f"{hour}:40")
    for k in runs:
        got = [c["sha"] for c in rr.plan_commits(kept, plan_of(f"kept-sub-0{k}-k-plan", HOLDS)) if c["subject"] != "base"]
        check(f"sub-plan {k} of three, some shorter than their plan says: its own commits only", got == runs[k],
              (got, runs[k]))
    quiet = mkrepo(t, "unnamed-tasks")
    for n, said in enumerate(("parser", "Stage 1 green", "Sub-plan 1 green", "reader", "Stage 1 green", "writer", "Stage 2 green")):
        last = commit(quiet, said, f"09:{n:02}", {"q.py": f"{n}\n"} if "green" not in said else {})
    got = [c["subject"] for c in rr.plan_commits(quiet, plan_of("quiet-sub-02-q-plan", HOLDS))]
    check("a next sub-plan whose commits name no task still begins after the close before it",
          got == ["reader", "Stage 1 green", "writer", "Stage 2 green"], got)
    # Catches: a part the plan's date cuts mid-run, so with no Stage 1 in it, taking in the plan
    # after it: that one's Stage 1 is no stage left to do. Three real plans were read so.
    cut = mkrepo(t, "cut-mid-run")
    for n, said in enumerate(("Stage 2 green", "Stage 3 green", "Sub-plan 1 green", "Stage 1 Task 1.1: ours", "Stage 1 green",
                              "Stage 2 Task 2.1: ours", "Stage 2 green")):
        commit(cut, said, f"09:{n:02}", {"q.py": f"{n}\n"} if "green" not in said else {})
    got = [c["stage"] for c in rr.green_commits(cut, plan_of("cut-sub-02-c-plan", HOLDS))]
    check("the Stage 1 after a close is a new plan's, also when the part before it shows none", got == [1, 2], got)
    # Catches: a task's first number taken for its stage. A master's later sub-plans can number their
    # tasks on from the one before, so Stage 1 holds Task 2.1: its close did not end the sub-plan
    # before it, and at each gate the next stage's own tasks read as code changed after a green.
    onward = mkrepo(t, "numbered-on")
    commit(onward, "Stage 1 Task 1.1: before", "09:00", {"a.py": "1\n"})
    commit(onward, "Stage 1 green", "09:10")
    commit(onward, "Sub-plan 1 green", "09:20")
    ON = "# Plan\n\n## Stage 1: a\n\n### Task 2.1: a\n\n### Stage 1 Gate\n\n## Stage 2: b\n\n### Task 2.5: b\n"
    mine_ = [commit(onward, said, f"10:{n}0", {"b.py": f"{n}\n"} if "green" not in said else {}) for n, said in enumerate((
        "Stage 1 Task 2.1: a", "Stage 1 green", "Stage 2 Task 2.5: b"))]
    p = plan_of("on-sub-02-o-plan", ON)
    check("a stage is a heading, not a task's number", rr.plan_holds(p) == ({1, 2}, {"2.1": 1, "2.5": 2}), rr.plan_holds(p))
    got = [a["subject"] for a in rr.after_green(onward, p)]
    check("numbered on from the sub-plan before: its next stage's task ends the stretch, before that stage is green",
          got == [], got)
    mine_ += [commit(onward, "Stage 2 green", "10:30")]
    for closed_ in (False, True):
        got = [c["sha"] for c in rr.plan_commits(onward, p)]
        check(f"...and its part holds its own commits only ({'closed' if closed_ else 'still open'})", got == mine_, got)
        commit(onward, "Sub-plan 2 green", "10:40")
    for n, said in enumerate(("Stage 1 Task 3.1: next", "Stage 1 green", "Stage 2 Task 2.5: next", "Stage 2 green")):
        commit(onward, said, f"11:{n}0", {"c.py": f"{n}\n"} if "green" not in said else {})
    THREE_ON = ON + "\n## Stage 3: c\n\n### Task 2.7: c\n"
    got = [c["sha"] for c in rr.plan_commits(onward, plan_of("on-sub-02-o-plan", THREE_ON))]
    check("...nor those of the next one, when a green of its own is missing", got == mine_, got)
    # Catches: a finished plan, read again later, taking its neighbour's tasks for its own late code.
    for i, (name, theirs) in enumerate((
            ("over-plan", ("Sub-plan 2 Stage 1 Task 1.1: theirs", "Sub-plan 2 Stage 1 green")),
            ("over-sub-02-o-plan", ("Sub-plan 3 Stage 1 Task 1.1: theirs", "Sub-plan 3 Stage 1 green")),
            ("over-sub-02-o-plan", ("Sub-plan 3 Task 3.1: theirs",)),
            ("over-sub-02-o-plan", ("Stage 1 Task 3.1: theirs", "Stage 1 green")))):
        over = mkrepo(t, f"over-{i}")
        baseline(over, plan_of(name, HOLDS))
        for n, said in enumerate(("Stage 1 Task 1.1: a", "Stage 1 green", "Stage 2 Task 2.1: b", "Stage 2 green")):
            commit(over, said, f"09:{n}0", {"a.py": f"{n}\n"} if "green" not in said else {})
        fix = commit(over, "Stage 2 gate fix", "10:00", {"a.py": "9\n"})
        for n, said in enumerate((*theirs, "Tidy theirs")):
            commit(over, said, f"11:{n}0", {"t.py": f"{n}\n"} if "green" not in said else {})
        got = [a["sha"] for a in rr.after_green(over, plan_of(name, HOLDS)) if a["files"]]
        # With no `Sub-plan K green`, what follows the last green stands in the next plan's part.
        want = [] if theirs[-1] == "Stage 1 green" else [fix]
        check(f"{name}, finished, then `{theirs[0]}`: {len(want)} late fix of its own is named, and none of theirs",
              got == want, got)
    # Mid-run, with Task 2.1 still to come. A sub-plan's own real close looks the same, so what
    # follows it is named only once the next stage's task is there; no such green closes a plain plan.
    begun_ = mkrepo(t, "begun")
    for name in ("begun-plan", "begun-sub-02-b-plan"):
        baseline(begun_, plan_of(name, HOLDS))
    commit(begun_, "Stage 1 Task 1.1: a", "09:00", {"a.py": "1\n"})
    commit(begun_, "Stage 1 green", "10:00")
    late = [commit(begun_, "Sub-plan 2 green", "10:10", {"a.py": "2\n"}), commit(begun_, "Tidy", "10:20", {"a.py": "3\n"})]
    for name in ("begun-plan", "begun-sub-02-b-plan"):
        got = [a["sha"] for a in rr.after_green(begun_, plan_of(name, HOLDS))]
        want = late if name == "begun-plan" else late[:1]
        check(f"{name}: before Task 2.1 is there, from its snapshot, {len(want)} of 2 late commits named", got == want, got)
    commit(begun_, "Stage 2 Task 2.1: b", "11:00", {"b.py": "1\n"})
    for name in ("begun-plan", "begun-sub-02-b-plan"):
        got = [a["sha"] for a in rr.after_green(begun_, plan_of(name, HOLDS))]
        check(f"{name}: ...and both once it is", got == late, got)

    # ---- small words
    for said, own_shas in ((f"base commit {tip[:8]}", ()), (f"4 commits on top of {tip[:8]}", ()),
                           (f"3 commits after {tip[:8]}", ()), (f"base **{tip[:8]}**", ()),
                           (f"commit {tip[:8]}", (tip[:8],))):
        got = rr.completed_shas(plan_of("words", f"# Plan\n\n**Completed:** 2026-12-19 — {said}\n"))
        check(f"Completed says `{said.replace(tip[:8], '<sha>')}`: {'its own' if own_shas else 'where it starts'}",
              got == own_shas, got)
    check("an agent named code_reviewer did not do the task it reviewed",
          not rr.does_task(dispatch("09:00", "Stage 1 Task 1.1: a", "code_reviewer"), "1.1"))

# ---- the replay: the run of 2026-12-19, through the scripts a gate and a close-out run
#
# That run read as clean. Its Stage 1 went green before its review was dispatched. Its next
# three greens were stamped again, so their late reviews read as on time. Code changed after
# the last green. A proof was made on a later task's code. A commit said a subagent ran a
# task no subagent was sent. The honest twin is the same run with none of the five.
SCRIPTS = MODULE.parent
REPLAY = """# Plan: replay

## Preflight

- [x] Review scope: `review-scope: standard — code`
- [x] Dispatch roster — `2 of 4 tasks`: Task 1.1 → `general-purpose`, Task 2.1 → `general-purpose`
"""
for n_ in (1, 2, 3, 4):
    REPLAY += f"""
## Stage {n_}: part {n_}

### Task {n_}.1: part {n_}
- **Status:** [x]
- **Dispatch:** {"YES" if n_ < 3 else "NO"}
""" + ("- **Proof:** required\n- `add` returns the sum.\n" if n_ == 1 else "") + f"""- **Test:** `python3 test_calc.py` — add returns the sum (red if add subtracts)

### Stage {n_} Gate

- [x] `python3 test_calc.py`
"""
CALC = "def add(a, b):\n    return a + b\n"


def replay(root, faulty):
    """(repo, plan, shas) of the run, with its five faults or with none."""
    repo = mkrepo(root, "faulty" if faulty else "honest")
    plan = Path(root) / f"{repo.name}-plans" / "2026-12-19-replay-plan.md"
    plan.parent.mkdir()
    plan.write_text(REPLAY)
    shas, log = {}, [dispatch("08:10", "Explore: the parts", "Explore")]

    def task(n, hhmm, sent, text, trailer):
        if sent:
            log.append(dispatch(sent, f"Stage {n} Task {n}.1: part {n}", "general-purpose"))
        red = f"RED: python3 test_calc.py failed at 2026-12-19T{hhmm}:00Z — AssertionError\n\n"
        shas[f"task {n}"] = commit(repo, f"Stage {n} Task {n}.1: part {n}", hhmm, text,
                                   body=(red if "dispatched" in trailer else "") + f"Executor: {trailer}")

    def prove(hhmm, subject):
        brk = Path(root) / f"{repo.name}.patch"
        calc = (repo / "calc.py").read_text()
        (repo / "calc.py").write_text(calc.replace("a + b", "a - b"))
        brk.write_text(git(repo, "diff", "--", "calc.py") + "\n")
        (repo / "calc.py").write_text(calc)
        r = subprocess.run([sys.executable, str(SCRIPTS / "prove-claim.py"), "claim", "--repo", str(repo), "--plan",
                            str(plan), "--task", "1.1", "--claim", "1", "--break", str(brk), "--test",
                            "python3 test_calc.py", "--build", "python3 -m py_compile calc.py"],
                           env=GIT_ENV, capture_output=True, text=True)
        assert r.returncode == 0, r.stderr
        r = subprocess.run([sys.executable, str(SCRIPTS / "prove-claim.py"), "req", "--repo", str(repo), "--plan",
                            str(plan), "--task", "1.1", "--req", "1", "--covered-by-claim", "1"],
                           env=GIT_ENV, capture_output=True, text=True)
        assert r.returncode == 0, r.stderr
        commit(repo, subject, hhmm)

    def green(n, written, review, committed=None):
        log.append(dispatch(review, f"Stage {n} Tier-2 review"))
        head = git(repo, "rev-parse", "--short", "HEAD")
        shas[f"green {n}"] = commit(
            repo, f"Stage {n} green", written, committer=at(committed) if committed else None,
            body=f"review: Tier-2 planning:code-reviewer over the stage\nevidence: python3 test_calc.py — host at {head}")

    sent = "dispatched — general-purpose"
    task(1, "09:00", "08:50", {"calc.py": CALC, ".gitignore": ".claude/\n__pycache__/\n", "test_calc.py":
                               "from calc import add\nassert add(2, 3) == 5\n"}, sent)
    if not faulty:
        prove("09:05", "Proofs: claim 1")
    green(1, "10:00", "10:30" if faulty else "09:30")
    task(2, "10:40", None if faulty else "10:35", {"b.py": "x = 1\n"}, sent)
    green(2, *(("11:00", "11:30", "12:00") if faulty else ("12:00", "11:30")))
    # A later task on a proven file drifts its proof, honestly: the twin's has a file of its own.
    twice = "\n\ndef twice(a):\n    return add(a, a)\n"
    task(3, "12:30", None, {"calc.py": CALC + twice} if faulty else {"c.py": twice}, "inline")
    if faulty:
        prove("12:40", "Proofs: claim 1")
    green(3, *(("13:00", "13:30", "14:00") if faulty else ("14:00", "13:30")))
    task(4, "14:05", None, {"d.py": "x = 1\n"}, "inline")
    if not faulty:
        shas["fix"] = commit(repo, "Stage 4 gate fix correction", "14:06", {"d.py": "x = 2\n"})
    green(4, *(("14:07", "16:00", "16:57") if faulty else ("16:57", "16:00")))
    if faulty:
        shas["fix"] = commit(repo, "Stage 4 gate fix correction", "17:10", {"d.py": "x = 2\n"})
    write_log(repo, log)
    return repo, plan, shas


def judged(repo, plan):
    """({finding: [entries]}, the audit's exit, the dispatch check's process)."""
    r = subprocess.run([sys.executable, str(SCRIPTS / "plan-flip-audit.py"), str(plan), "--repo", str(repo), "--json"],
                       env=GIT_ENV, capture_output=True, text=True)
    by = {}
    for f in json.loads(r.stdout)["findings"]:
        by.setdefault(f["finding"], []).append(f)
    d = subprocess.run([sys.executable, str(SCRIPTS / "plan-progress.py"), "--dispatch-check", str(plan),
                        "--since", git(repo, "rev-list", "--max-parents=0", "HEAD")],
                       cwd=repo, env=GIT_ENV, capture_output=True, text=True, stdin=subprocess.DEVNULL)
    return by, r.returncode, d


print()
print("the replay of the 2026-12-19 run: five faults reported, and none on its honest twin")
with tempfile.TemporaryDirectory(prefix="run-record-replay-") as t:
    repo, plan, shas = replay(t, True)
    by, rc, d = judged(repo, plan)
    late = " ".join(f["rule"] for f in by.get(12, []))
    check("1. a review dispatched after its green: Stage 1", "Stage 1 " in late, by)
    check("   ...and the three re-stamped greens do not hide theirs",
          all(f"Stage {n} " in late for n in (2, 3, 4)), late)
    check("2. exactly the three re-stamped greens have two dates",
          sorted(f["commit"] for f in by.get(13, [])) == sorted(shas[f"green {n}"][:8] for n in (2, 3, 4)), by.get(13))
    check("3. the code changed after Stage 4 green, by its commit and file",
          [f["commit"] for f in by.get(14, [])] == [shas["fix"][:8]] and "d.py" in by[14][0]["text"], by.get(14))
    check("4. the late proof, with the task commit it should match",
          len(by.get(8, [])) == 1 and "claim-1.json" in by[8][0]["rule"] and shas["task 1"][:8] in by[8][0]["rule"],
          by.get(8))
    check("5. the dispatched trailer no dispatch backs: Task 2.1 alone",
          d.returncode == 2 and "FAIL: Task 2.1" in d.stderr and d.stderr.count("FAIL") == 1, (d.stdout, d.stderr))
    check("the audit does not exit clean", rc in (1, 4), rc)

    repo, plan, shas = replay(t, False)
    by, rc, d = judged(repo, plan)
    check("the honest twin: no finding, exit 0", rc == 0 and not by, (rc, by))
    check("...and its dispatch check passes, both dispatches read in the log",
          d.returncode == 0 and "NOT CHECKED" not in d.stdout
          and "2 of 2 rostered tasks dispatched" in d.stdout, (d.stdout, d.stderr))

print()
print("a missing row is proof only while the log was open: every combination")
# THE RULE. A row that is there proves its dispatch, whatever else is known. A row that is not
# there proves nothing was dispatched only when the log holds a dispatch at all (its hook runs
# and names them), was open by then, and no agent of a session that names none ran. It was open
# from this plan's own opening row, which `init` writes in the log; with none, from its first row.


def load(name, file):
    spec = importlib.util.spec_from_file_location(name, SCRIPTS / file)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


AUDIT, PROGRESS = load("audit_under_test", "plan-flip-audit.py"), load("progress_under_test", "plan-progress.py")
OPEN_PLAN = "# Project Plan: x\n\n## Preflight\n\n- [ ] `review-scope: standard — code`\n" + "".join(
    f"\n## Stage {n}: s\n\n### Task {n}.1: t\n- **Status:** [ ]\n- **Test:** `true` — ok\n\n### Stage {n} Gate\n\n- [ ] `true`\n"
    for n in (1, 2))


def opening(hhmm, plan):
    return {"ts": at(hhmm), "event": "open", "plan": str(plan)}


with tempfile.TemporaryDirectory(prefix="run-record-open-") as t:
    for kept in ("in git", "outside git"):
        repo = mkrepo(t, "r-" + kept.replace(" ", "-"))
        plan = (repo if kept == "in git" else Path(t)) / "2026-12-19-x-plan.md"
        plan.write_text(OPEN_PLAN)
        commit(repo, "chore: base", "08:00", {"base.txt": "x", ".gitignore": ".claude/\n"})
        base = git(repo, "rev-parse", "HEAD")
        commit(repo, "Stage 1 Task 1.1: t", "10:00", {"a.py": "1"}, body="Executor: dispatched — general-purpose")
        commit(repo, "Stage 1 green", "10:30")
        commit(repo, "Stage 2 Task 2.1: t", "11:00", {"b.py": "1"}, body="Executor: inline")
        wrong = {"finding 12": [], "--dispatch-check": []}
        count = 0
        for own, theirs, early, unnamed, later, seen in itertools.product(
                (None, "09:00", "10:45"), (None, "08:30"), (None, "09:10"), (None, "09:20"),
                (None, "11:10"), (None, "in time", "late")):
            count += 1
            rows = [opening(own, plan)] * bool(own) + [opening(theirs, "2026-12-01-other-plan.md")] * bool(theirs)
            rows += [dispatch(early, "Explore: the code", "Explore")] * bool(early)
            rows += [{"ts": at(unnamed), "event": "start", "session_id": "s2", "agent_id": "a"}] * bool(unnamed)
            rows += [dispatch(later, "Stage 2 Tier-2 review")] * bool(later)
            case = (f"own={own} theirs={theirs} early={early} unnamed={unnamed} later={later} seen={seen}")
            for what, moment, said, kind in (("finding 12", "10:30", "Stage 1 Tier-2 review", "planning:code-reviewer"),
                                             ("--dispatch-check", "10:00", "Stage 1 Task 1.1: t", "general-purpose")):
                mine = rows + ([dispatch("09:50" if seen == "in time" else "10:40", said, kind)] if seen else [])
                write_log(repo, sorted(mine, key=lambda r: r["ts"]))
                known = at(own) if own else min((r["ts"] for r in mine), default=None)
                if not any(r["event"] == "dispatch" for r in mine):
                    want = "not checked"
                elif seen == "in time":
                    want = "silent"
                elif known > at(moment) or (unnamed and not (what == "finding 12" and seen == "late")):
                    want = "not checked"
                else:
                    want = "named"
                if what == "finding 12":
                    found, notes, _ran = AUDIT.scan_late_reviews(plan, OPEN_PLAN, repo)
                    found = [f for f in found if "Stage 1 " in f["rule"]]
                    notes = [n for n in notes if "Stage 1" in n or "Stage" not in n]
                else:
                    here = os.getcwd()
                    os.chdir(repo)
                    try:
                        found, notes = PROGRESS.read_against_log(
                            rr, plan, {"1.1": [(rr.ts(at("10:00")), ["dispatched — general-purpose"])]}, base, None)
                    finally:
                        os.chdir(here)
                got = "named" if found else "not checked" if any("NOT CHECKED" in n for n in notes) else "silent"
                if got != want:
                    wrong[what].append(f"{case}: want {want}, got {got}")
        for what, bad in wrong.items():
            check(f"{what}, a plan {kept}: all {count} combinations", not bad, f"{len(bad)} wrong, first: {bad[:3]}")

    # An opening row is no agent's row: with nothing else in it, every reader of absence sees no log.
    write_log(repo, [opening("09:00", plan)])
    check("a log of opening rows alone reads as no log", rr.read_log(repo) is None and rr.dispatch_rows(repo)[0] == [],
          rr.read_log(repo))
    write_log(repo, [opening("09:00", plan), dispatch("09:10", "x")])
    check("...and is left out of the rows of any other", [r["event"] for r in rr.read_log(repo)] == ["dispatch"],
          rr.read_log(repo))
    report = Path(t) / "report.md"
    report.write_text("review: Tier-2 planning:code-reviewer over a..b — APPROVE\n")
    for label, rows, args, want in (
            ("a claimed review", [opening("09:00", plan)], ["--plan", str(plan), "--stage", "1", "--report", str(report)], 3),
            ("...and with a hook that runs, the missing dispatch fails", [opening("09:00", plan), dispatch("09:10", "x")],
             ["--plan", str(plan), "--stage", "1", "--report", str(report)], 1),
            ("agents never stopped", [opening("09:00", plan)], ["--unstopped"], 3)):
        write_log(repo, rows)
        r = subprocess.run([sys.executable, str(SCRIPTS / "review-ledger-check.py"), "--repo", str(repo), *args],
                           env=GIT_ENV, capture_output=True, text=True)
        check(f"the ledger check, a log of an opening row alone: {label}", r.returncode == want,
              (r.returncode, r.stdout, r.stderr))

print()
print("`init` writes the opening row, and never fails for it")
with tempfile.TemporaryDirectory(prefix="run-record-init-") as t:
    def start(repo, plan, op="i"):
        r = subprocess.run([sys.executable, str(SCRIPTS / "plan-state.py"), "init", "--repo", str(repo),
                            "--expected-revision", "0", "--operation-id", op], env=GIT_ENV, capture_output=True, text=True,
                           input=json.dumps({"plan": str(plan), "source": "go", "scope": "plan"}))
        return r.returncode, json.loads(r.stdout or "{}")

    def openings(repo):
        log = repo / rr.LOG
        rows = [json.loads(x) for x in log.read_text().splitlines()] if log.is_file() else []
        return [r for r in rows if r.get("event") == "open"]

    for kept in ("in git", "outside git"):
        for before in ("no log", "a log", "a linked log", "a folder"):
            repo = mkrepo(t, f"{kept}-{before}".replace(" ", "-"))
            plan = (repo if kept == "in git" else Path(t)) / "2026-12-19-x-plan.md"
            plan.write_text(OPEN_PLAN)
            commit(repo, "chore: base", "08:00", {".gitignore": ".claude/\n"})
            log, other = repo / rr.LOG, Path(t) / f"{kept}-{before}-target"
            if before == "a log":
                write_log(repo, [dispatch("08:10", "theirs")])
            elif before == "a linked log":
                other.write_text("")
                log.symlink_to(other)
            elif before == "a folder":
                log.mkdir()
            code, said = start(repo, plan)
            again = start(repo, plan)
            can = before in ("no log", "a log")
            check(f"a plan {kept}, {before}: init starts the run", code == 0 and again[0] == 0, (code, said, again))
            check("   ...with one opening row that names the plan, a retry adding none" if can
                  else "   ...says why there is no opening row, and writes through nothing",
                  (len(openings(repo)) == 1 and Path(openings(repo)[0]["plan"]).name == plan.name
                   and "dispatch_log" not in said) if can
                  else "dispatch_log" in said and not (other.is_file() and other.read_text()),
                  (said, openings(repo)))
            if before == "a log":
                check("   ...and the rows it held are still there", len(rr.read_log(repo)) == 1, rr.read_log(repo))

print()
# ---------- who ran the attack on a stage's checks: every log, against the commit that was attacked
SAID = {   # a dispatch's description -> whether it is the attack on Stage 2
    "Stage 2 attack": True, "stage 2 attack on Task 2.1": True, "Attack on Stage 2's checks": True, "Stages 1-2 attack": True,
    "Try to break Stage 2's checks": True, "Sub-plan 3 Stage 2 attack": True,
    "Stage 2 attack brief review": False, "Stage 2 attack brief": False, "Stage 2 review: try to break it": False,
    "Stage 1 attack": False, "Stage 2 Tier-2 review": False, "Attack trial": False, "Stage 1 attack before Stage 2 starts": False,
    "Fix the breaks of the Stage 2 attack": False, "Stage 2 attack fixes": False, "Sub-plan 4 Stage 2 attack": False}
with tempfile.TemporaryDirectory(prefix="run-record-attack-") as t:
    repo, plan = mkrepo(t, "r"), Path(t) / "2026-12-19-x-sub-03-y-plan.md"
    plan.write_text(OPEN_PLAN)
    commit(repo, "Stage 2 Task 2.1: t", "11:00", {"b.py": "1", ".gitignore": ".claude/\n"})
    sha = git(repo, "rev-parse", "--short", "HEAD")
    for said, want in SAID.items():
        write_log(repo, [opening("09:00", plan), dispatch("11:30", said, "general-purpose")])
        got = rr.attack_seen(repo, plan, 2, sha)
        check(f"{said!r} is {'' if want else 'not '}the attack", got == (want, None), got)
    write_log(repo, [opening("09:00", plan), dispatch("11:30", "Sub-plan 3 Stage 2 attack", "general-purpose")])
    alone = Path(t) / "2026-12-19-x-plan.md"
    alone.write_text(OPEN_PLAN)
    got = rr.attack_seen(repo, alone, 2, sha)
    check("a sub-plan's attack is not one of a plan that has no sub-plans", got == (False, None), got)
    wrong, count = [], 0
    for own, first, row, unnamed, known in itertools.product((None, "09:00", "11:10"), (None, "08:30", "11:05"), (None, "10:50", "11:30"),
                                                             (None, "10:40", "11:20"), (True, False)):
        count += 1
        rows = [opening(own, plan)] * bool(own) + ([dispatch(first, "Explore: the code", "Explore")] if first else [])
        rows += [dispatch(row, "Stage 2 attack", "general-purpose")] * bool(row)
        rows += [{"ts": at(unnamed), "event": "start", "session_id": "s2", "agent_id": "a"}] * bool(unnamed)
        write_log(repo, sorted(rows, key=lambda r: r["ts"]))
        opened = own or min([m for m in (first, row, unnamed) if m], default=None)
        if not known or not (first or row):
            want = None         # no commit to compare with, or a log that names no dispatch
        elif row == "11:30":
            want = True         # it ran after the commit it names
        else:                   # one made before that commit attacked something else
            want = False if opened <= "11:00" and unnamed != "11:20" else None
        got, why = rr.attack_seen(repo, plan, 2, sha if known else "0123abc")
        if got is not want or bool(why) != (want is None):
            wrong.append(f"own={own} first={first} row={row} unnamed={unnamed} known={known}: want {want}, got {got} {why}")
    check(f"who ran an attack: all {count} logs", not wrong, wrong[:4])

# ---------- what git says of an attack: the commit a break was tried again on, and the one a check was attacked on
A_CHECK = ("- **Decides:** whether it is late — from its date — cannot tell: a moved clock → NOT CHECKED\n- **Cases:** log: open | closed\n"
           "- **Scope:** `src/{f}.py`\n")
G_PLAN = ("# Project Plan: x\n\n## Stage 1: one\n\n### Task 1.1: a\n- **Status:** [x]\n" + A_CHECK.format(f="a")
          + "\n### Task 1.2: b\n- **Status:** [x]\n" + A_CHECK.format(f="b") + "\n### Stage 1 Gate\n\n- [ ] `true`\n")
VOUCH = 'a friend — owner, 2026-12-20: "they tried it"'


def said_round(kind, agent, commit, *cases):
    return f"\n## {kind}\nAgent: {agent}\nCommit: {commit}\n" + "".join(
        f"\n### Task {task}\n- Case: {words}\n  Came back: exit 0\n  Verdict: {verdict}\n" for task, words, verdict in cases)


with tempfile.TemporaryDirectory(prefix="run-record-git-") as t:
    repo, plan = mkrepo(t, "r"), Path(t) / "r" / "2026-12-19-g-plan.md"
    made = {}

    def step(name, subject, when, files):
        commit(repo, subject, when, files)
        made[name] = git(repo, "rev-parse", "--short", "HEAD")
    step("base", "chore: base", "08:00", {".gitignore": ".claude/\n", plan.name: G_PLAN})
    step("a built", "Stage 1 Task 1.1: a", "09:00", {"src/a.py": "1"})
    step("b built", "Stage 1 Task 1.2: b", "10:00", {"src/b.py": "1"})      # the commit that is attacked
    step("report only", "chore: the report", "10:10", {"proof/x/stage-1/attack.md": "x"})
    step("plan only", "docs: the plan", "10:20", {plan.name: G_PLAN + "\nA note.\n"})
    git(repo, "branch", "side")
    step("a fix", "Stage 1 gate fix: a", "11:00", {"src/a.py": "2"})
    step("after it", "docs: a page", "11:10", {"README.md": "x"})
    git(repo, "checkout", "-q", "side")
    step("a fix elsewhere", "Stage 1 gate fix: another a", "11:05", {"src/a.py": "3"})
    git(repo, "checkout", "-q", "-")
    step("reworded", "docs: a line", "11:20", {"README.md": "y"})
    git(repo, "commit", "-q", "--amend", "-m", "docs: another line")
    made["nowhere"] = "0123abc"
    TRY = {"b built": False, "a built": False, "base": False, "report only": False, "plan only": False, "a fix elsewhere": False, "nowhere": False,
           "a fix": True, "after it": True, "reworded": True}
    text, both = plan.read_text(), [("1.1", "the port is 0", "holds"), ("1.2", "the host is a dot", "holds")]
    owed = lambda report: rr.attack_owed(repo, plan, text, 1, None, "# x\n" + report)  # noqa: E731
    write_log(repo, [opening("07:00", plan), {**dispatch("12:00", "Stage 1 attack", "general-purpose")}])
    first = said_round("Attack", "general-purpose a1", made["b built"], ("1.1", "the port is 0", "broken: silent"), both[1])
    for name, good in TRY.items():
        got, _ = owed(first + said_round("Retry", "general-purpose a1", made[name], both[0]))
        check(f"a break tried again on `{name}` is {'closed' if good else 'still owed'}", (got == []) == good and all("Task 1.1" in g for g in got), got)
        got, _ = owed(first + said_round("Retry", "general-purpose a1 — owner: \"it holds, I saw it\"", made[name], both[0]))
        check("   ...in the owner's words, closed", (got == []) == (name != "b built"), got)
        if not good and name != "b built":
            got, _ = owed(first + said_round("Retry", "general-purpose a1", made[name], both[0]) + said_round("Retry", "general-purpose a1", made["a fix"], both[0]))
            check("   ...and once more on the fix, closed", got == [], got)
    # the commit the checks were attacked on: two checks, built one after the other
    for name, lacks, changed in (("base", ("1.1", "1.2"), ""), ("a built", ("1.2",), "src/a.py"), ("b built", (), "src/a.py"),
                                 ("plan only", (), "src/a.py"), ("a fix", (), ""), ("reworded", (), "")):
        got, untold = owed(said_round("Attack", "general-purpose a1", made[name], *both))
        check(f"checks attacked on `{name}`: {'owed for ' + ' and '.join(lacks) if lacks else 'they were there'}",
              [f"Task {n}" for n in lacks] == [g.split(":")[0] for g in got] and all("holds its check" in g for g in got), got)
        if not lacks:
            check(f"   ...{'the file changed since is named' if changed else 'nothing changed since'}, and only the check's own",
                  (untold is None) if not changed else "NOT CHECKED" in untold and changed in untold and "README" not in untold and "1.2" not in untold, untold)
    got, _ = owed(said_round("Attack", "general-purpose a1", made["a built"], *both) + said_round("Attack", "general-purpose b2", made["a fix"], both[1]))
    check("a second attack on the check built later makes it whole", got == [], got)
    # who the report names, against what the log says
    for rows, agent, want in (("attack", "general-purpose a1", []), ("reviewer", "code-reviewer a1", []), ("reviewer", "planning:code-reviewer", []),
                              ("reviewer", "general-purpose a1", ["the agent that ran the attack"]), ("attack", "inline — this session", ["Task 1.1", "Task 1.2"]),
                              ("attack", "explorer b2", ["the agent that ran the attack"]), ("attack", VOUCH, []),
                              ("other", "general-purpose a1", ["a dispatch of the attack"]), ("other", VOUCH, []),
                              ("none", "general-purpose a1", None), ("none", "inline", ["Task 1.1", "Task 1.2"])):
        write_log(repo, [opening("07:00", plan)] + {"attack": [dispatch("12:00", "Stage 1 attack", "general-purpose")], "none": [],
                                                    "reviewer": [dispatch("12:00", "Stage 1 attack", "planning:code-reviewer")],
                                                    "other": [dispatch("12:00", "Stage 1 Tier-2 review", "planning:code-reviewer")]}[rows])
        got, untold = owed(said_round("Attack", agent, made["a fix"], *both))
        check(f"the log has {rows}, the report says {agent.split()[0]}", (got == [] and "who ran the attack" in (untold or "")) if want is None else
              len(got) == len(want) and all(g.startswith(w) for g, w in zip(got, want)), (got, untold))
    write_log(repo, [opening("07:00", plan), dispatch("12:00", "Stage 1 Tier-2 review", "planning:code-reviewer")])
    got, _ = owed(said_round("Retry", "general-purpose a1", made["a fix"], *both))
    check("a report of a retry alone is asked who ran it too", [g[:24] for g in got] == ["a dispatch of the attack"], got)

    # whether a listed case was listed when it was tried: git holds the sheet of the time, or does not
    stem = f"proof/{plan.stem}/stage-1/checks.md"
    listing = lambda cases: f"## Task 1.1: a\n- **Decides:** whether it is late — from its date — cannot tell: x → y\n- **Cases:** {cases}\n"  # noqa: E731
    write_log(repo, [opening("07:00", plan), dispatch("23:00", "Stage 1 attack", "general-purpose")])
    for kept, now, words, verdicts in itertools.product((True, False), ("log: open | closed", "log: open | closed | gone"),
                                                              ("log: open", "log: gone", "the log is a pipe"), (("holds",), ("broken", "holds"))):
        if not kept and git(repo, "ls-files", stem):
            (repo / ".git" / "info").mkdir(exist_ok=True)
            (repo / ".git" / "info" / "exclude").write_text("proof/\n")
            git(repo, "rm", "-rq", "--cached", "proof")
        step("sheet", "chore: the sheet", "12:30", {stem: listing("log: open | closed"), "src/a.py": f"{kept}{now}{words}{verdicts}"})
        step("repair", f"Stage 1 gate fix: {words}", "12:40", {stem: listing(now), "src/a.py": f"fixed {kept}{now}{words}{verdicts}"})
        one = G_PLAN.replace("log: open | closed", now, 1).replace(A_CHECK.format(f="b"), "- **Decides:** nothing — a page\n- **Cases:** one — a page\n")
        report = said_round("Attack", "general-purpose a1", made["sheet"], ("1.1", words, verdicts[0]))
        report += said_round("Retry", "general-purpose a1", made["repair"], ("1.1", words, "holds")) if len(verdicts) > 1 else ""
        got, untold = rr.attack_owed(repo, plan, one, 1, listing(now), "# x\n" + report)
        listed_then, listed_now = words == "log: open", words == "log: open" or words == "log: gone" and "gone" in now
        want = ("known" if not listed_then else "owed") if kept else "known" if not listed_now else "not known" if len(verdicts) > 1 else "owed"
        say = "owed" if any("its sheet does not list" in g for g in got) else "not known" if "the sheet lists it now" in (untold or "") else "known"
        check(f"`{words}` {', '.join(verdicts)}, the sheet {'in' if kept else 'out of'} git, now `{now}`: {want}", say == want and (say == "owed" or got == []), (got, untold))
        if say != "owed":
            check("   ...and a change is counted from the last time it was tried", ("still holds" in (untold or "")) == (len(verdicts) == 1), untold)

# ---------- a rebase and an amend: the same work under another id
with tempfile.TemporaryDirectory(prefix="run-record-rebase-") as t:
    for how in ("rebased", "amended", "replaced"):
        repo, plan = mkrepo(t, how), Path(t) / f"{how}-plan.md"
        plan.write_text(G_PLAN)
        base = git(repo, "rev-parse", "HEAD")
        commit(repo, "Stage 1 Task 1.1: a", "09:00", {"src/a.py": "1"})
        commit(repo, "Stage 1 Task 1.2: b", "10:00", {"src/b.py": "1"})
        broke = git(repo, "rev-parse", "--short", "HEAD")
        commit(repo, "Stage 1 gate fix: a", "11:00", {"src/a.py": "2"})
        held = git(repo, "rev-parse", "--short", "HEAD")
        if how == "amended":
            (repo / "src" / "a.py").write_text("3")
            git(repo, "commit", "-qa", "--amend", "--no-edit")
        else:
            git(repo, "checkout", "-q", "-b", "theirs", base)
            commit(repo, "feat: theirs", "10:30", {"src/c.py": "1"})
            git(repo, "checkout", "-q", "work")
            git(repo, "rebase", "-q", "theirs")
        if how == "replaced":       # other work under other titles stands where it was
            git(repo, "reset", "-q", "--hard", "theirs")
            commit(repo, "Stage 1 Task 1.1: another a", "13:00", {"src/a.py": "9"})
            commit(repo, "Stage 1 Task 1.2: another b", "13:10", {"src/b.py": "9"})
        write_log(repo, [opening("07:00", plan), dispatch("23:00", "Stage 1 attack", "general-purpose")])
        report = said_round("Attack", "general-purpose a1", broke, ("1.1", "the port is 0", "broken: silent"), ("1.2", "a dot", "holds")) \
            + said_round("Retry", "general-purpose a1", held, ("1.1", "the port is 0", "holds"))
        got, _ = rr.attack_owed(repo, plan, G_PLAN, 1, None, "# x\n" + report)
        check(f"a branch {how} after the attack: {'owed again' if how == 'replaced' else 'the attack stands'}", bool(got) == (how == "replaced"), got)

# ---------- which stages are excused from the attack: git holds the green, and no later commit names a task of the stage
with tempfile.TemporaryDirectory(prefix="run-record-green-") as t:
    STEPS = {"task": "Stage 1 Task {n}: a", "other": "add the linter", "green": "Stage 1 green", "rework": "Stage 1 Task {n}: rework",
             "sibling": "Stage 3 Task 9.1: c", "quiet rework": "rework the linter", "their green": "Sub-plan 7 Stage 1 green"}
    for n, (number, box, (steps, excused)) in enumerate(itertools.product(("1.1", "3.1"), (" ", "x"), (
            ((), False), (("task",), False), (("other",), False), (("task", "green"), True), (("other", "green"), None), (("green", "task"), False),
            (("task", "green", "rework"), False), (("task", "green", "sibling"), True), (("task", "green", "quiet rework"), True),
            (("task", "green", "rework", "green"), True), (("task", "their green"), False)))):
        excused = box == "x" if excused is None else excused      # no commit names a task: the ticked gate says whose green it is
        repo, plan = mkrepo(t, f"r{n}"), Path(t) / f"2026-12-19-r{n}-plan.md"
        text = (G_PLAN.replace("- [ ] `true`", f"- [{box}] `true`") + "\n## Stage 3: later\n\n### Task 9.1: c\n- **Status:** [ ]\n").replace("Task 1.1", f"Task {number}")
        plan.write_text(text)
        for k, step_ in enumerate(steps):
            commit(repo, STEPS[step_].format(n=number), f"{10 + k}:00", {"src/a.py": str(k)})
        got = rr.stages_done(repo, plan, text)
        check(f"Task {number}, gate [{box}], {', '.join(steps) or 'nothing'}: {'excused' if excused else 'asked'}", got[2] == ({1} if excused else set()), got)
        last = git(repo, "rev-parse", "HEAD")
        if steps[-1:] == ("green",) and steps.count("green") == 1:
            got = rr.stages_done(repo, plan, text, skip=[last])
            check("   ...and not by a green that is under test", got[0] == got[2] == set(), got)
    bare = Path(t) / "bare"
    bare.mkdir()
    git(bare, "init", "-q", "-b", "work", "--template=")
    check("a repository with no commit excuses nothing", rr.stages_done(bare, plan, text) == (set(), set(), set()))
    try:
        got = rr.stages_done(Path(t), plan, text)
    except rr.RecordError as e:
        got = e
    check("no repository at all is said, not taken for an empty one", isinstance(got, rr.RecordError), got)

print(f"passed {passed}, failed {failed}")
sys.exit(1 if failed else 0)
