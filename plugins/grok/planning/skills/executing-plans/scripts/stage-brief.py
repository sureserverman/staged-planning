#!/usr/bin/env python3
"""stage-brief.py — the sheet a stage is built to and the reports its gate is judged on.

    python3 stage-brief.py premise --plan <plan> --repo <repo> --stage N
    python3 stage-brief.py checks  --plan <plan> --repo <repo> --stage N
    python3 stage-brief.py attack  --plan <plan> --repo <repo> --stage N
    python3 stage-brief.py demo    --plan <plan> --repo <repo> --stage N

`premise` (Step 3.0, before the first task) writes proof/<plan>/stage-N/premise.md:
the stage's Goal, Outcomes and Risk, and an entry per assumption to fill in —
what was checked, on the real environment, and what came back. It prints the
file's path and what to do with it.

`checks` (Step 3.0, before the first task) writes proof/<plan>/stage-N/checks.md: each
task's `Decides:` and `Cases:` lines, and one line per combination of the cases with
`expected:` and `test:` to fill. A task the plan gives no such lines, as an old plan does,
gets them empty; fill them in the sheet, never in the plan, and run it again for its
combinations. Above 48 it asks for the values that get one answer to be grouped. It adds
what is missing and never changes a line that is there, and prints what is still owed
before the stage may start.

`attack` (at the stage's gate, once its work is committed) is for a stage that builds a check:
an agent that did not build it tries to break it. It writes the report's form,
proof/<plan>/stage-N/attack.md, and prints the brief: the Outcomes, each check's rule, evidence
and blind spot, and the cases tried with what each gives, never the code. Pass it on EXACTLY as
printed. Run it again when the agent has answered: it prints what the gate still finds owed, and
the one thing to do next: an answer to finish, a break to fix and commit, the retry's form and the
message for the same agent, or a form and the brief for another attack. It only adds to the
report; a form of its own that is still as it wrote it makes way for the next. For a stage that
builds no check and has no break on record it says so and writes nothing. The copy it tells the
agent to make is of --repo alone, one repository.

`demo` runs once per plan, at the last stage's gate. There it writes
proof/<plan>/stage-N/demo.md with every stage's Outcomes quoted word for word,
each under its stage and numbered across the plan, and prints the evaluator's
brief. Pass the brief to the evaluator EXACTLY as printed: it is generated so
that nobody has to write it, because a written brief drifts — it paraphrases
Outcomes, drops one, and lets a test suite stand in for the demo. For an earlier
stage it prints one line saying the demo is owed at the last gate, and writes
nothing.

The verdicts are holds, does not hold, and not shown here. Only "does not hold",
a crash, or a user who gets nothing is Blocking; "not shown here" is a residual
that names what a person would need to show it.

The `Stage N green` commit carries the premise worksheet, and the last stage's
commit the demo worksheet too; the git hook checks them (plan-flip-audit's
demo_problems / premise_problems). An existing premise or demo file is never
overwritten: delete it to start again.

Exit 0 written, already present, or not owed at this stage · 2 bad arguments,
the stage has no Outcomes (premise), the plan has none (demo; Step 3.0 derives them
first), the plan has no task under that stage or a file cannot be read (checks, attack), or
the stage's sheet is not ready or the repo has no commit (attack).
"""
import argparse
import importlib.util
import json
import re
import shlex
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent


