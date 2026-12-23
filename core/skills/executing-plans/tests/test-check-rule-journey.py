#!/usr/bin/env python3
"""A plan that builds a check, from its first task to `finish`, on each host's build:

    python3 core/skills/executing-plans/tests/test-check-rule-journey.py

WHAT IT GUARDS. The other suites take one script of core/ and one rule at a time. This one takes
the scripts each host ships and a whole run, twelve times: four builds, and a plan with its
`Decides:` and `Cases:` lines, a plan written before those lines, and a Light plan. Each run
meets every refusal once and gets past it by the command the refusal itself prints, so a run
that a refusal leaves with no way on fails here:

  - the stage starts without its sheet, and with a case that has no expected result;
  - a fix round for a failure that came back, with no rethink on record;
  - the stage is left with a case nobody tests, with no attack, and with a break still open;
  - and the record audit blocks (finding 17) where a run skipped the state tool.

What it cannot see: whether a live session on that host makes these calls. No host is started.
The text each host's session reads is held by test-review-cost-contract.py.
"""
import itertools
import json
import shlex
import subprocess
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = next((p for p in HERE.parents if (p / "build" / "build.py").is_file()), None)
BUILDS = {"claude": "plugins/claude/planning", "codex": "plugins/codex/planning", "grok": "plugins/grok/planning",
          "opencode": "packages/opencode"}
LINES = ("- **Decides:** whether an entry is late — from its date — cannot tell: a moved clock → a note\n"
         "- **Cases:** log: open | closed\n")
PAGE = "- **Decides:** nothing — a page\n- **Cases:** one — a page\n"
STAGE = ("## Stage {n}: {name}\n\n**Outcomes:** a person who runs it\n- Works: they see what is late\n\n"
         "### Task {n}.1: {name}\n- **Status:** [ ]\n{lines}- **Test:** `true` — it works\n\n### Stage {n} Gate\n\n- [ ] `true`\n\n")
ONE, TWO = {"n": 1, "name": "the check"}, {"n": 2, "name": "the page"}
PLANS = {
    "new": ("x-plan.md", "# Plan: late\n\n" + STAGE.format(**ONE, lines=LINES) + STAGE.format(**TWO, lines=PAGE)),
    "old": ("x-plan.md", "# Plan: late\n\n" + STAGE.format(**ONE, lines="") + STAGE.format(**TWO, lines="")),
    "Light": ("x-light-plan.md", "# Light Plan: late\n\n" + STAGE.format(**ONE, lines=LINES)),
}
FAILURE = "a late entry is not named"


class Wrong(Exception):
    """The journey met something other than what the rule says."""


