#!/usr/bin/env python3
"""Protocol corpus and subprocess acceptance. Run bare for all implemented groups."""
import argparse
import importlib.util
from concurrent.futures import ThreadPoolExecutor
import datetime
import itertools
import json
import os
from pathlib import Path
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
import time
import unittest

HERE = Path(__file__).resolve().parent
SCRIPT = HERE.parent / 'scripts' / 'plan-state.py'
GROUPS = ('contract', 'storage', 'rounds', 'dispositions', 'strategy')


class Contract(unittest.TestCase):
    def test_contract_and_corpus_cover_master_invariants(self):
        corpus = json.loads((HERE / 'fixtures/workflow-recovery/manifest.json').read_text())
        contract = (HERE.parent / 'references/execution-state-contract.md').read_text()
        self.assertEqual(set(corpus['invariants']), set(range(1, 12)))
        for operation in ('init', 'show', 'transition', 'begin-round', 'record-verification',
                          'complete-round', 'authorize', 'set-blocker', 'strategy-review',
                          'migrate', 'finish'):
            self.assertIn(operation, contract)
        required = {'active-two', 'completed-two', 'missing', 'corrupt', 'partial-write',
                    'interruption', 'concurrent', 'worktree', 'retry', 'extension',
                    'no-go-repair', 'premises', 'baseline', 'environment', 'strategy'}
        self.assertEqual(required, {case['id'] for case in corpus['cases']})
        for case in corpus['cases']:
            self.assertTrue(case['expected'])
            self.assertTrue(case['invariants'])
        handoff = json.loads((HERE.parent / 'scripts/workflow-recovery-manifest.json').read_text())
        self.assertEqual(handoff['schema_version'], 2)
        self.assertEqual(set(handoff['state_groups']), set(GROUPS))


HID = 'h-' + '0123456789abcdef0123'


def handoff_id_cases(Case):
    class HandoffId(Case):
        """A measured handoff records the id handoff-envelope.py minted; a supervisor
        reads it from the snapshot, so a malformed one, or one on any other blocker, is
        refused, and a handoff without one stays valid."""

        def handoff(self, status='ok', **extra):
            return self.call('set-blocker', {'disposition': 'handoff', 'prevented_operation': 'next stage',
                'evidence': 'context-usage.py verdict', 'dependency': 'fresh session',
                'remaining_work': [], 'reason': 'rule context: 60% > 50%', **extra}, status=status)

        def test_handoff_state_carries_handoff_id(self):
            self.init(); self.gate(); self.handoff(handoff_id=HID)
            shown = self.state()
            self.assertEqual((shown['phase'], shown['blocker']['handoff_id']), ('handoff', HID))

        def test_handoff_id_is_refused_malformed_or_off_handoff(self):
            self.init(); self.gate()
            self.handoff(handoff_id='h-123', status='state_error')
            self.call('set-blocker', {'disposition': 'waiting_external', 'prevented_operation': 'live claim',
                'dependency': 'fixture service', 'evidence': 'original missing fixture',
                'remaining_work': [], 'handoff_id': HID}, status='state_error')

        def test_handoff_without_id_stays_valid(self):
            self.init(); self.gate(); self.handoff()
            self.assertNotIn('handoff_id', self.state()['blocker'])

        def test_contract_names_the_field(self):
            contract = (HERE.parent / 'references/execution-state-contract.md').read_text()
            self.assertIn('handoff_id', contract)
    return HandoffId


PROGRESS = HERE.parent / 'scripts' / 'plan-progress.py'
STAGE_PLAN = ('# Plan: fixture\n\n## Stage 1: first\n\n'
              + ''.join(f'### Task 1.{n}: step {n}\n- **Status:** [x]\n'
                        '- **Decides:** nothing — a page\n- **Cases:** one — a page\n\n' for n in range(1, 5))
              + '## Stage 2: second\n\n### Task 2.1: next step\n- **Status:** [ ]\n'
                '- **Decides:** nothing — a page\n- **Cases:** one — a page\n')


RULE = '- **Decides:** whether it is late — from its date — cannot tell: a moved clock → NOT CHECKED\n'
LINES = RULE + '- **Cases:** log: open | closed\n'
SHEETS = {   # what the sheet of one stage holds, by the name the sheet's cases use
    'absent': None,
    'ready to start': ('late', ''), 'ready to close': ('late', 't.py::a'),
    'not attacked': ('late', 't.py::a'),
    'unreadable': b'\xff\xfe\x00'}
# A report no log has to vouch for: the owner says who ran it.
ATTACKED = ('# Stage 1 attack — x\n\n## Attack\nAgent: {agent}\nCommit: {commit}\n\n### Task {task}: one\n'
            '- Case: the log is a folder\n  Came back: exit 0\n  Verdict: {verdict}\n')
OWNER = 'a friend — owner, 2026-10-02: "they tried it"'


