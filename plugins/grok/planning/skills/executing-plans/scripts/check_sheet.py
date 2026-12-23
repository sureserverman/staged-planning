"""check_sheet.py — what a task says its check decides, and over which cases.

A plan's task carries two lines:

    - **Decides:** <the rule, for every case> — from <the evidence> — cannot tell: <when> → <what it says then>
    - **Cases:** <name>: <a> | <b>; <name>: <c> | <d>

`cannot tell: never — <why>` is allowed. A task that builds no check says
`- **Decides:** nothing — <what the task makes>`; one with a single case says
`- **Cases:** one — <why>`. The combinations to test are the product of the names.

A stage's sheet, proof/<plan>/stage-<N>/checks.md, holds a line per combination: what the rule
gives there, and the test that runs it. write_sheet() writes what the plan states and adds what
the sheet lacks; sheet_problems() says what is missing before the stage may start, or close.

task_lines() is the one reading of them, so every program that asks gets the same answer. It
reports which parts are written. It cannot say whether a part is true, whether a case is
missing from the list, or that lines indented under another bullet were meant as an example.
"""
import importlib.util
import re
from pathlib import Path

_spec = importlib.util.spec_from_file_location(
    "staged_planning_plan_parser", Path(__file__).resolve().parents[3] / "lib" / "plan_parser.py")
_pp = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_pp)

TASK = re.compile(r"^\s{0,3}(#{2,6})\s+(?:\[[ xX~]\]\s+)?(?:\*\*)?Task\s+((?=[\w.]*\d)\w{1,4}(?:\.\w{1,4})?)\b\s*[:.\-—–]?\s*(.*)$", re.I)
STAGE = re.compile(r"^\s{0,3}#{1,3}\s+Stage\s+(\d+)\b", re.I)
HEADING = re.compile(r"^\s{0,3}(#{1,6})\s")
BULLET = re.compile(r"^\s*(?:[-*+]|\d+[.)])\s+")
FIELD = re.compile(r"^\s*[-*+]\s+\*\*(Decides|Cases|Status)(?::\*\*|\*\*:)\s*(.*)$", re.I)
NOTE = re.compile(r"\s*\*\((?:`[^`]*`|[^`*])*\)\*")
DASH = r"(?:—|–|--)"
# Before a word of the form: `--from` is an option of some command, `-- from` is the dash.
WORD_DASH = r"(?:[—–]\s*|--\s+)"
NOTHING = re.compile(rf"^nothing\s*\.?\s*(?:{DASH}\s*(.*))?$", re.I)
ONE = re.compile(rf"^one\s*\.?\s*(?:{DASH}\s*(.*))?$", re.I)
FROM = re.compile(rf"(?:^|\s){WORD_DASH}from(?=\s|$)", re.I)
CANNOT = re.compile(rf"(?:^|\s){WORD_DASH}cannot\s+tell\s*:", re.I)
NEVER = re.compile(rf"^never\s*\.?\s*(?:{DASH}\s*(.*))?$", re.I)
ARROW = re.compile(r"→|->")
# A placeholder: two words or more in `<…>` or `[…]`, or one of the single words the formats
# print there. `<p>`, `[ERROR]`, `[x]` and `[1, 2]` are values.
_WORDS = r"(?:[a-z][\w'’-]*,?(?:\s+[a-z][\w'’-]*,?)+|name|when|why|another|a|b|c|d)"
UNFILLED = re.compile(rf"^(?:<{_WORDS}>|\[{_WORDS}\]|TBD|TODO|\.\.\.|…|\?)\.?$", re.I)


def _masked(text):
    """`text` with every code span blanked out, at the same length: a mark inside one is not
    the line's own."""
    return re.sub(r"`[^`]*`", lambda m: "_" * len(m.group(0)), text)


def _said(part):
    """The part as written, or None when it is empty or a placeholder never filled in."""
    part = (part or "").strip()
    return None if not part or UNFILLED.match(part) else part


def _decides(text):
    """The parts of a `Decides:` line and which of them are missing."""
    out = {"builds": None, "rule": None, "evidence": None, "blind": None, "makes": None}
    if not text:
        return out, ["the `Decides:` line"]
    if m := NOTHING.match(text):
        out.update(builds=False, makes=_said(m.group(1)))
        return out, [] if out["makes"] else ["what the task makes"]
    out["builds"], missing, plain = True, [], _masked(text)
    # The blind spot runs to the end of the line; the evidence stands before it.
    cannot = CANNOT.search(plain)
    head = cannot.start() if cannot else len(text)
    source = FROM.search(plain, 0, head)
    out["rule"] = _said(text[:source.start() if source else head])
    out["evidence"] = _said(text[source.end():head]) if source else None
    missing += [name for key, name in (("rule", "the rule"), ("evidence", "the evidence")) if not out[key]]
    blind = text[cannot.end():].strip() if cannot else ""
    if not blind:
        return out, missing + ["the blind spot"]
    if m := NEVER.match(blind):
        out["blind"] = blind if _said(m.group(1)) else None
        return out, missing + ([] if out["blind"] else ["why it can always tell"])
    arrow = ARROW.search(_masked(blind))
    when, then = (blind[:arrow.start()], blind[arrow.end():]) if arrow else (blind, "")
    untold = [name for part, name in ((when, "when it cannot tell"), (then, "what it says when it cannot tell"))
              if not _said(part)]
    out["blind"] = None if untold else blind
    return out, missing + untold