class Journey:
    def __init__(self, base, host, kind):
        self.host, self.kind, self.met = host, kind, []
        self.scripts = ROOT / BUILDS[host] / "skills" / "executing-plans" / "scripts"
        self.repo = Path(tempfile.mkdtemp(dir=base)) / "repo"
        self.repo.mkdir()
        name, text = PLANS[kind]
        self.plan = self.repo.parent / name
        self.plan.write_text(text)
        self.stage_dir = self.repo / "proof" / self.plan.stem / "stage-1"
        (self.repo / ".gitignore").write_text(".claude/\nproof/\n")
        self.git("init", "-q", "-b", "work", "--template=")
        self.commit("base")
        self.calls = 0

    def git(self, *args):
        r = subprocess.run(["git", "-C", str(self.repo), "-c", "user.name=t", "-c", "user.email=t@t", *args],
                           capture_output=True, text=True)
        if r.returncode:
            raise Wrong(f"git {args[0]}: {r.stderr}")
        return r.stdout.strip()

    def commit(self, subject):
        self.git("add", "-A")
        self.git("commit", "-q", "--allow-empty", "-m", subject)
        return self.git("rev-parse", "--short=12", "HEAD")

    def run(self, argv, stdin=""):
        r = subprocess.run(argv, input=stdin, capture_output=True, text=True, cwd=self.repo)
        if "Traceback" in r.stderr:
            raise Wrong(r.stderr[-600:])
        return r

    def state(self):
        return json.loads(self.run([sys.executable, str(self.scripts / "plan-state.py"), "show", "--repo", str(self.repo)]).stdout)["state"]

    def move(self, operation, payload, refused=None):
        """One call of the state tool. refused: what the refusal must say; it must change nothing
        and print a command, which is returned."""
        before = {} if operation == "init" else self.state()
        self.calls += 1
        r = self.run([sys.executable, str(self.scripts / "plan-state.py"), operation, "--repo", str(self.repo), "--expected-revision",
                      str(before.get("revision", 0)), "--operation-id", f"j{self.calls}"], json.dumps(payload))
        got = json.loads(r.stdout)
        if refused is None:
            if got["status"] != "ok":
                raise Wrong(f"{operation} {payload} was refused: {got}")
            return got
        if got["status"] == "ok" or refused not in got.get("message", ""):
            raise Wrong(f"{operation} {payload} should be refused with {refused!r}: {got}")
        if self.state() != before:
            raise Wrong(f"the refusal of {operation} {payload} changed the state")
        self.met.append(refused)
        return got["message"].split("\nrun: ", 1)[1]

    def printed(self, command):
        """Run the script call a refusal printed, on this host's build."""
        argv = shlex.split(command.split("\n", 1)[0])
        if Path(argv[1]).parent != self.scripts:
            raise Wrong(f"the refusal names another build's script: {argv[1]}")
        r = self.run([sys.executable, *argv[1:]])
        if r.returncode:
            raise Wrong(f"{command} exits {r.returncode}: {r.stdout}{r.stderr}")
        return r.stdout

    def edit(self, name, *pairs, stage=1):
        path = self.stage_dir.with_name(f"stage-{stage}") / name
        text = path.read_text()
        for old, new in pairs:
            if old not in text:
                raise Wrong(f"{name} holds no {old!r}: {text}")
            text = text.replace(old, new)
        path.write_text(text)

    def audit(self):
        """The record audit's blocking findings 17."""
        r = self.run([sys.executable, str(self.scripts / "plan-flip-audit.py"), str(self.plan), "--repo", str(self.repo), "--json"])
        return [f["text"] for f in json.loads(r.stdout)["findings"] if f["finding"] == 17 and f["severity"] == "blocking"]

    def dispatch(self, description):
        """What this host's log hook would leave. Codex tells a hook nothing about a dispatch."""
        if self.host != "codex":
            with (self.repo / ".claude" / "dispatch-log.jsonl").open("a") as log:
                log.write(json.dumps({"ts": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "event": "dispatch", "session_id": "s",
                                      "agent_type": "general-purpose", "description": description}) + "\n")

    def answer(self, verdict):
        """The attacker's report, in the last form the script wrote."""
        path = self.stage_dir / "attack.md"
        head, form = path.read_text().rsplit("\nAgent:", 1)
        for old, new in ((" Case:", " Case: the log is a folder"), ("Came back:", "Came back: exit 0"), ("Verdict:", f"Verdict: {verdict}")):
            line = next((ln for ln in form.split("\n") if ln.strip().lstrip("- ").startswith(old.strip())), None)
            if line is None:
                raise Wrong(f"the form has no {old!r}: {form}")
            form = form.replace(line, line.split(old.strip())[0] + new.strip(), 1)
        agent = form.split("\n", 1)[0].strip() or "general-purpose a1"
        path.write_text(f"{head}\nAgent: {agent}\n" + form.split("\n", 1)[1])

    def go(self):
        self.move("init", {"plan": str(self.plan), "scope": "plan", "source": "owner: run it"})
        first = ("transition", {"phase": "task", "stage": 1, "task": "1.1"})
        # 1. The sheet comes first.
        checks = self.move(*first, refused="the stage's sheet")
        self.printed(checks)
        if self.kind == "old":      # its lines stand in the sheet, never in the plan
            self.edit("checks.md", ("- **Decides:**\n- **Cases:**\n", LINES))
            self.printed(checks)
        self.move(*first, refused="what is expected for `log: open`")
        self.edit("checks.md", ("open — expected:", "open — expected: it is named"), ("closed — expected:", "closed — expected: it is not"))
        self.move(*first)
        self.plan.write_text(self.plan.read_text().replace("[ ]", "[x]", 1))
        work = self.commit("Task 1.1: the check")
        # 2. A failure that comes back needs a rethink before the next fix.
        gate = lambda commit: self.move("transition", {"phase": "gate", "stage": 1, "gate": {  # noqa: E731
            "id": "stage-1", "repair_revision": commit, "checks": ["test"]}})
        gate(work)
        for came_back in (True, False):
            self.move("begin-round", {"gate_id": "stage-1", "failed": [FAILURE]})
            fix = self.commit("fix")
            gate(fix)
            self.move("record-verification", {"gate_id": "stage-1", "repair_revision": fix, "evidence": "ran it",
                                              "checks": {"test": "failed" if came_back else "passed"},
                                              **({"failed": [FAILURE]} if came_back else {})})
            self.move("complete-round", {"gate_id": "stage-1"})
            if came_back:
                command = self.move("begin-round", {"gate_id": "stage-1", "failed": [FAILURE]}, refused="the same failure came back")
                call, payload = command.split(" <<'JSON'\n", 1)
                payload = payload.split("\nJSON", 1)[0]
                for blank, words in (("<what every fix so far took for granted>", "that the log is a file"),
                                     ("<what you do differently now>", "list what a log can be")):
                    if blank not in payload:
                        raise Wrong(f"the printed rethink has no {blank}: {payload}")
                    payload = payload.replace(blank, words)
                r = self.run([sys.executable, *shlex.split(call)[1:]], payload)
                if json.loads(r.stdout)["status"] != "ok":
                    raise Wrong(f"the printed rethink is refused: {r.stdout}")
        # 3. The stage is left when each case has its test, and somebody else tried the check.
        leave = ("transition", {"phase": "closeout"} if self.kind == "Light" else {"phase": "task", "stage": 2})
        self.move(*leave, refused="the test of `log: open`")
        if not self.audit():
            raise Wrong("the audit does not block a stage with a case nobody tests")
        self.edit("checks.md", ("— test:", "— test: t.py::late"))
        attack = self.move(*leave, refused="an attack on the check of Task 1.1")
        if not self.audit():
            raise Wrong("the audit does not block a stage nobody attacked")
        brief = self.printed(attack)
        if "whether an entry is late" not in brief or "t.py::late" in brief or str(self.plan) in brief:
            raise Wrong(f"the brief leaves out the rule, or gives away the tests or the plan: {brief}")
        self.dispatch("Stage 1 attack")
        self.answer("broken: they see what is late")
        self.move(*leave, refused="broke at")
        if not self.audit():
            raise Wrong("the audit does not block a stage with a break open")
        time.sleep(1.1)         # the retry's commit is a later second than the attack's row
        self.commit("the log may be a folder")
        if "same agent" not in (retry := self.printed(attack)):
            raise Wrong(f"the retry does not go to the same agent: {retry}")
        self.dispatch("Stage 1 attack, again")
        self.answer("holds")
        if self.audit():
            raise Wrong(f"the audit still blocks: {self.audit()}")
        got = self.move(*leave)
        if ("NOT CHECKED" in got.get("note", "")) != (self.host == "codex"):
            raise Wrong(f"who ran the attack: {got}")
        # 4. A stage that builds no check owes neither, and the run ends.
        if self.kind != "Light":
            page = ("transition", {"phase": "task", "stage": 2, "task": "2.1"})
            if self.kind == "old":
                self.printed(self.move(*page, refused="Task 2.1"))
                self.edit("checks.md", ("- **Decides:**\n- **Cases:**\n", PAGE), stage=2)
            self.move(*page)
            self.move("transition", {"phase": "closeout"})
        self.move("finish", {"evidence": "Completed: today"})
        ended = json.loads((self.repo / ".claude" / "plan-progress.json").read_text())
        if ended.get("disposition") != "complete":
            raise Wrong(f"the run did not finish: {ended.get('disposition')}, {ended.get('phase')}")
        return self.met


def journey(base, host, kind):
    try:
        return Journey(base, host, kind).go(), None
    except (Wrong, KeyError, IndexError, ValueError, OSError) as e:
        return None, f"{type(e).__name__}: {e}"


def main():
    if ROOT is None:
        print("SKIP: not in the source repo; the four builds are not beside this file")
        return 0
    runs, failed = list(itertools.product(BUILDS, PLANS)), 0
    with tempfile.TemporaryDirectory(prefix="check-journey-") as base, ThreadPoolExecutor(6) as pool:
        for (host, kind), (met, wrong) in zip(runs, pool.map(lambda r: journey(base, *r), runs)):
            want = 6 + (kind == "old")
            if wrong is None and len(met) != want:
                wrong = f"met {len(met)} refusals, not {want}: {met}"
            failed += wrong is not None
            print(f"  FAIL  {host}, {kind} plan\n        | {wrong}" if wrong else f"  ok    {host}, {kind} plan: {len(met)} refusals met, and it finished")
    print(f"\n{len(runs)} journeys, {failed} failed")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
