#!/usr/bin/env python3
"""A leftover run never needs a hand-moved file.

Each case rebuilds one state a session really met (2026-11 and 2026-12), in a scratch
repo, with the real scripts. The question is always the same: can the next plan start, by
`init` alone or after the one command the refusal names, with nothing lost?
"""
import datetime
import hashlib
import json
import os
from pathlib import Path
import re
import shlex
import shutil
import subprocess
import sys
import unittest
from unittest import mock

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent/'scripts'))
sys.dont_write_bytecode = True
from workflow_state_cases import Case, SCRIPT  # noqa: E402
import plan_state  # noqa: E402

PROGRESS = HERE.parent/'scripts'/'plan-progress.py'
OLD, NEW = '2026-11-20-old-plan.md', '2026-12-18-new-plan.md'
HID = 'h-ef618919ea47c3409ac2'
# The display file as an October version wrote it: five keys, no schema_version.
LEGACY = {'plan': 'portable-master-plan.md', 'phase': 'handoff', 'reason': 'rule sub-plan boundary',
          'handoff_id': 'h-7c02a381fd8a90ad7cab', 'updated': '2026-10-22T18:00:23Z'}
# Runs plan-state.py up to its parsed arguments, so a printed command is checked, not run.
PARSE_ONLY = '''
import argparse, os, runpy, sys
parse = argparse.ArgumentParser.parse_args
def only(self, *a, **k):
    parse(self, *a, **k); print("PARSED"); sys.exit(0)
argparse.ArgumentParser.parse_args = only
sys.argv = sys.argv[1:]; sys.path.insert(0, os.path.dirname(sys.argv[0]))
runpy.run_path(sys.argv[0], run_name="__main__")
'''
# A run finished over a plan with a task still open: the one the bar goes on drawing.
OPEN_PLAN = '# Project Plan: Old\n\n## Stage 1: Work\n\n### Task 1.1: a\n- **Status:** [ ]\n'


# Binds one folder at a second path for one command, where the machine allows it.
BIND = [shutil.which('bwrap') or 'bwrap', '--dev-bind', '/', '/']
if not shutil.which('bwrap') or subprocess.run([*BIND, 'true'], capture_output=True).returncode:
    BIND = None