def _split(text, mark):
    """`text` cut at every `mark` that stands outside a code span."""
    plain, parts, start = _masked(text), [], 0
    for i, c in enumerate(plain):
        if c == mark:
            parts.append(text[start:i].strip())
            start = i + 1
    return parts + [text[start:].strip()]


def _cases(text):
    """("one" | [(name, [value])] | None, what is missing)."""
    if not text:
        return None, ["the `Cases:` line"]
    if m := ONE.match(text):
        return "one", [] if _said(m.group(1)) else ["why there is one case"]
    names, missing = [], []
    for part in _split(text, ";"):
        if not part:
            continue
        name, *rest = _split(part, ":")
        if not rest or not name:
            missing.append(f"a name before `{part.lstrip(': ')}`")
            continue
        values = _split(part[_masked(part).index(":") + 1:], "|")
        if UNFILLED.match(name):
            if all(UNFILLED.match(v) for v in values):
                return None, ["the cases, in place of the template's"]
            missing.append(f"a name before `{' | '.join(values)}`")
            continue
        missing += [f"a value for `{name}` in place of `{v}` (one that is a value goes in backticks)"
                    for v in values if UNFILLED.match(v)]
        # `a: 1 | 2 b: 3 | 4` lost its `;`, and would read as one name with three values.
        missing += [f"the `;` before the next name in `{v}` (a value holding `:` goes in backticks)"
                    for v in values if ":" in _masked(v)]
        distinct = list(dict.fromkeys(v for v in values if _said(v)))
        if name in dict(names):
            missing.append(f"one line of values for `{name}`, not two")
            continue
        names.append((name, distinct))
        if any(UNFILLED.match(v) for v in values):
            continue
        if len(distinct) < 2:
            missing.append(f"a second value for `{name}`")
        elif len(distinct) < len(values):
            missing.append(f"an empty value for `{name}`" if "" in values else f"the value written twice for `{name}`")
    return names, missing or ([] if names else ["a name and its values"])


def task_lines(text):
    """One dict per task of the plan, in plan order: `task` (its number as headed), `stage`,
    `title`; `rule`, `evidence`, `blind`, `makes` (None where not written); `builds` (True, False,
    or None with no `Decides:` line); `blind` only when both its sides are; `cases` ("one",
    [(name, [value])] or None); `said`, both lines as written; and `missing`, a phrase for each
    part that is not written, [] when both lines are whole; `lacks`, the same by line; and
    `done`, whether its Status is ticked.

    A task runs to the next task's heading, or to a heading of its own level or above: a
    deeper heading inside it keeps it open."""
    tasks, now, stage, field, level, indent = [], None, None, None, 0, 0
    for line in _pp.live_lines(text):
        if h := HEADING.match(line):
            field = None
            if m := TASK.match(line):
                level = len(m.group(1))
                now = {"task": m.group(2), "stage": stage, "title": m.group(3).strip(), "lines": [], "under": []}
                tasks.append(now)
            elif now is None or len(h.group(1)) <= level:
                now = None
                if m := STAGE.match(line):
                    stage = int(m.group(1))
            continue
        if now is None:
            continue
        if m := FIELD.match(line):
            field, indent = [m.group(1).capitalize(), m.group(2)], len(line) - len(line.lstrip())
            now["lines"].append(field)
        elif not line.strip():
            field = None
        elif BULLET.match(line):
            if field and field[0] != "Status" and len(line) - len(line.lstrip()) > indent:
                now["under"].append(field[0])
                continue
            field = None
        elif field:
            field[1] += " " + line.strip()
    out, seen = [], set()
    for t in tasks:
        lines, under = t.pop("lines"), t.pop("under")
        # `#### Task 1.1 result` names a task that already stands above; it is not one more.
        if t["task"] in seen and "Status" not in [name for name, _ in lines]:
            continue
        seen.add(t["task"])
        said, twice = {}, {"Decides": [], "Cases": []}
        for name in ("Decides", "Cases"):
            written = [" ".join(NOTE.sub("", body).split()) for n, body in lines if n == name]
            said[name] = written[0] if written else ""
            if len(written) > 1:
                twice[name].append(f"one `{name}:` line, not {len(written)}")
            if name in under:
                twice[name].append(f"the `{name}:` line in one bullet: what stands under it is not read")
        parts, missing = _decides(said["Decides"])
        cases, uncased = _cases(said["Cases"])
        lacks = {"Decides": twice["Decides"] + missing, "Cases": twice["Cases"] + uncased}
        done = any(re.match(r"\[[xX]\]", body) for name, body in lines if name == "Status")
        out.append({**t, **parts, "cases": cases, "said": said, "done": done, "lacks": lacks,
                    "missing": twice["Decides"] + twice["Cases"] + missing + uncased})
    return out