def sheet_cases(Case):
    class Sheet(Case):
        """A stage starts with a sheet that says what each case should give, and is left
        when each case has its test. The answers below are the sheet of the plan that
        brought this in, case by case; a refused move leaves the state as it was."""
        PLAN = ('# Plan: fixture\n\n## Stage 1: first\n\n### Task 1.1: one\n- **Status:** [ ]\n' + LINES
                + '\n### Task 1.2: two\n- **Status:** [ ]\n- **Decides:** nothing — a page\n- **Cases:** one — a page\n'
                + '\n## Stage 2: second\n\n### Task 2.1: next\n- **Status:** [ ]\n' + LINES)
        MOVES = {'first task': ('transition', {'phase': 'task', 'stage': 1, 'task': '1.1'}),
                 'later task': ('transition', {'phase': 'task', 'stage': 1, 'task': '1.2'}),
                 'next stage': ('transition', {'phase': 'task', 'stage': 2}),
                 'close-out': ('transition', {'phase': 'closeout', 'stage': 1}),
                 'finish': ('finish', {'evidence': 'Completed: today'})}

        def put(self, kind, plan, stage=1, task='1.1'):
            path = self.repo/'proof'/plan.stem/f'stage-{stage}'/'checks.md'
            body = SHEETS[kind]
            report = path.with_name('attack.md')
            report.unlink(missing_ok=True)
            if kind == 'ready to close':    # ready also means that somebody else tried the check
                path.parent.mkdir(parents=True, exist_ok=True)
                report.write_text(ATTACKED.format(agent=OWNER, commit='abc1234', task=task, verdict='holds'))
            if body is None:
                path.unlink(missing_ok=True)
                return
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(body if isinstance(body, bytes) else (
                f'## Task {task}: one\n' + LINES + ''.join(f'- log: {v} — expected: {body[0]} — test: {body[1]}\n'
                                                       for v in ('open', 'closed'))).encode())

        def fresh(self, where, text=None):
            Case.setUp(self)        # a repository of its own for each combination
            folder = self.repo if where == 'in git' else Path(tempfile.mkdtemp(dir=self.repo.parent))
            plan = folder/'x-plan.md'
            plan.write_text(text or self.PLAN)
            self.call('init', {'plan': str(plan), 'scope': 'fixture', 'source': 'owner: run it'})
            return plan

        def one(self, move, kind, run, where):
            """One combination, in a repository of its own."""
            plan = self.fresh(where)
            if move != 'first task':
                # "already inside": the first task was started with no sheet, by a version
                # that did not ask, which left this same snapshot.
                self.put('ready to start', plan)
                self.call('transition', {'phase': 'task', 'stage': 1, 'task': '1.1'})
            self.put(kind, plan)
            if move in ('close-out', 'finish'):
                self.put('ready to close', plan, stage=2, task='2.1')   # Stage 1's sheet is the one asked about
            before = self.state()
            if move == 'later task' or kind == 'ready to close' or (move, kind) == ('first task', 'ready to start'):
                want = 'allowed'
            elif kind == 'unreadable':
                want = 'noted'
            else:
                want = 'refused'
            operation, payload = self.MOVES[move]
            got = self.call(operation, payload, status='conflict' if want == 'refused' else 'ok')
            said = json.dumps(got, ensure_ascii=False)
            self.assertEqual('note' in got, want == 'noted', said)
            if want == 'refused':
                self.assertIn('Task 1.1', said)
                self.assertIn("the stage's sheet" if kind == 'absent' else 'the test of `log: open`', said)
                self.assertIn(f'stage-brief.py checks --plan {plan}', said)
                self.assertIn('--stage 1', said)
                self.assertEqual(self.state(), before)
            elif want == 'noted':
                self.assertIn('checks.md', got['note'])

        def test_every_move_sheet_run_and_place(self):
            # impossible: a run already inside a stage has had its first task
            combos = [c for c in itertools.product(self.MOVES, [k for k in SHEETS if k != 'not attacked'], ('started now', 'already inside'),
                                                   ('in git', 'outside git')) if (c[0], c[2]) != ('first task', 'already inside')]
            self.assertEqual(len(combos), 72)

            def judge(combo):
                case = type(self)('test_every_move_sheet_run_and_place')
                try:
                    case.one(*combo)
                except AssertionError as e:
                    return combo, e
                finally:
                    case.doCleanups()
            with ThreadPoolExecutor(8) as pool:
                for wrong in filter(None, pool.map(judge, combos)):
                    with self.subTest(combination=wrong[0]):
                        raise wrong[1]

        def test_the_moves_the_table_does_not_name(self):
            plan = self.fresh('in git')
            self.call('transition', {'phase': 'task', 'stage': 1})          # opening it: the sheet is written now
            self.call('transition', {'phase': 'task', 'stage': 1, 'task': '1.1'}, status='conflict')
            self.put('ready to start', plan)
            self.call('transition', {'phase': 'task', 'stage': 1, 'task': '1.1'})
            self.call('transition', {'phase': 'gate', 'stage': 1})          # the gate itself is not a way out
            self.call('transition', {'phase': 'task', 'stage': 2, 'task': '2.1'}, status='conflict')
            self.put('ready to close', plan)
            got = self.call('transition', {'phase': 'task', 'stage': 2, 'task': '2.1'}, status='conflict')
            self.assertIn('--stage 2', json.dumps(got))                     # both ends of the move are asked
            self.put('ready to close', plan, stage=2, task='2.1')
            self.call('transition', {'phase': 'task', 'stage': 2, 'task': '2.1'})
            self.put('absent', plan)
            self.call('transition', {'phase': 'task', 'stage': 1, 'task': '1.1'}, status='conflict')
            open_plan = plan.read_text()
            plan.write_text(open_plan.replace('\n## Stage 2', '\n### Stage 1 Gate\n\n- [x] `true`\n\n## Stage 2'))
            self.call('transition', {'phase': 'task', 'stage': 1, 'task': '1.1'})   # back to repair a green stage
            plan.write_text(open_plan)
            self.put('ready to close', plan)
            self.call('transition', {'phase': 'closeout', 'stage': 2})
            self.put('absent', plan)
            self.put('absent', plan, stage=2)
            self.call('finish', {'evidence': 'Completed: today'})           # asked at the move into close-out

        def test_no_road_leads_round_the_sheet(self):
            """Every state a run can get into, by every payload the tool accepts: what holds is
            asked of the state reached, so a move of a shape nobody listed is caught too."""
            sys.path.insert(0, str(HERE.parent/'scripts'))
            import plan_state as ps
            plan = self.fresh('in git')
            module = ps.check_sheet()
            loads, ps.check_sheet = ps.check_sheet, lambda: module
            self.addCleanup(setattr, ps, 'check_sheet', loads)
            payloads = [('finish', {'evidence': 'done'})]
            for phase, stage, task in itertools.product(('preflight', 'task', 'gate', 'closeout'), (None, 1, 2),
                                                        (None, '1.1', '1.2', '2.1')):
                payloads.append(('transition', {'phase': phase, **({} if stage is None else {'stage': stage}),
                                                **({} if task is None else {'task': task})}))
            home = {'': 0, '1.1': 1, '1.2': 1, '2.1': 2}
            asked = 0
            for one, two in (('absent', 'absent'), ('ready to start', 'absent'), ('ready to close', 'absent'),
                             ('ready to close', 'ready to start'), ('ready to close', 'ready to close'),
                             ('not attacked', 'ready to close'), ('ready to close', 'not attacked')):
                self.put(one, plan)
                self.put(two, plan, stage=2, task='2.1')
                start = {1: one != 'absent', 2: two != 'absent'}
                close = {1: one == 'ready to close', 2: two == 'ready to close'}
                todo, seen = [{**self.state(), 'stage': 0, 'phase': 'preflight', 'task': ''}], set()
                while todo:
                    state = todo.pop()
                    for operation, payload in payloads:
                        new = json.loads(json.dumps(state))
                        asked += 1
                        try:
                            ps.mutate(new, operation, dict(payload))
                        except ps.StateError as e:
                            if all(close.values()):     # ready everywhere: only a task under another stage's number is refused
                                self.assertIn('name `stage`', str(e), (state['stage'], payload))
                            continue
                        told = (one, two, state['phase'], state['stage'], state['task'], operation, payload)
                        if new['task'] != state['task'] and new['task']:
                            self.assertTrue(start[home[new['task']]], told)
                            self.assertEqual(home[new['task']], new['stage'], told)
                        if new['stage'] > state['stage'] > 0:
                            self.assertTrue(close[state['stage']], told)
                        if operation == 'finish':
                            if state['phase'] != 'closeout' and state['stage']:
                                self.assertTrue(close[state['stage']], told)
                            continue
                        if new['phase'] == 'closeout':
                            self.assertTrue(all(close.values()), told)
                        key = (new['phase'], new['stage'], new['task'])
                        if key not in seen:
                            seen.add(key)
                            todo.append(new)
            self.assertGreater(asked, 1500)

        def attack_case(self, report, log, move, where):
            """One combination of the attack on Stage 1's check, in a repository of its own."""
            plan = self.fresh(where)
            self.put('ready to start', plan)
            self.call('transition', {'phase': 'task', 'stage': 1, 'task': '1.1'})
            self.put('ready to close', plan)
            self.put('ready to close', plan, stage=2, task='2.1')
            path = self.repo/'proof'/plan.stem/'stage-1'/'attack.md'
            subprocess.run(['git', '-C', str(self.repo), '-c', 'user.name=t', '-c', 'user.email=t@t', 'commit', '-q', '--allow-empty',
                            '-m', 'Task 1.1: one'], check=True)     # the stage's work, after `init` opened the log
            at = lambda f: subprocess.run(['git', '-C', str(self.repo), 'log', '-1', '--format=' + f], capture_output=True, text=True).stdout.strip()
            path.unlink()
            if report == 'not text':
                path.write_bytes(b'\xff\xfe\x00')
            elif report == 'a folder':
                path.mkdir()
            elif report != 'absent':
                path.write_text(ATTACKED.format(agent='general-purpose a1', commit=at('%h'), task='1.1',
                                                verdict='holds' if report == 'holds' else 'broken: silent'))
            when = (datetime.datetime.fromisoformat(at('%cI')) + datetime.timedelta(minutes=1)).isoformat()
            rows = {'has the row': [('dispatch', 'Stage 1 attack')], 'open, no row': [('dispatch', 'Stage 1 Tier-2 review')],
                    'not known to be open': [('dispatch', 'Stage 1 Tier-2 review')], 'no dispatch rows': [('start', ''), ('stop', '')]}[log]
            book = self.repo/'.claude'/'dispatch-log.jsonl'
            opening = book.read_text() if book.exists() and log != 'not known to be open' else ''
            self.assertTrue(opening or log == 'not known to be open', 'init opens the log')
            book.write_text(opening + ''.join(json.dumps({'ts': when, 'event': e, 'session_id': 's', 'description': d,
                                                          'subagent_type': 'general-purpose'}) + '\n' for e, d in rows))
            before = self.state()
            if report in ('absent', 'broken', 'not text') or (report, log) == ('holds', 'open, no row'):
                want = 'refused'
            else:
                want = 'allowed' if (report, log) == ('holds', 'has the row') else 'noted'
            operation, payload = self.MOVES[move]
            got = self.call(operation, payload, status='conflict' if want == 'refused' else 'ok')
            said = json.dumps(got, ensure_ascii=False)
            self.assertEqual('note' in got, want == 'noted', said)
            if want == 'refused':
                self.assertEqual(self.state(), before)
                self.assertIn(f'stage-brief.py attack --plan {plan}', said)
                self.assertIn({'absent': 'an attack on the check of Task 1.1', 'broken': '`the log is a folder` broke at',
                               'holds': '`Stage 1 attack`',
                               'not text': 'who ran it'}[report], said)
            elif want == 'noted':
                self.assertIn('attack.md' if report == 'a folder' else 'NOT CHECKED', got['note'])

        def test_every_attack_report_log_move_and_place(self):
            combos = list(itertools.product(('absent', 'holds', 'broken', 'not text', 'a folder'),
                                            ('has the row', 'open, no row', 'not known to be open', 'no dispatch rows'),
                                            ('next stage', 'close-out', 'finish'), ('in git', 'outside git')))
            self.assertEqual(len(combos), 120)

            def judge(combo):
                case = type(self)('test_every_attack_report_log_move_and_place')
                try:
                    case.attack_case(*combo)
                except AssertionError as e:
                    return combo, e
                finally:
                    case.doCleanups()
            with ThreadPoolExecutor(8) as pool:
                for wrong in filter(None, pool.map(judge, combos)):
                    with self.subTest(combination=wrong[0]):
                        raise wrong[1]

        def test_what_a_stage_behind_the_run_still_owes(self):
            """Stage 1 was worked on, before this run or in it, and the run goes past it without ever naming it. Whatever is ticked, and whatever road it
            takes, it is asked in full; only a green of its own in git, with no later commit on its tasks, excuses it, and then what it lacks is said. A
            break on record is refused even so, and a plan that no longer names the check fixed nothing. The audit gives the same answer each time."""
            gate = '\n### Stage 1 Gate\n\n- [{}] `true`\n\n## Stage 2'
            two = {'phase': 'task', 'stage': 2, 'task': '2.1'}
            start = {'scope': 'fixture', 'source': 'owner: run it'}
            roads = {'starts at Stage 2': [('init', {**start, 'stage': 2, 'task': '2.1'})],
                     'names no stage, then Stage 2': [('init', start), ('transition', two)],
                     'names no stage, then finishes': [('init', start), ('finish', {'evidence': 'done'})],
                     'names no stage, then closes out': [('init', start), ('transition', {'phase': 'closeout'})]}
            named, green = 'Stage 1 Task 1.1: one', 'Stage 1 green'
            history = {'first commit of the repo': [named], 'not committed': [], 'named': [named], 'not named': ['add the linter'], 'green': [named, green],
                       'green, reworked': [named, green, 'Stage 1 Task 1.1: rework it'], 'green, renumbered': [named, green]}
            combos = [c for c in itertools.product(roads, ('ticked', 'not ticked'), (' ', 'x'), ('nothing', 'a finished attack', 'an open break'), (True, False),
                                                   history, ('before the run', 'in it'))
                      if (len(roads[c[0]]) > 1 or c[6] == 'before the run') and (
                          c[3] == 'nothing' and c[4] or c[5] in ('named', 'green') and c[1] == 'ticked' and c[6] == 'before the run')]

            def git(case, *args):
                subprocess.run(['git', '-C', str(case.repo), '-c', 'user.name=t', '-c', 'user.email=t@t', *args], check=True, capture_output=True)

            def judge(combo):
                road, tick, box, held, builds, commits, when = combo
                case = type(self)('test_what_a_stage_behind_the_run_still_owes')
                try:
                    Case.setUp(case)
                    if commits == 'first commit of the repo':
                        shutil.rmtree(case.repo/'.git')
                        git(case, 'init', '-q', '-b', 'work')
                    plan = case.repo/'x-plan.md'
                    text = self.PLAN.replace('\n## Stage 2', gate.format(box))
                    text = text.replace('**Status:** [ ]', '**Status:** [x]', 2) if tick == 'ticked' else text
                    case.put('absent' if held == 'nothing' else 'ready to close', plan)
                    if held == 'an open break':
                        path = case.repo/'proof'/plan.stem/'stage-1'/'attack.md'
                        path.write_text(path.read_text().replace('Verdict: holds', 'Verdict: broken'))
                    case.put('ready to close', plan, stage=2, task='2.1')
                    text = text if builds else text.replace(LINES, '- **Decides:** nothing — a page\n- **Cases:** one — a page\n', 1)
                    plan.write_text(text.replace('[x]', '[ ]'))
                    git(case, 'add', '-f', plan.name)
                    if commits != 'first commit of the repo':
                        git(case, 'commit', '-qm', 'the plan')

                    def work():
                        plan.write_text(text.replace('Task 1.1', 'Task 1.7') if commits == 'green, renumbered' else text)
                        for subject in history[commits]:
                            git(case, 'commit', '-qam' if subject == named else '-qm', subject, '--allow-empty')
                    if when == 'before the run':
                        work()
                    excused = commits == 'green' or commits == 'green, renumbered' and box == 'x'
                    begun = tick == 'ticked' or box == 'x' or commits in ('first commit of the repo', 'named', 'green', 'green, reworked')
                    asked = not excused and (begun or road == 'names no stage, then closes out')
                    want = ('refused' if held == 'an open break' or builds and held == 'nothing' and asked else
                            'noted' if builds and held == 'nothing' and excused else 'allowed')
                    moves = [(op, {'plan': str(plan), **p} if op == 'init' else p) for op, p in roads[road]]
                    for op, p in moves[:-1]:
                        case.call(op, p)
                    if when == 'in it':
                        work()
                    if len(moves) > 1 and held == 'nothing':
                        said = subprocess.run([sys.executable, str(SCRIPT.with_name('plan-flip-audit.py')), str(plan), '--repo', str(case.repo)],
                                              capture_output=True, text=True).stdout
                        case.assertNotIn('unreadable (', said)
                        audit = [m for m in re.findall(r'\[finding 17 · (\w+)\]', said)]
                        case.assertEqual(audit, [] if not builds or not (begun or excused) else ['advisory'] if excused else ['blocking'], said)
                    op, p = moves[-1]
                    if want == 'noted' and op == 'transition' and p['phase'] == 'task':
                        want = 'allowed'    # init and the end say it; not every move between
                    got = case.call(op, p, status='conflict' if want == 'refused' else 'ok')
                    case.assertEqual('note' in got, want == 'noted', (want, got))
                    if want != 'allowed':
                        case.assertIn('Stage 1', got.get('note') or got['message'])
                except AssertionError as e:
                    return combo, e
                finally:
                    case.doCleanups()
            with ThreadPoolExecutor(12) as pool:
                for wrong in filter(None, pool.map(judge, combos)):
                    with self.subTest(combination=wrong[0]):
                        raise wrong[1]

        def test_a_history_nobody_can_read_excuses_nothing(self):
            for readable, held in itertools.product((True, False), ('absent', 'ready to close')):
                with self.subTest(readable=readable, held=held):
                    Case.setUp(self)
                    plan = self.repo/'x-plan.md'
                    plan.write_text(self.PLAN.replace('**Status:** [ ]', '**Status:** [x]', 1))
                    self.put(held, plan)
                    self.put('ready to close', plan, stage=2, task='2.1')
                    def git(*args):
                        return subprocess.run(['git', '-C', str(self.repo), '-c', 'user.name=t', '-c', 'user.email=t@t', *args],
                                              check=True, capture_output=True, text=True).stdout.strip()
                    for subject in ('Stage 1 Task 1.1: one', 'Stage 1 green'):
                        git('commit', '-qm', subject, '--allow-empty')
                    if not readable:
                        gone = git('rev-parse', 'HEAD~1')
                        (self.repo/'.git'/'objects'/gone[:2]/gone[2:]).unlink()
                    got = self.call('init', {'plan': str(plan), 'scope': 'fixture', 'source': 'owner: run it', 'stage': 2, 'task': '2.1'},
                                    status='ok' if readable or held == 'ready to close' else 'conflict')
                    if got['status'] == 'ok':
                        self.assertEqual('none is excused' in got.get('note', ''), not readable, got)

        def test_one_stage_nobody_can_read_hides_no_other(self):
            plan = self.fresh('in git')
            self.put('ready to start', plan)
            self.call('transition', {'phase': 'task', 'stage': 1, 'task': '1.1'})
            self.put('unreadable', plan)
            self.put('not attacked', plan, stage=2, task='2.1')
            got = self.call('transition', {'phase': 'closeout'}, status='conflict')
            self.assertIn('Stage 2', got['message'])

        def test_a_stage_that_builds_no_check_owes_no_attack(self):
            plan = self.fresh('in git')
            plan.write_text(self.PLAN.replace(LINES, '- **Decides:** nothing — a page\n- **Cases:** one — a page\n'))
            self.call('transition', {'phase': 'task', 'stage': 1, 'task': '1.1'})
            for phase, stage in (('task', 2), ('closeout', 2)):
                self.assertNotIn('note', self.call('transition', {'phase': phase, 'stage': stage}))

        def test_a_run_that_starts_inside_a_stage(self):
            payload = {'scope': 'fixture', 'source': 'owner: run it', 'stage': 1, 'task': '1.1'}
            for kind, status in (('absent', 'conflict'), ('ready to start', 'ok'), ('unreadable', 'ok')):
                Case.setUp(self)
                plan = self.repo/'x-plan.md'
                plan.write_text(self.PLAN)
                self.put(kind, plan)
                got = self.call('init', {'plan': str(plan), **payload}, status=status)
                self.assertEqual('note' in got, kind == 'unreadable', got)

        def test_close_out_asks_every_stage_that_did_not_go_green(self):
            """A stage with a green of its own closed before, perhaps under a version that had no
            sheet: it is not asked again. A ticked gate alone says nothing of that."""
            gate = '\n### Stage 1 Gate\n\n- [{}] `true`\n'
            for box, green in itertools.product(('x', ' ', '~'), (True, False)):
                status = 'ok' if green else 'conflict'
                plan = self.fresh('in git', self.PLAN.replace('\n## Stage 2', gate.format(box) + '\n## Stage 2'))
                for subject in ('Stage 1 Task 1.1: one', 'Stage 1 green')[:2 if green else 1]:
                    self.git('-c', 'user.name=t', '-c', 'user.email=t@t', 'commit', '-q', '--allow-empty', '-m', subject)
                self.put('ready to close', plan, stage=2, task='2.1')
                self.call('transition', {'phase': 'task', 'stage': 2, 'task': '2.1'}, status=status)
                self.call('transition', {'phase': 'closeout'}, status=status)

        def test_a_plan_with_nothing_to_ask(self):
            plan = self.fresh('in git')
            plan.write_text('# Master Plan: x\n\n## Sub-plans\n')
            self.assertNotIn('note', self.call('transition', {'phase': 'task', 'stage': 1, 'task': '1.1'}))
            plan = self.fresh('in git')
            plan.unlink()
            got = self.call('transition', {'phase': 'task', 'stage': 1, 'task': '1.1'})
            self.assertIn('x-plan.md', got['note'])
    return Sheet