def _audit():
    spec = importlib.util.spec_from_file_location("plan_flip_audit", HERE / "plan-flip-audit.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _sheet():
    spec = importlib.util.spec_from_file_location("check_sheet", HERE / "check_sheet.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


PFA = _audit()
CS = _sheet()
RR = PFA.rr

# The staleness probe lives in the plugin's lib/, not beside this file: loaded by
# explicit path, as in plan-flip-audit.py, so a stale plugin-cache copy says so before
# it writes a brief under yesterday's rules.
_STALE = Path(__file__).resolve().parents[3] / "lib" / "staleness.py"


def _warn_if_stale():
    try:
        spec = importlib.util.spec_from_file_location("staleness_probe", _STALE)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        mod.warn_if_stale(__file__)
    except Exception:  # noqa: BLE001 — a probe that cannot load must never stop the command
        pass


def platform(repo):
    """What the user starts from, judged by the files the project's build reads."""
    r = Path(repo)
    if any((r / f).exists() for f in ("settings.gradle", "settings.gradle.kts",
                                       "app/build.gradle", "app/build.gradle.kts")):
        return "android"
    manifest = r / "manifest.json"
    if manifest.is_file():
        try:
            if "manifest_version" in json.loads(manifest.read_text()):
                return "browser-extension"
        except (OSError, ValueError):
            pass
    pkg = r / "package.json"
    if pkg.is_file():
        try:
            scripts = json.loads(pkg.read_text()).get("scripts", {})
            if any(k in scripts for k in ("dev", "start", "preview", "serve")):
                return "web"
        except (OSError, ValueError):
            pass
    return "command-line"


def devices():
    try:
        out = subprocess.run(["adb", "devices"], capture_output=True, text=True, timeout=10).stdout
    except (OSError, subprocess.SubprocessError):
        return []
    return [l.split()[0] for l in out.splitlines()[1:] if l.strip().endswith("\tdevice")]


PLATFORM_HOWTO = {
    "android": """Android. Another app is the probe; the screen is uiautomator. Never start the app
under test by class name (`am start -n`) except for its own launcher entry.
If an installed platform stage-verify skill for Android ships a probe app (one
that shares files to the app under test, asks it for files as another app does,
and reads what it hands onward), use it by that skill's own instructions: share
to the app with and without a read grant, ask it for a file, and check what came
back is readable, by name, size and content. With no such probe, drive the app
from the apps a user would share from, by uiautomator.
Crashes: adb -s <serial> logcat -d | grep "FATAL EXCEPTION".""",
    "browser-extension": """Browser extension. Load the built extension into a real browser profile
(Firefox: `web-ext run`; Chromium: --load-extension) and drive pages and the
extension's UI with browser automation, as a user would. Never call the
extension's functions directly.""",
    "web": """Web app. Start the app with its own script (package.json), then use it in a real
browser through automation (e.g. `npx playwright`): navigate, click, type, read
what the page shows. Never call the app's modules or API handlers directly.""",
    "command-line": """Command line or library. Build it the way it ships, then run it from a shell
with real inputs, as its user would; read its output, exit code and files.
Never import its modules in place of running it.""",
}


def plan_title(text):
    """The plan's `# <Kind> Plan: <title>` line, or its first heading."""
    for line in text.splitlines():
        if line.startswith("# "):
            return line[2:].strip()
    return "(untitled)"


def gate_lines(text, stage):
    """Every box under `### Stage <stage> Gate`, as written, notes and all."""
    out, inside = [], False
    for line in text.splitlines():
        if PFA.GATE_HEAD.match(line):
            inside = PFA._is_stage(PFA.GATE_HEAD.match(line).group(1), stage)
            continue
        if inside and PFA.ANY_HEAD.match(line):
            break
        if inside and PFA.BULLET_BOX.match(line):
            out.append(line.strip())
    return out


def stage_numbers(text):
    """Every `## Stage N` the plan carries, in plan order, each once."""
    nums = [int(m.group(1)) for m in map(PFA.STAGE_SECTION.match, text.splitlines()) if m]
    return list(dict.fromkeys(nums))


def plan_outcomes(text):
    """[(stage, Outcomes)] for every stage that carries Outcomes, in plan order."""
    return [(s, o) for s in stage_numbers(text) if (o := PFA.stage_outcomes(text, s))]


def master_goal(plan, text):
    """A sub-plan's master register Goal: the `**Goal:**` of the register entry whose
    `**Plan:**` names this file, in the master its `Master:` line points at. None for a
    plan with no master, or when the master cannot be read."""
    m = re.search(r"^Master:\s*(\S+)", text, re.M)
    if not m:
        return None
    try:
        master = (Path(plan).resolve().parent / m.group(1)).read_text(errors="replace")
    except OSError:
        return None
    name, entry = Path(plan).name, None
    for block in re.split(r"(?m)^###\s+", master):
        if re.search(r"^\s*-\s*\*\*Plan:\*\*\s*\S*" + re.escape(name), block, re.M):
            entry = block
            break
    g = re.search(r"^\s*-\s*\*\*Goal:\*\*\s*(.+)$", entry or "", re.M)
    return g.group(1).strip() if g else None


def stage_paths(plan, repo, stage):
    d = Path(repo) / PFA._prove_claim().PROOF_DIR / Path(plan).stem / f"stage-{stage}"
    return d / "premise.md", d / "demo.md"


def write_new(path, body):
    if path.exists():
        return False
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(body)
    return True


def premise(plan, repo, stage, text):
    f = PFA.stage_fields(text, stage)
    outcomes = PFA.stage_outcomes(text, stage)
    path, _ = stage_paths(plan, repo, stage)
    lines = [f"# Stage {stage} premises — {Path(plan).stem}", "",
             f"Goal: {f.get('goal', {}).get('text', '(none)')}",
             f"Risk: {f.get('risk', {}).get('text', '(none)')}", "",
             "Outcomes:"] + [f"- {o}" for o in outcomes] + [
             "",
             "These Outcomes are what `Stage N green` is checked against. Changing one after",
             "this point needs the owner's words in its amendment note: owner, <date>: \"<words>\".",
             "",
             "One entry per thing the Goal, Outcomes or Risk assume about what the code does",
             "not control (the platform, another app, a permission, the engine, a service).",
             "Check each on the real environment before building on it. Verdict: holds, false,",
             "or not checkable here — <why>. A false premise is a Stop condition.", ""]
    lines += ["## Premise 1", "Assumption: ", "Checked: ", "Result: ", "Verdict: ", ""]
    made = write_new(path, "\n".join(lines))
    print(f"{'wrote' if made else 'exists'}: {path}")
    print("Fill in one `## Premise K` per assumption (copy the block), each checked by a command")
    print("on the real environment. Commit it with the stage's work; `Stage N green` needs it.")


def checks(plan, repo, stage, text):
    if not any(t["stage"] == stage for t in CS.task_lines(text)):
        print(f"stage-brief: the plan has no task under a `## Stage {stage}` heading; nothing written.",
              file=sys.stderr)
        return 2
    path = CS.sheet_path(repo, plan, stage)
    try:
        old = CS.read_sheet(path)
        new = CS.write_sheet(text, old, stage, Path(plan).stem)
        if new != old:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(new, encoding="utf-8")
    except (OSError, ValueError) as e:
        print(f"stage-brief: cannot read or write the sheet {path}: {e}", file=sys.stderr)
        return 2
    print(f"{'wrote' if old is None else 'nothing to add to' if new == old else 'added to'}: {path}")
    owed = CS.sheet_problems(text, new, stage, False)
    if owed:
        print(f"Owed before the stage's first task ({len(owed)}):")
    else:
        owed = CS.sheet_problems(text, new, stage, True)
        print(f"Ready to start. Owed before the stage closes ({len(owed)}):" if owed else
              "Ready to start, and to close.")
    for task, what in owed:
        print(f"  Task {task}: {what}")
    if owed:
        print("A result comes from the rule, never from what the code returns; a test is named by its "
              "file and case. Then run this again.")
    r = subprocess.run(["git", "-C", str(repo), "status", "--porcelain", "--", str(path)],
                       capture_output=True, text=True)
    if r.returncode == 0 and r.stdout.strip():
        print("Not committed yet: this repo keeps proof/ in git, and `Stage N green` is judged on "
              "the sheet its commit holds.")
    return 0


def tried_cases(sheet, task):
    """The sheet's cases of a task, each with what the rule gives there; never the test's name."""
    return [f"- {case} → {expected}" for case, found in CS._rows(sheet).get(task, {}).items()
            for expected, _ in found]


def check_block(text, sheet, stage):
    """Each check of the stage as the attacker is told it."""
    out = []
    for t, _ in CS.attacked(text, sheet, stage):
        own = next((x for x in CS.task_lines(sheet) if x["task"] == t["task"]), t)
        said = own if t["lacks"]["Decides"] else t
        files = CS.program_files(text, t["task"])
        out += [f"Task {t['task']}: {t['title']}", f"  Its rule: {said['rule']}", f"  It reads: {said['evidence']}",
                f"  It says it cannot tell: {said['blind']}",
                "  The program: " + (", ".join(files) if files else "see the README and each program's --help"),
                "  Cases already tried, and what each gives:"]
        out += ["    " + line for line in tried_cases(sheet, t["task"])] + [""]
    return "\n".join(out)


ATTACK_BRIEF = """You are trying to break a check that someone else built. You did not write it and you owe it
nothing. A check is a program that reads some evidence and says whether a rule holds. It is
broken when it stays silent on something its rule says it must report, when it reports
something its rule says is fine, or when it promises more than its evidence can show.

Work like this:
1. Read what is promised, what each check reads, and the cases already tried (below).
2. Ask what those cases have in common. What do they all take for granted about the evidence,
   the names, the order, the environment? Write that down first, after `Assumption:`.
3. Attack each "it says it cannot tell" too. It is a claim, not an excuse: ask whether the promise
   still holds there, and call the check broken where the promise says more than the blind
   spot allows. A listed case is not settled either: hold what it gives up against the promise.
4. Build cases that break the assumption, not more of the same kind. Try what a person doing
   ordinary work would really produce before the exotic.
5. Run each case for real, on input you make up. Beside each one that seems broken run a
   control: the same input with one thing changed, where the check answers correctly.

Rules:
- Work in your own copy of commit {commit}, and nowhere else:
    D=$(mktemp -d) && git -C {repo} archive {commit} | tar -x -C "$D"
  Build it the way its README says. Never change the project's own folder; the report below is
  the one file outside your copy that you write.
- Do not read the program's source, its tests or the plan. Run it, and read what its user
  reads: its output, `--help`, the README and the docs. The question is what it does, not how.
- At most 45 cases. Finding nothing is a fair result: say so, and say what you tried.
- Wait on any background job you start by its own completion (the harness notification,
  `wait <pid>`, or a sentinel file the job writes last), never by searching for its name. Return
  only after your background work has finished or been stopped, and say which.

What is promised:
{outcomes}

The checks:

{checks}How to run it, on this platform —
{howto}
"""
REPORT_RULES = """Write your report into {path}
It has a form. Leave the `Agent:` and `Commit:` lines as they are, and fill in the rest: under each
check, one entry for each case you ran, copying the blank one. `Case:` says the case in one line,
in your own words; `Ran:` the commands that build and run it, complete enough to repeat; `Came
back:` what was printed, and the exit code; `Control:` the one thing changed and what came back;
`Verdict:` `holds`, or `broken: <which words of the promise fail>`. Put output of more than a line
in a code fence, `~~~~` when it holds ``` itself; start each line of a quoted report with `> `. Each check needs at least one case that is not on its list above.
Return the same entries in your reply, with the breaks first, worst first.
"""


def git_said(repo, *args):
    """What git prints, or None when it fails or is not there."""
    try:
        r = subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True, errors="replace")
    except OSError:
        return None
    return r.stdout.strip() if r.returncode == 0 else None


def attack(plan, repo, stage, text):
    def stop(why):
        print(f"stage-brief: {why}", file=sys.stderr)
        return 2
    if not any(t["stage"] == stage for t in CS.task_lines(text)):
        return stop(f"the plan has no task under a `## Stage {stage}` heading; nothing written.")
    path = CS.attack_path(repo, plan, stage)
    try:
        sheet = CS.read_sheet(CS.sheet_path(repo, plan, stage))
    except (OSError, ValueError) as e:
        return stop(f"cannot read the stage's sheet {CS.sheet_path(repo, plan, stage)}: {e}")
    if owed := CS.sheet_problems(text, sheet, stage, False):
        return stop(f"Stage {stage}'s sheet is not ready, and the brief is made from it "
                    f"({PFA.shorter([f'Task {t}: {what}' for t, what in owed], 2)}). Run `checks` first.")
    try:
        report = CS.read_sheet(path, report=True)
        if not CS.attacked(text, sheet, stage) and not CS.open_breaks(report) and not (report and RR.not_fixed(repo, plan, report)):
            print(f"stage-brief: no attack is owed at Stage {stage}: none of its tasks builds a check; nothing written.")
            return 0
        head = git_said(repo, "rev-parse", "--verify", "--quiet", "HEAD")
        if not head:
            return stop(f"{repo} has no commit, and an attack is made on one: commit the stage's work first.")
        head = head[:12]
        if git_said(repo, "status", "--porcelain", "--", ".", ":(exclude)proof"):
            print(f"stage-brief: some changes are not committed; the attack is on commit {head}, which does not hold them.",
                  file=sys.stderr)
        next_step(plan, repo, stage, text, sheet, path, report or "", head)
    except (OSError, ValueError, RR.RecordError) as e:
        return stop(f"cannot read the report {path}, or bring it up to date: {e}")
    return 0


def add_form(path, form, own):
    """Put a form at the end of the report. Bytes that are there stay; only a form at the end that is
    still, byte for byte, one of `own`, the ones this command wrote, makes way for it."""
    data = path.read_bytes() if path.exists() else b""
    for old in own:
        if old and data.endswith(old.encode()):
            data = data[:-len(old.encode())]
            break
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data + (b"" if data.endswith(b"\n") or not data else b"\n") + form.encode())