# ---------- the stage's sheet

LIMIT = 48      # combinations written out; above it the values are grouped first
EXPECTED, TEST = (re.compile(rf"\s*{DASH}\s*{word}:") for word in ("expected", "test"))
BLANK = re.compile(r"^[\s.?…–—-]*$")
NO_TEST = re.compile(r"^(?:none|n/?a|no tests?|not yet|later|missing|pending|to ?do)\b[^/.:`]*$", re.I)
GATE = re.compile(r"^\s{0,3}#{2,5}\s+Stage\s+(\d+)\s+Gate\b", re.I)
BOX = re.compile(r"^\s*[-*+]\s+\[(.)\]")
IMPOSSIBLE = re.compile(rf"^impossible\b\s*(?:{DASH}\s*(.*))?$", re.I)
SHEET_HEAD = """# Stage {stage} checks — {plan}

Written before the stage's first task, one line per case. `expected:` is what the rule gives in
that case: from the rule, never from what the code returned. A case that cannot occur is
`impossible — <why>`. Before the stage closes, `test:` names the test that runs the case.
"""


def sheet_path(root, plan, stage):
    return Path(root) / "proof" / Path(plan).stem / f"stage-{stage}" / "checks.md"


def combinations(cases):
    """A line of text for each combination of the names' values."""
    if cases == "one":
        return ["the one case"]
    rows = [[]]
    for name, values in cases:
        rows = [row + [f"{name}: {v}"] for row in rows for v in values]
    return ["; ".join(row) for row in rows]


def count(cases):
    n = 1
    for _, values in [] if cases == "one" else cases:
        n *= len(values)
    return n


def _ungrouped(cases, groups):
    """The plan's values that stand in no group of the sheet's line. The longest is looked for
    first and taken out, so `ready` is not found inside `ready to start`."""
    lost, groups = [], dict(groups)
    for name, values in cases:
        text, found = " | ".join(groups.get(name, [])), set()
        for v in sorted(values, key=len, reverse=True):
            text, n = re.subn(rf"(?<!\w){re.escape(v)}(?!\w)", "\0", text)
            if n:
                found.add(v)
        lost += [f"`{name}: {v}` in a group" for v in values if v not in found]
    return lost


def stated(task, sheet):
    """(the task as its check is bound, what is missing). Each of the plan's two lines stands
    where it is whole; the sheet's own takes the place of one that is not, and of that one alone.
    The sheet's copy of a whole `Decides:` line must be the plan's: results filled in for another
    rule say nothing of this one, and a sheet can come from an older plan, from another plan of
    the same file name, or from the task that had this number before. More than LIMIT
    combinations are grouped in the sheet's `Cases:` line, each of the plan's values in a group."""
    own = next((t for t in task_lines(sheet) if t["task"] == task["task"]), None)
    use, missing = dict(task), []
    if task["lacks"]["Decides"]:
        missing += (own or task)["lacks"]["Decides"]
        use["builds"] = (own or task)["builds"]
    elif own and task["builds"] and own["said"]["Decides"] != task["said"]["Decides"]:
        missing.append("the plan's own `Decides:` line: the sheet's is another rule's or an older one. "
                       "Copy the plan's, and set each result again from it")
    if task["lacks"]["Cases"]:
        missing += (own or task)["lacks"]["Cases"]
        use["cases"] = (own or task)["cases"]
    if missing or not use["builds"]:
        return use, missing
    fewer = f"a `Cases:` line of {LIMIT} combinations or fewer, not {{}}: values that get one answer go in one group"
    n = count(use["cases"])
    if n <= LIMIT:
        return use, []
    if not own or not isinstance(own["cases"], list) or own["cases"] == use["cases"]:
        return use, [fewer.format(n)]
    lost = _ungrouped(use["cases"], own["cases"])
    if count(own["cases"]) > LIMIT:
        lost.append(fewer.format(count(own["cases"])))
    return {**use, "cases": own["cases"]}, lost