def stage_open_cases(Case):
    class StageOpen(Case):
        """A stage opens with a transition naming no task. The bar must then
        show the stage alone, not the last stage's task."""

        def test_stage_open_clears_previous_task(self):
            plan = self.repo/'fixture-plan.md'
            plan.write_text(STAGE_PLAN)
            self.call('init', {'plan': str(plan), 'scope': 'fixture',
                               'source': 'owner: execute the fixture plan'})
            self.call('transition', {'phase': 'task', 'stage': 1, 'task': '1.4',
                                     'task_desc': 'step 4'})
            self.call('transition', {'phase': 'task', 'stage': 2})
            shown = self.state()
            self.assertEqual((shown['task'], shown['task_desc']), ('', ''))
            # A desc unlike the plan's title for 2.1, so the bar can tell a stale state
            # task from the plan's next open task, which it names once the state has none.
            self.call('transition', {'phase': 'task', 'stage': 2, 'task': '2.1',
                                     'task_desc': 'stale words'})
            self.assertEqual(self.state()['task'], '2.1')
            self.call('transition', {'phase': 'task', 'stage': 2})
            env = {**os.environ, 'STAGED_PLANNING_CONFIG': str(self.repo/'no-config.yaml')}
            # Its own stdin: the renderer reads stdin to EOF, and an inherited one (a
            # harness's open socket) never ends, so the call would wait out its timeout.
            out = subprocess.run([sys.executable, str(PROGRESS)], cwd=self.repo, env=env,
                                 stdin=subprocess.DEVNULL, capture_output=True, text=True,
                                 timeout=20).stdout
            self.assertIn('S2/2', out)
            self.assertNotIn('T1.4', out)
            self.assertNotIn('stale words', out)
            self.assertIn('T2.1 \x1b[0mnext step', out)

        def test_gate_transition_keeps_the_task(self):
            # The status-lag marker reads the task at the gate, where unticked markers matter.
            self.init()
            self.call('transition', {'phase': 'task', 'stage': 1, 'task': '1.4',
                                     'task_desc': 'step 4'})
            self.call('transition', {'phase': 'gate', 'stage': 1})
            shown = self.state()
            self.assertEqual((shown['task'], shown['task_desc']), ('1.4', 'step 4'))
    return StageOpen