class Leftovers(Case):
    def setUp(self):
        super().setUp()
        self.branch = self.git('symbolic-ref', '--short', 'HEAD')

    # ---- what the sessions did
    def start(self, plan, repo=None, status='ok'):
        out = self.call('init', {'plan': plan, 'scope': 'plan', 'source': 'owner: execute the plan'},
                        expected=0, repo=repo, status=status)
        return out

    def finish(self, repo=None, status='ok'):
        return self.call('finish', {'evidence': 'Completed 2026-11-20'}, repo=repo, status=status)

    def hold(self, disposition, **extra):
        return self.call('set-blocker', {'disposition': disposition, 'prevented_operation': 'Task 6.2',
            'evidence': 'the record of the stop', 'dependency': 'an answer', 'remaining_work': ['Task 6.2'],
            **extra})

    def release(self, repo=None, code=0):
        repo = repo or self.repo
        out = subprocess.run([sys.executable, str(HERE.parent/'scripts/plan-state.py'), 'release',
                              '--repo', str(repo)], stdin=subprocess.DEVNULL, capture_output=True,
                             text=True, timeout=10)
        self.assertNotIn('Traceback', out.stderr)
        self.assertEqual(out.returncode, code, out.stdout+out.stderr)
        return json.loads(out.stdout)

    def released(self, before, repo=None):
        """`release` answers ok, and the archive holds what it removed, byte for byte."""
        answer = self.release(repo)
        self.assertEqual((answer['status'], answer['operation']), ('ok', 'release'))
        self.assertEqual([Path(p).read_bytes() for p in answer['archived']], before)
        for p in answer['archived']:
            self.assertEqual(Path(p).parent, (repo or self.repo)/'.claude/plan-state-archive')
        return answer

    def fingerprint(self):
        """Every byte a refused `release` could have touched."""
        files = [p for d in ('.claude', '.git/plan-state-runs') for p in (self.repo/d).rglob('*')
                 if p.is_file()]
        return (self.git('status', '--porcelain', '--ignored'),
                {str(p): hashlib.sha256(p.read_bytes()).hexdigest() for p in files})

    def pointers(self):
        return sorted((self.repo/'.git/plan-state-runs').glob('*.json'))

    def progress(self, repo=None):
        out = subprocess.run([sys.executable, str(PROGRESS), '--json'], cwd=repo or self.repo,
                             env={**os.environ, 'STAGED_PLANNING_CONFIG': str(self.repo/'none.yaml')},
                             input='{}', capture_output=True, text=True, timeout=20)
        self.assertEqual(out.returncode, 0, out.stderr)
        self.assertNotIn('state_error', out.stdout+out.stderr)
        return json.loads(out.stdout)

    def worktree(self, name):
        path = self.repo/'.claude/worktrees'/name
        self.git('worktree', 'add', '-q', '-b', name, str(path))
        return path

    def drop_worktree(self, path):
        self.git('worktree', 'remove', '--force', str(path))
        self.git('branch', '-q', '-D', path.name)

    # ---- B1: a finished run's worktree is removed, and a new one takes its name
    def test_b1_a_new_worktree_of_the_same_name_starts(self):
        tree = self.worktree('sweep')
        old = self.start(OLD, tree)['run_id']
        self.finish(tree)
        self.assertEqual(self.pointers(), [], 'finish must leave no pointer')
        self.drop_worktree(tree)
        tree = self.worktree('sweep')
        new = self.start(NEW, tree)
        named = [json.loads(p.read_text())['run_id'] for p in self.pointers()]
        self.assertEqual(named, [new['run_id']])
        self.assertNotEqual(new['run_id'], old)

    def test_b1_a_finished_run_is_still_read_from_its_state_file(self):
        # As 5.5.0 and before could end it: over a plan with an open task and no closing line.
        self.start(OLD)
        receipt = self.call('finish', {'evidence': 'Completed'}, op_id='last')
        (self.repo/OLD).write_text(OPEN_PLAN)
        self.assertEqual(self.state()['disposition'], 'complete')
        self.assertEqual([(g['name'], g['phase']) for g in self.progress()['groups']], [('2026-11-20-old', 'closeout')])
        # Neither a retried finish nor a refused later call brings the pointer back.
        self.assertEqual(self.call('finish', {'evidence': 'Completed'}, expected=1, op_id='last'), receipt)
        self.call('transition', {'phase': 'task'}, status='conflict')
        self.assertEqual(self.pointers(), [])

    def test_b1_a_finish_stopped_before_it_dropped_the_pointer_is_completed_by_its_retry(self):
        run = self.start(OLD)['run_id']
        self.call('finish', {'evidence': 'Completed'}, op_id='last')
        plan_state.publish_pointer(plan_state.owner_of(self.repo), run)
        self.assertEqual(self.state()['disposition'], 'complete')
        self.call('finish', {'evidence': 'Completed'}, expected=1, op_id='last')
        self.assertEqual(self.pointers(), [])

    def test_b1_an_older_versions_pointer_with_no_state_file(self):
        tree = self.worktree('sweep')
        run = self.start(OLD, tree)['run_id']
        owner = plan_state.owner_of(tree)
        self.finish(tree)
        plan_state.publish_pointer(owner, run)      # finish kept it before 5.4.0
        self.drop_worktree(tree)
        tree = self.worktree('sweep')
        self.start(NEW, tree, status='state_error')
        self.released([self.pointers()[0].read_bytes()], tree)
        self.assertEqual(self.pointers(), [])
        self.start(NEW, tree)

    def test_b1_the_same_name_in_another_folder(self):
        # git names a worktree by its folder's last part, so the pointer still matches.
        tree = self.worktree('sweep')
        self.start(OLD, tree)
        self.drop_worktree(tree)
        moved = self.repo.parent/'elsewhere'/'sweep'
        self.git('worktree', 'add', '-q', '-b', 'sweep', str(moved))
        self.released([self.pointers()[0].read_bytes()], moved)
        self.start(NEW, moved)

    def cancel(self):
        self.hold('awaiting_owner_decision', cancelled=True, owner_source='owner: drop it')

    def taken_over(self, plan=NEW):
        """`init` starts, and the run it took over is in the archive, whole."""
        state = self.repo/'.claude/plan-progress.json'
        before = json.loads(state.read_text())
        new = self.start(plan)
        kept = self.repo/'.claude/plan-state-archive'/(before['run_id']+'.json')
        self.assertEqual(json.loads(kept.read_text()), before)
        self.assertEqual(new['archived'], str(kept))
        self.assertNotEqual(new['run_id'], before['run_id'])
        self.assertEqual([json.loads(p.read_text())['run_id'] for p in self.pointers()], [new['run_id']])

    def not_taken_over(self, plan=NEW):
        before = self.fingerprint()
        self.assertIn(OLD, self.start(plan, status='conflict')['message'])
        self.assertEqual(self.fingerprint(), before)

    def test_b2_a_run_the_owner_cancelled(self):
        self.start(OLD)
        self.cancel()
        self.taken_over()

    def test_b2_a_cancelled_run_left_on_another_branch(self):
        self.git('switch', '-qc', 'fix/review')
        self.start(OLD)
        self.cancel()
        self.git('switch', '-q', self.branch)
        self.taken_over()

    def test_b2_the_cancelled_request_does_not_start_its_plan_again(self):
        self.start(OLD)
        self.cancel()
        self.not_taken_over(OLD)            # the request the owner cancelled
        self.call('init', {'plan': OLD, 'scope': 'plan', 'source': 'owner: start it afresh'}, expected=0)

    def test_b2_a_refused_init_archives_nothing(self):
        self.start(OLD)
        self.cancel()
        before = self.fingerprint()
        for bad in ({'budget': 0}, {'source': ''}, {'stage': '1'}, {'task': None}, {'task_desc': 7}):
            self.call('init', {'plan': NEW, 'scope': 'plan', 'source': 'owner: go', **bad}, expected=0,
                      status='state_error')
        self.assertEqual(self.fingerprint(), before)

    def test_b2_a_replayed_init_of_the_cancelled_run_returns_its_receipt(self):
        payload = {'plan': OLD, 'scope': 'plan', 'source': 'owner: execute the plan'}
        first = self.call('init', payload, expected=0, op_id='first')
        self.cancel()
        before = self.fingerprint()
        self.assertEqual(self.call('init', payload, expected=0, op_id='first'), first)
        self.call('init', {**payload, 'plan': NEW}, expected=0, op_id='first', status='conflict')
        self.assertEqual(self.fingerprint(), before)

    def test_b2_a_run_that_waits_for_the_owner_is_not_taken_over(self):
        self.start(OLD)
        self.hold('awaiting_owner_decision')
        self.not_taken_over()

    def test_b2_a_cancelled_run_the_owner_authorized_again_is_live(self):
        self.start(OLD)
        self.cancel()
        self.call('authorize', {'source': 'owner: go on after all', 'scope': 'plan'})
        self.not_taken_over()

    def test_b3_a_run_on_a_branch_since_deleted(self):
        self.git('switch', '-qc', 'fix/review')
        self.start(OLD)
        self.git('switch', '-q', self.branch)
        self.git('branch', '-q', '-D', 'fix/review')
        self.assertIn('fix/review', self.start(NEW, status='conflict')['message'])
        self.released([(self.repo/'.claude/plan-progress.json').read_bytes()])
        self.assertEqual((self.pointers(), (self.repo/'.claude/plan-progress.json').exists()), ([], False))
        self.start(NEW)

    def test_b4_a_finished_run_whose_state_file_was_renamed(self):
        self.git('switch', '-qc', 'feat/migration')
        run = self.start(OLD)['run_id']
        self.finish()
        plan_state.publish_pointer(plan_state.owner_of(self.repo), run)
        state = self.repo/'.claude/plan-progress.json'
        state.rename(state.with_name('plan-progress.2026-10-13.json'))
        self.git('switch', '-qc', 'cleanup')
        self.start(NEW, status='conflict')
        self.released([self.pointers()[0].read_bytes()])
        self.start(NEW)

    def test_b5_a_legacy_display_file(self):
        (self.repo/'.claude').mkdir()
        state = self.repo/'.claude/plan-progress.json'
        state.write_text(json.dumps(LEGACY, indent=4)+'\n\n')
        self.start(NEW, status='state_error')
        self.released([state.read_bytes()])
        self.start(NEW)

    def handed_off(self, claim):
        self.start(OLD)
        self.hold('handoff', reason='rule sub-plan boundary', handoff_id=HID)
        folder = self.repo/'.claude/handoffs'
        folder.mkdir()
        if claim is not None:
            (folder/f'.{HID}.claim').write_text(claim if isinstance(claim, str) else json.dumps(claim))

    def outcome(self, event, **other):
        return {'protocol': 'planning-handoff', 'version': 1, 'event': event, 'handoff_id': HID,
                'managed_session_id': 'fixture', 'timestamp': '2026-12-14T19:00:00Z', 'plan': None, **other}

    def test_b6_a_run_held_for_a_handoff_that_was_taken_elsewhere(self):
        self.handed_off(self.outcome('HANDOFF_ACCEPTED'))
        self.taken_over()

    def test_b6_the_claim_is_the_one_the_handoff_script_writes(self):
        for command, extra in (('accept', ()), ('fail', ('--code', 'cwd-mismatch'))):
            with self.subTest(command=command):
                self.handed_off(None)
                subprocess.run([sys.executable, str(SCRIPT.with_name('handoff-envelope.py')), command, '--root',
                                str(self.repo), '--handoff-id', HID, '--plan', str(self.repo/OLD), *extra], check=True,
                               cwd=self.repo, env={**os.environ, 'PLANNING_SUPERVISOR_ID_CMD': 'echo fixture-session'},
                               capture_output=True, timeout=20)
                self.taken_over()
                self.finish()
                for p in (self.repo/'.claude/handoffs').iterdir():
                    p.unlink()
                (self.repo/'.claude/handoffs').rmdir()

    def test_b6_a_failed_handoff_makes_way_for_another_plan_only(self):
        self.handed_off(self.outcome('HANDOFF_FAILED', failure_code='cwd-mismatch'))
        self.not_taken_over(OLD)    # nobody took its work, and `init` would drop its rounds
        self.not_taken_over(str(self.repo/OLD))
        self.says(OLD, 'handoff failed', 'another plan', asked=('release',))
        command = self.command_of(self.start(OLD, status='conflict')['message'])
        self.assertIn('fill in ', json.loads(self.paste(command).stdout)['message'])
        self.taken_over()

    def test_b6_a_failed_handoff_is_resumed_by_the_command_named(self):
        self.handed_off(self.outcome('HANDOFF_FAILED', failure_code='cwd-mismatch'))
        self.git('switch', '-qc', 'elsewhere')
        done = self.paste(self.filled(self.command_of(self.start(OLD, status='conflict')['message'])))
        self.assertEqual(done.returncode, 0, done.stdout+done.stderr)
        self.assertEqual(self.state()['disposition'], 'working')

    def test_b6_a_handoff_with_no_outcome_on_record_is_not_taken_over(self):
        self.handed_off(None)
        self.not_taken_over()
        claim = self.repo/'.claude/handoffs'/f'.{HID}.claim'
        for body in ('', '{"event": "HANDOFF_ACC', '[]', json.dumps(self.outcome('HANDOFF_READY')),
                     json.dumps(self.outcome('HANDOFF_ACCEPTED', handoff_id='h-'+'0'*20))):
            claim.write_text(body)
            self.not_taken_over()
        claim.unlink()
        other = claim.with_name('elsewhere')
        other.write_text(json.dumps(self.outcome('HANDOFF_ACCEPTED')))
        claim.symlink_to(other)
        self.not_taken_over()

    def test_b6_a_handoff_that_named_no_id_is_not_taken_over(self):
        self.start(OLD)
        self.hold('handoff', reason='rule context')
        self.not_taken_over()

    # ---- `release` never touches live work
    def refused(self, *words):
        before = self.fingerprint()
        answer = self.release(code=4)
        self.assertEqual((answer['status'], self.fingerprint()), ('conflict', before))
        for word in words:
            self.assertIn(word, answer['message'])
        return answer['message']

    def test_release_refuses_a_run_at_work(self):
        self.start(OLD)
        self.refused(OLD, self.branch, 'working', 'plan-state.py finish')

    def test_release_refuses_every_unfinished_state(self):
        self.start(OLD)
        for disposition, extra in (('waiting_external', {}), ('awaiting_owner_decision', {}),
                                   ('handoff', {'reason': 'rule context', 'handoff_id': HID})):
            self.hold(disposition, **extra)
            self.refused(OLD, disposition, 'plan-state.py set-blocker')

    def test_release_refuses_a_run_on_another_branch_that_exists(self):
        self.git('switch', '-qc', 'fix/review')
        self.start(OLD)
        self.git('switch', '-q', self.branch)
        self.refused(OLD, 'fix/review', 'switch fix/review', 'plan-state.py finish')

    def test_release_refuses_a_renamed_branch(self):
        self.git('switch', '-qc', 'fix/review')
        self.start(OLD)
        self.git('branch', '-m', 'fix/review', 'fix/reviewed')
        self.refused(OLD, 'fix/review', 'renamed', 'fix/reviewed')
        self.git('switch', '-q', self.branch)
        self.refused('renamed')

    def left_on(self, branch):
        self.git('switch', '-qc', branch)
        self.start(OLD)

    def test_release_refuses_a_branch_renamed_twice(self):
        self.left_on('fix/review')
        self.git('branch', '-m', 'fix/review', 'two')
        self.git('branch', '-m', 'two', 'three')
        self.assertIn('branch -m three fix/review', self.refused(OLD, 'renamed to three'))

    def test_release_names_the_runs_own_branch_when_another_was_renamed(self):
        self.git('branch', 'two')
        self.left_on('fix/review')
        self.git('branch', '-m', 'two', 'unrelated')
        self.git('branch', '-m', 'fix/review', 'two')
        self.assertIn('branch -m two fix/review', self.refused(OLD, 'renamed to two'))

    def test_release_refuses_when_git_keeps_no_reflog(self):
        self.git('config', 'core.logAllRefUpdates', 'false')
        self.left_on('fix/review')
        self.git('branch', '-m', 'fix/review', 'fix/reviewed')
        self.refused(OLD, 'fix/review', 'no reflog')
        self.obey()

    def test_release_refuses_a_branch_that_shares_its_name_with_a_tag(self):
        self.git('tag', 'v1')
        self.left_on('v1')
        self.assertEqual(self.state()['owner']['branch'], 'v1')
        self.refused(OLD, 'on branch v1 ')
        self.git('switch', '-q', self.branch)
        self.refused(OLD, 'on branch v1 ')
        self.git('tag', '-d', 'v1')
        self.refused(OLD, 'on branch v1 ')

    def test_a_run_recorded_under_the_old_ambiguous_name_is_still_this_branchs(self):
        # Before 5.4.0 a branch sharing its name with a tag was recorded as `heads/v1`.
        self.git('switch', '-qc', 'v1')
        real = plan_state.owner_of
        old = lambda repo: {**real(repo), 'branch': 'heads/v1'}
        with mock.patch.object(plan_state, 'owner_of', old):
            made = plan_state.result(self.repo, 'init', {'plan': OLD, 'scope': 'plan', 'source': 'owner: go'}, 0, 'old')
        self.assertEqual(made['status'], 'ok')
        self.refused(OLD, 'working')
        self.assertEqual(self.state()['plan'], OLD)
        self.git('switch', '-q', self.branch)
        self.refused(OLD, 'switch v1')
        self.obey()

    def test_a_branch_checked_out_in_another_worktree_is_freed_there_first(self):
        # Two worktrees on one branch move each other's HEAD, so no command may set that up.
        self.left_on('fix/review')
        self.git('switch', '-q', self.branch)
        other = self.repo.parent/'other'
        self.git('worktree', 'add', '-q', str(other), 'fix/review')
        message = self.refused(OLD, 'checked out in the worktree', str(other))
        self.assertIn(f'show --repo {other.resolve()}', self.command_of(message))
        self.assertNotIn('git ', self.command_of(message))
        subprocess.run(['git', '-C', str(other), 'switch', '-q', '--detach'], check=True)
        self.obey()

    def test_release_is_not_misled_by_a_copy_of_the_renamed_branch(self):
        self.left_on('fix/review')
        self.git('branch', '-m', 'fix/review', 'renamed')
        self.git('branch', '-c', 'renamed', 'a-copy')
        self.refused(OLD, 'renamed to renamed')

    def aged(self, repo, hours=25):
        """The run as it would read that many hours after its last change."""
        path = repo/'.claude/plan-progress.json'
        state = json.loads(path.read_text())
        then = datetime.datetime.now(datetime.timezone.utc)-datetime.timedelta(hours=hours)
        state['updated'] = then.isoformat()
        state['integrity'] = plan_state.digest({k: v for k, v in state.items() if k != 'integrity'})
        path.write_text(json.dumps(state))

    def test_a_run_seen_under_another_path_may_be_at_work(self):
        self.start(OLD)
        seen = self.repo.with_name('workspace')     # what a container sees of the same folder
        self.repo.rename(seen)
        self.aged(seen, 23)
        before = (seen/'.claude/plan-progress.json').read_bytes()
        self.assertIn('may be at work', self.release(seen, code=4)['message'])
        self.says(OLD, self.branch, 'working', str(self.repo), 'not visible here', repo=seen)
        self.assertEqual((seen/'.claude/plan-progress.json').read_bytes(), before)

    def test_a_deleted_worktree_git_still_lists_is_pruned(self):
        self.left_on('fix/review')
        self.git('switch', '-q', self.branch)
        other = self.repo.parent/'other'
        self.git('worktree', 'add', '-q', str(other), 'fix/review')
        shutil.rmtree(other)
        command = self.command_of(self.refused(OLD, 'which is gone', str(other)))
        self.assertIn('worktree prune', command)
        self.paste(command)
        self.obey()

    def test_a_run_whose_folder_was_moved_is_cleared_and_kept(self):
        self.start(OLD)
        moved = self.repo.with_name('moved')
        self.repo.rename(moved)
        self.aged(moved)
        self.says(OLD, self.branch, 'working', str(self.repo), 'is gone', repo=moved, asked=('init', 'show', 'finish'))
        self.obey(moved)
        kept = list((moved/'.claude/plan-state-archive').iterdir())
        self.assertEqual([json.loads(p.read_text())['plan'] for p in kept], [OLD])

    def test_release_from_a_detached_head_changes_nothing(self):
        self.start(OLD)
        self.git('switch', '-q', '--detach')
        self.refused(OLD, 'working')

    def test_release_from_a_detached_head_clears_a_pointer(self):
        self.start(OLD)
        (self.repo/'.claude/plan-progress.json').unlink()
        self.git('switch', '-q', '--detach')
        self.paste(self.command_of(self.ask('show', self.repo)['message']))
        self.assertEqual((self.pointers(), self.ask('show', self.repo)['status']), ([], 'no_active_plan'))

    def test_a_renamed_branch_another_worktree_has_is_not_renamed_under_it(self):
        self.left_on('fix/review')
        self.git('branch', '-m', 'fix/review', 'taken')
        self.git('switch', '-q', self.branch)
        other = self.repo.parent/'other'
        self.git('worktree', 'add', '-q', str(other), 'taken')
        self.assertNotIn('git ', self.command_of(self.refused(OLD, 'renamed to taken', str(other))))

    def test_a_worktree_that_was_moved_is_cleared_and_kept(self):
        tree = self.worktree('sweep')
        self.start(OLD, tree)
        moved = tree.with_name('elsewhere')
        self.git('worktree', 'move', str(tree), str(moved))
        self.aged(moved)
        self.says(OLD, 'sweep', 'is gone', repo=moved, asked=('init', 'show', 'finish'))
        self.obey(moved)

    @unittest.skipIf(os.getuid() == 0, 'root writes to a read-only folder')
    def test_finish_stands_when_the_git_folder_cannot_be_written(self):
        self.start(OLD)
        folder = self.repo/'.git/plan-state-runs'
        folder.chmod(0o555)
        self.addCleanup(folder.chmod, 0o700)
        receipt = self.call('finish', {'evidence': 'Completed'}, op_id='last')
        self.assertIn('EACCES', receipt['pointer'])
        self.assertIn(str(folder), receipt['pointer'])
        self.assertEqual(self.call('finish', {'evidence': 'Completed'}, expected=1, op_id='last'), receipt)
        self.assertEqual(self.state()['disposition'], 'complete')
        folder.chmod(0o700)
        self.assertNotIn('pointer', self.call('finish', {'evidence': 'Completed'}, expected=1, op_id='last'))
        self.assertEqual(self.pointers(), [])

    def gone(self):
        self.left_on('fix/review')
        self.git('switch', '-q', self.branch)
        self.git('branch', '-q', '-D', 'fix/review')

    def test_release_removes_nothing_when_the_copy_cannot_be_written(self):
        self.gone()
        (self.repo/'.claude/plan-state-archive').write_text('a file in the way')
        state = self.repo/'.claude/plan-progress.json'
        for leftover in ('a run', 'a legacy file over it', 'a pointer alone'):
            with self.subTest(leftover=leftover):
                if leftover == 'a legacy file over it':
                    state.write_text(json.dumps(LEGACY))
                elif leftover == 'a pointer alone':
                    state.unlink()
                before = self.fingerprint()
                self.assertIn('OSError ENOTDIR', self.release(code=3)['message'])
                self.assertEqual(self.fingerprint(), before)

    def test_release_stopped_half_way_is_completed_by_the_next_call(self):
        self.gone()
        state = self.repo/'.claude/plan-progress.json'
        whole = state.read_bytes()
        unlink = os.unlink
        def stop(name, **where):
            if name == 'plan-progress.json':
                raise OSError(5, 'stopped here', name)
            unlink(name, **where)
        with mock.patch.object(plan_state.os, 'unlink', stop):
            self.assertIn('OSError EIO', plan_state.result(self.repo, 'release', {})['message'])
        self.assertEqual((state.read_bytes(), self.pointers()), (whole, []))
        self.released([whole])
        self.start(NEW)

    def test_a_rename_older_than_the_run_does_not_hold_it(self):
        self.git('switch', '-qc', 'fix/review')
        env = {**os.environ, 'GIT_COMMITTER_DATE': '2026-01-01T00:00:00Z'}
        subprocess.run(['git', '-C', str(self.repo), 'branch', '-m', 'fix/review', 'kept'], env=env, check=True)
        self.git('switch', '-qc', 'fix/review')
        self.start(OLD)
        self.git('switch', '-q', self.branch)
        self.git('branch', '-q', '-D', 'fix/review')
        self.released([(self.repo/'.claude/plan-progress.json').read_bytes()])

    def test_release_refuses_a_run_on_a_branch_with_no_commit_yet(self):
        self.git('switch', '-q', '--orphan', 'fresh')
        self.start(OLD)
        self.refused(OLD, 'fresh', 'working')

    def test_release_refuses_a_finished_run_which_init_starts_over(self):
        self.start(OLD)
        self.finish()
        self.refused(OLD, 'complete', 'init')

    def test_release_with_nothing_to_release_says_so(self):
        self.assertEqual(self.release()['status'], 'no_active_plan')
        self.assertFalse((self.repo/'.claude/plan-state-archive').exists())

    def test_release_refuses_a_file_it_cannot_read_as_any_of_the_three(self):
        state = self.repo/'.claude/plan-progress.json'
        self.start(OLD)
        good = state.read_text()
        for junk in ('{not json', '[]', good.replace('"revision": 1', '"revision": 2')):
            state.write_text(junk)
            before = self.fingerprint()
            self.assertEqual(self.release(code=3)['status'], 'state_error')
            self.assertEqual(self.fingerprint(), before)
        for junk in ('', good[:200], '{not json'):
            state.write_text(junk)
            for answer in (self.release(code=3), self.ask('init', self.repo), self.ask('show', self.repo)):
                self.assertIn('plan-progress.json is damaged', answer['message'])
        state.write_text(good)
        self.pointers()[0].write_text('{')
        self.assertIn('plan-state-runs/'+self.pointers()[0].name+' is damaged', self.ask('show', self.repo)['message'])

    def test_release_keeps_both_copies_when_the_archive_has_the_name(self):
        archive = self.repo/'.claude/plan-state-archive'
        self.git('switch', '-qc', 'fix/review')
        run = self.start(OLD)['run_id']
        self.git('switch', '-q', self.branch)
        self.git('branch', '-q', '-D', 'fix/review')
        archive.mkdir()
        (archive/(run+'.json')).write_text('an earlier copy')
        self.released([(self.repo/'.claude/plan-progress.json').read_bytes()])
        self.assertEqual((archive/(run+'.json')).read_text(), 'an earlier copy')

    def test_release_clears_a_pointer_whose_state_file_was_replaced(self):
        state = self.repo/'.claude/plan-progress.json'
        self.start(OLD)
        pointer = self.pointers()[0].read_bytes()
        state.write_text(json.dumps(LEGACY))    # an older version wrote over the run
        self.says(LEGACY['plan'], '`recover`', asked=('init', 'show', 'finish'))
        self.released([state.read_bytes(), pointer])
        self.assertEqual((self.pointers(), state.exists()), ([], False))

    def test_release_drops_another_runs_pointer_and_keeps_the_run(self):
        state = self.repo/'.claude/plan-progress.json'
        self.start(OLD)
        kept = state.read_bytes()
        plan_state.publish_pointer(plan_state.owner_of(self.repo), '0'*8+'-0000-4000-8000-'+'0'*12)
        self.released([self.pointers()[0].read_bytes()])
        self.assertEqual((self.pointers(), state.read_bytes()), ([], kept))
        self.assertEqual(self.state()['plan'], OLD)

    # ---- every refusal says what is true and what to run
    def ask(self, operation, repo):
        """One operation as a session would call it, wherever the run in the way came from."""
        payload = {'init': {'plan': NEW, 'scope': 'plan', 'source': 'owner: go'},
                   'finish': {'evidence': 'Completed'}}.get(operation)
        cmd = [sys.executable, str(SCRIPT), operation, '--repo', str(repo)]
        if payload:
            cmd += ['--expected-revision', '0', '--operation-id', 'sweep-'+operation]
        out = subprocess.run(cmd, input=json.dumps(payload or {}), capture_output=True, text=True, timeout=10)
        self.assertNotIn('Traceback', out.stderr)
        return json.loads(out.stdout)

    def command_of(self, message):
        """The one `run:` line, once its plan-state.py call has parsed."""
        lines = [l for l in message.splitlines() if l.startswith('run: ')]
        self.assertEqual((len(lines), message.splitlines()[-1:]), (1, lines), message)
        command = lines[0].removeprefix('run: ')
        words = shlex.split(command.rsplit('python3 ', 1)[1])
        self.assertEqual(Path(words[0]).name, 'plan-state.py')
        parsed = subprocess.run([sys.executable, '-c', PARSE_ONLY, *words], capture_output=True, text=True, timeout=10)
        self.assertEqual((parsed.returncode, parsed.stdout), (0, 'PARSED\n'), command+parsed.stderr)
        if ' | ' in command:
            printed = shlex.split(command.rsplit(' | python3 ', 1)[0].rsplit("printf ", 1)[1])
            self.assertEqual((printed[0], type(json.loads(printed[1]))), ('%s\\n', dict))
        return command

    def paste(self, command):
        return subprocess.run(['bash', '-c', command], cwd=self.temp.name, capture_output=True, text=True, timeout=20)

    def filled(self, command):
        return re.sub(r'<([^<>]*)>', r'\1', command)

    def says(self, *facts, repo=None, asked=('init', 'show', 'finish', 'release')):
        """Each operation answers, and each refusal holds the facts and a command."""
        refusals = 0
        for operation in asked:
            with self.subTest(case=self.id().rsplit('.', 1)[1], operation=operation):
                answer = self.ask(operation, repo or self.repo)
                self.assertIn(answer['status'], ('conflict', 'state_error'))
                for fact in facts:
                    self.assertIn(fact, answer['message'])
                self.command_of(answer['message'])
                refusals += 1
        self.assertEqual(refusals, len(asked))

    def obey(self, repo=None):
        """Run what `init`'s refusal names, its placeholders filled; then the next plan starts.
        With a placeholder left in, it changes nothing."""
        repo = repo or self.repo
        command = self.command_of(self.ask('init', repo)['message'])
        if '<' in command:
            state = repo/'.claude/plan-progress.json'
            before = state.read_bytes()
            self.assertIn('fill in ', json.loads(self.paste(command).stdout)['message'])
            self.assertEqual(state.read_bytes(), before)
            command = self.command_of(self.ask('init', repo)['message'])     # its git part has run
        done = self.paste(self.filled(command))
        self.assertEqual(done.returncode, 0, command+done.stdout+done.stderr)
        self.assertEqual(self.ask('init', repo)['status'], 'ok')

    def test_says_b1_a_pointer_with_no_state_file(self):
        self.start(OLD)
        (self.repo/'.claude/plan-progress.json').unlink()
        self.says('plan is not on record', self.branch, 'state file is gone', '.claude/plan-progress.json',
                  self.pointers()[0].name, asked=('init', 'show', 'finish'))
        self.obey()

    def test_says_b3_a_run_whose_branch_is_gone(self):
        self.git('switch', '-qc', 'fix/review')
        self.start(OLD)
        self.git('switch', '-q', self.branch)
        self.git('branch', '-q', '-D', 'fix/review')
        self.says(OLD, 'fix/review', 'working', '.claude/plan-progress.json', asked=('init', 'show', 'finish'))
        self.obey()

    def test_says_b4_a_pointer_from_another_branch(self):
        self.git('switch', '-qc', 'feat/migration')
        self.start(OLD)
        (self.repo/'.claude/plan-progress.json').unlink()
        self.git('switch', '-qc', 'cleanup')
        self.says('plan is not on record', 'feat/migration', 'state file is gone', asked=('init', 'show', 'finish'))
        self.obey()

    def test_says_b5_a_legacy_display_file(self):
        (self.repo/'.claude').mkdir()
        (self.repo/'.claude/plan-progress.json').write_text(json.dumps(LEGACY))
        self.says(LEGACY['plan'], 'branch', 'handoff', '.claude/plan-progress.json', asked=('init', 'show', 'finish'))
        self.obey()

    def test_says_a_live_run_on_this_branch(self):
        self.start(OLD)
        self.says(OLD, self.branch, 'working', '.claude/plan-progress.json', asked=('init', 'release'))
        self.obey()

    def test_says_a_live_run_on_another_branch(self):
        self.git('switch', '-qc', 'fix/review')
        self.start(OLD)
        self.git('switch', '-q', self.branch)
        self.says(OLD, 'fix/review', 'working', '.claude/plan-progress.json')
        self.obey()

    def test_says_a_live_run_from_a_detached_head(self):
        self.start(OLD)
        self.git('switch', '-q', '--detach')
        self.says(OLD, self.branch, 'working', asked=('show',))
        self.says('detached HEAD', OLD, self.branch, 'working', asked=('init', 'finish'))
        self.assertIn('fill in ', json.loads(self.paste(self.command_of(self.ask('init', self.repo)['message'])).stdout)['message'])
        self.assertEqual(self.git('symbolic-ref', '--short', 'HEAD'), self.branch)      # its git part has run

    def test_says_a_run_with_no_live_work_from_a_detached_head(self):
        self.start(OLD)
        self.cancel()
        self.git('switch', '-q', '--detach')
        for operation in ('init', 'finish'):
            message = self.ask(operation, self.repo)['message']
            self.assertIn('switch to a branch first', message)
            self.assertNotIn('\nrun: ', message)    # `init` from here would only meet this again

    def test_says_every_held_run(self):
        self.start(OLD)
        for disposition, extra in (('waiting_external', {}), ('awaiting_owner_decision', {}),
                                   ('handoff', {'reason': 'rule context', 'handoff_id': HID})):
            self.hold(disposition, **extra)
            self.says(OLD, self.branch, disposition, 'waits on: an answer', '`finish`', asked=('init', 'release'))
            done = self.paste(self.filled(self.command_of(self.ask('init', self.repo)['message'])))
            self.assertEqual((json.loads(done.stdout)['operation'], self.state()['disposition']), ('set-blocker', 'working'))
            self.rev = self.state()['revision']
        self.obey()

    def test_b6_a_failed_handoff_whose_branch_is_gone_or_renamed(self):
        for change, named in ((('branch', '-m', 'fix/review', 'renamed'), 'branch -m renamed fix/review'),
                              (('branch', '-D', 'renamed'), ' release ')):
            with self.subTest(change=change):
                if change[1] == '-m':
                    self.git('switch', '-qc', 'fix/review')
                    self.handed_off(self.outcome('HANDOFF_FAILED', failure_code='cwd-mismatch'))
                    self.git('switch', '-q', self.branch)
                else:
                    self.git('branch', '-m', 'fix/review', 'renamed')
                self.git(*change)
                command = self.command_of(self.start(OLD, status='conflict')['message'])
                self.assertIn(named, command)
                self.paste(command)
                self.assertEqual(self.git('branch', '--list', 'fix/review', 'renamed').strip(),
                                 'fix/review' if change[1] == '-m' else '')
        self.assertEqual(self.start(OLD)['status'], 'ok')

    def test_says_a_run_that_init_would_start_over(self):
        self.left_on('fix/review')
        self.cancel()
        self.git('switch', '-q', self.branch)
        self.says(OLD, 'fix/review', 'cancelled by the owner', '`init` starts', asked=('show', 'finish', 'release'))
        done = self.paste(self.filled(self.command_of(self.ask('show', self.repo)['message'])))
        self.assertEqual(json.loads(done.stdout)['operation'], 'init', done.stdout)

    def test_says_a_recovered_run_waits_for_the_owner(self):
        self.start(OLD)
        owner, state = plan_state.owner_of(self.repo), self.state()
        state['recovery'] = {'resolution': None}
        command = self.command_of(plan_state.next_step(owner, state))
        self.assertIn(' resolve-recovery ', command)
        self.assertIn('fill in ', json.loads(self.paste(command).stdout)['message'])

    def test_a_run_that_saved_an_example_before_the_check_is_still_read(self):
        gate = {'id': 'g', 'repair_revision': 'a', 'checks': ['t']}
        self.start(OLD)
        self.call('transition', {'phase': 'gate', 'gate': gate})
        self.call('begin-round', {'gate_id': 'g'})
        with mock.patch.object(plan_state, 'filled', lambda payload: None):
            saved = plan_state.result(self.repo, 'record-verification', {'gate_id': 'g', 'repair_revision': 'a',
                'evidence': '<what ran, and its result>', 'checks': {'t': 'passed'}}, self.rev, 'old')
        self.assertEqual((saved['status'], self.state()['rounds']['active']['number']), ('ok', 1))
        self.rev = saved['revision']
        self.call('complete-round', {'gate_id': 'g'})

    def test_says_a_renamed_branch(self):
        self.git('switch', '-qc', 'fix/review')
        self.start(OLD)
        self.git('branch', '-m', 'fix/review', 'fix/reviewed')
        self.says(OLD, 'fix/review', 'fix/reviewed', 'working')
        command = self.command_of(self.ask('init', self.repo)['message'])
        subprocess.run(['bash', '-c', command], check=True, capture_output=True, timeout=20)
        self.assertEqual(self.state()['plan'], OLD)

    def test_says_an_open_repair_round(self):
        self.start(OLD)
        self.call('transition', {'phase': 'gate', 'gate': {'id': "stage 1's", 'repair_revision': 'a', 'checks': ['t']}})
        self.call('begin-round', {'gate_id': "stage 1's"})
        self.says(OLD, self.branch, 'repairing', 'round 1', asked=('init', 'release'))
        answer = self.call('finish', {'evidence': 'Completed'}, status='conflict')
        for message in (answer['message'], self.ask('init', self.repo)['message']):
            self.assertIn(' record-verification ', self.command_of(message))    # nothing is verified yet
        self.call('record-verification', {'gate_id': "stage 1's", 'repair_revision': 'a', 'evidence': 'ran',
                                          'checks': {'t': 'passed'}})
        command = self.command_of(self.ask('init', self.repo)['message'])
        self.assertIn(' complete-round ', command)
        (self.repo/'later.txt').write_text('a change after the checks ran')
        self.assertIn(' record-verification ', self.command_of(self.ask('init', self.repo)['message']))
        (self.repo/'later.txt').unlink()
        subprocess.run(['bash', '-c', command], check=True, capture_output=True, timeout=20)
        self.obey()

    def test_says_a_finished_run(self):
        self.start(OLD)
        self.finish()
        self.says(OLD, self.branch, 'complete', asked=('release',))
        self.assertIn(' init ', self.command_of(self.call('finish', {'evidence': 'again'}, status='conflict')['message']))

    def test_says_a_state_file_copied_from_another_worktree(self):
        tree = self.worktree('sweep')
        self.start(OLD, tree)
        (self.repo/'.claude').mkdir(exist_ok=True)
        (self.repo/'.claude/plan-progress.json').write_bytes((tree/'.claude/plan-progress.json').read_bytes())
        (self.repo/'.claude/plan-progress.json').chmod(0o600)
        original = (tree/'.claude/plan-progress.json').read_bytes()
        self.says(OLD, 'sweep', 'working', str(tree), 'copy', asked=('init', 'show', 'finish'))
        self.obey()
        self.assertEqual((tree/'.claude/plan-progress.json').read_bytes(), original)
        self.assertEqual(self.ask('show', tree)['state']['plan'], OLD)

    def test_a_copied_state_file_outlives_the_run_it_was_copied_from(self):
        """`cp -a` of a repository brings its state file along; the original then moves on."""
        self.start(OLD)
        copy = self.repo.with_name('copy')
        shutil.copytree(self.repo, copy)
        self.says(OLD, 'copy', repo=copy, asked=('init', 'show', 'finish'))
        self.finish()
        self.says(OLD, 'copy', repo=copy, asked=('init', 'show', 'finish'))
        self.start(NEW)                             # the original's run is in its archive now
        self.says(OLD, 'copy', repo=copy, asked=('init', 'show', 'finish'))
        self.obey(copy)
        self.assertEqual(self.state()['plan'], NEW)

    def test_one_folder_under_two_paths_is_no_copy(self):
        """A bind mount: the state file at the other path is this one. Removing it would end live work."""
        self.start(OLD)
        seen = self.repo.with_name('mounted')
        shutil.copytree(self.repo, seen)            # stands in for the mount; the patches say it is one
        lexists = os.path.lexists
        for name, patch in (
                ('the same inode', mock.patch.object(plan_state.os.path, 'samefile', lambda a, b: True)),
                ('a file made here shows there', mock.patch.object(plan_state.os.path, 'lexists',
                    lambda p: '.plan-state-probe-' in str(p) or lexists(p)))):
            with self.subTest(name), patch:
                before = (seen/'.claude/plan-progress.json').read_bytes()
                answer = plan_state.result(str(seen), 'release', {})
                self.assertEqual(answer['status'], 'conflict', answer)
                self.assertIn('the same folder', answer['message'])
                self.assertIn(f'show --repo {self.repo}', self.command_of(answer['message']))
                self.assertEqual((seen/'.claude/plan-progress.json').read_bytes(), before)
                self.assertEqual([p for p in (seen/'.claude').iterdir() if 'probe' in p.name], [])
        self.assertEqual(self.release(seen)['status'], 'ok')        # with no patch it is a copy

    @unittest.skipUnless(BIND, 'needs bwrap, which can bind a folder without root')
    def test_a_real_bind_mount_is_no_copy(self):
        self.start(OLD)
        seen = self.repo.with_name('mounted')
        seen.mkdir()
        before = (self.repo/'.claude/plan-progress.json').read_bytes()
        for operation in ('show', 'release'):
            out = subprocess.run([*BIND, '--bind', str(self.repo), str(seen), sys.executable, str(SCRIPT), operation,
                                  '--repo', str(seen)], stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=20)
            self.assertIn('the same folder', json.loads(out.stdout)['message'], out.stderr)
        self.assertEqual((self.repo/'.claude/plan-progress.json').read_bytes(), before)

    def test_a_foreign_run_with_no_trace_in_its_folder_is_not_a_copy(self):
        tree = self.worktree('sweep')
        self.start(OLD, tree)
        (self.repo/'.claude').mkdir(exist_ok=True)
        shutil.move(tree/'.claude/plan-progress.json', self.repo/'.claude/plan-progress.json')
        self.says(OLD, 'sweep', 'belongs to the worktree')
        self.assertIn(f'show --repo {tree}', self.command_of(self.ask('init', self.repo)['message']))

    def test_a_parked_run_seen_under_another_path_is_not_offered_for_release(self):
        """A run that waits is silent for days, so silence says nothing about it."""
        for disposition, extra in (('waiting_external', {}), ('awaiting_owner_decision', {}),
                                   ('handoff', {'reason': 'rule context', 'handoff_id': HID})):
            with self.subTest(disposition=disposition):
                self.setUp()
                self.start(OLD)
                self.hold(disposition, **extra)
                seen = self.repo.with_name('workspace')
                self.repo.rename(seen)
                self.aged(seen, 24*9)
                before = (seen/'.claude/plan-progress.json').read_bytes()
                self.says(OLD, disposition, 'not visible here', '`release`', repo=seen, asked=('init', 'show', 'finish'))
                command = self.command_of(self.ask('init', seen)['message'])
                self.assertNotIn(' release ', command)
                self.paste(command)
                self.assertEqual((seen/'.claude/plan-progress.json').read_bytes(), before)
                self.assertEqual(self.release(seen)['status'], 'ok')       # the owner's word, not the script's

    def test_a_reader_whose_file_is_replaced_under_it_reads_the_old_one(self):
        """A read outside the lock: another writer swaps the file between open and check."""
        self.start(OLD)
        path, real, swapped = self.repo/'.claude/plan-progress.json', os.fstat, []

        def fstat(fd):
            if not swapped and os.path.samestat(real(fd), os.stat(path)):
                swapped.append(fd)
                shutil.copy2(path, path.with_name('next'))
                os.replace(path.with_name('next'), path)
            return real(fd)
        with mock.patch.object(plan_state.os, 'fstat', fstat):
            answer = plan_state.result(str(self.repo), 'show', {})
        self.assertEqual((len(swapped), answer['status']), (1, 'ok'), answer)
        os.link(path, path.with_name('second-name'))        # still refused: two names, one file
        self.assertEqual(plan_state.result(str(self.repo), 'show', {})['status'], 'state_error')

    def test_says_another_runs_pointer(self):
        self.start(OLD)
        plan_state.publish_pointer(plan_state.owner_of(self.repo), '0'*8+'-0000-4000-8000-'+'0'*12)
        self.says(OLD, self.branch, 'working', self.pointers()[0].name, asked=('init', 'show', 'finish'))

    def test_a_folder_with_no_run_says_so(self):
        empty = Path(self.temp.name)/'empty'
        empty.mkdir()
        for operation in ('init', 'show', 'finish', 'release'):
            self.assertIn('no run in this folder', self.ask(operation, empty)['message'])
        for operation in ('show', 'release'):
            answer = self.ask(operation, self.repo)
            self.assertEqual(answer['status'], 'no_active_plan')
            self.assertIn('no run in this folder', answer['message'])
        self.assertIn('no run in this folder', self.call('finish', {'evidence': 'x'}, status='state_error')['message'])

    @unittest.skipIf(os.getuid() == 0, 'root writes to a read-only folder')
    def test_a_folder_that_cannot_be_written_is_named(self):
        self.start(OLD)
        folder = self.repo/'.claude'
        folder.chmod(0o555)
        self.addCleanup(folder.chmod, 0o700)
        message = self.call('transition', {'phase': 'task'}, status='state_error')['message']
        self.assertIn(f'OSError EACCES {folder.resolve()}/', message)
        (folder/'plan-state.lock').chmod(0)
        self.assertIn(f'OSError EACCES {folder.resolve()}/plan-state.lock', self.release(code=3)['message'])


if __name__ == '__main__':
    unittest.main(verbosity=2)