def _row(text):
    """(combination, expected, test) of one bullet, or None. A mark inside a code span is a
    word of the result; of two bare `— test:` the last one is the line's own."""
    masked = _masked(text)
    e = EXPECTED.search(masked)
    tests = list(TEST.finditer(masked, e.end())) if e else []
    return (text[:e.start()], text[e.end():tests[-1].start()].strip(), text[tests[-1].end():].strip()) if tests else None


def _rows(sheet):
    """{task: {combination: [(expected, test)]}}. A wrapped line is indented under its bullet: a
    line at the margin, or one after an empty line, is a note and no part of a case."""
    out, now, bullets, open_ = {}, None, [], False
    for line in _pp.live_lines(sheet):
        if HEADING.match(line):
            m = TASK.match(line)
            now, open_ = m.group(2) if m else None, False
        elif m := BULLET.match(line):
            bullets.append([now, line[m.end():]])
            open_ = True
        elif open_ and line[:1] in (" ", "\t") and line.strip():
            bullets[-1][1] += " " + line.strip()
        else:
            open_ = False
    for task, text in bullets:
        if task and (row := _row(" ".join(text.split()))):
            out.setdefault(task, {}).setdefault(row[0], []).append(row[1:])
    return out


def _given(part):
    """A result as written, or None for an empty one: dashes and dots, or a word like TODO.
    Brackets are no placeholder here: `[NOT CHECKED]` is something a check prints."""
    return None if BLANK.match(part) or (UNFILLED.match(part) and not part.startswith("[")) else part


def sheet_problems(plan, sheet, stage, closing):
    """[(task, what is missing)] before `stage` may start, or close. `plan` and `sheet` are the
    files' text; no sheet is None. It sees that a result and a test are written, never that the
    result is right or that the test covers its case."""
    out, rows = [], _rows(sheet or "")
    for t in task_lines(plan):
        if t["stage"] != stage:
            continue
        if t["builds"] is False and not t["missing"]:
            continue        # it builds no check: a stage of such tasks owes no sheet
        if sheet is None:
            out.append((t["task"], "the stage's sheet"))
            continue
        use, missing = stated(t, sheet)
        out += [(t["task"], m) for m in missing]
        if missing or not use["builds"]:
            continue
        for combo in combinations(use["cases"]):
            found = rows.get(t["task"], {}).get(" ".join(combo.split()), [])
            if len(found) != 1:
                out.append((t["task"], f"one line for `{combo}`, not {len(found)}" if found else f"the line for `{combo}`"))
                continue
            expected, test = found[0]
            if m := IMPOSSIBLE.match(expected):
                if not _said(m.group(1)) or BLANK.match(m.group(1)):
                    out.append((t["task"], f"why `{combo}` is impossible"))
            elif not _given(expected):
                out.append((t["task"], f"what is expected for `{combo}`"))
            elif closing and (not _given(test) or NO_TEST.match(test)):
                out.append((t["task"], f"the test of `{combo}`"))
    return out


def decoded(data, report=False):
    """A sheet's text from its bytes. One that is not UTF-8 raises a ValueError: every reader
    must give one answer, and a guess at a byte would let one of them pass it. An attack's
    `report` quotes what programs print, in any encoding: there a byte that is not UTF-8 is a
    mark in the quote, and the verdicts beside it are read."""
    return data.decode("utf-8", errors="replace" if report else "strict")


def read_sheet(path, report=False):
    """The text of the sheet (or of the attack's `report`), or None where there is none. OSError or
    ValueError when something stands there that cannot be read as the stage's own file, a symlink
    included: git holds the link, not the sheet."""
    path = Path(path)
    if path.is_symlink():
        raise OSError("it is a symlink, not the stage's own file")
    if path.exists() and not path.is_file():
        raise OSError("it is not a regular file")
    try:
        return decoded(path.read_bytes(), report)
    except FileNotFoundError:
        return None


def closed_stages(plan):
    """The stages whose `### Stage N Gate` has boxes, every one ticked."""
    stage, boxes = None, {}
    for line in _pp.live_lines(plan):
        if HEADING.match(line):
            m = GATE.match(line)
            stage = int(m.group(1)) if m else None
        elif stage is not None and (m := BOX.match(line)):
            boxes.setdefault(stage, []).append(m.group(1) in "xX")
    return {s for s, ticked in boxes.items() if all(ticked)}


def _add(sheet, task, rows):
    """`rows` after the last line of the task's section."""
    lines, live, at, inside = sheet.splitlines(), _pp.live_lines(sheet), None, False
    for i, line in enumerate(live):
        if HEADING.match(line):
            m = TASK.match(line)
            inside = bool(m) and m.group(2) == task
        if inside and lines[i].strip():
            at = i
    return "\n".join(lines[:at + 1] + rows + lines[at + 1:]) + "\n"