FINISHED_PLAN = ('# Project Plan: Fixture\n\n## Stage 1: Work\n\n'
                 '### Task 1.1: Repair\n- **Status:** [x]\n'
                 '- **Decides:** nothing — a page\n- **Cases:** one — a page\n')


def finished_run_cases(Case):
    class FinishedRun(Case):
        """A finished run blocks nothing: `init` archives it and starts the next run, on
        its branch or another, and a reader on another branch sees no run. An unfinished
        run still refuses `init`, naming its plan and branch."""

        def finished(self):
            (self.repo/'fixture-plan.md').write_text(FINISHED_PLAN)
            self.init()
            old = self.state()['run_id']
            self.call('finish', {'evidence': 'fixture close-out complete'})
            return old

        def pointer(self):
            runs = list((self.repo/'.git/plan-state-runs').glob('*.json'))
            self.assertEqual(len(runs), 1)
            return json.loads(runs[0].read_text())

        def archived(self, run_id):
            path = self.repo/'.claude/plan-state-archive'/(run_id+'.json')
            self.assertTrue(path.is_file(), path)
            return json.loads(path.read_text())

        def readers(self):
            env = {**os.environ, 'STAGED_PLANNING_CONFIG': str(self.repo/'no-config.yaml')}
            out = []
            for args in (('--json',), ()):
                out.append(subprocess.run([sys.executable, str(PROGRESS), *args], cwd=self.repo,
                    env=env, input=json.dumps({'cwd': str(self.repo)}), capture_output=True,
                    text=True, timeout=20))
            classify = SCRIPT.parents[3]/'hooks'/'plan_continue_classify.py'
            out.append(subprocess.run([sys.executable, str(classify), '--inputs'], cwd=self.repo,
                input=json.dumps({'cwd': str(self.repo)}), capture_output=True, text=True,
                timeout=20))
            return out

        def test_init_after_finish_archives_on_the_same_branch(self):
            old = self.finished()
            self.rev = 0
            new = self.init()
            self.assertNotEqual(new['run_id'], old)
            self.assertEqual(self.archived(old)['disposition'], 'complete')
            shown = self.state()
            self.assertEqual((shown['run_id'], shown['revision'], shown['disposition']),
                             (new['run_id'], 1, 'working'))
            self.assertEqual(self.pointer()['run_id'], new['run_id'])

        def test_a_new_run_says_which_rounds_it_does_not_count(self):
            for rounds, still_open, ended, same in itertools.product((0, 1, 2), (True, False), ('finish', 'cancel'), (True, False)):
                if still_open and (not rounds or ended == 'finish'):
                    continue        # no round to leave open; `finish` refuses an open one
                with self.subTest(rounds=rounds, still_open=still_open, ended=ended, same=same):
                    Case.setUp(self)
                    (self.repo/'fixture-plan.md').write_text(FINISHED_PLAN)
                    (self.repo/'other-plan.md').write_text(FINISHED_PLAN)
                    self.init()
                    self.gate()
                    for n in range(rounds):
                        self.call('begin-round', {'gate_id': 'stage-1', 'failed': [f'fault {n}']})
                        self.call('record-verification', {'gate_id': 'stage-1', 'repair_revision': 'sha-1', 'evidence': 'ran',
                                                          'checks': {'task-test': 'passed', 'review': 'passed'}})
                        if not (still_open and n == rounds - 1):
                            self.call('complete-round', {'gate_id': 'stage-1'})
                    if ended == 'finish':
                        self.call('finish', {'evidence': 'fixture close-out complete'})
                    else:
                        self.call('set-blocker', {'disposition': 'awaiting_owner_decision', 'prevented_operation': 'x', 'evidence': 'y',
                                                  'dependency': 'z', 'remaining_work': [], 'cancelled': True, 'owner_source': 'owner: stop'})
                    self.rev = 0
                    note = self.init(source='owner: go again', **({} if same else {'plan': 'other-plan.md'})).get('note', '')
                    self.assertEqual(f'({rounds} at stage-1)' in note, bool(rounds and same), note)
                    self.assertEqual('do not count' in note, bool(rounds and same), note)

        def test_init_after_finish_archives_on_another_branch(self):
            old = self.finished()
            self.git('switch', '-qc', 'next-plan')
            self.call('show', status='no_active_plan')
            self.rev = 0
            new = self.init()
            self.assertNotEqual(self.archived(old)['owner']['branch'], 'next-plan')
            shown = self.state()
            self.assertEqual((shown['run_id'], shown['owner']['branch']), (new['run_id'], 'next-plan'))
            self.assertEqual(self.pointer()['owner']['branch'], 'next-plan')

        def test_init_retry_after_an_interrupted_archive(self):
            # Archived and the old pointer removed, but the new snapshot never written.
            old = self.finished()
            self.git('switch', '-qc', 'next-plan')
            for p in (self.repo/'.git/plan-state-runs').glob('*.json'):
                p.unlink()
            self.call('show', status='no_active_plan')
            self.rev = 0
            new = self.init()
            self.assertEqual(self.archived(old)['run_id'], old)
            self.assertEqual(self.pointer()['run_id'], new['run_id'])

        def test_init_over_an_unfinished_run_conflicts_naming_plan_and_branch(self):
            self.init()
            branch = self.git('symbolic-ref', '--short', 'HEAD')
            snapshot = (self.repo/'.claude/plan-progress.json').read_bytes()
            for expected in (0, self.rev):
                refused = self.call('init', {'plan': 'second-plan.md', 'scope': 'fixture',
                                    'source': 'owner'}, expected=expected, status='conflict')
                self.assertIn('fixture-plan.md', refused['message'])
                self.assertIn(branch, refused['message'])
            self.git('switch', '-qc', 'other')
            self.call('show', status='conflict')
            refused = self.call('init', {'plan': 'second-plan.md', 'scope': 'fixture',
                                'source': 'owner'}, expected=0, status='conflict')
            self.assertIn('fixture-plan.md', refused['message'])
            self.assertIn(branch, refused['message'])
            self.assertEqual((self.repo/'.claude/plan-progress.json').read_bytes(), snapshot)
            self.assertFalse((self.repo/'.claude/plan-state-archive').exists())

        def test_reader_on_another_branch_than_a_finished_run_shows_no_run(self):
            self.finished()
            self.git('switch', '-qc', 'next-plan')
            progress_json, progress_line, classify = self.readers()
            for result in (progress_json, progress_line, classify):
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertNotIn('state_error', result.stdout + result.stderr)
            self.assertNotIn('state_status', json.loads(progress_json.stdout))
            self.assertFalse(any(g.get('role') == 'pinned'
                                 for g in json.loads(progress_json.stdout)['groups']))
            # The hooks see it as the finished run it is, so they stand aside as they do
            # on its own branch; only the display shows no run.
            self.assertEqual(json.loads(classify.stdout)['state']['disposition'], 'complete')

        def test_hooks_stand_aside_for_a_finished_run_on_another_branch_or_detached(self):
            self.finished()
            for move in (('switch', '-qc', 'next-plan'), ('checkout', '-q', '--detach')):
                self.git(*move)
                self.call('show', status='no_active_plan')
                classify = self.readers()[2]
                self.assertEqual(json.loads(classify.stdout)['state']['disposition'], 'complete')
                (self.repo/'replay.txt').write_text(' '.join(move))
                self.git('add', 'replay.txt')
                result = subprocess.run(['git', '-C', str(self.repo), '-c', 'user.name=Fixture',
                    '-c', 'user.email=fixture@example.invalid', 'commit', '-qm',
                    'Stage 1 green'], capture_output=True, text=True, timeout=20)
                self.assertEqual(result.returncode, 0, (move, result.stderr))
                result = subprocess.run(['bash', str(SCRIPT.parents[3]/'hooks/commit-check.sh')],
                    input=json.dumps({'cwd': str(self.repo),
                                      'tool_input': {'command': 'git commit -qm "Stage 1 green"'}}),
                    capture_output=True, text=True, timeout=30)
                self.assertEqual((result.returncode, result.stdout), (0, ''), (move, result.stderr))

        def test_replayed_init_after_finish_returns_its_original_receipt(self):
            (self.repo/'fixture-plan.md').write_text(FINISHED_PLAN)
            data = {'plan': 'fixture-plan.md', 'scope': 'fixture', 'source': 'owner: execute'}
            first = self.call('init', data, op_id='first-init')
            self.call('finish', {'evidence': 'fixture close-out complete'})
            replay = self.call('init', data, expected=0, op_id='first-init')
            self.assertEqual(replay, first)
            self.assertEqual(self.state()['disposition'], 'complete')
            self.assertFalse((self.repo/'.claude/plan-state-archive').exists())
            self.call('init', {**data, 'plan': 'other'}, expected=0, op_id='first-init',
                      status='conflict')

        def test_contract_names_the_archive(self):
            contract = (HERE.parent/'references/execution-state-contract.md').read_text()
            self.assertIn('.claude/plan-state-archive/', contract)
    return FinishedRun


NO_DOCUMENT = ('show', 'release')
TAKES_DOCUMENT = ('init', 'transition', 'begin-round', 'record-verification', 'complete-round',
                  'authorize', 'set-blocker', 'strategy-review', 'migrate', 'finish', 'recover',
                  'resolve-recovery')


