#!/usr/bin/env python3
"""Every mutation in battery-proof-tools.py still finds its anchor.

The battery runs only at a stage gate that changed a proof tool, so an anchor
whose line was rewritten goes stale unseen: the battery then exits 4 and mutates
nothing. This suite runs the battery's cheap `--anchors-only` mode on every test
run, so a stale anchor turns the suite red in the commit that moved its line.
"""
import subprocess
import sys
from pathlib import Path

BATTERY = Path(__file__).resolve().parent / 'battery-proof-tools.py'
passed = failed = 0


def check(name, cond, detail=''):
    global passed, failed
    if cond:
        passed += 1
        print(f'ok   {name}')
    else:
        failed += 1
        print(f'FAIL {name}{": " + detail if detail else ""}')


r = subprocess.run([sys.executable, str(BATTERY), '--anchors-only'],
                   capture_output=True, text=True, timeout=60, stdin=subprocess.DEVNULL)
out = r.stdout + r.stderr
skipped = [ln.strip() for ln in out.splitlines() if ln.lstrip().startswith('SKIP')]
check('every battery mutation finds its anchor', r.returncode == 0 and not skipped,
      f'exit {r.returncode}; ' + '; '.join(skipped or out.strip().splitlines()[-1:]))
check('the battery reports how many anchors it checked', 'anchors: all ' in r.stdout,
      r.stdout.strip()[-200:])

print(f'\n{passed} passed, {failed} failed')
sys.exit(1 if failed else 0)