def write_sheet(plan, sheet, stage, name):
    """The sheet with what the plan states and the sheet lacks added; `sheet` is None for a new
    one. A line that is there is never changed, so it can be run again once a line is filled in,
    or after the plan gained a task or a case."""
    text = SHEET_HEAD.format(stage=stage, plan=name) if sheet is None else sheet
    for t in task_lines(plan):
        if t["stage"] != stage:
            continue
        if t["task"] not in [x["task"] for x in task_lines(text)]:
            said, note = dict(t["said"]), ""
            if t["missing"]:
                said = {"Decides": "" if _decides(said["Decides"])[1] else said["Decides"],
                        "Cases": "" if _cases(said["Cases"])[1] else said["Cases"]}
            elif t["builds"] and count(t["cases"]) > LIMIT:
                note = (f"<!-- The plan's cases make {count(t['cases'])} combinations. Group the values that get one "
                        f"answer, as `<value>, <value> | <value>`, for {LIMIT} or fewer:\n"
                        f"{said['Cases'].replace('-->', '->')} -->\n")
                said["Cases"] = ""
            text = text.rstrip("\n") + f"\n\n## Task {t['task']}: {t['title']}\n" + note
            text += "".join(f"- **{k}:** {said[k]}".rstrip() + "\n" for k in ("Decides", "Cases"))
        use, missing = stated(t, text)
        if not missing and use["builds"]:
            have = _rows(text).get(t["task"], {})
            new = [f"- {c} — expected: — test:" for c in combinations(use["cases"]) if " ".join(c.split()) not in have]
            text = _add(text, t["task"], new) if new else text
    return text


# ---------- the attack on a stage's checks

ROUND = re.compile(r"^\s{0,3}#{1,6}\s+(Attack|Retry)\b", re.I)
LABEL = re.compile(r"^\s*(?:[-*+]\s+|\d+[.)]\s+)?\**(Agent|Commit|Assumption|Case|Ran|Came back|Control|Verdict)"
                   r"(?:\s+\d+)?\**\s*:\**\s*(.*)$", re.I)
HOLDS = re.compile(r"^holds\s*(?:\.|\(.*\)\.?|(?:—|–|--|-|:|;)\s.*)?$", re.I)
BROKEN = re.compile(r"^broken\b", re.I)
COMMIT = re.compile(r"^`?([0-9a-f]{7,40})\b", re.I)
OWNER_SAID = re.compile(r"\b(?:owner|user)\b[^\"“”\n]{0,30}:\s*[\"“][^\"”\n]{2,}[\"”]", re.I)
FILLER = re.compile(r"\b(?:a|an|and|the|with|of|is|case|x)\b", re.I)
ATTACK_HEAD = """# Stage {stage} attack — {plan}

An agent that did not build the stage's checks tries to break them. One entry per case it ran, in
its own words; `Verdict:` is `holds` or `broken: <which words of the promise fail>`. What came back
goes on the line or in a code fence under it (`~~~~` when it holds ``` itself; a quoted report has `> ` before each line). A break stays open
until a later round, on a later commit that holds a fix, has the same agent's `holds` for the same words.
"""
ENTRY = "- Case:{words}\n  Ran:\n  Came back:\n  Control:\n  Verdict:\n"


def _plain(text):
    return " ".join(text.replace("`", "").lower().split()).rstrip(" .")


def _blank(text):
    return not text or BLANK.match(text) is not None or UNFILLED.match(text) is not None


def attack_path(root, plan, stage):
    return sheet_path(root, plan, stage).with_name("attack.md")


