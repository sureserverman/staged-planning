#!/usr/bin/env python3
"""Contract: the handoff procedure's text agrees with the v2 envelope reader.

Two properties, checked on every copy of session-handoff.md that carries the
supervised adoption procedure (core, and each host copy with an
"## Adopting a handoff (`--adopt-handoff" section):

1. The RESUME HERE template in "## On `handoff`" puts handoff_id, cwd, branch,
   plan and next each at the start of its own line. handoff_v2.checkpoint reads a
   field only where a line starts with `<key>:`, so a field sharing a line is
   read as absent and the successor's accept is refused (cwd-mismatch).
2. "## Adopting a handoff" resumes the owned run before it runs `accept`.
   handoff_v2.outcome requires a destination-owned working run before it claims
   the id, so an accept placed before the resume is refused (run-not-runnable).
"""
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
FIELDS = ('handoff_id', 'cwd', 'branch', 'plan', 'next')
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
    # The template is a fence inside a numbered step, so it carries the step's indent.
    fences = re.findall(r'^( *)```\n(\1\*\*RESUME HERE \(.*?)\n\1```', on_handoff, re.S | re.M)
    check(f'{rel}: one RESUME HERE template in On handoff', len(fences) == 1, f'{len(fences)} found')
    lines = [ln[len(fences[0][0]):] for ln in fences[0][1].splitlines()] if fences else []
    for key in FIELDS:
        starts = [ln for ln in lines if ln.startswith(key + ':')]
        check(f'{rel}: template puts {key}: at a line start, once', len(starts) == 1,
              f'{len(starts)} line(s) start with {key}:')

    adopt = section(text, '## Adopting a handoff (`--adopt-handoff') or ''
    resume = adopt.find('plan-state.py set-blocker')
    accept = adopt.find('handoff-envelope.py accept')
    check(f'{rel}: adoption resumes the run (set-blocker) before accept',
          0 <= resume < accept, f'set-blocker at {resume}, accept at {accept}')

print(f'\n{passed} passed, {failed} failed')
sys.exit(1 if failed else 0)