def stdin_cases(Case):
    class Stdin(Case):
        """Only an operation with a document waits on stdin: a caller whose stdin is an open
        socket must not hang `show`. Every other operation still reads what it is sent, so a
        missing document is refused by the same checks as an empty one."""

        def git(self, *args):
            # The fixture repo Case.setUp creates: no template, so no hooks of this machine's.
            return super().git(*(('init', '-q', '--template=') if args == ('init', '-q') else args))

        def command(self, operation):
            self.seq += 1
            return [sys.executable, str(SCRIPT), operation, '--repo', str(self.repo),
                    '--expected-revision', str(self.rev), '--operation-id', 'stdin-'+str(self.seq)]

        def open_silent(self, operation):
            """Start the operation on a pipe whose write end stays open and unwritten."""
            read_end, write_end = os.pipe()
            self.open_ends.add(write_end)
            p = subprocess.Popen(self.command(operation), stdin=read_end, stdout=subprocess.PIPE,
                                 stderr=subprocess.PIPE, text=True)
            os.close(read_end)
            self.addCleanup(p.stdout.close)
            self.addCleanup(p.stderr.close)
            # Cleanups run last first: kill the child, then reap it.
            self.addCleanup(p.wait)
            self.addCleanup(p.kill)
            return p, write_end

        def setUp(self):
            super().setUp()
            self.open_ends = set()
            self.addCleanup(lambda: [os.close(end) for end in self.open_ends])

        def silent(self, operation):
            p, _ = self.open_silent(operation)
            try:
                out, _ = p.communicate(timeout=2)
            except subprocess.TimeoutExpired:
                self.fail(operation+' did not return within 2 s with stdin an open silent pipe')
            return p.returncode, json.loads(out)

        def sent(self, operation, data):
            p = subprocess.run(self.command(operation), input=data, capture_output=True,
                               text=True, timeout=10)
            self.assertNotIn('Traceback', p.stderr)
            return p.returncode, json.loads(p.stdout)

        def snapshot(self):
            return (self.repo/'.claude/plan-progress.json').read_bytes()

        def test_the_two_lists_are_every_operation(self):
            usage = subprocess.run([sys.executable, str(SCRIPT), '--help'], capture_output=True,
                                   text=True, check=True).stdout
            self.assertEqual(set(re.search(r'{([^}]+)}', usage).group(1).split(',')),
                             set(NO_DOCUMENT) | set(TAKES_DOCUMENT))

        def test_no_document_operation_returns_on_a_silent_pipe(self):
            for operation in NO_DOCUMENT:
                with self.subTest(operation=operation):
                    code, value = self.silent(operation)
                    self.assertEqual((code, value['status']), (0, 'no_active_plan'))
            self.init()
            code, value = self.silent('show')
            self.assertEqual((code, value['status'], value['state']['revision']), (0, 'ok', 1))
            code, value = self.silent('release')    # a run at work: refused, and it returns
            self.assertEqual((code, value['status']), (4, 'conflict'))

        def test_document_operation_reads_what_it_is_sent(self):
            # Unparseable input is refused before any operation runs, so only a read reports it.
            self.init(); before = self.snapshot()
            for operation in TAKES_DOCUMENT:
                with self.subTest(operation=operation):
                    self.assertEqual(self.sent(operation, '{not json'),
                                     (3, {'status': 'state_error', 'message': 'invalid JSON payload; in your text write a double quote '
                                          'as \\" and a backslash as \\\\, and in an echo \'...\' call an apostrophe as \\u0027'}))
            self.assertEqual(self.snapshot(), before)

        def test_document_operation_without_one_is_refused(self):
            self.init(); self.gate(); before = self.snapshot()
            for operation in TAKES_DOCUMENT:
                with self.subTest(operation=operation):
                    code, value = self.sent(operation, '')
                    self.assertIn(value['status'], ('state_error', 'conflict'), value)
                    self.assertIn(operation, value['message'], value)
                    self.assertNotEqual(code, 0)
            self.assertEqual(self.snapshot(), before)

        def test_closed_or_blank_stdin_is_refused_naming_the_operation(self):
            self.init(); self.gate(); before = self.snapshot()
            for operation in TAKES_DOCUMENT:
                with self.subTest(operation=operation):
                    p = subprocess.run(self.command(operation), stdin=None, capture_output=True, text=True,
                                       timeout=10, preexec_fn=lambda: os.close(0))
                    self.assertNotIn('Traceback', p.stderr)
                    value = json.loads(p.stdout)
                    self.assertIn(operation, value['message'], value)
                    self.assertNotEqual(p.returncode, 0)
                    code, value = self.sent(operation, ' \n')
                    self.assertIn(operation, value['message'], value)
                    self.assertNotEqual(code, 0)
            self.assertEqual(self.snapshot(), before)

        def test_a_call_refused_whatever_its_document_does_not_wait_for_one(self):
            self.init()
            read_end, write_end = os.pipe()
            self.open_ends.add(write_end)
            p = subprocess.Popen([sys.executable, str(SCRIPT), 'transition', '--repo', str(self.repo)],
                                 stdin=read_end, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
            os.close(read_end)
            out, _ = p.communicate(timeout=5)
            self.assertEqual(json.loads(out)['status'], 'state_error')
            self.git('checkout', '-q', '--detach')
            code, value = self.silent('transition')
            self.assertEqual(value['status'], 'state_error', value)
            self.assertIn('detached', value['message'])

        def test_stdin_that_cannot_be_read_is_refused_naming_the_operation(self):
            self.init(); self.gate(); before = self.snapshot()
            read_end, write_end = os.pipe()
            os.set_blocking(read_end, False)
            self.open_ends.add(write_end)
            for name, stdin in (('write-only', subprocess.DEVNULL), ('non-blocking', read_end)):
                for operation in TAKES_DOCUMENT:
                    with self.subTest(shape=name, operation=operation):
                        if name == 'write-only':
                            write_only = os.open(os.devnull, os.O_WRONLY)
                            self.addCleanup(os.close, write_only)
                            stdin = write_only
                        p = subprocess.run(self.command(operation), stdin=stdin, capture_output=True,
                                           text=True, timeout=10)
                        self.assertNotIn('Traceback', p.stderr)
                        self.assertIn(operation, json.loads(p.stdout)['message'])
                        self.assertNotEqual(p.returncode, 0)
            os.close(read_end)
            self.assertEqual(self.snapshot(), before)

        def test_corrupt_state_is_refused_before_stdin_is_read(self):
            self.init()
            for damaged in ('{corrupt', '[]', '42', '"x"', '{}', '{"plan":"x"}'):
                with self.subTest(snapshot=damaged):
                    (self.repo/'.claude/plan-progress.json').write_text(damaged)
                    code, value = self.silent('transition')
                    self.assertEqual(value['status'], 'state_error', value)
                    self.assertNotEqual(code, 0)

        def test_strategy_review_waits_for_its_document(self):
            # An empty payload is its read-only re-entry, so it must wait to see the payload.
            self.init(); before = self.snapshot()
            p, write_end = self.open_silent('strategy-review')
            time.sleep(0.5)
            self.assertIsNone(p.poll(), 'strategy-review returned before its document arrived')
            os.write(write_end, b'{}')
            os.close(write_end); self.open_ends.discard(write_end)
            out, _ = p.communicate(timeout=10)
            self.assertEqual((p.returncode, json.loads(out)['status']), (4, 'conflict'))
            self.assertEqual(self.snapshot(), before)
    return Stdin


DOCUMENT_OPS = ('init', 'transition', 'begin-round', 'record-verification', 'complete-round',
                'authorize', 'set-blocker', 'strategy-review', 'migrate', 'finish', 'recover',
                'resolve-recovery')


def help_cases(Case):
    class Help(Case):
        """An executor learns a call from the script it called: `<op> --help` prints the
        payload's fields and a call that works, and a refusal names what to change."""

        def help(self, *args):
            p = subprocess.run([sys.executable, str(SCRIPT), *args], capture_output=True,
                               text=True, timeout=10, stdin=subprocess.DEVNULL)
            self.assertEqual(p.returncode, 0, p.stderr)
            return p.stdout

        def example(self, op):
            line = [l for l in self.help(op, '--help').splitlines() if l.startswith('example: ')]
            self.assertEqual(len(line), 1, op)
            m = re.match(r"example: echo '(.*)' \| python3 \S+plan-state\.py " + re.escape(op)
                         + r" --repo <repo> --expected-revision (\d+) --operation-id <id>$", line[0])
            self.assertIsNotNone(m, line[0])
            # The line is copied into a shell: it must split, and echo must get the JSON whole.
            words = shlex.split(line[0][len('example: '):])
            self.assertEqual(words[:2], ['echo', m.group(1)], line[0])
            return json.loads(m.group(1))

        def run_example(self, op, expected=None):
            self.seq += 1
            p = subprocess.run([sys.executable, str(SCRIPT), op, '--repo', str(self.repo),
                                '--expected-revision', str(self.rev if expected is None else expected),
                                '--operation-id', 'ex-'+str(self.seq)],
                               input=re.sub(r'<([^<>]*)>', r'\1', json.dumps(self.example(op))), capture_output=True,
                               text=True, timeout=10)
            self.assertNotIn('Traceback', p.stderr)
            value = json.loads(p.stdout)
            if value['status'] == 'ok':
                self.rev = value['revision']
            return value

        def test_each_help_names_its_required_fields(self):
            """each operation's --help names its required fields and one complete call"""
            sys.path.insert(0, str(SCRIPT.parent))
            from plan_state import PAYLOAD_FIELDS
            self.assertEqual(set(PAYLOAD_FIELDS), set(DOCUMENT_OPS) | set(NO_DOCUMENT))
            listing = self.help('--help')
            for op in DOCUMENT_OPS:
                with self.subTest(op=op):
                    required, optional = PAYLOAD_FIELDS[op]
                    out = self.help(op, '--help')
                    req = [l for l in out.splitlines() if l.startswith('required fields:')]
                    opt = [l for l in out.splitlines() if l.startswith('optional fields:')]
                    self.assertEqual(len(req), 1, out)
                    self.assertEqual([f.strip() for f in req[0].split(':', 1)[1].split(',') if f.strip()]
                                     if required else [], list(required))
                    for f in optional:
                        self.assertIn(f, opt[0])
                    self.assertIn('example: ', out)
                    self.assertIn(op, listing)
                    for f in required:
                        self.assertIn(f, listing)

        def test_each_example_is_accepted(self):
            """each example is accepted for its payload, run at the point it belongs"""
            # The payload is what is checked. The printed --expected-revision is a placeholder
            # (it is the last receipt's in a real run), so each call uses this run's revision.
            # recover and resolve-recovery cannot be accepted in a scratch run (their evidence
            # names real files and an owner review): they are checked to pass the field check.
            self.assertEqual(self.run_example('init', 0)['status'], 'ok')
            self.assertEqual(self.run_example('transition')['status'], 'ok')
            self.call('transition', {'phase': 'gate', 'gate': {'id': 'stage-1',
                      'repair_revision': 'commit', 'checks': ['check']}})
            self.assertEqual(self.run_example('authorize')['status'], 'ok')
            for op in ('begin-round', 'record-verification', 'complete-round', 'strategy-review'):
                with self.subTest(op=op):
                    self.assertEqual(self.run_example(op)['status'], 'ok')
            value = self.run_example('resolve-recovery')
            self.assertNotIn('payload fields', value.get('message', ''))
            self.assertEqual(self.run_example('set-blocker')['status'], 'ok')
            self.assertEqual(self.run_example('finish')['status'], 'ok', 'finish after a blocker')

        def test_each_example_is_accepted_finish_and_recovery(self):
            """each example is accepted for its payload: finish, migrate and recover"""
            self.init()
            self.assertEqual(self.run_example('finish')['status'], 'ok')
            other = Path(self.temp.name)/'legacy'
            other.mkdir()
            subprocess.run(['git', 'init', '-q', str(other)], check=True)
            # The same .gitignore setUp writes, so a template pre-commit hook has nothing to add.
            (other/'.gitignore').write_text((self.repo/'.gitignore').read_text())
            subprocess.run(['git', '-C', str(other), 'add', '.gitignore'], check=True)
            subprocess.run(['git', '-C', str(other), '-c', 'user.name=F', '-c',
                            'user.email=f@example.invalid', 'commit', '-qm', 'f'], check=True)
            (other/'.claude').mkdir()
            (other/'.claude/plan-progress.json').write_text(json.dumps({'plan': 'p.md', 'phase': 'task'}))
            self.repo, self.rev = other, 0
            self.assertEqual(self.run_example('migrate', 0)['status'], 'ok')
            (other/'.claude/plan-progress.json').unlink()
            value = self.run_example('recover', 0)
            self.assertNotEqual(value['status'], 'ok')
            self.assertNotIn('payload fields', value['message'])

        def test_help_reads_the_operation_not_an_option_value(self):
            """--help prints the positional operation's fields, not an option value's"""
            out = self.help('--operation-id', 'finish', 'set-blocker', '--help')
            self.assertIn('required fields: disposition', out)

        def test_stale_refusal_names_the_current_revision(self):
            """a stale refusal names the current revision"""
            self.init()
            self.call('transition', {'phase': 'task', 'stage': 1})
            value = self.call('transition', {'phase': 'task', 'stage': 1}, expected=1, status='conflict')
            self.assertIn('expected revision is stale: the current revision is 2', value['message'])

        def test_field_refusal_names_the_field(self):
            """a field refusal names the field and ends with an example call"""
            self.init()
            self.seq += 1
            p = subprocess.run([sys.executable, str(SCRIPT), 'transition', '--repo', str(self.repo),
                                '--expected-revision', '1', '--operation-id', 'f-1'],
                               input=json.dumps({'stage': 1, 'tsk': '1.1'}), capture_output=True,
                               text=True, timeout=10)
            value = json.loads(p.stdout)
            self.assertEqual((p.returncode, value['status']), (3, 'state_error'))
            self.assertIn('missing payload fields: phase; unknown: tsk', value['message'])
            self.assertTrue(p.stderr.strip().splitlines()[-1].startswith('example: echo '), p.stderr)
            value = self.call('set-blocker', {'disposition': 'waiting_external',
                              'prevented_operation': 'x', 'evidence': 'y', 'remaining_work': []},
                              status='state_error')
            self.assertIn('missing payload fields: dependency', value['message'])
            value = self.call('authorize', {'source': 'owner', 'scope': 'fixture', 'ceiling': 3},
                              status='state_error')
            self.assertIn('unknown payload fields: ceiling', value['message'])

        def test_verification_refusal_names_the_check(self):
            """a verification refusal names each check it lacks, adds or misreads"""
            self.init(); self.gate()
            self.call('begin-round', {'gate_id': 'stage-1', 'failed': ['x']})
            value = self.call('record-verification', {'gate_id': 'stage-1', 'repair_revision': 'sha-1',
                              'evidence': 'ran', 'checks': {'task-test': 'ok', 'lint': 'passed'}},
                              status='state_error')
            for part in ('missing declared checks: review', 'undeclared checks: lint',
                         'task-test'):
                self.assertIn(part, value['message'])
    return Help


def rethink_cases(Case):
    def review(gate='stage-1', after=1, **extra):
        return {'gate_id': gate, 'checkpoint': {'after_completed': after, 'source': 'the rule'}, 'observations': [],
                'assessment': 'continue_repair',
                'alternatives': [{'kind': 'repair', 'scope': 'existing', 'evidence': 'see new_method'}], **extra}

    def thought(n, **extra):
        return {'shared_assumption': f'fix {n} took the input for sorted', 'new_method': f'method {n}', **extra}

    class Run:
        """A run's rounds without the file and git round it: the operations themselves, and the
        receipt each leaves, as execute() writes it."""

        def __init__(self, ps, budget=9):
            self.ps, self.n = ps, 0
            self.state = {'revision': 0, 'disposition': 'working', 'strategy': None, 'receipts': {},
                          'gate': {'id': 'stage-1', 'repair_revision': 'r', 'checks': ['fix-scope']}, 'gate_accounts': {},
                          'authorization': {'source': 's', 'scope': 'p', 'id': 'a' * 64}, 'phase': 'gate',
                          'owner': {'root': '/nowhere'}, 'plan': 'x-plan.md', 'stage': 1, 'task': '',
                          'qualification': 'pending', 'rounds': {'completed': 0, 'budget': budget, 'active': None}}

        def call(self, operation, payload):
            new = json.loads(json.dumps(self.state))
            real, self.ps.worktree_digest = self.ps.worktree_digest, lambda owner: '0' * 64
            try:
                self.ps.filled(payload)
                said = self.ps.mutate(new, operation, json.loads(json.dumps(payload))) or {}
            finally:
                self.ps.worktree_digest = real
            self.n += 1
            new['revision'] += 1
            # ids whose order is not the order of the calls: the file keeps its keys sorted
            key = f'{(self.n * 7919) % 1000:03d}-{self.n}'
            new['receipts'][key] = {'request': 'x', 'receipt': {'status': 'ok', 'revision': new['revision'],
                                    'operation': operation, 'operation_id': key, **said}}
            new['receipts'] = dict(sorted(new['receipts'].items()))
            self.state = new
            return said

        def verify(self, failed=(), gate='stage-1'):
            return self.call('record-verification', {'gate_id': gate, 'repair_revision': 'r', 'evidence': 'ran',
                             'checks': {'fix-scope': 'failed' if failed else 'passed'},
                             **({'failed': list(failed)} if failed else {})})

        def round(self, failed=(), fixes=(), gate='stage-1'):
            self.call('begin-round', {'gate_id': gate, 'failed': list(fixes) or [f'what call {self.n} is for']})
            self.verify(failed, gate)
            self.call('complete-round', {'gate_id': gate})

        def at(self, gate):
            self.call('transition', {'phase': 'gate', 'gate': {'id': gate, 'repair_revision': 'r', 'checks': ['fix-scope']}})

        def as_5_4_0_wrote_it(self):
            """Its receipts of rounds hold none of what this version adds."""
            for row in self.state['receipts'].values():
                if row['receipt']['operation'] in ('begin-round', 'record-verification'):
                    for key in set(row['receipt']) - {'status', 'revision', 'operation', 'operation_id'}:
                        del row['receipt'][key]

    class Rethink(Case):
        def setUp(self):
            super().setUp()
            sys.path.insert(0, str(SCRIPT.parent))
            import plan_state
            self.ps = plan_state

        def opens(self, run, failed=('one never seen here',)):
            try:
                run.call('begin-round', {'gate_id': run.state['gate']['id'], 'failed': list(failed)})
            except self.ps.StateError as e:
                self.assertEqual(e.status, 'strategy_review_due', e)
                return False
            return True

        def test_every_combination_opens_or_is_refused_by_the_rule(self):
            """The expected answers are the rule's, written on the stage's sheet before the code."""
            answers = {'opens': 0, 'refused': 0, 'impossible': 0}
            for rounds, last, rethink, writer in itertools.product(
                    range(4), ('new', 'named before', 'not named'),
                    ('none', 'since the last round', 'older', 'for another gate'), ('5.4.0', 'this version')):
                told = (rounds, last, rethink, writer)
                if last == 'named before' and (rounds == 0 or writer == '5.4.0') \
                        or rethink == 'since the last round' and rounds == 0 or rethink == 'older' and rounds < 2:
                    answers['impossible'] += 1
                    continue
                run = Run(self.ps)
                for n in range(1, rounds + 1):
                    name = {'new': [f'fault {n}'], 'named before': ['fault 1'], 'not named': []}[last] if n == rounds else [f'fault {n}']
                    if n > 1:
                        said = run.call('strategy-review', review(after=n - 1, **thought(n)))    # each round before the last was opened by the rule
                        self.assertIn('rethink', said)
                    run.round(name, fixes=name if rounds == 1 and last == 'named before' else ())
                if rethink != 'older' and rounds > 1:       # those that opened the rounds are the older ones
                    run.state['receipts'] = {k: r for k, r in run.state['receipts'].items() if r['receipt']['operation'] != 'strategy-review'}
                if rethink == 'since the last round':
                    run.call('strategy-review', review(after=rounds, **thought(9)))
                if rethink == 'for another gate':
                    run.at('other')
                    run.round(['fault 9'], gate='other')
                    run.call('strategy-review', review('other', **thought(9)))
                    run.at('stage-1')
                if writer == '5.4.0':
                    run.as_5_4_0_wrote_it()
                want = rounds == 0 or rethink == 'since the last round' or rounds == 1 and last != 'named before'
                self.assertEqual(self.opens(run), want, told)
                answers['opens' if want else 'refused'] += 1
            self.assertEqual(sum(answers.values()), 96)
            self.assertTrue(all(answers.values()), answers)

        def test_what_counts_as_the_same_failure(self):
            """One round behind: every way its failure can have been named, or not."""
            for told, build, extra, want in (
                    ('what round 1 set out to fix is still there', lambda r: r.round(['x'], fixes=['x']), {}, False),
                    ('another is there', lambda r: r.round(['y'], fixes=['x']), {}, True),
                    ('one of two is still there', lambda r: r.round(['y', 'x'], fixes=['x']), {}, False),
                    ('a full stop of another script', lambda r: r.round(['\u9875\u9762\u7a7a\u767d\u3002'], fixes=['\u9875\u9762\u7a7a\u767d']), {}, False),
                    ('a dot in front is part of the name', lambda r: r.round(['.env is missing'], fixes=['env is missing']), {}, True),
                    ('other spacing, case and full stop', lambda r: r.round(['  Test-A  FAILS. '], fixes=['test-a fails']), {}, False),
                    ('fixed in round 1, and back', lambda r: r.round(fixes=['x']), {'failed': ['x']}, False),
                    ('fixed in round 1, and another came', lambda r: r.round(fixes=['x']), {'failed': ['z']}, True),
                    ('the next round names what the last one just found', lambda r: r.round(['y'], fixes=['x']), {'failed': ['y']}, True),
                    ('and what was there before it too', lambda r: r.round(['y'], fixes=['x']), {'failed': ['y', 'x']}, False)):
                run = Run(self.ps)
                build(run)
                self.assertEqual(self.opens(run, **extra), want, told)
            # inside one round: what its verifications found, and whether what is left at its end came back
            x, y = ['x'], ['y']
            for found, extra, want in (([x, x], {}, True), ([x, x, x], {'failed': ['x']}, True), ([x, []], {}, True),
                                       ([x, []], {'failed': ['x']}, False), ([x, y], {}, True), ([x, y], {'failed': ['x']}, False),
                                       ([x, y, x], {}, False), ([x, [], x], {}, False), ([['x', 'y'], x], {}, True),
                                       ([['x', 'y'], x], {'failed': ['y']}, False)):
                run = Run(self.ps)
                run.call('begin-round', {'gate_id': 'stage-1', 'failed': ['z']})
                for names in found:
                    run.verify(names)
                run.call('complete-round', {'gate_id': 'stage-1'})
                self.assertEqual(self.opens(run, **extra), want, (found, extra))
            run = Run(self.ps)          # another gate's failure of that name is another failure
            run.round(['x'], fixes=['x'])
            run.at('other')
            run.round(['x'], gate='other')
            self.assertTrue(self.opens(run))
            run = Run(self.ps)          # a state rebuilt by `recover` has lost its names, and a round says so
            run.round(['x'], fixes=['x'])
            run.state['receipts'] = {}
            self.assertIn('look new', run.call('begin-round', {'gate_id': 'stage-1', 'failed': ['x']})['note'])
            run = Run(self.ps)          # the same when the round it was in goes on after `recover`
            run.call('begin-round', {'gate_id': 'stage-1', 'failed': ['x']})
            run.state['receipts'] = {}
            run.verify()
            run.call('complete-round', {'gate_id': 'stage-1'})
            self.assertIn('look new', run.call('begin-round', {'gate_id': 'stage-1', 'failed': ['x']})['note'])
            run = Run(self.ps)
            run.round(['x'])
            self.assertNotIn('note', run.call('begin-round', {'gate_id': 'stage-1', 'failed': ['x']}))
            run = Run(self.ps)          # a round 5.4.0 began has no name either, and the next one says so
            run.round(['x'])
            run.as_5_4_0_wrote_it()
            self.assertIn('note', run.call('begin-round', {'gate_id': 'stage-1', 'failed': ['x']}))
            run = Run(self.ps)          # and with one verification, that one is still the last
            run.call('begin-round', {'gate_id': 'stage-1', 'failed': ['y']})
            run.state['receipts'] = {}
            run.verify(['x'])
            run.call('complete-round', {'gate_id': 'stage-1'})
            self.assertTrue(self.opens(run, failed=['x']))
            run = Run(self.ps)          # 5.4.0 went on with the run: what it saw last has no name
            run.round(['x'], fixes=['x'])
            for row in run.state['receipts'].values():
                if row['receipt']['operation'] == 'record-verification':
                    row['receipt'].pop('failed')
            self.assertTrue(self.opens(run))

        def test_what_a_rethink_must_be(self):
            for told, extra, status in (
                    ('both parts', thought(1), None), ('no part: a review as before', {}, None),
                    ('one part', {'new_method': 'm'}, 'state_error'), ('the other part', {'shared_assumption': 'a'}, 'state_error'),
                    ('an empty part', thought(1, new_method=' '), 'state_error'), ('a part that is no text', thought(1, new_method=['m']), 'state_error'),
                    ('the example as printed', thought(1, new_method='<what you do differently>'), 'state_error')):
                run = Run(self.ps)
                run.round(['x'], fixes=['x'])
                if status is None:
                    said = run.call('strategy-review', review(**extra))
                    self.assertEqual('rethink' in said, bool(extra), told)
                    self.assertEqual(self.opens(run), bool(extra), told)
                    self.assertEqual(set(run.state['strategy']), set(review()), 'the state an older version checks keeps its shape')
                else:
                    with self.assertRaises(self.ps.StateError, msg=told) as e:
                        run.call('strategy-review', review(**extra))
                    self.assertEqual(e.exception.status, status, told)
            # the round after it needs a new one, and the same method is no new one
            run = Run(self.ps)
            run.round(['x'], fixes=['x'])
            run.call('strategy-review', review(**thought(1)))
            run.call('begin-round', {'gate_id': 'stage-1', 'failed': ['x']})
            with self.assertRaises(self.ps.StateError) as e:    # it answers a round that has ended
                run.call('strategy-review', review(**thought(2)))
            self.assertEqual(e.exception.status, 'conflict')
            run.verify(['x'])
            run.call('complete-round', {'gate_id': 'stage-1'})
            self.assertFalse(self.opens(run))
            with self.assertRaises(self.ps.StateError) as e:
                run.call('strategy-review', review(after=2, **thought(2, new_method=' METHOD 1.')))
            self.assertEqual(e.exception.status, 'conflict')
            # one put aside for a better idea before any round was tried by nobody
            run.call('strategy-review', review(after=2, **thought(3)))
            run.call('strategy-review', review(after=2, **thought(2)))
            self.assertTrue(self.opens(run))
            run.verify(['x'])
            run.call('complete-round', {'gate_id': 'stage-1'})
            run.call('strategy-review', review(after=3, **thought(3)))
            # said again for the same round, to put its wording right, it is still the one method
            run.call('strategy-review', review(after=3, **thought(3, shared_assumption='said better')))
            self.assertTrue(self.opens(run))

        def test_a_refusal_says_which_failure_is_back(self):
            """Past two rounds every round waits for a rethink; the reason still names a returned failure,
            whether an earlier round set out to fix it or only found it."""
            for first, back, said in (({'fixes': ['x']}, ['x'], 'came back: x'), ({'failed': ['x']}, ['x'], 'came back: x'),
                                      ({'fixes': ['x'], 'failed': ['z']}, ['new'], 'two rounds are complete')):
                run = Run(self.ps)
                run.round(**first)
                run.call('strategy-review', review(**thought(1)))
                run.round(['y'], fixes=['w'])
                with self.assertRaises(self.ps.StateError) as e:
                    run.call('begin-round', {'gate_id': 'stage-1', 'failed': back})
                self.assertIn(said, str(e.exception).splitlines()[0], (first, back))

        def test_what_failed_is_named_when_a_check_failed(self):
            for checks, failed, status in ((('failed', 'passed'), None, 'state_error'), (('failed', 'passed'), ['x'], None),
                                           (('passed', 'passed'), None, None), (('passed', 'passed'), ['x'], 'state_error'),
                                           (('failed', 'failed'), [], 'state_error'), (('failed', 'failed'), 'x', 'state_error'),
                                           (('failed', 'failed'), [''], 'state_error'), (('failed', 'failed'), [1], 'state_error'),
                                           (('failed', 'failed'), ['<what failed>'], 'state_error'),
                                           (('failed', 'failed'), ['x'] * 17, 'state_error'), (('failed', 'failed'), ['x' * 301], 'state_error')):
                Case.setUp(self)
                self.init(); self.gate()
                self.call('begin-round', {'gate_id': 'stage-1', 'failed': ['y']})
                payload = {'gate_id': 'stage-1', 'repair_revision': 'sha-1', 'evidence': 'ran',
                           'checks': dict(zip(('task-test', 'review'), checks)), **({} if failed is None else {'failed': failed})}
                before = self.state()
                got = self.call('record-verification', payload, status=status or 'ok')
                if status:
                    self.assertIn('failed', got['message'])
                    self.assertEqual(self.state(), before)
                else:
                    held = self.state()
                    self.assertEqual(set(held['rounds']['active']['verification']),
                                     {'gate_id', 'repair_revision', 'evidence', 'checks', 'worktree_digest'})
                    kept = next(r['receipt'] for r in held['receipts'].values() if r['receipt']['revision'] == held['revision'])
                    self.assertEqual(kept.get('failed'), failed)
                    self.assertEqual(set(got) & {'failed', 'rethink'}, set(), 'free text stays out of what is printed')
                    again = self.call('record-verification', payload, expected=held['revision'] - 1, op_id=got['operation_id'])
                    self.assertEqual(again, got, 'a retry prints what the first call did')

        def test_four_rounds_that_patched_one_check_stop_at_the_third(self):
            """A real gate's four failed rounds, replayed through the program: each fix was new, the
            assumption was not, and the owner had raised the limit."""
            self.init(budget=6); self.gate()
            opened = []
            for n in range(1, 6):
                opens = {'gate_id': 'stage-1', 'failed': [f'shape {n - 1} is misread']}
                if n >= 3:
                    before = self.state()
                    got = self.call('begin-round', opens, status='strategy_review_due')
                    self.assertEqual(self.state(), before)
                    for part in ({3: 'two rounds'}.get(n, f'{n - 1} rounds'), 'shared_assumption', 'new_method', 'strategy-review', '--expected-revision', 'a double quote in them is written \\"'):
                        self.assertIn(part, got['message'])
                    # the command it prints runs once its two blanks are filled, with whatever a person writes
                    command = re.search(r"\nrun: (.*?\nJSON)\n", got['message'], re.S).group(1)
                    p = subprocess.run(['bash', '-c', command], capture_output=True, text=True)
                    self.assertEqual(json.loads(p.stdout)['status'], 'state_error', 'as printed it is not an answer')
                    bare = command.replace('<what you do differently now>', 'read "the rule" in C:\\x')
                    p = subprocess.run(['bash', '-c', bare], capture_output=True, text=True)
                    for told in ('a double quote as \\"', 'a backslash as \\\\'):
                        self.assertIn(told, json.loads(p.stdout)['message'])
                    for blank, prose in (('<what every fix so far took for granted>', "the parser doesn't see a wrap, `$HOME` or $(x)"),
                                         ('<what you do differently now>', f"we don't list, it's a rule, no {n}, " + r'say \"it\" in C:\\x')):
                        self.assertIn(blank, command)
                        command = command.replace(blank, prose)
                    p = subprocess.run(['bash', '-c', command], capture_output=True, text=True)
                    self.assertEqual(json.loads(p.stdout)['status'], 'ok', p.stdout)
                    self.assertNotIn('rethink', json.loads(p.stdout), 'free text stays out of what is printed')
                    self.rev = json.loads(p.stdout)['revision']
                    kept = next(r['receipt']['rethink'] for r in self.state()['receipts'].values() if r['receipt']['revision'] == self.rev)
                    self.assertIn("doesn't see a wrap, `$HOME` or $(x)", kept['shared_assumption'])
                self.call('begin-round', opens)
                (self.repo / 'code.py').write_text(f'fix = {n}\n')
                self.call('record-verification', {'gate_id': 'stage-1', 'repair_revision': 'sha-1', 'evidence': 'ran',
                          'checks': {'task-test': 'failed', 'review': 'failed'}, 'failed': [f'shape {n} is misread']})
                self.call('complete-round', {'gate_id': 'stage-1'})
                opened.append(n)
            self.assertEqual(opened, [1, 2, 3, 4, 5])

        def test_nothing_done_to_the_files_makes_a_second_failure(self):
            """Between two looks inside a round a person commits, adds, or leaves a report: what was
            found once is found once. What the round set out to fix is still refused."""
            git = ['git', '-C', str(self.repo), '-c', 'core.hooksPath=/dev/null', '-c', 'user.name=f', '-c', 'user.email=f@example.invalid']
            for then, starts in itertools.product(('nothing', 'commit', 'add', 'report', 'edit'), (False, True)):
                Case.setUp(self)
                git[2] = str(self.repo)
                self.init(); self.gate()
                self.call('begin-round', {'gate_id': 'stage-1', 'failed': ['a late log passes' if starts else 'another']})
                verify = {'gate_id': 'stage-1', 'repair_revision': 'sha-1', 'evidence': 'ran',
                          'checks': {'task-test': 'failed', 'review': 'passed'}, 'failed': ['a late log passes']}
                (self.repo / 'code.py').write_text('x = 2\n')
                self.call('record-verification', verify)
                if then in ('commit', 'add'):
                    subprocess.run([*git, 'add', '-A'], check=True)
                if then == 'commit':
                    subprocess.run([*git, 'commit', '-qm', 'repair'], check=True)
                elif then == 'report':
                    (self.repo / 'report.xml').write_text('<x/>\n')
                elif then == 'edit':
                    (self.repo / 'code.py').write_text('x = 3\n')
                self.call('record-verification', verify)
                self.call('complete-round', {'gate_id': 'stage-1'})
                self.call('begin-round', {'gate_id': 'stage-1', 'failed': ['a late log passes']}, status='strategy_review_due' if starts else 'ok')

        def test_the_templates_name_what_failed(self):
            """Whoever follows a printed call names the failure: without that the rule sees nothing come back."""
            self.init(); self.gate()
            spec = importlib.util.spec_from_file_location('run_card', SCRIPT.parent / 'run-card.py')
            card = importlib.util.module_from_spec(spec)
            sys.modules['run_card'] = card
            spec.loader.exec_module(card)
            shown = lambda: [c.payload for c in card.calls_of('gate', self.state(), [1, 2]) if c.payload and 'gate_id' in c.payload]  # noqa: E731
            self.assertEqual([p.get('failed') is not None for p in shown()], [True])
            self.call('begin-round', {'gate_id': 'stage-1', 'failed': ['x']})
            record = next(c for c in card.calls_of('gate', self.state(), [1, 2]) if c.payload and 'checks' in c.payload)
            self.assertIn('one failed: add "failed"', record.label)
            printed = self.ps.next_step(self.state()['owner'], self.state())
            self.assertIn('If one failed, add `failed`', printed)

        def test_a_round_says_what_it_is_to_fix(self):
            """Unnamed, a failure that outlives its round would look new. Refused at any round, nothing
            changed, with what to add; a name for something else does not hide what the last round left."""
            self.init(); self.gate()
            for n in (0, 1):
                before = self.state()
                for bad in ({}, {'failed': []}, {'failed': ['<what this round is to fix>']}, {'failed': 'x'}):
                    got = self.call('begin-round', {'gate_id': 'stage-1', **bad}, status='state_error')
                    self.assertIn('`failed`', got['message'])
                    self.assertIn('you would use again', got['message'])
                self.assertEqual(self.state(), before)
                if n:
                    break
                self.call('begin-round', {'gate_id': 'stage-1', 'failed': ['x']})
                self.call('record-verification', {'gate_id': 'stage-1', 'repair_revision': 'sha-1', 'evidence': 'ran',
                          'checks': {'task-test': 'failed', 'review': 'passed'}, 'failed': ['x']})
                self.call('complete-round', {'gate_id': 'stage-1'})
            self.call('begin-round', {'gate_id': 'stage-1', 'failed': ['something else']}, status='strategy_review_due')
            self.assertIn('failed', self.ps.PAYLOAD_FIELDS['begin-round'][0], 'the help lists it as required')

        def test_the_owners_limit_is_unchanged(self):
            run = Run(self.ps, budget=2)
            run.round(['x'])
            run.round(['y'])
            for thinking in (False, True):
                if thinking:
                    run.call('strategy-review', review(after=2, **thought(1)))
                with self.assertRaises(self.ps.StateError) as e:
                    run.call('begin-round', {'gate_id': 'stage-1'})
                self.assertEqual(e.exception.status, 'budget_exhausted')
    return Rethink


def suite(group):
    if group == 'contract':
        return unittest.defaultTestLoader.loadTestsFromTestCase(Contract)
    # A missing behavioral implementation is never a green empty selection.
    from workflow_state_cases import Case, Storage, Rounds, ProjectionReaders, Dispositions, Strategy
    if group == 'storage':
        return unittest.TestSuite(unittest.defaultTestLoader.loadTestsFromTestCase(c)
                                  for c in (Storage, ProjectionReaders, stdin_cases(Case),
                                            stage_open_cases(Case), sheet_cases(Case), finished_run_cases(Case),
                                            help_cases(Case)))
    if group == 'dispositions':
        return unittest.TestSuite(unittest.defaultTestLoader.loadTestsFromTestCase(c)
                                  for c in (Dispositions, handoff_id_cases(Case)))
    if group == 'strategy':
        return unittest.TestSuite(unittest.defaultTestLoader.loadTestsFromTestCase(c)
                                  for c in (Strategy, rethink_cases(Case)))
    return unittest.defaultTestLoader.loadTestsFromTestCase(
        {'storage': Storage, 'rounds': Rounds, 'strategy': Strategy}[group])


if __name__ == '__main__':
    p = argparse.ArgumentParser()
    p.add_argument('--group', choices=GROUPS)
    p.add_argument('--manifest', type=Path)
    args = p.parse_args()
    if args.manifest:
        supplied = json.loads(args.manifest.read_text())
        if supplied.get('schema_version') != 2:
            p.error('unsupported manifest')
    tests = unittest.TestSuite(suite(g) for g in ([args.group] if args.group else GROUPS))
    if tests.countTestCases() == 0:
        p.error('empty group')
    sys.exit(not unittest.TextTestRunner(verbosity=2).run(tests).wasSuccessful())