def read_attack(report):
    """The rounds of a report, in order: `name` ("Attack", "Retry 2"), `agent`, `commit` (None where
    not said) and `cases`: `task`, `words`, `came` (whether something is said) and `verdict`, None
    unless the case has exactly one and it is `holds` or `broken`. A label counts where a reader
    sees it: one inside a code fence is what a program printed."""
    rounds, now, task, field = [], None, None, None

    def opened(kind):
        n = sum(r["kind"] == kind for r in rounds) + 1
        rounds.append({"kind": kind, "name": kind if n == 1 else f"{kind} {n}", "said": {}, "cases": []})
        return rounds[-1]
    for live, raw in zip(_pp.live_lines(report), report.splitlines()):
        if HEADING.match(live):
            field = None
            if m := ROUND.match(live):
                now, task = opened(m.group(1).capitalize()), None
            elif m := TASK.match(live):
                task = m.group(2)
        elif m := LABEL.match(live):
            now, label = now or opened("Attack"), m.group(1).lower()
            if label == "case":
                now["cases"].append({"task": task, "said": {}})
            of = now if label in ("agent", "commit", "assumption") else now["cases"][-1] if now["cases"] else None
            field = of and of["said"].setdefault(label, [])
            if field is not None:
                field.append([m.group(2)])
        elif field and (raw.strip() or label == "came back"):
            field[-1].append(raw)
        else:
            field = None

    def one(said, label):       # the line and what wraps under it, of the first such label
        return " ".join(" ".join(said.get(label, [[""]])[0]).split())
    for r in rounds:
        said, commit = r.pop("said"), None
        if m := COMMIT.match(one(said, "commit")):
            commit = m.group(1).lower()
        agent = one(said, "agent")
        r.update(agent=None if _blank(agent) else agent, commit=commit, assumption=one(said, "assumption"))
        for c in r["cases"]:
            said = c.pop("said")
            c["blank"] = all(_blank(" ".join(part for text in said.get(k, []) for part in text)) for k in ("ran", "came back", "control", "verdict"))
            verdict = re.sub(r"[*_`]", "", one(said, "verdict")).strip()
            c.update(words=one(said, "case"), verdict=None, came=not _blank(re.sub(r"[`~]{3,}\w*", "", one(said, "came back"))))
            if len(said.get("verdict", [])) == 1:
                c["verdict"] = ("broken" if BROKEN.match(verdict) else
                                "holds" if HOLDS.match(verdict) and not re.search(r"\bbroken\b", verdict, re.I) else None)
    # a round nobody has answered: a form as it was written, whoever is named on it
    broke = set()
    for r in rounds:
        r["blank"] = not r["assumption"] and all(c["blank"] and (_blank(c["words"]) or r["kind"] == "Retry" and (c["task"], _plain(c["words"])) in broke)
                                                 for c in r["cases"])
        broke |= {(c["task"], _plain(c["words"])) for c in r["cases"] if c["verdict"] == "broken"}
        # a line of the form nobody filled in is no case
        r["cases"] = [c for c in r["cases"] if not (_blank(c["words"]) and c["verdict"] is None and not c["came"])]
    return rounds


def program_files(text, task):
    """The files a task's `Scope:` line names, without its tests: which program its check is."""
    said, inside, reading = "", False, False
    for line in _pp.live_lines(text):
        if HEADING.match(line):
            m = TASK.match(line)
            inside, reading = bool(m) and m.group(2) == task, False
        elif inside and (m := re.match(r"^\s*[-*+]\s+\*\*Scope(?::\*\*|\*\*:)\s*(.*)$", line, re.I)):
            said, reading = m.group(1), True
        elif reading and line.strip() and not BULLET.match(line):
            said += " " + line.strip()
        else:
            reading = False
    named = [f for f in re.findall(r"`([^`]+)`", said) if re.search(r"[./]", f)]
    # a test by its folder, its first word or its last one: `check-test-coverage.py` is a program
    return [f for f in named if not re.search(r"(?:^|[/_-])tests?_*/|(?:^|/)tests?[_.-]|[_.-]tests?\.\w+$|(?:^|/)tests?$", f, re.I)]


def attacked(plan, sheet, stage):
    """[(task, its cases as named values)]: the stage's tasks that build a check, by the plan's lines or
    the sheet's."""
    out = []
    for t in task_lines(plan):
        if t["stage"] == stage:
            use, _ = stated(t, sheet or "")
            if use["builds"]:
                out.append((t, [c for c in (t["cases"], use["cases"]) if c]))
    return out


def _listed(words, cases, task):
    """Whether a case is made of nothing but the names and values the stage's sheet lists; the
    number of its own task says nothing of it."""
    known = set()
    for named in cases:
        for name, values in [("the one case", [])] if named == "one" else named:
            known |= {name, *values, *(part for v in values for part in v.split(","))}
    text = re.sub(rf"(?<![\w.])(?:task\s+)?{re.escape(task)}(?![\w.])", " ", _plain(words))
    for k in sorted(filter(None, map(_plain, known)), key=len, reverse=True):
        text = re.sub(rf"(?<!\w){re.escape(k)}(?!\w)", " ", text)
    return not re.search(r"\w", FILLER.sub(" ", text))


def _breaks(rounds):
    """(the open breaks {(task, plain words): (the case, the round it broke in)}, what a retry
    lacks, the breaks closed as (the case, the round it broke in, the rounds it held in)). The last
    round that tried a case decides; one that says both in a round says broken. A later `holds`
    closes a break on another commit, from the same agent; whether that commit is a later one and
    holds a fix is git's to say (run_record.attack_owed)."""
    open_, lacks, closed = {}, [], {}
    for r in rounds:
        tried = {}
        for c in r["cases"]:
            if c["verdict"] and not _blank(c["words"]):
                tried.setdefault((c["task"], _plain(c["words"])), []).append(c)
        for key, cases in tried.items():
            if broke := [c for c in cases if c["verdict"] == "broken"]:
                open_[key] = (broke[0], r)
                closed.pop(key, None)
            elif key in open_ or key in closed:
                case, at = open_.get(key) or closed[key][:2]
                if not r["commit"] or not at["commit"]:
                    continue
                if r["commit"].startswith(at["commit"]) or at["commit"].startswith(r["commit"]):
                    lacks.append((case, at, f"the retry of `{case['words']}` on a later commit than {at['commit']}, where it broke"))
                elif _plain(r["agent"] or "") != _plain(at["agent"] or "") and not OWNER_SAID.search(r["agent"] or ""):
                    lacks.append((case, at, f"the retry of `{case['words']}` by the agent that broke it, "
                                            "or the owner's words for another"))
                else:
                    lacks = [x for x in lacks if x[0] is not case]
                    closed.setdefault(key, (case, at, []))[2].append(r)
                    open_.pop(key, None)
    return open_, lacks, list(closed.values())