def next_step(plan, repo, stage, text, sheet, path, report, head):
    """Say what the report owes and the one thing to do next: answers to finish come before a break to
    try again, and that before another attack."""
    rounds, same = CS.read_attack(report), lambda a, b: bool(a and b) and (a.startswith(b) or b.startswith(a))
    owed, untold = RR.attack_owed(repo, plan, text, stage, sheet, report if report.strip() else None)
    new = [what for what in owed if any(n in what for n in CS.NEW_ROUND)]
    broke = [what for what in owed if any(n in what for n in CS.OPEN)]
    waiting = []        # the forms at the end that nobody has answered
    while rounds[:len(rounds) - len(waiting)] and rounds[-1 - len(waiting)]["blank"]:
        waiting.insert(0, rounds[-1 - len(waiting)])
    answered = len(waiting) < len(rounds)

    def brief(commit):
        outcomes = PFA.stage_outcomes(text, stage) or [PFA.stage_fields(text, stage).get("goal", {}).get("text", "(the plan states none)")]
        print(ATTACK_BRIEF.format(commit=commit, repo=shlex.quote(repo), outcomes="\n".join(f"- {o}" for o in outcomes),
                                  checks=check_block(text, sheet, stage), howto=PLATFORM_HOWTO[platform(repo)]))
        print(REPORT_RULES.format(path=path))

    def said(mark=""):
        print(f"{mark}Owed before anyone builds on Stage {stage}'s checks ({len(owed)}), in {path}:")
        for what in owed:
            print(f"{mark}  {what}")
    if not owed:
        print(f"Nothing is owed: Stage {stage}'s checks were tried, and no break is open. Commit the report with the stage, "
              "unless proof/ is kept out of git.")
        if untold:
            print(f"Not checked, so say it in the gate report: {untold}")
        return
    if len(new) + len(broke) < len(owed) and answered:
        said()
        print("Finish the report first: each line says what is missing or wrong in it. Ask the agent that wrote it for what only it can "
              "say. If it cannot be reached any more, take its unfinished entry out. Then run this again.")
        return
    if broke:
        no_fix = lambda broke_at, now: RR._no_fix(repo, plan, broke_at, now)  # noqa: E731
        again = [(c, at) for c, at, _ in RR.not_fixed(repo, plan, report)]
        retry = CS.retry_form(report, head, no_fix, again)
        if not retry:
            said()
            print("Fix each break, or add the test that shows the case holds. Then run this again on a later commit: it "
                  "writes the retry's form and the message for the same agent.")
            return
        key = lambda rs: {(r["agent"], c["task"], c["words"]) for r in rs for c in r["cases"]}  # noqa: E731
        now = [r for r in waiting if r["kind"] == "Retry" and same(r["commit"], head)]
        wanted = CS.read_attack(retry)
        if key(wanted) <= key(now):
            wanted = now
        else:
            add_form(path, retry, [CS.retry_form(report, r["commit"], no_fix, again, handed=False) for r in waiting if r["commit"]])
        since = next((git_said(repo, "log", "--format=- %s", f"{at['commit']}..HEAD") for _, at in CS.open_breaks(report) + again if at["commit"]), None)
        met = {r["agent"] for r in rounds if not r["blank"]}
        said("# ")
        print(f"# The retry's form is at the end of: {path}\n# Send everything below this line, unchanged, to the same agent"
              f"{'s, each its own cases' if len(wanted) > 1 else ''}: {'; '.join(r['agent'] or '(not named)' for r in wanted)}.\n"
              "# If it cannot be reached any more, who tries again is the owner's to decide: name the new agent after\n"
              "# that round's `Agent:` with the owner's words, `<type and id> — owner: \"<words>\"`, and run this again.\n")
        if any(r["agent"] not in met for r in wanted):
            print("You take over from another agent. This is the brief it had; the cases for you come after it.\n")
            brief(head)
        print(f"The breaks reported were answered. Try them again on commit {head}, the rules of your brief as before:\n"
              f"    D=$(mktemp -d) && git -C {shlex.quote(repo)} archive {head} | tar -x -C \"$D\"\n\nTo try again, each with its control:")
        print("\n".join(f"- {c['words']}" for r in wanted for c in r["cases"]))
        print(f"\nWhat changed since:\n{since or '- (not known)'}\n\nThe checks, as they stand now:\n\n{check_block(text, sheet, stage)}"
              "Then try at most 10 new cases aimed at what changed.\n")
        print(REPORT_RULES.format(path=path).replace("Each check needs at least one case that is not on its list above.\n",
              "Your cases stand under the last `## Retry`; leave their words as they are, and add the new ones there.\n"))
        return
    if waiting and waiting[-1]["kind"] == "Attack" and waiting[-1]["agent"]:    # somebody is named on it: it is theirs, commit and all
        commit = waiting[-1]["commit"] or head
        print(f"# The blank form in {path} names {waiting[-1]['agent']}. Wait for its report. If it ended without one,\n"
              f"# empty that `Agent:` line and run this again. Its brief, for commit {commit}, is below.\n")
        brief(commit)
        return
    form = CS.attack_round(text, sheet, stage, head)
    if not (rounds and report.endswith(form)):
        add_form(path, form if report.strip() else CS.attack_form(text, sheet, stage, Path(plan).stem, head),
                 [CS.attack_round(text, sheet, stage, r["commit"]) for r in waiting if r["commit"]])
    if answered or not rounds and report.strip():
        said("# ")
    print(f"# The form is at the end of: {path}\n# Dispatch a fresh agent that built none of this, with the description `Stage {stage} attack`\n"
          "# and everything below this line, unchanged. Then put its type and id after `Agent:` in the report,\n"
          "# and run this command again: it says what is still owed.\n")
    if answered:
        print(f"The report holds an earlier round. Write only under its last `## Attack`, the one on commit {head}.\n")
    brief(head)


