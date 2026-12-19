#!/usr/bin/env python3
"""Contract: the handoff procedure's text agrees with the v2 envelope reader.

Checked on every copy of session-handoff.md that carries the supervised adoption
procedure (core, and each host copy with an "## Adopting a handoff (`--adopt-handoff"
section):

1. "## On `handoff`" writes the block with `handoff-envelope.py checkpoint`, passing
   the id, the plan, the next locator and the reason. The tool puts each field at a
   line start, last in the file, and demotes older blocks; a hand-written block
   could share a line or sit mid-file, and the successor's verify reads the wrong one.
2. "## Adopting a handoff" resumes the owned run before it runs `accept`.

And on every doc that mentions the block (core, hosts, packages, docs):

3. No hand-written block: no `**RESUME HERE (` template line, and no instruction
   to append or write a RESUME HERE block by hand.
4. Every copy of session-handoff.md that holds "## On `handoff`" runs `checkpoint`.
5. One placement rule: no doc puts the block under the master's register entry, and every
   copy of master-plans.md and session-handoff.md carries the same sentence for a
   same-root sub-plan boundary (PLACEMENT below).
6. Nothing is left running: every doc that names the block's `running:` line says to
   stop every background shell, monitor and agent, whether or not its result was used,
   and no doc keeps the exception that let unused work run on (it raised Claude's exit
   dialog at the predecessor's /exit, and the supervisor's stop never answered it).
   handoff_v2.outcome requires a destination-owned working run before it claims
   the id, so an accept placed before the resume is refused (run-not-runnable).
"""
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
CHECKPOINT_FLAGS = ('--handoff-id', '--plan', '--next', '--reason')
# Split so this file is not itself a hit for the plan's grep of the phrase.
MASTER_FILE_PLACEMENT = 'under the register ' + 'entry'
STOP_ALL = 'whether or not its result was used'
RUN_ON = re.compile(r'stop each whose result was used|name each one still running|one still running is named|Exit 1 → name each one in the report')
PLACEMENT = 'At a sub-plan boundary in this same root, the block goes in the next sub-plan'
TEMPLATE_LINE = re.compile(r'^\s*\*\*RESUME HERE \(', re.M)
# An instruction to write the block by hand: append/write, up to four words, then the block.
HAND_WRITE = re.compile(r"\b(?:[Aa]ppend|[Ww]rite)\b(?:\s+[\w'`]+){0,4}?\s+`?RESUME HERE`?\s+block")
passed = failed = 0


def check(name, cond, detail=''):
    global passed, failed
    if cond:
        passed += 1
        print(f'ok   {name}')
    else:
        failed += 1
        print(f'FAIL {name}{": " + detail if detail else ""}')


def section(text, heading_prefix):
    start = text.find(heading_prefix)
    if start < 0:
        return None
    end = text.find('\n## ', start + 1)
    return text[start:] if end < 0 else text[start:end]


copies = [ROOT / 'core/skills/executing-plans/references/session-handoff.md']
copies += sorted(ROOT.glob('hosts/*/overrides/skills/executing-plans/references/session-handoff.md'))
carrying = [p for p in copies if '## Adopting a handoff (`--adopt-handoff' in p.read_text()]
check('the core copy carries the adoption procedure', carrying[:1] == copies[:1])

for path in carrying:
    rel = path.relative_to(ROOT)
    text = path.read_text()
    on_handoff = section(text, '## On `handoff`') or ''
    cmd = re.search(r'handoff-envelope\.py checkpoint\b(.*?)```', on_handoff, re.S)
    check(f'{rel}: On handoff writes the block with checkpoint', cmd is not None)
    for flag in CHECKPOINT_FLAGS:
        check(f'{rel}: the checkpoint command passes {flag}', bool(cmd) and flag in cmd.group(1))

    adopt = section(text, '## Adopting a handoff (`--adopt-handoff') or ''
    resume = adopt.find('plan-state.py set-blocker')
    accept = adopt.find('handoff-envelope.py accept')
    check(f'{rel}: adoption resumes the run (set-blocker) before accept',
          0 <= resume < accept, f'set-blocker at {resume}, accept at {accept}')

mentions = sorted(p for d in ('core', 'hosts', 'packages', 'docs')
                  for p in (ROOT / d).rglob('*.md') if 'RESUME HERE' in p.read_text())
check('the sweep finds the docs that mention the block', len(mentions) >= 10, f'{len(mentions)} found')
for path in mentions:
    rel = path.relative_to(ROOT)
    text = path.read_text()
    tpl = TEMPLATE_LINE.findall(text)
    check(f'{rel}: no hand-written RESUME HERE template', not tpl, f'{len(tpl)} template line(s)')
    hand = [m.group(0) for m in HAND_WRITE.finditer(text)
            if 'checkpoint' not in text[text.rfind('\n', 0, m.start()) + 1:text.find('\n', m.end())]]
    check(f'{rel}: no instruction to write the block by hand', not hand, repr(hand[:2]))
    if path.name == 'session-handoff.md' and '## On `handoff`' in text:
        check(f'{rel}: On handoff runs checkpoint', 'handoff-envelope.py checkpoint' in text)

for d in ('core', 'hosts', 'packages', 'docs'):
    for path in sorted((ROOT / d).rglob('*.md')):
        check(f'{path.relative_to(ROOT)}: no block placed in the master file',
              MASTER_FILE_PLACEMENT not in path.read_text())

placed = sorted(p for d in ('core', 'hosts', 'packages') for p in (ROOT / d).rglob('*.md')
                if p.name in ('master-plans.md', 'session-handoff.md')
                and 'skills/executing-plans/references' in str(p))
check('the placement sweep finds master-plans.md and session-handoff.md copies',
      {p.name for p in placed} == {'master-plans.md', 'session-handoff.md'})
for path in placed:
    flat = ' '.join(path.read_text().split())
    check(f'{path.relative_to(ROOT)}: names the next sub-plan for a same-root boundary', PLACEMENT in flat)

every_md = sorted(p for d in ('core', 'hosts', 'packages') for p in (ROOT / d).rglob('*.md'))
stop_docs = [p for p in every_md if '`running:`' in p.read_text()]
check('the sweep finds the docs that name the running: line', len(stop_docs) >= 6, f'{len(stop_docs)} found')
for path in stop_docs:
    flat = ' '.join(path.read_text().split())
    check(f'{path.relative_to(ROOT)}: stops every background task whether or not its result was used',
          STOP_ALL in flat and all(w in flat for w in ('shell', 'monitor', 'agent')))
for path in every_md:
    flat = ' '.join(path.read_text().split())
    hit = RUN_ON.search(flat)
    check(f'{path.relative_to(ROOT)}: no exception that lets background work run on',
          hit is None, hit.group(0) if hit else '')

print(f'\n{passed} passed, {failed} failed')
sys.exit(1 if failed else 0)