def closed_breaks(report):
    return _breaks(read_attack(report))[2]


def open_breaks(report):
    return list(_breaks(read_attack(report or ""))[0].values())


INLINE = re.compile(r"\W*inline\b", re.I)
# what only another attack answers; the rest is for the agent that wrote the report, or for a fix
NEW_ROUND = ("an attack on the check", "a case its sheet does not list", "an attack on a commit that holds its check",
             "a dispatch of the attack")
OPEN = (" broke at ", "tried again on a commit that can hold its fix", ": the retry of `")


def swallowed(report):
    """The numbers of the lines where a code fence hides the end of one case and the start of the
    next, as an output with a ``` of its own makes it: a verdict would then be read as the other
    case's; and so does what an output opens as an HTML comment. A quote of a report looks the same as a
    fence nobody closed, so each line of it starts with `> `, whatever the fence."""
    lines, fences, out = report.splitlines(), [], []
    live, plain = _pp.live_lines(report, fences=fences), _pp.live_lines(report, comments=False)
    hidden = [i for i, line in enumerate(lines) if LABEL.match(plain[i]) and not LABEL.match(live[i])]
    said = False
    for n, line in enumerate(plain):        # in a comment: every one of them counts, the quotes in a fence are below
        m = LABEL.match(line)
        if m and n in hidden:
            if m.group(1).lower() == "case" and said:
                out.append(n + 1)
            said = m.group(1).lower() == "verdict" or said and m.group(1).lower() != "case"
        elif live[n].strip():
            said = False        # that comment ended
    for first, last in fences:
        said = False
        for n in range(first + 1, last):
            if m := LABEL.match(lines[n]):
                if m.group(1).lower() == "case" and said:
                    out.append(n + 1)
                said = m.group(1).lower() == "verdict" or said and m.group(1).lower() != "case"
    return out


def sheet_cases(sheet):
    """{task: its cases as named values}, from the sheet's `Cases:` line and from its rows: a value
    the plan gained later has its row and not its place in the line."""
    out = {t["task"]: [t["cases"]] for t in task_lines(sheet) if t["cases"]}
    for task, rows in _rows(sheet).items():
        out[task] = out.get(task, []) + [named for combo in rows if isinstance(named := _cases(combo)[0], list)]
    return out


def tried(plan, sheet, stage, report, then=lambda commit: None):
    """{task: [(the round, whether that is known)]}: the rounds in which its check met a case of its
    own, one the sheet did not list at the time, in its `Cases:` line or in a row. `then(commit)` is the sheet's text at the commit a
    round names, or None. Without it the sheet as it is now answers, and a listed case that broke
    counts, not known: the repair puts it on the sheet. A round that says `inline` tried nothing: an
    agent that did not build the check must."""
    rows = sheet_cases(sheet or "")
    listed = {t["task"]: cases + rows.get(t["task"], []) for t, cases in attacked(plan, sheet, stage)}
    rounds = read_attack(report)
    broke = {(c["task"], _plain(c["words"])) for r in rounds for c in r["cases"] if c["verdict"] == "broken"}
    out = {t: [] for t in listed}
    for r in rounds:
        if r["agent"] and INLINE.match(r["agent"]):
            continue        # the session that built it
        at = r["commit"] and then(r["commit"])
        at = sheet_cases(at) if at else {}
        for c in r["cases"]:
            if c["task"] in listed and c["verdict"] and c["came"] and not _blank(c["words"]):
                own = not _listed(c["words"], at.get(c["task"], listed[c["task"]]), c["task"])
                if own or c["task"] not in at and (c["task"], _plain(c["words"])) in broke:
                    out[c["task"]].append((r, own))
    return out