def demo(plan, repo, stage, text):
    nums = stage_numbers(text)
    last = nums[-1] if nums else stage
    if int(stage) != last:
        print(f"stage-brief: no demo at Stage {stage} — the plan's one demo is owed at the last "
              f"gate (Stage {last}); nothing written.")
        return
    by_stage = plan_outcomes(text)
    f = PFA.stage_fields(text, stage)
    _, path = stage_paths(plan, repo, stage)
    unchecked = []
    for s in nums:
        prem_path, _ = stage_paths(plan, repo, s)
        if prem_path.is_file():
            for k, body in sorted(PFA._sections(prem_path.read_text(), "Premise").items()):
                if PFA._label(body, "Verdict").lower().startswith("not checkable"):
                    unchecked.append(PFA._label(body, "Assumption"))
    kind = platform(repo)
    env = ", ".join(devices()) if kind == "android" else "(see below)"
    lines = [f"# Plan demo — {Path(plan).stem}", "", f"Environment: {env}", "",
             "Fill in Verdict and Evidence under each Outcome. Do not edit the quoted lines.", ""]
    k, noted = 0, []
    for s, outcomes in by_stage:
        lines += [f"# Stage {s}", ""]
        for o, need in zip(outcomes, PFA.stage_outcome_needs(text, s)):
            k += 1
            if need:
                noted.append((k, o, need))
                lines += [f"## Outcome {k}", f"> {o}", "Verdict: not shown here",
                          f"Evidence: needs: {need}", "", ""]
            else:
                lines += [f"## Outcome {k}", f"> {o}", "Verdict: ", "Evidence:", "", ""]
    made = write_new(path, "\n".join(lines))
    rel = path.relative_to(repo)
    print(f"# {'wrote' if made else 'exists'}: {path}")
    print("# Dispatch the demo evaluator with everything below this line, unchanged.\n")
    goals = [l for l in gate_lines(text, stage) if "(goal)" in l]
    mgoal = master_goal(plan, text)
    print(f"""You are the plan's demo evaluator, at its last gate (Stage {stage}). You did not
build this. Do not read the source or the diff: use the product, as its user would,
and record what you saw.

Plan: {plan_title(text)}
Plan goal, as its gate checks it: {' / '.join(goals) if goals else '(no (goal) check at this gate)'}""")
    if mgoal:
        print(f"Master register Goal: {mgoal}")
    print("Gate criteria:")
    for line in gate_lines(text, stage) or ["(none listed)"]:
        print(f"  {line}")
    print("Outcomes, by stage:")
    k = 0
    for s, outcomes in by_stage:
        sf = PFA.stage_fields(text, s)
        print(f"  Stage {s} — goal: {sf.get('goal', {}).get('text', '')}")
        print(f"    who: {sf.get('outcomes', {}).get('text', '')}")
        for o in outcomes:
            k += 1
            print(f"    {k}. {o}")
    if noted:
        print("The plan says these Outcomes cannot be shown in this session. Their sheet "
              "sections are filled in already: leave them as written and do not try them.")
        for k, o, need in noted:
            print(f"    {k}. {o} — needs: {need}")
    print(f"""Premises not checked yet: {'; '.join(unchecked) if unchecked else 'none'}
Environment: {env}
Repo: {repo}

For each Outcome:
1. Start where that user starts, by the route they take. Never by class name, test
   hook, internal entry point, or a test suite standing in for the user.
2. Do what they do, then cause each failure the Outcome names.
3. Record the commands you ran and what came back: screen text, the result the
   caller got, crash lines.
If you cannot show an Outcome in this session by the user's route with the tools
below, its verdict is "not shown here" — do not substitute a test.

How, on this platform —
{PLATFORM_HOWTO[kind]}

Write your results into {rel}: under each `## Outcome K`, keep the quoted line exactly,
set `Verdict:` to holds / does not hold / not shown here, and put the commands and what
you saw under `Evidence:`. For "not shown here", write one line on what a person would
need to show it (a device, an account, a second machine). "Does not hold", a crash,
or "the user gets nothing" is Blocking, and so is a plan whose finished output
falls short of the plan goal. "Not shown here" is a residual, not Blocking. Other
defects are Material or Minor; list them after the Outcomes. A FAIL with no
Blocking finding is a PASS with residuals.
Wait on any background job you start by its own completion (the harness notification,
`wait <pid>`, or a sentinel file the job writes last), never by searching for its name.
Return only after your background work has finished or been stopped, and say which.
Return the same table and findings in your reply.""")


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