def attack_problems(plan, sheet, report, stage, then=lambda commit: None):
    """What is owed before anyone builds on the stage's checks, a phrase each; [] when nothing is.
    `report` is the file's text, None for no file. A stage that builds no check owes no attack; a
    break on record is owed even so, since a plan that no longer names the check fixed nothing.
    It sees that somebody is named, that each check met a case its sheet does not list, and that no
    break is open. It cannot tell whether the attack was any good, who really ran it, or whether
    the commit named is the one that was attacked."""
    checks = attacked(plan, sheet, stage)
    if not checks and not (report and _breaks(read_attack(report))[0]):
        return []
    if report is None:
        names = " and ".join(f"Task {t['task']}" for t, _ in checks)
        return [f"an attack on the check of {names} by an agent that did not build it" if len(checks) == 1 else
                f"an attack on the checks of {names} by an agent that did not build them"]
    rounds, out = read_attack(report), []
    # a form nobody has answered is not a round yet
    rounds = [r for r in rounds if not r["blank"]] or rounds[:1] or read_attack("# Attack\nAgent:\n")
    # the last answer to a case decides: a blank left in an earlier round owes nothing after it
    answered = {(c["task"], _plain(c["words"])): i for i, r in enumerate(rounds) for c in r["cases"] if c["verdict"] and c["came"]}

    def of(case, what):
        return f"Task {case['task']}: {what}" if case["task"] else what
    for i, r in enumerate(rounds):
        out += [f"{r['name']}: who ran it, after `Agent:`"] * (not r["agent"])
        out += [f"{r['name']}: the commit it was run on, after `Commit:`"] * (not r["commit"])
        for c in r["cases"]:
            if _blank(c["words"]):
                out.append(of(c, "the words of a case, after `Case:`"))
                continue
            if not (c["verdict"] and c["came"]) and answered.get((c["task"], _plain(c["words"])), -1) > i:
                continue
            if not c["verdict"]:
                out.append(of(c, f"one verdict, `holds` or `broken: <words>`, for `{c['words']}`"))
            if not c["came"]:
                out.append(of(c, f"what came back for `{c['words']}`"))
    out += [f"line {n}: a code fence or a comment hides the end of one case and the start of the next; close the fence of each output, "
            "with `~~~~` where the output has a fence mark of its own, and start each line of a quoted report with `> `" for n in swallowed(report)]
    open_, lacks, _ = _breaks(rounds)
    told = [case for case, _, _ in lacks]
    out += [of(case, what) for case, _, what in lacks]
    out += [of(case, f"`{case['words']}` broke at {at['commit'] or 'no named commit'}: fix it, commit, and have "
                     "the same agent try it again") for case, at in open_.values() if not any(case is c for c in told)]
    by = ", tried by an agent that did not build the check" if any(INLINE.match(r["agent"] or "") for r in rounds) else ""
    return out + [f"Task {t}: a case its sheet does not list{by}" for t, on in tried(plan, sheet, stage, report, then).items() if not on]


def attack_round(plan, sheet, stage, commit):
    """One attack to fill in: a blank case under each check of the stage."""
    return f"\n## Attack\nAgent:\nCommit: {commit}\nAssumption:\n" + "".join(
        f"\n### Task {t['task']}: {t['title']}\n" + ENTRY.format(words="") for t, _ in attacked(plan, sheet, stage))


def attack_form(plan, sheet, stage, name, commit):
    return ATTACK_HEAD.format(stage=stage, plan=name) + attack_round(plan, sheet, stage, commit)


def retry_form(report, commit, unfixed=lambda broke, now: None, again=(), handed=True):
    """The round a report with open breaks lacks, each case in its own words, or "" when no break
    is open or none has a later commit than the one it broke on. A case goes to the agent it is
    waiting for: the one named beside it in a blank retry, as the owner may have changed it; else
    the one that broke it, and always that one with `handed` false. `unfixed(broke, now)` says why a commit cannot
    hold a fix; `again` are the breaks closed on such a commit, as (the case, the round it broke in)."""
    open_, _, _ = _breaks(read_attack(report))
    waits = {(c["task"], _plain(c["words"])): r["agent"] for r in read_attack(report) for c in r["cases"]
             if handed and r["blank"] and r["agent"]}
    open_.update({(case["task"], _plain(case["words"])): (case, at) for case, at in again})
    due = [(case, waits.get(key) or at["agent"] or "") for key, (case, at) in open_.items()
           if not at["commit"] or not (commit.startswith(at["commit"]) or at["commit"].startswith(commit)
                                       or unfixed(at["commit"], commit))]
    if not due:
        return ""
    text = ""
    for agent in dict.fromkeys(who for _, who in due):     # each agent tries its own again
        text, last = text + f"\n## Retry\nAgent: {agent}".rstrip() + f"\nCommit: {commit}\n", object()
        for case, who in sorted(due, key=lambda d: (d[0]["task"] is not None, str(d[0]["task"]))):  # no task first: it has no heading
            if who != agent:
                continue
            if case["task"] != last:
                text += f"\n### Task {case['task']}\n" if case["task"] else "\n"
                last = case["task"]
            text += ENTRY.format(words=" " + case["words"])
    return text