def main(argv=None):
    _warn_if_stale()
    ap = ExampleParser(description=__doc__.split("\n")[0], example=(
        'python3 <planning-plugin>/skills/executing-plans/scripts/stage-brief.py premise --plan <plan> --repo <repo> --stage 1'))
    ap.add_argument("kind", choices=("premise", "checks", "attack", "demo"))
    ap.add_argument("--plan", required=True)
    ap.add_argument("--repo", default=".")
    ap.add_argument("--stage", required=True, type=int)
    a = ap.parse_args(argv)
    try:
        text = Path(a.plan).read_text(errors="replace")
    except OSError as e:
        print(f"stage-brief: cannot read the plan: {e}", file=sys.stderr)
        return 2
    repo = str(Path(a.repo).resolve())
    if a.kind in ("checks", "attack"):
        return (checks if a.kind == "checks" else attack)(a.plan, repo, a.stage, text)
    if a.kind == "premise" and not PFA.stage_outcomes(text, a.stage):
        print(f"stage-brief: Stage {a.stage} has no **Outcomes:** — derive them first "
              "(executing-plans Step 3.0, item 1).", file=sys.stderr)
        return 2
    nums = stage_numbers(text)
    if a.kind == "demo" and (not nums or a.stage == nums[-1]) and not plan_outcomes(text):
        print("stage-brief: the plan has no **Outcomes:** on any stage — derive them first "
              "(executing-plans Step 3.0, item 1).", file=sys.stderr)
        return 2
    (premise if a.kind == "premise" else demo)(a.plan, repo, a.stage, text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
