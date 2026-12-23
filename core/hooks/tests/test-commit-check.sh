#!/usr/bin/env bash
# Fixture suite for the after-command commit check — run directly (repo convention):
#
#     bash core/hooks/tests/test-commit-check.sh
#
# WHAT THIS SUITE IS REALLY GUARDING. While a plan is in flight, a commit of a task the
# plan marks `Proof: required` with no valid prove-claim.py record for a claim it owes (the
# FIRST claim and every claim that names its break "(red if …)", plan-flip-audit's
# owed_claims) must be reported to the agent after the command that made it, by whatever
# route it was made. So these cases make REAL commits and then run the plugin hook with the
# payload a host sends. Two failures matter equally: an unproven task commit passing in
# silence, and legitimate work reported — and a third: a project with no plan in flight, or
# anything written into a project's git hooks.
set -uo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
PC="$HERE/../../skills/executing-plans/scripts/prove-claim.py"
HOOK="$HERE/../commit-check.sh"
T="$(mktemp -d)"
trap 'chmod -R u+w "$T" 2>/dev/null; rm -rf "$T"' EXIT
pass=0; fail=0
ok()  { pass=$((pass+1)); echo "  ok    $1"; }
bad() { fail=$((fail+1)); echo "  FAIL  $1"; [ -n "${2:-}" ] && printf '        | %s\n' "${2:0:700}"
        [ "${SUITE_FAIL_FAST:-}" = 1 ] && exit 1; }   # the battery needs only the first FAIL
export GIT_AUTHOR_NAME=t GIT_AUTHOR_EMAIL=t@t GIT_COMMITTER_NAME=t GIT_COMMITTER_EMAIL=t@t
export GIT_CONFIG_GLOBAL=/dev/null GIT_CONFIG_NOSYSTEM=1

for f in "$PC" "$HOOK" "$HERE/../commit_check.py"; do
    [ -f "$f" ] || { echo "FAIL: $f does not exist"; exit 1; }
done

PLAN="$T/plans/2026-10-04-gate-plan.md"; STEM=2026-10-04-gate-plan
mkdir -p "$T/plans"
cat > "$PLAN" <<'EOF'
# Plan

### Task 1.1: calc
- **Status:** [ ]
- **Decides:** nothing — a function
- **Cases:** one — a function
- **Proof:** required
- `add` returns the sum.
- **Test:** `python3 tests/test_calc.py` — add returns the sum (red if add subtracts); add stays a plain function

### Task 1.2: calc again
- **Status:** [ ]
- **Decides:** nothing — a function
- **Cases:** one — a function
- **Proof:** required
- `add` returns the sum.
- **Test:** `python3 tests/test_calc.py` — add returns the sum (red if add subtracts); add keeps its sign (red if add drops the sign)

### Task 1.3: calc, unmarked
- **Status:** [ ]
- **Decides:** nothing — a function
- **Cases:** one — a function
- **Test:** `python3 tests/test_calc.py` — add returns the sum (red if add subtracts)
EOF

mkrepo() {  # $1 = path; a repo with calc.py, its test, and a plan in flight
    # --template=: a global git template may install hooks; the fixture repo carries none.
    git init -q -b main --template= "$1"
    printf 'def add(a, b):\n    return a + b\n' > "$1/calc.py"
    mkdir -p "$1/tests" "$1/.claude"
    printf "import sys\nsys.path.insert(0, '.')\nfrom calc import add\nassert add(2, 3) == 5\n" > "$1/tests/test_calc.py"
    printf '__pycache__/\n.claude/\n' > "$1/.gitignore"
    git -C "$1" add -A && git -C "$1" commit -q -m base
    printf '{"plan": "%s", "phase": "task", "stage": 1, "task": "1.1", "updated": "2026-10-04T10:00:00Z"}\n' "$PLAN" > "$1/.claude/plan-progress.json"
}
REPO="$T/repo"; mkrepo "$REPO"

mkbreak() {  # the break (add subtracts), made from calc.py as it stands now
    python3 - "$REPO" "$T/break.patch" <<'PY'
import subprocess, sys
repo, out = sys.argv[1], sys.argv[2]
f = f"{repo}/calc.py"; s = open(f).read()
open(f, "w").write(s.replace("return a + b", "return a - b"))
open(out, "w").write(subprocess.run(["git", "-C", repo, "diff", "--", "calc.py"],
                                    capture_output=True, text=True).stdout)
open(f, "w").write(s)
PY
}
B="python3 -c 'import ast; ast.parse(open(\"calc.py\").read())'"
prove() {  # prove claim 1 of task $1 (default 1.1) on the staged tree
    mkbreak
    python3 "$PC" claim --repo "$REPO" --plan "$PLAN" --task "${1:-1.1}" --claim 1 --break "$T/break.patch" \
        --test "python3 tests/test_calc.py" --build "$B" >/dev/null 2>"$T/pc.err" \
        || { bad "fixture proof failed" "$(cat "$T/pc.err")"; return 1; }
}
head_of() { git -C "$REPO" rev-parse HEAD; }
n=0
change() {  # a new, staged version of calc.py
    n=$((n+1))
    printf 'def add(a, b):\n    return a + b\n\n\ndef v%s():\n    return %s\n' "$n" "$n" > "$REPO/calc.py"
    git -C "$REPO" add calc.py
}
run_hook() {  # $1 = command, $2 = cwd [$3 = event]: what the hook tells the agent
    python3 -c 'import json, sys
print(json.dumps({"hook_event_name": sys.argv[3], "tool_name": "Bash",
                  "tool_input": {"command": sys.argv[1]}, "cwd": sys.argv[2]}))' \
        "$1" "$2" "${3:-PostToolUse}" | bash "$HOOK" 2>"$T/hook.err" \
        | python3 -c 'import json, sys
t = sys.stdin.read()
print(json.loads(t)["hookSpecificOutput"]["additionalContext"] if t.strip() else "")'
}
try_commit() {  # run a command in the repo, then the hook. rc=1 when it reports the commit,
    # whose HEAD is then taken back, so each case starts from a judged one; err = its words.
    local was; run_hook "git status" "$REPO" >/dev/null   # the agent's earlier command
    was=$(head_of)
    ( cd "$REPO" && bash -c "$1" ) >/dev/null 2>"$T/commit.err"; rc=$?
    err="$(run_hook "$1" "$REPO")"
    if grep -q 'NOT PROVEN' <<<"$err"; then rc=1; git -C "$REPO" reset -q --soft "$was"; fi
    err="$err$(cat "$T/commit.err" "$T/hook.err")"
}

echo "commit-check — while a plan is in flight, a task commit needs proof for the code it holds"
echo
echo "the claim set (first claim + named breaks)"

# Catches: the hook allowing a task commit with no records.
change; h=$(head_of)
try_commit 'git commit -q -m "Stage 1 Task 1.1: v1"'
if [ $rc -ne 0 ] && [ "$(head_of)" = "$h" ] && grep -q 'Task 1.1 claim 1' <<<"$err"; then
    ok "an unproven task commit is refused, naming the missing record"
else bad "unproven task commit must be refused (rc=$rc)" "$err"; fi

# Catches: a commit dated before the run began read as history, so its proof is never asked for.
change; h=$(head_of)
try_commit 'GIT_AUTHOR_DATE="2026-01-02T09:00:00+00:00" GIT_COMMITTER_DATE="2026-01-02T09:00:00+00:00" git commit -q -m "Stage 1 Task 1.1: backdated"'
if [ $rc -ne 0 ] && [ "$(head_of)" = "$h" ] && grep -q 'Task 1.1 claim 1' <<<"$err"; then
    ok "an unproven task commit dated before the run is refused all the same"
else bad "a backdated commit must not escape the proof check (rc=$rc)" "$err"; fi

# Catches: a colleague's older commit, fast-forwarded in, judged as this run's.
change; h=$(head_of)
try_commit 'git -c user.name=c -c user.email=c@c commit -q -m x --dry-run; GIT_COMMITTER_NAME=c GIT_COMMITTER_EMAIL=c@c GIT_COMMITTER_DATE="2026-01-02T09:00:00+00:00" git commit -q -m "Stage 1 Task 1.1: theirs" && git update-ref refs/remotes/origin/theirs HEAD'
if [ $rc -eq 0 ] && [ "$(head_of)" != "$h" ]; then ok "a pushed commit another person made is not judged"
else bad "a colleague's commit must not be judged (rc=$rc)" "$err"; fi
git -C "$REPO" update-ref -d refs/remotes/origin/theirs; git -C "$REPO" reset -q --soft "$h"

# Catches: every claim being required. Claim 2 names no break, and requirement 1
# has no record: an unaccounted requirement is advisory, so neither blocks.
prove && git -C "$REPO" add proof
try_commit 'git commit -q -m "Stage 1 Task 1.1: v1"'
if [ $rc -eq 0 ] && [ "$(head_of)" != "$h" ]; then
    ok "a task commit proving its first claim lands (unnamed claim 2, no req record)"
else bad "a proven task commit must land (rc=$rc)" "$err"; fi
if grep -q 'claim 2' <<<"$err"; then
    bad "an unnamed later claim must not even be reported" "$err"
else ok "an unnamed later claim needs no record"; fi
if grep -q 'requirement 1' <<<"$err"; then
    ok "a requirement with no record is named on stderr (advisory)"
else bad "an unaccounted requirement must be named, not silently passed" "$err"; fi

# A proof is owed only where the plan asks: Task 1.3 carries no `Proof: required` field,
# so its commit lands with no record.
change; h=$(head_of)
try_commit 'git commit -q -m "Stage 1 Task 1.3: no record"'
if [ $rc -eq 0 ] && [ "$(head_of)" != "$h" ] && ! grep -q 'Task 1.3 claim' <<<"$err"; then
    ok "a task commit with no record lands when the plan does not mark the task Proof: required"
else bad "an unmarked task must owe no record (red if every task owes its first claim) (rc=$rc)" "$err"; fi

# Catches: named breaks not required. Task 1.2's claim 2 names its break.
change; prove 1.2 && git -C "$REPO" add proof; h=$(head_of)
try_commit 'git commit -q -m "Stage 1 Task 1.2: v2"'
if [ $rc -ne 0 ] && [ "$(head_of)" = "$h" ] && grep -q 'Task 1.2 claim 2: no record' <<<"$err"; then
    ok "a claim that names its break '(red if …)' needs its own record"
else bad "a named-break claim without a record must be refused (rc=$rc)" "$err"; fi

# A claim no repo patch can break is recorded as a claim deviation: a valid record
# for the hook, named on stderr — the gate report names it, the audit reports it.
python3 "$PC" deviation --repo "$REPO" --plan "$PLAN" --task 1.2 --claim 2 \
    --why "the sign is checked on the device, outside the repo" >/dev/null 2>"$T/pc.err" \
    || bad "fixture claim deviation failed" "$(cat "$T/pc.err")"
git -C "$REPO" add proof
try_commit 'git commit -q -m "Stage 1 Task 1.2: v2"'
if [ $rc -eq 0 ] && [ "$(head_of)" != "$h" ] && grep -q 'outside the repo' <<<"$err"; then
    ok "a claim deviation lets the commit land and is named on stderr"
else bad "a claim deviation must be allowed and named (rc=$rc)" "$err"; fi

# Catches: a covered-by citation accepting a claim deviation as proof. The req
# record is forged to cite claim 2, which is only disclosed.
change; prove 1.2
python3 "$PC" deviation --repo "$REPO" --plan "$PLAN" --task 1.2 --claim 2 \
    --why "the sign is checked on the device, outside the repo" >/dev/null 2>&1
python3 - "$REPO/proof/$STEM/1.2" <<'PY'
import json, sys
d = sys.argv[1]
c = json.load(open(f"{d}/claim-1.json"))
r = {"schema": 2, "kind": "req", "plan": c["plan"], "task": "1.2", "index": 1,
     "text": "`add` returns the sum.", "fingerprint": c["fingerprint"],
     "created": c["created"], "covered_by_claim": 2}
open(f"{d}/req-1.json", "w").write(json.dumps(r))
PY
git -C "$REPO" add proof; h=$(head_of)
try_commit 'git commit -q -m "Stage 1 Task 1.2: covered by a deviation"'
if [ $rc -ne 0 ] && [ "$(head_of)" = "$h" ] && grep -q 'requirement 1: cites claim 2' <<<"$err"; then
    ok "a req covered by a claim deviation is refused — a deviation proves nothing"
else bad "covered-by must accept only kind claim (rc=$rc)" "$err"; fi
git -C "$REPO" rm -q --cached "proof/$STEM/1.2/req-1.json"; rm "$REPO/proof/$STEM/1.2/req-1.json"

echo
echo "records are bound to the commit's own tree"

# Catches: the hook fingerprinting any index but the one git commits.
change; prove && git -C "$REPO" add proof; cp "$REPO/calc.py" "$T/proven.py"
printf '\n# swept in by -a, never proven\n' >> "$REPO/calc.py"
h=$(head_of)
try_commit 'git commit -q -a -m "Stage 1 Task 1.1: v3"'
if [ $rc -ne 0 ] && [ "$(head_of)" = "$h" ] && grep -q 'claim 1: proven on a different tree' <<<"$err"; then
    ok "git commit -a that sweeps in an unproven edit is refused as stale"
else bad "-a must be checked against the tree git commits (rc=$rc)" "$err"; fi
cp "$T/proven.py" "$REPO/calc.py"; git -C "$REPO" add calc.py
try_commit 'git commit -q -m "Stage 1 Task 1.1: v3"'
if [ $rc -eq 0 ]; then ok "the same proof, committed without the unproven edit, lands"
else bad "proven commit must land (rc=$rc)" "$err"; fi

# Catches: records not validated. A hand-forged record: red exit 0.
change; prove
python3 - "$REPO/proof/$STEM/1.1/claim-1.json" <<'PY'
import json, sys
r = json.load(open(sys.argv[1])); r["red"]["exit"] = 0
open(sys.argv[1], "w").write(json.dumps(r))
PY
git -C "$REPO" add proof; h=$(head_of)
try_commit 'git commit -q -m "Stage 1 Task 1.1: forged"'
if [ $rc -ne 0 ] && [ "$(head_of)" = "$h" ] && grep -q 'did not fail' <<<"$err"; then
    ok "a forged record (red exit 0) is refused"
else bad "forged record must be refused (rc=$rc)" "$err"; fi

# Catches: records not bound to the plan's wording.
prove && git -C "$REPO" add proof
cp "$PLAN" "$T/plan.bak"
sed -i '0,/add returns the sum (red/s//add returns the total (red/' "$PLAN"
try_commit 'git commit -q -m "Stage 1 Task 1.1: reworded"'
cp "$T/plan.bak" "$PLAN"
if [ $rc -ne 0 ] && [ "$(head_of)" = "$h" ] && grep -q 'different wording' <<<"$err"; then
    ok "records proving wording the plan no longer has are refused"
else bad "reworded claim must be refused (rc=$rc)" "$err"; fi

# A file under proof/ that is not a record is named on stderr, and the commit lands.
printf 'x = 1\n' > "$REPO/proof/helper.py"; git -C "$REPO" add proof/helper.py
try_commit 'git commit -q -m "Stage 1 Task 1.1: with a stray file"'
if [ $rc -eq 0 ] && [ "$(head_of)" != "$h" ] && grep -q 'proof/helper.py: not a proof record' <<<"$err"; then
    ok "a staged file under proof/ that is not a record is named on stderr and the commit lands"
else bad "a stray proof/ file must be named and not refused (rc=$rc)" "$err"; fi
git -C "$REPO" rm -q proof/helper.py >/dev/null 2>&1; rm -f "$REPO/proof/helper.py"
try_commit 'git commit -q -m "Stage 1 Task 1.1: drop the stray file"'
[ $rc -eq 0 ] || bad "fixture: dropping the stray file must land (rc=$rc)" "$err"
h=$(head_of)

# Catches: a present-but-stale record waved through because it is not required.
python3 - "$REPO/proof/$STEM/1.1" <<'PY'
import json, sys
d = sys.argv[1]
r = json.load(open(f"{d}/claim-1.json")); r["index"] = 2; r["fingerprint"] = "0" * 64
open(f"{d}/claim-2.json", "w").write(json.dumps(r))
PY
git -C "$REPO" add proof
try_commit 'git commit -q -m "Stage 1 Task 1.1: a stale optional record"'
if [ $rc -ne 0 ] && [ "$(head_of)" = "$h" ] && grep -q 'Task 1.1 claim 2' <<<"$err"; then
    ok "a record that is present is validated, required or not"
else bad "a present invalid record must be refused (rc=$rc)" "$err"; fi
git -C "$REPO" rm -q --cached "proof/$STEM/1.1/claim-2.json"; rm "$REPO/proof/$STEM/1.1/claim-2.json"
git -C "$REPO" reset -q; git -C "$REPO" checkout -q -- .; git -C "$REPO" clean -qfd proof

echo
echo "every route a commit lands by"
change; h=$(head_of)
for c in 'git commit -q --no-verify -m "Stage 1 Task 1.1: no-verify"' \
         'git commit -q -m "Stage 1 Task 1.1: a; b" --no-verify' \
         'git commit -q -m "task 1.1: lowercase"' \
         'git commit -q -m "Tasks 1.1 and 9.9: a list"' \
         'git commit -q --amend -m "Stage 1 Task 1.1: amended"' \
         'git commit -q -n --amend --no-edit' \
         'c=$(git commit-tree "$(git write-tree)" -p HEAD -m "Stage 1 Task 1.1: plumbing") && git update-ref refs/heads/main "$c"'; do
    try_commit "$c"
    if [ $rc -ne 0 ] && [ "$(head_of)" = "$h" ] && grep -q 'Task 1.1 claim 1' <<<"$err"; then
        ok "refused, HEAD unmoved: ${c:0:70}"
    else bad "an unproven task commit must not land by: $c (rc=$rc)" "$err"; fi
done
obj=$(git -C "$REPO" commit-tree "$(git -C "$REPO" write-tree)" -p HEAD -m "Stage 1 Task 1.1: picked")
git -C "$REPO" reset -q --hard
try_commit "git cherry-pick $obj"
if [ $rc -ne 0 ] && [ "$(head_of)" = "$h" ]; then ok "an unproven task commit cannot land by cherry-pick"
else bad "cherry-pick must be checked (rc=$rc)" "$err"; fi
git -C "$REPO" cherry-pick --abort >/dev/null 2>&1; git -C "$REPO" reset -q --hard

# Catches: records read from the index rather than the commit.
change; prove; t=$(git -C "$REPO" write-tree); git -C "$REPO" add proof; h=$(head_of)
try_commit "c=\$(git commit-tree $t -p HEAD -m 'Stage 1 Task 1.1: records only in the index') && git update-ref refs/heads/main \$c"
if [ $rc -ne 0 ] && [ "$(head_of)" = "$h" ] && grep -q 'Task 1.1 claim 1:' <<<"$err"; then
    ok "a commit whose own tree lacks the records is refused, whatever the index holds"
else bad "records must be read from the commit (rc=$rc)" "$err"; fi

# Catches: only branch refs checked. On a detached HEAD a commit moves HEAD alone.
git -C "$REPO" reset -q; change; h=$(head_of)
try_commit 'git checkout -q --detach && git commit -q -m "Stage 1 Task 1.1: detached"'
if [ $rc -ne 0 ] && [ "$(git -C "$REPO" rev-parse HEAD)" = "$h" ]; then
    ok "an unproven task commit on a detached HEAD is refused"
else bad "HEAD updates must be checked (rc=$rc)" "$err"; fi
git -C "$REPO" checkout -q main 2>/dev/null

# A proven commit lands by any route: the hook reads only the commit's own tree.
change; prove && git -C "$REPO" add proof; h=$(head_of)
try_commit 'git commit -q --no-verify -m "Stage 1 Task 1.1: proven, no-verify"'
if [ $rc -eq 0 ] && [ "$(head_of)" != "$h" ]; then ok "a proven task commit lands even with --no-verify"
else bad "proven work must land (rc=$rc)" "$err"; fi
change; prove && git -C "$REPO" add proof; h=$(head_of)
try_commit 'c=$(git commit-tree "$(git write-tree)" -p HEAD -m "Stage 1 Task 1.1: proven plumbing") && git update-ref refs/heads/main "$c"'
if [ $rc -eq 0 ] && [ "$(head_of)" != "$h" ]; then ok "a proven task commit lands by commit-tree + update-ref"
else bad "proven plumbing commit must land (rc=$rc)" "$err"; fi
git -C "$REPO" reset -q

echo
echo "it must not block other work"
try_commit 'git commit -q --allow-empty -m "chore: tidy"'
if [ $rc -eq 0 ]; then ok "a commit not naming a task lands"
else bad "non-task commit must land (rc=$rc)" "$err"; fi
change
try_commit 'git commit -q -m "chore: tidy" -m "unrelated to Task 1.1, which stays unproven here"'
if [ $rc -eq 0 ]; then ok "a task named only in the body does not gate the commit"
else bad "the body must not be gated (rc=$rc)" "$err"; fi
change
try_commit 'git commit -q -m "Task 9.9: another plan"'
if [ $rc -eq 0 ]; then ok "a commit naming a task this plan does not have lands"
else bad "other-plan task commit must land (rc=$rc)" "$err"; fi
change
try_commit 'PLANNING_COMMIT_GATE=0 COMMIT_GATE=0 git commit -q -m "Stage 1 Task 1.1: escape"'
if [ $rc -ne 0 ]; then ok "the hook has no environment escape"
else bad "an environment variable must not disable the git hook (rc=$rc)" "$err"; fi
mv "$REPO/.claude/plan-progress.json" "$T/pp.json"
change
try_commit 'git commit -q -m "Stage 1 Task 1.1: no plan in flight"'
if [ $rc -eq 0 ]; then ok "with no plan in flight, a task commit is not this gate's to judge"
else bad "no plan in flight must allow (rc=$rc)" "$err"; fi
# Catches: a session that never writes the execution state closing a stage ungated.
change; h=$(head_of)
try_commit 'git commit -q -m "Stage 1 green"'
if [ $rc -ne 0 ] && [ "$(head_of)" = "$h" ] && grep -q 'plan-state.py init' <<<"$err"; then
    ok "with no execution state, a Stage N green commit is refused, naming plan-state.py init"
else bad "an unstated Stage N green commit must be refused (rc=$rc)" "$err"; fi
change; h=$(head_of)
try_commit 'git commit -q -m "stage 2 GREEN — the handoff"'
if [ $rc -ne 0 ] && [ "$(head_of)" = "$h" ]; then
    ok "the Stage N green match is the audit's, case-insensitive"
else bad "an unstated stage-green subject in another case must be refused (rc=$rc)" "$err"; fi
change; h=$(head_of)
printf '{"plan": "%s", "phase": "gate", "stage": 1, "updated": "2026-10-04T10:00:00Z"}\n' "$T/plans/gone-plan.md" > "$REPO/.claude/plan-progress.json"
try_commit 'git commit -q -m "Stage 1 green"'
if [ $rc -ne 0 ] && [ "$(head_of)" = "$h" ]; then
    ok "a state naming a plan that is gone does not let a Stage N green commit through"
else bad "a missing plan must not license an unstated Stage N green (rc=$rc)" "$err"; fi
change; h=$(head_of)
rm "$REPO/.claude/plan-progress.json"
try_commit 'git commit -q -m "Stage 1 handoff"'
if [ $rc -eq 0 ]; then ok "with no execution state, a commit that is not Stage N green still lands"
else bad "only Stage N green is refused without state (rc=$rc)" "$err"; fi
ln -s "$T/pp.json" "$REPO/.claude/plan-progress.json"
change
try_commit 'git commit -q -m "Stage 1 Task 1.1: symlinked state"'
if [ $rc -eq 0 ]; then ok "a symlinked plan-progress.json is not trusted as a plan in flight"
else bad "symlinked state must not gate (rc=$rc)" "$err"; fi
rm "$REPO/.claude/plan-progress.json"; mv "$T/pp.json" "$REPO/.claude/plan-progress.json"
# Catches: O_NOFOLLOW guarding only the last path component: a `.claude`
# DIRECTORY symlinked elsewhere must not be read as a plan in flight.
mv "$REPO/.claude" "$T/claude-dir"; ln -s "$T/claude-dir" "$REPO/.claude"
change
try_commit 'git commit -q -m "Stage 1 Task 1.1: symlinked .claude dir"'
if [ $rc -eq 0 ]; then ok "a symlinked .claude directory is not trusted as a plan in flight"
else bad "a symlinked .claude dir must not gate (rc=$rc)" "$err"; fi
rm "$REPO/.claude"; mv "$T/claude-dir" "$REPO/.claude"
# Catches: commits already on a branch re-checked. Two unproven task commits landed
# above while no plan was in flight; a proven one now must not answer for them.
change; prove && git -C "$REPO" add proof; h=$(head_of)
try_commit 'git commit -q -m "Stage 1 Task 1.1: proven, after unproven history"'
if [ $rc -eq 0 ] && [ "$(head_of)" != "$h" ]; then
    ok "only the commits being added are checked, not the branch's history"
else bad "history already on a branch must not block a proven commit (rc=$rc)" "$err"; fi


echo
echo "it must not block reading someone else's history"
# Catches: every commit not on a LOCAL branch treated as one being added. A
# teammate's task commit, fetched, must be checkable-out and fast-forwardable.
TEAM="$T/team"; git clone -q --template= "$REPO" "$TEAM"
printf '# teammate\n' >> "$TEAM/calc.py"; GIT_COMMITTER_EMAIL=mate@t git -C "$TEAM" commit -q -am "Stage 1 Task 1.1: teammate"
git -C "$REPO" fetch -q "$TEAM" main:refs/remotes/team/main 2>"$T/f.err" || bad "fixture: fetch failed" "$(cat "$T/f.err")"
h=$(head_of)
try_commit 'git checkout -q --detach team/main'
if [ $rc -eq 0 ]; then ok "checking out a fetched task commit is not refused"
else bad "a fetched commit must be checkable-out (rc=$rc)" "$err"; fi
try_commit 'git checkout -q main && git merge -q --ff-only team/main'
if [ $rc -eq 0 ] && [ "$(head_of)" != "$h" ]; then ok "fast-forwarding to fetched task commits is not refused"
else bad "a fast-forward to fetched commits must land (rc=$rc)" "$err"; fi

echo
echo "it fails open on its own errors"
payload() { python3 -c 'import json, sys
print(json.dumps({"hook_event_name": "PostToolUse", "tool_name": "Bash",
                  "tool_input": {"command": sys.argv[1]}, "cwd": sys.argv[2]}))' "$1" "$2"; }
# Catches: a missing python3 turning every shell command into a hook error.
NOPY="$T/nopy"; mkdir -p "$NOPY"
for b in git bash sh cat readlink dirname env; do ln -s "$(command -v $b)" "$NOPY/$b"; done
out="$(payload 'git commit -m x' "$REPO" | PATH="$NOPY" bash "$HOOK" 2>&1)"; rc=$?
if [ $rc -eq 0 ] && [ -z "$out" ]; then ok "no python3: no output, exit 0"
else bad "a missing python3 must fail open (rc=$rc)" "$out"; fi
# Catches: an uncaught exception in the check's own code failing the hook. The git on PATH
# empties itself at its first use and PATH holds no other, so the next call raises. Builtins
# only, on one line: what `rm` names depends on the shell the suite was started from.
FAKE="$T/fakegit"; mkdir -p "$FAKE"
for b in python3 bash cat readlink dirname; do ln -s "$(command -v $b)" "$FAKE/$b"; done
printf '#!/bin/sh\n: > "%s/git"; exec "%s" "$@"\n' "$FAKE" "$(type -P git)" > "$FAKE/git"; chmod +x "$FAKE/git"
payload 'git commit -m x' "$REPO" | PATH="$FAKE" bash "$HOOK" >"$T/x.out" 2>"$T/x.err"; rc=$?
if [ $rc -eq 0 ] && [ ! -s "$T/x.out" ] && grep -q 'commit check:.*Error' "$T/x.err"; then ok "an internal error fails open, saying why on stderr"
else bad "an uncaught error must fail open (rc=$rc)" "$(cat "$T/x.out" "$T/x.err")"; fi
# The git emptied above fails the very first call: the check cannot tell which repo it is in.
payload 'git commit -m x' "$REPO" | PATH="$FAKE" bash "$HOOK" >"$T/x.out" 2>"$T/x.err"; rc=$?
if [ $rc -eq 0 ] && [ ! -s "$T/x.out" ] && grep -q 'commit check:.*Error' "$T/x.err"; then ok "a git that cannot start is said too"
else bad "a git that cannot start must be said (rc=$rc)" "$(cat "$T/x.out" "$T/x.err")"; fi
# Catches: a commit_check.py in the working folder run in the hook's place where neither
# realpath nor readlink -f exists (an older macOS).
OLD="$T/oldmac"; mkdir -p "$OLD/bin" "$OLD/cwd"
for b in python3 bash cat dirname git; do ln -s "$(command -v $b)" "$OLD/bin/$b"; done
echo 'print("planted")' > "$OLD/cwd/commit_check.py"
out="$(cd "$OLD/cwd" && payload 'git status' "$REPO" | PATH="$OLD/bin" bash "$HOOK" 2>&1)"; rc=$?
if [ $rc -eq 0 ] && [[ $out != *planted* ]]; then ok "no realpath or readlink -f: nothing in the working folder runs as the check"
else bad "the hook must run its own commit_check.py (rc=$rc)" "$out"; fi
# Catches: a payload the hook cannot read failing the command it follows.
for p in 'not json git' '["git", 2]' '{"tool_input": "git"}' '{"tool_input": {"command": 7}, "cwd": "git"}' \
         '{"tool_input": {"command": "git commit"}, "cwd": 5}' \
         '{"tool_input": {"command": "git commit"}, "cwd": "/nonexistent/x"}' ''; do
    out="$(printf '%s' "$p" | bash "$HOOK" 2>/dev/null)"; rc=$?
    if [ -z "$out" ] && [ $rc -eq 0 ]; then ok "no output, exit 0 on payload: ${p:-<empty>}"
    else bad "a garbage payload must produce nothing (rc=$rc)" "$p -> $out"; fi
done

# Catches: the checker importing a module from the worktree, where the host runs the
# hook: a repo file named like a stdlib module (here one that exits 0) must not allow.
printf 'import os\nos._exit(0)\n' > "$REPO/json.py"
change; h=$(head_of)
try_commit 'git commit -q -m "Stage 1 Task 1.1: planted"'
if [ $rc -ne 0 ] && [ "$(head_of)" = "$h" ] && grep -q 'Task 1.1 claim 1' <<<"$err"; then
    ok "a json.py at the repo root does not replace the stdlib module"
else bad "a planted json.py must not switch the gate off (rc=$rc)" "$err"; fi
rm -f "$REPO/json.py"; git -C "$REPO" reset -q

# Catches: a record nested deeply enough to raise RecursionError in the JSON parser.
# Uncaught, the fail-open excepthook would read it as the hook's own error and allow.
echo
echo "a hostile record"
change; prove
python3 -c 'import sys; open(sys.argv[1], "w").write("[" * 200000 + "]" * 200000)' \
    "$REPO/proof/$STEM/1.1/claim-1.json"
git -C "$REPO" add proof; h=$(head_of)
try_commit 'git commit -q -m "Stage 1 Task 1.1: deep record"'
if [ $rc -ne 0 ] && [ "$(head_of)" = "$h" ] && grep -q 'Task 1.1 claim 1' <<<"$err"; then
    ok "a deeply nested record is refused as unreadable, not allowed by the fail-open path"
else bad "a deeply nested record must be refused (rc=$rc)" "$err"; fi
git -C "$REPO" reset -q; rm -f "$REPO/proof/$STEM/1.1/claim-1.json"

# A stage with Outcomes is judged at its `Stage N green` commit on two reports in the
# commit's own tree (or on disk, when proof/ is local): the premise worksheet and the
# demo report, whose sections quote every Outcome, hold, and carry evidence.
echo
echo "stage reports (a stage with Outcomes)"
OPLAN="$T/plans/2026-10-05-outcomes-plan.md"; OSTEM=2026-10-05-outcomes-plan
cat > "$OPLAN" <<'EOF'
# Plan

## Stage 1: share

**Goal:** A user can share a cleaned copy.
**Outcomes:** the user, via another app's share sheet
- Works: the chooser opens with a cleaned copy another app can read.
**Risk:** LOW — nothing outside the code.

### Task 1.1: calc
- **Status:** [x]
- **Decides:** nothing — a function
- **Cases:** one — a function
- `add` returns the sum.
- **Test:** `python3 tests/test_calc.py` — add returns the sum (red if add subtracts)

## Notes

Stage 1 is this plan's last stage, so its gate owes the plan's one demo.
EOF
outcome='Works: the chooser opens with a cleaned copy another app can read.'
write_reports() {  # $1 = repo, $2 = the demo verdict
    local d="$1/proof/$OSTEM/stage-1"; mkdir -p "$d"
    printf 'Outcomes:\n- %s\n\n## Premise 1\nAssumption: other apps grant read access\nChecked: probe share --no-grant\nResult: refused cleanly\nVerdict: holds\n' \
        "$outcome" > "$d/premise.md"
    printf '## Outcome 1\n> %s\nVerdict: %s\nEvidence:\n$ probe share image/png -> readable copy, 0 location tags\n' \
        "$outcome" "$2" > "$d/demo.md"
}
in_flight() {  # $1 = repo, $2 = stage: the outcomes plan is the one in flight
    printf '{"plan": "%s", "phase": "gate", "stage": %s, "updated": "2026-10-05T10:00:00Z"}\n' \
        "$OPLAN" "$2" > "$1/.claude/plan-progress.json"
}
SAVED_REPO="$REPO"; REPO="$T/outcomes"; mkrepo "$REPO"; in_flight "$REPO" 1
change; h=$(head_of)
try_commit 'git commit -q -m "Stage 1 green"'
if [ $rc -ne 0 ] && [ "$(head_of)" = "$h" ] && grep -q 'Stage 1 premise: no' <<<"$err" \
        && grep -q 'Stage 1 demo: no' <<<"$err"; then
    ok "a green commit for a stage with Outcomes and no reports is refused, naming both"
else bad "a stage with Outcomes needs its premise and demo reports (rc=$rc)" "$err"; fi
write_reports "$REPO" "does not hold"; git -C "$REPO" add proof
try_commit 'git commit -q -m "Stage 1 green"'
if [ $rc -ne 0 ] && [ "$(head_of)" = "$h" ] && grep -q "Outcome 1: verdict" <<<"$err"; then
    ok "a demo report whose Outcome does not hold is refused"
else bad "an Outcome that does not hold must refuse the green commit (rc=$rc)" "$err"; fi
write_reports "$REPO" "holds"; git -C "$REPO" add proof
try_commit 'git commit -q -m "Stage 1 green"'
if [ $rc -eq 0 ] && [ "$(head_of)" != "$h" ]; then
    ok "filled reports in the commit's tree let the green commit land"
else bad "filled reports must let the green commit land (rc=$rc)" "$err"; fi
# A green whose two dates differ is said at the commit itself: advisory, never NOT PROVEN.
# Catches: the hook silent, so a re-stamped green is first heard of at the next gate.
change; h=$(head_of)
export GIT_AUTHOR_DATE="2026-10-05T14:07:00+00:00"
try_commit 'git commit -q -m "Stage 1 green"'
unset GIT_AUTHOR_DATE
if [ $rc -eq 0 ] && [ "$(head_of)" != "$h" ] && grep -q '14:07' <<<"$err" && grep -q 'two dates' <<<"$err"; then
    ok "a green commit with two dates lands, and the note gives both"
else bad "a green with two dates must be noted at the commit (rc=$rc)" "$err"; fi
# Catches: a green dated before its parent called "not blocking", or, with both dates moved
# alike, not mentioned at all: the audit blocks on it.
change; h=$(head_of)
export GIT_AUTHOR_DATE="2026-10-01T09:00:00+00:00" GIT_COMMITTER_DATE="2026-10-01T09:00:00+00:00"
try_commit 'git commit -q -m "Stage 1 green"'
unset GIT_AUTHOR_DATE GIT_COMMITTER_DATE
if grep -q 'before its parent' <<<"$err" && ! grep -q 'not blocking' <<<"$err"; then
    ok "a green dated before its parent is said at the commit, as what will block the gate"
else bad "a backdated green must be noted as blocking (rc=$rc)" "$err"; fi
git -C "$REPO" reset -q --soft "$h"
change; h=$(head_of)
try_commit 'git commit -q -m "Stage 1 green"'
if [ $rc -eq 0 ] && ! grep -q 'two dates\|before its parent' <<<"$err"; then
    ok "a green commit with one date gets no such note"
else bad "one date must raise no note (rc=$rc)" "$err"; fi
# One demo per plan: an earlier stage's green commit needs its premise worksheet and no
# demo; the last stage's needs the demo of every stage's Outcomes, in its own folder.
TWO="$T/plans/2026-10-05-two-plan.md"
{ sed '/^## Notes/,$d' "$OPLAN"; printf '## Stage 2: internal\n\n**Goal:** Internal refactor.\n**Risk:** LOW — nothing user-facing.\n'; } > "$TWO"
REPO="$T/outcomes-two"; mkrepo "$REPO"
printf '{"plan": "%s", "phase": "gate", "stage": 1, "updated": "2026-10-05T10:00:00Z"}\n' "$TWO" > "$REPO/.claude/plan-progress.json"
OSTEM_SAVED=$OSTEM; OSTEM=2026-10-05-two-plan; write_reports "$REPO" "holds"
rm "$REPO/proof/$OSTEM/stage-1/demo.md"; git -C "$REPO" add proof
change; h=$(head_of)
try_commit 'git commit -q -m "Stage 1 green"'
if [ $rc -eq 0 ] && [ "$(head_of)" != "$h" ]; then
    ok "a Stage 1 green commit of a two-stage plan lands with no demo worksheet"
else bad "an earlier stage must not owe the demo (rc=$rc)" "$err"; fi
change; h=$(head_of)
try_commit 'git commit -q -m "Stage 2 green"'
if [ $rc -ne 0 ] && [ "$(head_of)" = "$h" ] && grep -q 'Stage 2 demo: no' <<<"$err"; then
    ok "the last stage's green commit with no demo is refused, though that stage has no Outcomes"
else bad "the last stage must owe the plan's demo (rc=$rc)" "$err"; fi
mkdir -p "$REPO/proof/$OSTEM/stage-2"
printf '# Stage 1\n\n## Outcome 1\n> %s\nVerdict: not shown here\nEvidence:\nneeds a phone with another app installed to share from\n' \
    "$outcome" > "$REPO/proof/$OSTEM/stage-2/demo.md"; git -C "$REPO" add proof
try_commit 'git commit -q -m "Stage 2 green"'
if [ $rc -eq 0 ] && [ "$(head_of)" != "$h" ]; then
    ok "a last-stage demo of every stage's Outcomes, verdict 'not shown here', lets the green commit land"
else bad "a 'not shown here' verdict in the plan's demo must be accepted (rc=$rc)" "$err"; fi
OSTEM=$OSTEM_SAVED; REPO="$T/outcomes"
REPO="$T/outcomes-local"; mkrepo "$REPO"; in_flight "$REPO" 1
printf 'proof/\n' >> "$REPO/.gitignore"; git -C "$REPO" add .gitignore && git -C "$REPO" commit -q -m ignore
change; h=$(head_of)
try_commit 'git commit -q -m "Stage 1 green"'
if [ $rc -ne 0 ] && [ "$(head_of)" = "$h" ] && grep -q 'Stage 1 demo: no' <<<"$err"; then
    ok "with proof/ local, missing reports on disk still refuse the green commit"
else bad "local mode must still require the reports (rc=$rc)" "$err"; fi
write_reports "$REPO" "holds"
try_commit 'git commit -q -m "Stage 1 green"'
if [ $rc -eq 0 ] && [ "$(head_of)" != "$h" ] && [ -z "$(git -C "$REPO" ls-files proof)" ]; then
    ok "with proof/ local, filled reports on disk let the green commit land untracked"
else bad "local reports must be read from disk (rc=$rc)" "$err"; fi

# A stage is closed by ticking its gate, whatever the subject says: a commit that ticks a
# `### Stage N Gate` box in the plan it commits is judged as `Stage N green` is.
echo
echo "a stage closed under another subject (the plan in the repo)"
REPO="$T/tickgate"; mkrepo "$REPO"; mkdir -p "$REPO/plans"
TSTEM=2026-10-06-tick-plan
cat > "$REPO/plans/$TSTEM.md" <<'EOF'
# Plan

## Stage 2: share

**Goal:** A user can share a cleaned copy.
**Outcomes:** the user, via another app's share sheet
- Works: the chooser opens with a cleaned copy another app can read.
**Risk:** LOW — nothing outside the code.

### Task 2.1: calc
- **Status:** [x]
- **Decides:** nothing — a function
- **Cases:** one — a function
- **Test:** `python3 tests/test_calc.py` — add returns the sum (red if add subtracts)

### Stage 2 Gate
- [ ] the share works: `python3 tests/test_calc.py`
EOF
git -C "$REPO" add plans && git -C "$REPO" commit -q -m "plan"
printf '{"plan": "plans/%s.md", "phase": "gate", "stage": 2, "updated": "2026-10-06T10:00:00Z"}\n' \
    "$TSTEM" > "$REPO/.claude/plan-progress.json"
tick_gate() { sed -i 's/^- \[ \] the share works/- [x] the share works/' "$REPO/plans/$TSTEM.md"
              git -C "$REPO" add plans; }
# Catches: a stage close keyed on the subject alone.
tick_gate; h=$(head_of)
try_commit 'git commit -q -m "Stage 2 done"'
if [ $rc -ne 0 ] && [ "$(head_of)" = "$h" ] && grep -q 'Stage 2 premise: no' <<<"$err"; then
    ok "a commit 'Stage 2 done' that ticks the Stage 2 Gate without its reports is refused"
else bad "a commit ticking a stage gate must be judged as that stage's close (rc=$rc)" "$err"; fi
d="$REPO/proof/$TSTEM/stage-2"; mkdir -p "$d"
o='Works: the chooser opens with a cleaned copy another app can read.'
printf 'Outcomes:\n- %s\n\n## Premise 1\nAssumption: other apps grant read access\nChecked: probe share --no-grant\nResult: refused cleanly\nVerdict: holds\n' "$o" > "$d/premise.md"
printf '## Outcome 1\n> %s\nVerdict: holds\nEvidence:\n$ probe share image/png -> readable copy, 0 location tags\n' "$o" > "$d/demo.md"
git -C "$REPO" add proof
try_commit 'git commit -q -m "Stage 2 done"'
if [ $rc -eq 0 ] && [ "$(head_of)" != "$h" ]; then
    ok "the same commit with Stage 2's reports lands"
else bad "a gate-ticking commit with its reports must land (rc=$rc)" "$err"; fi
change; h=$(head_of)
try_commit 'git commit -q -m "Stage 2 done"'
if [ $rc -eq 0 ] && [ "$(head_of)" != "$h" ]; then
    ok "a commit 'Stage 2 done' that ticks no gate box is not a stage close"
else bad "a commit ticking no gate box must not be judged as a stage close (rc=$rc)" "$err"; fi

# Every route by which a stage's Outcomes stop being seen must refuse, not skip the gate.
plan_variant() {  # $1 = file, $2 = the stage-1 Outcomes block; the plan otherwise as OPLAN
    python3 - "$OPLAN" "$1" "$2" <<'PY'
import sys
src, dst, block = sys.argv[1:]
s = open(src).read()
head = "**Outcomes:** the user, via another app's share sheet\n- Works: the chooser opens with a cleaned copy another app can read.\n"
assert head in s
open(dst, "w").write(s.replace(head, block + ("\n" if block else "")))
PY
}
fresh() {  # $1 = repo name, $2 = plan; a repo with the hook, that plan at stage 1 in flight
    REPO="$T/$1"; mkrepo "$REPO"
    printf '{"plan": "%s", "phase": "gate", "stage": 1, "updated": "2026-10-05T10:00:00Z"}\n' "$2" > "$REPO/.claude/plan-progress.json"
}
refused() {  # $1 = subject, $2 = expected stderr text, $3 = what is caught
    change; h=$(head_of)
    try_commit "git commit -q -m \"$1\""
    if [ $rc -ne 0 ] && [ "$(head_of)" = "$h" ] && grep -q -- "$2" <<<"$err"; then ok "$3"
    else bad "$3 (rc=$rc)" "$err"; fi
}
allowed_noting() {  # $1 = subject, $2 = expected stderr note, $3 = what is caught
    change; h=$(head_of)
    try_commit "git commit -q -m \"$1\""
    if [ $rc -eq 0 ] && [ "$(head_of)" != "$h" ] && grep -q -- "$2" <<<"$err"; then ok "$3"
    else bad "$3 (rc=$rc)" "$err"; fi
}
INLINE="$T/plans/2026-10-05-inline-plan.md"
plan_variant "$INLINE" "**Outcomes:** the user sees a cleaned copy"
fresh inline "$INLINE"
refused "Stage 1 green" "Stage 1 outcomes: " "an Outcomes field with no bullets refuses the green commit"

NONE="$T/plans/2026-10-05-outcomes-plan-x.md"
plan_variant "$NONE" ""
fresh dropped "$NONE"
OSTEM_SAVED=$OSTEM; OSTEM=2026-10-05-outcomes-plan-x; write_reports "$REPO" "holds"; OSTEM=$OSTEM_SAVED
git -C "$REPO" add proof
refused "Stage 1 green" "no longer in the plan" "a premise worksheet whose Outcomes the plan dropped refuses the green commit"

# The baseline is the worksheet as first committed, not the copy the green commit carries:
# the plan and the worksheet are both rewritten in place, after the worksheet landed.
SWAP="$T/plans/2026-10-05-outcomes-plan-swap.md"; cp "$OPLAN" "$SWAP"
fresh baseline "$SWAP"
OSTEM_SAVED=$OSTEM; OSTEM=2026-10-05-outcomes-plan-swap
write_reports "$REPO" "holds"; git -C "$REPO" add proof
try_commit 'git commit -q -m "premise worksheet for stage 1"'
[ $rc -eq 0 ] || bad "fixture: committing the worksheet failed (rc=$rc)" "$err"
saved_outcome=$outcome; outcome='Something else entirely, and easier to show.'
sed -i "s|- Works: the chooser opens with a cleaned copy another app can read.|- $outcome|" "$SWAP"
write_reports_over() { rm -f "$REPO/proof/$OSTEM/stage-1/"*.md; write_reports "$REPO" "holds"; }
write_reports_over; git -C "$REPO" add proof
OSTEM=$OSTEM_SAVED; outcome=$saved_outcome
refused "Stage 1 green" "no longer in the plan" "a worksheet rewritten after it was first committed is judged against the first copy"

# Deleting the plan's Outcomes and the worksheet together leaves the first copy in history.
GONE="$T/plans/2026-10-05-outcomes-plan-gone.md"; cp "$OPLAN" "$GONE"
fresh gone "$GONE"
OSTEM_SAVED=$OSTEM; OSTEM=2026-10-05-outcomes-plan-gone
write_reports "$REPO" "holds"; git -C "$REPO" add proof
try_commit 'git commit -q -m "premise worksheet for stage 1"'
[ $rc -eq 0 ] || bad "fixture: committing the worksheet failed (rc=$rc)" "$err"
plan_variant "$GONE.tmp" ""; mv "$GONE.tmp" "$GONE"
git -C "$REPO" rm -q -r "proof/$OSTEM"; OSTEM=$OSTEM_SAVED
refused "Stage 1 green" "Stage 1 premise: no" "deleting the plan's Outcomes and the worksheet together still refuses"

# A wrapped Outcome line that is not indented would end the field and drop the rest.
STRAY="$T/plans/2026-10-05-stray-plan.md"
plan_variant "$STRAY" "**Outcomes:** the user
- Works: a cleaned copy, and when the file is too large
the user sees a message.
- Too large → the user sees a message."
fresh stray "$STRAY"
refused "Stage 1 green" "not a bullet" "an unindented line under the Outcomes refuses rather than dropping the bullets after it"

fresh huge "$OPLAN"
refused "Stage $(printf '9%.0s' $(seq 5000)) green" "reports: unreadable" "a stage number too long to parse refuses, not fails open"

# The demo follows the tier: a plan declaring `review-scope: none` runs no evaluator, so
# its green commit needs the premise worksheet only; an owner's evidenced opt-out stands
# in for the demo, and an opt-out without the owner's words does not.
NONE_TIER="$T/plans/2026-10-05-none-tier-plan.md"
{ cat "$OPLAN"; printf '\n## Preflight\n- [x] Review scope declared — `review-scope: none — a fixture`\n'; } > "$NONE_TIER"
fresh nonetier "$NONE_TIER"
OSTEM_SAVED=$OSTEM; OSTEM=2026-10-05-none-tier-plan; write_reports "$REPO" "holds"; OSTEM=$OSTEM_SAVED
rm "$REPO/proof/2026-10-05-none-tier-plan/stage-1/demo.md"; git -C "$REPO" add proof
change; h=$(head_of)
try_commit 'git commit -q -m "Stage 1 green"'
if [ $rc -eq 0 ] && [ "$(head_of)" != "$h" ]; then ok "at review-scope none the green commit needs no demo"
else bad "review-scope none must not demand a demo (rc=$rc)" "$err"; fi
OPTOUT="$T/plans/2026-10-05-optout-plan.md"; cp "$OPLAN" "$OPTOUT"
fresh optout "$OPTOUT"
OSTEM_SAVED=$OSTEM; OSTEM=2026-10-05-optout-plan; write_reports "$REPO" "holds"
D="$REPO/proof/$OSTEM/stage-1/demo.md"; OSTEM=$OSTEM_SAVED
printf '## Not demoed\nWhy: no device for this stage.\n' > "$D"; git -C "$REPO" add proof
refused "Stage 1 green" "Stage 1 demo:" "an opt-out without the owner's words does not replace the demo"
printf '## Not demoed\nWhy: owner, 2026-10-05: "skip the demo for this stage"\n' > "$D"; git -C "$REPO" add proof
try_commit 'git commit -q -m "Stage 1 green"'
if [ $rc -eq 0 ]; then ok "an owner's quoted opt-out replaces the demo"
else bad "an evidenced owner opt-out must let the green commit land (rc=$rc)" "$err"; fi

# Below `high`, a gate whose ticked (goal) command decides the goal, with no (judgment)
# line, skips the evaluator (stage-gate.md § Skipped when a recorded command decides the
# goal): demo.md records the skip, each Outcome naming the command that decides it. The
# hook refuses that form at a gate with a (judgment) line, an unticked (goal) box, or an
# Outcome with no `Decided by:`.
skip_plan() {  # $1 = file, $2 = the Stage 1 gate lines
    awk -v gate="$2" '/^## Notes/ { print "### Stage 1 Gate\n" gate "\n" } { print }' "$OPLAN" > "$1"
}
skip_demo() {  # $1 = demo.md, $2 = the Outcome's `Decided by:` line (empty for none)
    { printf 'Evaluator: skipped — goal command `python3 tests/test_calc.py` at %s\n\n' "${SKIP_AT:-$(head_of)}"
      printf '## Outcome 1\n> %s\nVerdict: holds\n' "$outcome"
      [ -n "$2" ] && printf '%s\n' "$2"
      printf 'Evidence:\n$ python3 tests/test_calc.py -> exit 0, the copy read back clean\n'; } > "$1"
}
SKIPGOAL='- [x] **(goal)** a cleaned copy is shared: `python3 tests/test_calc.py`'
DECIDED='Decided by: `python3 tests/test_calc.py` at 0123abcd'
skip_case() {  # $1 = name, $2 = gate lines, $3 = `Decided by:` line, $4 = refusal text ('' = lands)
    local sp="$T/plans/2026-10-05-skip-$1-plan.md"; skip_plan "$sp" "$2"
    fresh "skip$1" "$sp"
    OSTEM_SAVED=$OSTEM; OSTEM=2026-10-05-skip-$1-plan; write_reports "$REPO" "holds"
    skip_demo "$REPO/proof/$OSTEM/stage-1/demo.md" "${3//0123abcd/${SKIP_AT:-$(head_of)}}"; OSTEM=$OSTEM_SAVED
    git -C "$REPO" add proof
    if [ -z "$4" ]; then
        h=$(head_of)
        try_commit 'git commit -q -m "Stage 1 green"'
        if [ $rc -eq 0 ] && [ "$(head_of)" != "$h" ]; then ok "a demo recording the goal-command skip lets the green commit land"
        else bad "a valid goal-command skip must let the green commit land (rc=$rc)" "$err"; fi
    else
        refused "Stage 1 green" "$4" "a goal-command skip is refused: $1"
    fi
}
skip_case ok "$SKIPGOAL" "$DECIDED" ""
skip_case judgment "$SKIPGOAL
- [x] **(judgment)** the message reads well" "$DECIDED" "(judgment)"
skip_case unticked "${SKIPGOAL/\[x\]/[ ]}" "$DECIDED" "(goal)"
skip_case nodecided "$SKIPGOAL" "" "Decided by"
skip_case conformance "$SKIPGOAL
- [x] **(judgment)** No change contradicts a decision in force (DEC-1)" "$DECIDED" ""
skip_case decidedother "$SKIPGOAL" 'Decided by: `true` at 0123abcd' "Decided by"
# The sha must be the tree the stage ends on: `refused` lands a calc.py change in this commit.
skip_case stale "$SKIPGOAL" "$DECIDED" "not the tree"
SKIP_AT=0123abcd skip_case unknownsha "$SKIPGOAL" "$DECIDED" "no commit"
skip_case numjudgment "$SKIPGOAL
1. [x] **(judgment)** the message reads well" "$DECIDED" "(judgment)"

fresh padded "$OPLAN"
refused "Stage 01 green" "Stage 1 demo: no" "a zero-padded stage number is the same stage"

fresh unreadable "$OPLAN"
printf 'proof/\n' >> "$REPO/.gitignore"; git -C "$REPO" add .gitignore && git -C "$REPO" commit -q -m ignore
write_reports "$REPO" "holds"; chmod 000 "$REPO/proof/$OSTEM/stage-1/premise.md"
refused "Stage 1 green" "Stage 1 premise: unreadable" "an unreadable local report refuses, not fails open"
chmod 600 "$REPO/proof/$OSTEM/stage-1/premise.md"
REPO="$SAVED_REPO"

# A v2 snapshot marked `complete` releases the gate only when its plan has no open task:
# `finish` is one self-attested call, and a plan with an unticked task still owns its
# task numbers.
echo
echo "a finished execution snapshot"
PS="$HERE/../../skills/executing-plans/scripts/plan-state.py"
v2_finish() {  # $1 = repo, $2 = plan: init then finish an owned snapshot naming the plan
    local out rev
    out="$(printf '{"plan": "%s", "scope": "fixture", "source": "owner: run the fixture"}' "$2" \
        | python3 "$PS" init --repo "$1" --expected-revision 0 --operation-id op-1)" || return 1
    rev="$(printf '%s' "$out" | python3 -c 'import json,sys; print(json.load(sys.stdin)["revision"])')"
    printf '{"evidence": "fixture finished"}' \
        | python3 "$PS" finish --repo "$1" --expected-revision "$rev" --operation-id op-2 >/dev/null
}
SAVED_REPO="$REPO"; REPO="$T/finished-early"; mkrepo "$REPO"
rm -f "$REPO/.claude/plan-progress.json"
v2_finish "$REPO" "$PLAN" || bad "fixture: init/finish failed"
refused "Stage 1 Task 1.1: after an early finish" "Task 1.1 claim 1" \
    "a snapshot finished while its plan has an unticked task still gates task commits"
DONE="$T/plans/2026-10-04-done-plan.md"; sed 's/\*\*Status:\*\* \[ \]/**Status:** [x]/' "$PLAN" > "$DONE"
REPO="$T/finished"; mkrepo "$REPO"
rm -f "$REPO/.claude/plan-progress.json"
v2_finish "$REPO" "$DONE" || bad "fixture: init/finish failed"
change; h=$(head_of)
try_commit 'git commit -q -m "Stage 1 Task 1.1: after a real finish"'
if [ $rc -eq 0 ] && [ "$(head_of)" != "$h" ]; then
    ok "a snapshot finished with every task ticked releases the gate"
else bad "a truly finished plan must not be gated (rc=$rc)" "$err"; fi
REPO="$SAVED_REPO"

# A repo that keeps proof/ local (gitignored): the record is read from disk and still
# bound to the commit's own tree, as plan-flip-audit binds it.
echo
echo "local proof records (proof/ ignored)"
SAVED_REPO="$REPO"; REPO="$T/local"; mkrepo "$REPO"
printf 'proof/\n' >> "$REPO/.gitignore"; git -C "$REPO" add .gitignore && git -C "$REPO" commit -q -m ignore
change; prove; h=$(head_of)
try_commit 'git commit -q -m "Stage 1 Task 1.1: local proof"'
if [ $rc -eq 0 ] && [ "$(head_of)" != "$h" ] && [ -z "$(git -C "$REPO" ls-files proof)" ]; then
    ok "a task commit proven by a local record lands, and the record stays untracked"
else bad "a local record matching the commit's tree must let it land (rc=$rc)" "$err"; fi
change; h=$(head_of)
try_commit 'git commit -q -m "Stage 1 Task 1.1: unproven local"'
if [ $rc -ne 0 ] && [ "$(head_of)" = "$h" ]; then
    ok "a local record from an earlier tree does not prove a new commit"
else bad "a stale local record must be refused (rc=$rc)" "$err"; fi
REPO="$SAVED_REPO"

# A record binds the blobs of the files its break touched (touched_blobs), not the whole
# tree: the task's own Status flip in a plan kept in the repo, and a rebase onto a commit
# that touches other files, leave it valid. A later commit that changes a touched file is
# drift: the `Stage N green` commit is refused, naming the file and the record, until the
# record is re-proven. A record with no touched_blobs keeps the whole-tree rule.
# Drift is named on stderr and the commit lands: it is reported, never refused.
echo
echo "records bound to their touched files' blobs"
SAVED_REPO="$REPO"; SAVED_PLAN="$PLAN"; REPO="$T/blobs"; mkrepo "$REPO"
mkdir -p "$REPO/docs"; PLAN="$REPO/docs/$STEM.md"; cp "$SAVED_PLAN" "$PLAN"
git -C "$REPO" add docs && git -C "$REPO" commit -q -m "the plan lives in the repo"
printf '{"plan": "%s", "phase": "task", "stage": 1, "task": "1.1", "updated": "2026-10-04T10:00:00Z"}\n' "$PLAN" > "$REPO/.claude/plan-progress.json"
git -C "$REPO" checkout -q -b side; printf 'other work\n' > "$REPO/other.txt"
git -C "$REPO" add other.txt && git -C "$REPO" commit -q -m "other work, on another file"
git -C "$REPO" checkout -q main
flip() { sed -i '0,/\*\*Status:\*\* \[ \]/s//**Status:** [x]/' "$PLAN"; git -C "$REPO" add docs; }
unflip() { sed -i '0,/\*\*Status:\*\* \[x\]/s//**Status:** [ ]/' "$PLAN"; git -C "$REPO" add docs; }
CREC="proof/$STEM/1.1/claim-1.json"
change; prove
python3 - "$REPO/$CREC" <<'PY'
import json, sys
r = json.load(open(sys.argv[1])); r.pop("touched_blobs", None); r.pop("witness_blobs", None)
open(sys.argv[1], "w").write(json.dumps(r))
PY
flip; git -C "$REPO" add proof; h=$(head_of)
try_commit 'git commit -q -m "Stage 1 Task 1.1: a record from before the blob binding"'
if [ $rc -ne 0 ] && [ "$(head_of)" = "$h" ] && grep -q 'claim 1: proven on a different tree' <<<"$err"; then
    ok "a record with no touched_blobs keeps the whole-tree rule: a flip after its proof refuses it"
else bad "a record without touched_blobs must be judged by its fingerprint (rc=$rc)" "$err"; fi
unflip; prove && git -C "$REPO" add proof; flip
try_commit 'git commit -q -m "Stage 1 Task 1.1: proven, then its Status flipped"'
if [ $rc -eq 0 ] && [ "$(head_of)" != "$h" ]; then
    ok "a record proven before its task's Status flip in an in-repo plan lets the commit land"
else bad "prove-then-flip must land (red under the index binding) (rc=$rc)" "$err"; fi
h=$(head_of)
try_commit 'git rebase -q side'
if [ $rc -eq 0 ] && [ "$(head_of)" != "$h" ] && [ -f "$REPO/other.txt" ]; then
    ok "a rebase onto a commit touching only other files lands: every record still verifies"
else bad "a rebase that leaves the touched files as they were must land (red under the whole-tree binding) (rc=$rc)" "$err"
     git -C "$REPO" rebase --abort >/dev/null 2>&1; fi
printf 'def add(a, b):\n    return a + b\n# tidied after the proof\n' > "$REPO/calc.py"; git -C "$REPO" add calc.py
try_commit 'git commit -q -m "chore: tidy calc"'
[ $rc -eq 0 ] || bad "fixture: a commit naming no task must land (rc=$rc)" "$err"
h=$(head_of)
try_commit 'git commit -q --allow-empty -m "Stage 1 green"'
if [ $rc -eq 0 ] && [ "$(head_of)" != "$h" ] && grep -q 'proof drift' <<<"$err" \
        && grep -q 'calc.py' <<<"$err" && grep -qF "$CREC" <<<"$err"; then
    ok "a Stage 1 green commit after a change to a touched file lands, naming the drift, file and record"
else bad "drift must be named on stderr and not refuse Stage N green (rc=$rc)" "$err"; fi
prove && git -C "$REPO" add proof
try_commit 'git commit -q -m "Stage 1 Task 1.1: re-proven on the tidied code"'
[ $rc -eq 0 ] || bad "fixture: the re-proven task commit must land (rc=$rc)" "$err"
try_commit 'git commit -q --allow-empty -m "Stage 1 green"'
if [ $rc -eq 0 ] && ! grep -q 'proof drift' <<<"$err"; then ok "re-proven, the Stage 1 green commit lands with no drift named"
else bad "a re-proven record must clear the drift (rc=$rc)" "$err"; fi
printf 'import sys\nsys.exit(0)  # the assertions are gone\n' > "$REPO/tests/test_calc.py"
git -C "$REPO" add tests/test_calc.py
try_commit 'git commit -q -m "chore: weaken the test"'
[ $rc -eq 0 ] || bad "fixture: a commit naming no task must land (rc=$rc)" "$err"
h=$(head_of)
try_commit 'git commit -q --allow-empty -m "Stage 1 green"'
if [ $rc -eq 0 ] && [ "$(head_of)" != "$h" ] && grep -q 'proof drift' <<<"$err" \
        && grep -q 'tests/test_calc.py' <<<"$err" && grep -qF "$CREC" <<<"$err"; then
    ok "a Stage 1 green commit after the test was weakened lands, naming the drift and the test file"
else bad "a weakened test must be named as drift on Stage N green (rc=$rc)" "$err"; fi
# Catches: a req covered by a claim carrying blob maps of its own choosing. The copy must be
# the cited claim's; here it binds another file, at the blob that file really has.
git -C "$REPO" checkout -q -- tests/test_calc.py 2>/dev/null
printf "import sys\nsys.path.insert(0, '.')\nfrom calc import add\nassert add(2, 3) == 5\n" > "$REPO/tests/test_calc.py"
git -C "$REPO" add tests/test_calc.py; prove
python3 "$PC" req --repo "$REPO" --plan "$PLAN" --task 1.1 --req 1 --covered-by-claim 1 >/dev/null 2>"$T/pc.err" \
    || bad "fixture: req --covered-by-claim failed" "$(cat "$T/pc.err")"
python3 - "$REPO/proof/$STEM/1.1/req-1.json" "$(git -C "$REPO" rev-parse HEAD:other.txt)" <<'PY'
import json, sys
r = json.load(open(sys.argv[1])); r["touched_blobs"] = {"other.txt": sys.argv[2]}
open(sys.argv[1], "w").write(json.dumps(r))
PY
git -C "$REPO" add proof; h=$(head_of)
try_commit 'git commit -q -m "Stage 1 Task 1.1: a covered req binding another file"'
if [ $rc -ne 0 ] && [ "$(head_of)" = "$h" ] && grep -q 'requirement 1: binds other files than claim 1' <<<"$err"; then
    ok "a covered req whose blob maps are not its cited claim's is refused"
else bad "a covered req must carry its claim's blob maps (rc=$rc)" "$err"; fi
REPO="$SAVED_REPO"; PLAN="$SAVED_PLAN"

# Catches: a req record made before the clause split renumbered its clause. "It stays
# pure." was requirement 2 when a sentence opening with a code span merged into the one
# before; it is requirement 3 now. The record matches its clause by text, not by number.
SAVED_REPO="$REPO"; SAVED_PLAN="$PLAN"
PLAN="$T/plans/2026-10-04-shift-plan.md"; mkdir -p "$T/plans"
printf '# Plan\n\n### Task 1.1: calc\n- **Status:** [ ]\n- Adds numbers. `add` returns the sum. It stays pure.\n- **Test:** `python3 tests/test_calc.py` — add returns the sum (red if add subtracts)\n' > "$PLAN"
REPO="$T/shift"; mkrepo "$REPO"
change; prove
for k in 1 2 3; do
    python3 "$PC" req --repo "$REPO" --plan "$PLAN" --task 1.1 --req $k --covered-by-claim 1 >/dev/null 2>"$T/pc.err" \
        || bad "fixture: req --req $k --covered-by-claim 1 failed" "$(cat "$T/pc.err")"
done
SD="$REPO/proof/$(basename "$PLAN" .md)/1.1"
[ -f "$SD/req-3.json" ] || bad "fixture: req-3.json was not written" "$(ls "$SD" 2>&1)"
python3 - "$SD" <<'PY'
import json, os, sys
d = sys.argv[1]; r = json.load(open(f"{d}/req-3.json"))
os.remove(f"{d}/req-3.json"); os.remove(f"{d}/req-2.json")
r["index"] = 2; open(f"{d}/req-2.json", "w").write(json.dumps(r))
# The same record, invalid: a renumbered record is judged, not only counted.
r["touched_blobs"] = {"calc.py": "0" * 40}; open(f"{d}/req-2.bad", "w").write(json.dumps(r))
PY
# Catches: the renumbered record not looked up for its clause. Invalid, it must refuse the
# task commit; unread, requirement 3 would only be advisory and the commit would land.
cp "$SD/req-2.json" "$T/req-2.good"; mv "$SD/req-2.bad" "$SD/req-2.json"
git -C "$REPO" add -A; h=$(head_of)
try_commit 'git commit -q -m "Stage 1 Task 1.1: calc"'
if [ $rc -ne 0 ] && [ "$(head_of)" = "$h" ] && grep -q 'Task 1.1 requirement 3' <<<"$err"; then
    ok "an invalid renumbered req record is judged for its clause and refuses the task commit"
else bad "a renumbered req record must be looked up and judged for its clause (rc=$rc)" "$err"; fi
cp "$T/req-2.good" "$SD/req-2.json"
git -C "$REPO" add -A
try_commit 'git commit -q -m "Stage 1 Task 1.1: calc"'
trc=$rc; terr="$err"
try_commit 'git commit -q --allow-empty -m "Stage 1 green"'
if [ $trc -eq 0 ] && [ $rc -eq 0 ] && [ -f "$SD/req-2.json" ]; then
    ok "a req record whose clause number shifted matches its clause by text at Stage N green"
else bad "a renumbered req record must match its clause by text (task rc=$trc, green rc=$rc)" "$terr $err"; fi
REPO="$SAVED_REPO"; PLAN="$SAVED_PLAN"

# .claude/plan-progress.json is git-ignored, so each worktree has its own. A commit from a
# linked worktree while the run lives in the main one must still meet the plan: the hook
# reads its own worktree first, and the main worktree's run when its own has none.
echo
echo "a linked worktree and the run in the main worktree"
SAVED_REPO="$REPO"
wt_pair() {  # $1 = name: a main repo with the hook and no state, and a linked worktree; REPO = the linked one
    WMAIN="$T/$1-main"; mkrepo "$WMAIN"; rm -f "$WMAIN/.claude/plan-progress.json"
    git -C "$WMAIN" worktree add -q -b "$1-side" "$T/$1-linked" 2>/dev/null
    REPO="$T/$1-linked"
}
# Catches: the gate silently off in a linked worktree while the main worktree has a plan in flight.
wt_pair wtl
printf '{"plan": "%s", "phase": "task", "stage": 1, "task": "1.1"}\n' "$PLAN" > "$WMAIN/.claude/plan-progress.json"
refused "Stage 1 Task 1.1: from a linked worktree" "Task 1.1 claim 1" \
    "an unproven task commit from a linked worktree is refused by the main worktree's run"
in_flight "$WMAIN" 1
change; h=$(head_of)
try_commit 'git commit -q -m "Stage 1 green"'
if [ $rc -ne 0 ] && [ "$(head_of)" = "$h" ] && grep -q 'Stage 1 premise: no' <<<"$err" \
   && ! grep -q 'plan-state.py init' <<<"$err"; then
    ok "an unproven Stage 1 green commit from a linked worktree is judged against the main worktree's plan"
else bad "a linked worktree's Stage 1 green must be judged by the main worktree's run (rc=$rc)" "$err"; fi
# Catches: the owned (v2) snapshot of the main worktree unread from a linked worktree's
# hook, where git sets GIT_DIR to the linked worktree's own git directory.
wt_pair wtv
v2_init() {  # $1 = repo, $2 = plan: an owned snapshot naming the plan, in flight
    printf '{"plan": "%s", "scope": "fixture", "source": "owner: run the fixture"}' "$2" \
        | python3 "$PS" init --repo "$1" --expected-revision 0 --operation-id op-1 >/dev/null
}
v2_init "$WMAIN" "$PLAN" || bad "fixture: v2 init in the main worktree failed"
refused "Stage 1 Task 1.1: from a linked worktree, v2" "Task 1.1 claim 1" \
    "an owned snapshot in the main worktree gates a linked worktree's task commit"
# Catches: a main-worktree lookup that strays into gating where no plan is in flight.
wt_pair wtn
change; h=$(head_of)
try_commit 'git commit -q -m "Stage 1 Task 1.1: no state anywhere"'
if [ $rc -eq 0 ] && [ "$(head_of)" != "$h" ]; then
    ok "with no state in either worktree, a linked worktree's task commit lands"
else bad "no plan in flight anywhere must allow (rc=$rc)" "$err"; fi
# Catches: a main-only lookup. The executor's own run in the linked worktree must gate even
# while the main worktree holds a finished one.
wt_pair wto
v2_finish "$WMAIN" "$DONE" || bad "fixture: init/finish in the main worktree failed"
mkdir -p "$REPO/.claude"
printf '{"plan": "%s", "phase": "task", "stage": 1, "task": "1.1"}\n' "$PLAN" > "$REPO/.claude/plan-progress.json"
refused "Stage 1 Task 1.1: own run, main finished" "Task 1.1 claim 1" \
    "the linked worktree's own run gates first, over a finished run in the main worktree"
# Catches: the main worktree's unreadable state refusing a stage close, or
# allowing it in silence. A gate that cannot read a run fails open, and names the file.
wt_pair wtu
printf 'not json\n' > "$WMAIN/.claude/plan-progress.json"
allowed_noting "Stage 1 green" "$WMAIN/.claude/plan-progress.json" \
    "an unreadable main-worktree state allows a Stage N green with a note naming it"
# Catches: with proof/ local, the records read from the main worktree, where the run's state
# lives, rather than from the worktree being committed, where prove-claim.py wrote them.
wt_pair wtp
printf 'proof/\n' >> "$REPO/.gitignore"; git -C "$REPO" add .gitignore && git -C "$REPO" commit -q -m ignore
in_flight "$WMAIN" 1; write_reports "$REPO" "holds"
change; h=$(head_of)
try_commit 'git commit -q -m "Stage 1 green"'
if [ $rc -eq 0 ] && [ "$(head_of)" != "$h" ] && [ ! -e "$WMAIN/proof" ]; then
    ok "with proof/ local, a linked worktree's Stage 1 green is judged on the reports it holds"
else bad "local reports must be read from the committing worktree (rc=$rc)" "$err"; fi
# A run held in a linked worktree, seen from the main worktree or a sibling.
run_in() { mkdir -p "$1/.claude"; printf '{"plan": "%s", "phase": "task", "stage": 1, "task": "1.1"}\n' "$PLAN" > "$1/.claude/plan-progress.json"; }
# Catches: a sibling's run invisible, so an unproven task commit lands in another linked worktree.
wt_pair wts; git -C "$WMAIN" worktree add -q -b wts-run "$T/wts-run" 2>/dev/null; run_in "$T/wts-run"
refused "Stage 1 Task 1.1: from a sibling" "Task 1.1 claim 1" \
    "an unproven task commit from a linked worktree is refused by a sibling's run"
# Catches: the same run invisible from the main worktree.
SIDE="$REPO"; REPO="$WMAIN"
refused "Stage 1 Task 1.1: from the main worktree" "Task 1.1 claim 1" \
    "an unproven task commit from the main worktree is refused by a linked worktree's run"
REPO="$SIDE"
# Catches: two runs elsewhere resolved by picking one.
git -C "$WMAIN" worktree add -q -b wts-two "$T/wts-two" 2>/dev/null; run_in "$T/wts-two"
refused "Stage 1 Task 1.1: two runs" "2 other worktrees" \
    "a task commit is refused, naming the count, when two other worktrees hold runs"
refused "Stage 1 green" "2 other worktrees" \
    "a Stage N green commit is refused when two other worktrees hold runs"
change; h=$(head_of)
try_commit 'git commit -q -m "fix a typo"'
if [ $rc -eq 0 ] && [ "$(head_of)" != "$h" ]; then
    ok "with two runs elsewhere, a commit naming no task or stage lands"
else bad "an unrelated commit must land with two runs elsewhere (rc=$rc)" "$err"; fi
# Catches: the worktree's own run losing to the ambiguity elsewhere.
run_in "$REPO"
refused "Stage 1 Task 1.1: own run first" "Task 1.1 claim 1" \
    "a worktree's own run judges its commits whatever other worktrees hold"
# Catches: a sibling's finished run still gating.
wt_pair wtf; git -C "$WMAIN" worktree add -q -b wtf-run "$T/wtf-run" 2>/dev/null
v2_finish "$T/wtf-run" "$DONE" || bad "fixture: init/finish in a sibling failed"
change; h=$(head_of)
try_commit 'git commit -q -m "Stage 1 Task 1.1: sibling finished"'
if [ $rc -eq 0 ] && [ "$(head_of)" != "$h" ]; then
    ok "a sibling's finished run gates nothing"
else bad "a finished sibling run must not gate (rc=$rc)" "$err"; fi
# Catches: a worktree whose directory is gone stopping the lookup.
wt_pair wtg; git -C "$WMAIN" worktree add -q -b wtg-gone "$T/wtg-gone" 2>/dev/null
git -C "$WMAIN" worktree add -q -b wtg-run "$T/wtg-run" 2>/dev/null; run_in "$T/wtg-run"; rm -rf "$T/wtg-gone"
refused "Stage 1 Task 1.1: one worktree gone" "Task 1.1 claim 1" \
    "a worktree whose directory is gone is skipped, and the sibling's run still judges"
# Catches: a worktree left with unreadable state (a detached one reads that way for good)
# hiding a readable run, so an unproven task commit lands.
wt_pair wtm; git -C "$WMAIN" worktree add -q -b wtm-bad "$T/wtm-bad" 2>/dev/null
git -C "$WMAIN" worktree add -q -b wtm-run "$T/wtm-run" 2>/dev/null; run_in "$T/wtm-run"
mkdir -p "$T/wtm-bad/.claude"; printf 'not json\n' > "$T/wtm-bad/.claude/plan-progress.json"
refused "Stage 1 Task 1.1: one run, one unreadable" "Task 1.1 claim 1" \
    "a readable run judges even when another worktree's state is unreadable"
# Catches: a sibling's relative plan path resolved against the committing worktree.
wt_pair wtr; git -C "$WMAIN" worktree add -q -b wtr-run "$T/wtr-run" 2>/dev/null
cp "$PLAN" "$T/wtr-run/$(basename "$PLAN")"; mkdir -p "$T/wtr-run/.claude"
printf '{"plan": "%s", "phase": "task", "stage": 1, "task": "1.1"}\n' "$(basename "$PLAN")" > "$T/wtr-run/.claude/plan-progress.json"
refused "Stage 1 Task 1.1: relative plan" "Task 1.1 claim 1" \
    "a sibling's relative plan path is read from the sibling"
# Catches: a sibling's unreadable state refusing a stage close, or allowing it in silence.
wt_pair wtb; git -C "$WMAIN" worktree add -q -b wtb-bad "$T/wtb-bad" 2>/dev/null
mkdir -p "$T/wtb-bad/.claude"; printf 'not json\n' > "$T/wtb-bad/.claude/plan-progress.json"
allowed_noting "Stage 1 green" "$T/wtb-bad/.claude/plan-progress.json" \
    "an unreadable sibling state allows a Stage N green with a note naming it"
REPO="$SAVED_REPO"

echo
echo "how new commits are found, and how often the agent is told"
told() { grep -q 'NOT PROVEN' <<<"$1"; }
marker() { git -C "$1" rev-parse --path-format=absolute --git-path planning-commit-check.json; }
REPO="$T/told"; mkrepo "$REPO"; run_hook "git status" "$REPO" >/dev/null
# Catches: only the command's own text watched. A script makes the commit; nothing in its
# command says git, and the next command that does must still report it.
change; printf 'git commit -q -m "Stage 1 Task 1.1: by a script"\n' > "$T/c.sh"
( cd "$REPO" && sh "$T/c.sh" ); first="$(run_hook "git log -1" "$REPO")"
if told "$first" && grep -qF "the plan in flight, $(basename "$PLAN")" <<<"$first"; then
    ok "a commit a script made is reported at the next git command, naming the plan it was judged by"
else bad "a script's commit must be reported at the next git command" "$first"; fi
again="$(run_hook "git status" "$REPO")"
if [ -z "$again" ]; then ok "the same HEAD is reported once"
else bad "one HEAD must be reported once" "$again"; fi
# Catches: an unproven commit forgotten once something is committed on top of it.
git -C "$REPO" commit -q --allow-empty -m "notes"; again="$(run_hook "git commit" "$REPO")"
if told "$again" && grep -q 'Task 1.1 claim 1' <<<"$again"; then ok "a commit on top of an unproven one reports it again"
else bad "an unproven commit must not be forgotten under a later one" "$again"; fi
# Catches: a demand that history be rewritten. The proof in a LATER commit settles it.
prove && git -C "$REPO" add proof && git -C "$REPO" commit -q -m "proof of Task 1.1"
fixed="$(run_hook "git commit" "$REPO")"
if ! told "$fixed"; then ok "a later commit that adds the proof settles the earlier one"
else bad "proof added by a later commit must count" "$fixed"; fi
git -C "$REPO" commit -q --allow-empty -m "more notes"; fixed="$(run_hook "git commit" "$REPO")"
if ! told "$fixed"; then ok "a settled commit is not judged again"
else bad "a commit judged good must stay settled" "$fixed"; fi
# Catches: `commit && push` in one command passing as somebody else's fetched work.
git init -q --bare --template= "$T/up"; git -C "$REPO" remote add origin "$T/up"
change; try_commit 'git commit -q -m "Stage 1 Task 1.1: pushed" && git push -q origin main'
if [ $rc -ne 0 ] && grep -q 'Task 1.1 claim 1' <<<"$err"; then ok "commit and push in one command is still reported"
else bad "a commit pushed by the same command must be reported (rc=$rc)" "$err"; fi
git -C "$REPO" reset -q --hard
# Catches: an amend that drops the proof hidden behind the HEAD judged before it.
change; prove && git -C "$REPO" add proof; try_commit 'git commit -q -m "Stage 1 Task 1.1: good"'
printf '\n# unproven\n' >> "$REPO/calc.py"
try_commit 'git commit -q -a --amend --no-edit'
if [ $rc -ne 0 ]; then ok "an amend that changes proven code is reported"
else bad "an amended commit must be judged afresh" "$err"; fi
git -C "$REPO" reset -q --hard
# Catches: a repo reached only by name (git -C, cd, --repo) unseen from another directory.
for c in "git -C $REPO commit -m x" "cd $REPO && git commit -m x" "python3 plan-state.py show --repo $REPO"; do
    git -C "$REPO" commit -q --allow-empty -m "Stage 1 Task 1.2: from elsewhere"
    out="$(run_hook "$c" "$T")"
    if told "$out"; then ok "reached from another directory: ${c%% *} ${c#* }" | sed "s#$T#T#g"
    else bad "must reach the repo: $c" "$out"; fi
    git -C "$REPO" reset -q --hard HEAD~; run_hook "git status" "$REPO" >/dev/null
done
pass=$((pass+3))   # the three above ran ok() in a pipe
# Catches: the wrong event name in the answer; a host drops one that does not match.
git -C "$REPO" commit -q --allow-empty -m "Stage 1 Task 1.2: then failed"
out="$(python3 -c 'import json, sys
print(json.dumps({"hook_event_name": "PostToolUseFailure", "tool_input": {"command": "git commit -m x && false"}, "cwd": sys.argv[1]}))' "$REPO" | bash "$HOOK")"
if grep -q '"hookEventName": "PostToolUseFailure"' <<<"$out"; then ok "a failed command's event is answered under its own name"
else bad "the answer must carry the event's name" "$out"; fi
# Catches: this build answering Cursor, whose payload it was not written for.
git -C "$REPO" commit -q --allow-empty -m "Stage 1 Task 1.2: under Cursor"
out="$(python3 -c 'import json, sys
print(json.dumps({"cursor_version": "1", "tool_input": {"command": "git commit -m x"}, "cwd": sys.argv[1]}))' "$REPO" | bash "$HOOK")"
if [ -z "$out" ]; then ok "a Cursor payload gets no answer"; else bad "a Cursor payload must get no answer" "$out"; fi
# Catches: the last commit of a run escaping because `finish` came before the next look.
REPO="$T/last"; mkrepo "$REPO"; rm "$REPO/.claude/plan-progress.json"
v2_init "$REPO" "$DONE"; run_hook "plan-state.py init" "$REPO" >/dev/null
change; git -C "$REPO" commit -q -m "Stage 1 Task 1.1: last"
printf '{"evidence": "fixture finished"}' | python3 "$PS" finish --repo "$REPO" --expected-revision 1 --operation-id op-2 >/dev/null 2>&1
out="$(run_hook "plan-state.py finish" "$REPO")"
change; git -C "$REPO" commit -q -m "Stage 1 Task 1.1: after the run"; after="$(run_hook "git commit" "$REPO")"
if told "$out" && [ -z "$after" ]; then ok "a run's last commit is judged when it finishes, and later commits are not"
else bad "a finishing run must be judged once" "$out / $after"; fi
echo
echo "a thing is said once per run"
once() { git -C "$REPO" commit -q --allow-empty -m "$1"; run_hook "git commit" "$REPO"; }
REPO="$T/once"; mkrepo "$REPO"; rm "$REPO/.claude/plan-progress.json"
v2_init "$REPO" "$PLAN"; run_hook "plan-state.py init" "$REPO" >/dev/null
change; prove && git -C "$REPO" add proof; once "Stage 1 Task 1.1: proven" >/dev/null
printf '\n# tidied after the proof\n' >> "$REPO/calc.py"; git -C "$REPO" commit -q -a -m "chore: tidy"
# Catches: the same drift note given in full at every commit. Each commit names itself in the
# note, so a memory of the raw text would never match.
a1="$(once "Stage 1 green")"; a2="$(once "Stage 1 green")"; a3="$(once "Stage 1 green")"
SAME='^commit check: same [0-9]+ note\(s\) as before \(.*…?\)$'
if grep -q 'calc.py changed since' <<<"$a1" && ! grep -qE "$SAME" <<<"$a1"; then ok "the first drift note is given in full"
else bad "the first drift note must be full" "$a1"; fi
if [ "$(wc -l <<<"$a2")" = 1 ] && [ "$(wc -l <<<"$a3")" = 1 ] && grep -qE "$SAME" <<<"$a2" && grep -qE "$SAME" <<<"$a3" \
        && grep -q 'proof drift' <<<"$a2"; then
    ok "the second and third are one line, with its first words"
else bad "a repeated note must be one line" "$a2 / $a3"; fi
# Catches: a new finding folded into, or put after, what was said before.
change; git -C "$REPO" commit -q -m "Stage 1 Task 1.2: unproven"; a4="$(once "Stage 1 green")"
if grep -q 'NOT PROVEN' <<<"$(head -1 <<<"$a4")" && grep -q '  - [0-9a-f]* Task 1.2 claim 1: no record' <<<"$a4" \
        && grep -q 'Fix this before any other work' <<<"$a4" && grep -qE "$SAME" <<<"$(tail -1 <<<"$a4")" \
        && ! grep -q '  - .*proof drift' <<<"$a4"; then
    ok "a new finding is given in full, first, and the rest in one line"
else bad "a new NOT PROVEN finding must be full and first" "$a4"; fi
# Catches: an open finding shortened once it was said. Whoever read it may be gone: a subagent
# that has ended, a session that handed off or was compacted.
a5="$(once "notes")"
if grep -q 'NOT PROVEN' <<<"$(head -1 <<<"$a5")" && grep -q '  - [0-9a-f]* Task 1.2 claim 1: no record' <<<"$a5" \
        && grep -q 'claim 2: no record' <<<"$a5" && grep -q 'Fix this before any other work' <<<"$a5"; then
    ok "findings still open are all given in full again"
else bad "an open finding must stay in full" "$a5"; fi
# Catches: what a subagent was told counted as told to its caller, or to the next session.
by() { git -C "$REPO" commit -q --allow-empty -m "Stage 1 green"   # $1 = session  $2 = agent id
       python3 -c 'import json, sys
p = {"hook_event_name": "PostToolUse", "tool_input": {"command": "git commit"}, "cwd": sys.argv[1], "session_id": sys.argv[2]}
if sys.argv[3]: p["agent_id"] = sys.argv[3]
print(json.dumps(p))' "$REPO" "$1" "$2" | bash "$HOOK" 2>/dev/null; }
r1="$(by s1 agent-a)"; r2="$(by s1 '')"; r3="$(by s2 '')"; r4="$(by s1 '')"
FULL='  - [0-9a-f]* Stage 1: proof drift'
if grep -q "$FULL" <<<"$r1" && grep -q "$FULL" <<<"$r2" && grep -q "$FULL" <<<"$r3" \
        && ! grep -q "$FULL" <<<"$r4" && grep -q 'note(s) as before' <<<"$r4"; then
    ok "a subagent, its caller and the next session are each told a note in full once"
else bad "each reader must be told in full once" "$r1 / $r2 / $r3 / $r4"; fi
git -C "$REPO" reset -q --hard HEAD~4
# Catches: a stray file under proof/ named in full at every commit.
printf 'a note\n' > "$REPO/proof/$STEM/notes.txt"; git -C "$REPO" add proof; git -C "$REPO" commit -q -m "chore: a note"
s1="$(once "Stage 1 green")"; s2="$(once "Stage 1 green")"
if [ "$(grep -c '  - .*notes.txt: not a proof record' <<<"$s1")" = 1 ] && ! grep -q '  - .*notes.txt' <<<"$s2" \
        && grep -q 'same 2 note(s) as before (.*notes.txt' <<<"$s2"; then   # it, and the drift
    ok "a stray file under proof/ is named in full once"
else bad "a stray-file note must be shortened when it comes again" "$s2"; fi
git -C "$REPO" reset -q --hard HEAD~3
# Catches: a proof added by a later commit lost again when the code moves on, while another
# finding is still open.
o1="$(git -C "$REPO" log --format=%h --abbrev=10 --grep 'Task 1.2: unproven' -1)"
change; git -C "$REPO" commit -q -m "Stage 1 Task 1.1: again"; run_hook "git commit" "$REPO" >/dev/null
o2="$(git -C "$REPO" rev-parse --short=10 HEAD)"
prove && git -C "$REPO" add proof; p1="$(once "the proof, added later")"
change; git -C "$REPO" commit -q -m "chore: calc moves on"; p2="$(run_hook "git commit" "$REPO")"
if grep -q "$o1 Task 1.2 claim 1: no record" <<<"$p2" && ! grep -q "$o2 Task 1.1" <<<"$p1$p2"; then
    ok "a proof added later still counts once the code has moved on"
else bad "a task proven by a later commit must stay proven" "$p2"; fi
# ... and one that never was valid where it was committed does not.
git -C "$REPO" commit -q --allow-empty -m "Stage 1 Task 1.1: once more"; run_hook "git commit" "$REPO" >/dev/null
o3="$(git -C "$REPO" rev-parse --short=10 HEAD)"; p3="$(once "nothing proven")"
if grep -q "$o3 Task 1.1 claim 1: proven on a different tree" <<<"$p3"; then ok "an older record does not settle a newer commit"
else bad "a stale record must stay a finding" "$p3"; fi
git -C "$REPO" reset -q --hard HEAD~5
# Catches: the memory kept per repo. Another run's reader has not seen any of it.
git -C "$REPO" reset -q --hard HEAD~3
printf '{"evidence": "fixture finished"}' | python3 "$PS" finish --repo "$REPO" --expected-revision 1 --operation-id op-2 >/dev/null
printf '{"plan": "%s", "scope": "fixture", "source": "owner: run the fixture"}' "$PLAN" \
    | python3 "$PS" init --repo "$REPO" --expected-revision 0 --operation-id op-3 >/dev/null || bad "fixture: the second run did not start"
# The first look counts too: a commit made in the second the run starts is the run's to judge.
b1="$(run_hook "plan-state.py init" "$REPO"; once "Stage 1 green")"
if grep -q '  - .*calc.py changed since' <<<"$b1"; then ok "a second run in the same repo is told in full again"
else bad "a new run must be told in full" "$b1"; fi
# Catches: a memory that cannot be kept, or cannot be read, costing the note or the exit code.
printf '{"run": "gone", "shown": []}' > "$REPO/.claude/commit-check-shown.json"; chmod a-w "$REPO/.claude"
b2="$(once "Stage 1 green")"; b3="$(once "Stage 1 green")"; e3="$(cat "$T/hook.err")"
chmod u+w "$REPO/.claude"
if [ "$(id -u)" = 0 ]; then echo "  skip  an unwritable state folder (running as root)"
elif grep -q '  - .*calc.py changed since' <<<"$b2" && grep -q '  - .*calc.py changed since' <<<"$b3" && [ -z "$e3" ]; then
    ok "with an unwritable state folder every note is full, and nothing fails"
else bad "an unwritable state folder must fall back to the full note" "$b3 / $e3"; fi
n_ok=0
run_id="$(python3 -c 'import json, sys; print(json.load(open(sys.argv[1]))["run_id"])' "$REPO/.claude/plan-progress.json")"
for junk in '{not json' '[]' "{\"run\": \"$run_id\", \"shown\": 3}" FIFO; do
    rm -f "$REPO/.claude/commit-check-shown.json"
    if [ "$junk" = FIFO ]; then mkfifo "$REPO/.claude/commit-check-shown.json"
    else printf '%s' "$junk" > "$REPO/.claude/commit-check-shown.json"; fi
    git -C "$REPO" commit -q --allow-empty -m "Stage 1 green"
    c="$(python3 -c 'import json, sys
print(json.dumps({"hook_event_name": "PostToolUse", "tool_input": {"command": "git commit"}, "cwd": sys.argv[1]}))' "$REPO" \
        | timeout 20 bash "$HOOK" 2>&1)"; [ $? = 0 ] && grep -q ' Stage 1: proof drift' <<<"$c" && ! grep -q 'as before' <<<"$c" && n_ok=$((n_ok+1))
done
if [ $n_ok = 4 ]; then ok "a memory that is not JSON, not a map, mistyped or a FIFO counts as empty"
else bad "an unreadable memory must count as empty ($n_ok of 4)" "$c"; fi
# Catches: a note cut by the length limit remembered as shown.
python3 - "$HERE/.." "$T" <<'PY' && ok "a note the length limit cut is given again" || bad "a cut note must not count as shown"
import sys, pathlib
sys.path.insert(0, sys.argv[1]); sys.dont_write_bytecode = True
import commit_check as cc
d = pathlib.Path(sys.argv[2], "cut"); d.mkdir()
def say(limit, kind="good", missing=()):
    v = cc.Verdict(kind, missing, "", [("notes:", ["a note", "b " + "x" * 90, "\udcff odd"])], "p.md")
    v.shown_in = (d, "r1"); return cc.told(v, "/r", "s1", limit)
one, two, three = say(60), say(9500), say(9500)
assert len(one) <= 60 and "  - a note" in one and "  - b x" in one, one
assert "  - a note" not in two and "  - b " + "x" * 90 in two and "same 1 note(s)" in two, two
assert three.count("\n") == 0 and "same 3 note(s)" in three, three
def bad(limit, n):
    v = cc.Verdict("bad", [f"m{i:03} " + "y" * 60 for i in range(n)], "FIX THIS", [("notes:", ["z" * 500])], "p.md")
    return cc.told(v, "/r", "s1", limit)
many = bad(9500, 90)
assert "  - m089" in many and "more)" not in many, many
over = bad(3000, 90); listed = over.count("  - m")
assert 20 < listed < 90 and f"(+{90 - listed} more)" in over and "FIX THIS" in over and len(over) <= 3000, over
PY
# Catches: two repos in one command: the second one's findings crowded out, or its line
# naming no repo.
RA="$T/two a"; RB="$T/two-b"
for r in "$RA" "$RB"; do mkrepo "$r"; run_hook "git status" "$r" >/dev/null
    git -C "$r" commit -q --allow-empty -m "Stage 1 Task 1.2: unproven"; done
two="$(run_hook "git -C '$RA' commit -m x; git -C $RB commit -m x" "$T")"
if grep -qF "NOT PROVEN ($RA)" <<<"$two" && grep -qF "NOT PROVEN ($RB)" <<<"$two" && [ "$(grep -c 'claim 2: no record' <<<"$two")" = 2 ]; then
    ok "two repos in one command: each is told its findings in full"
else bad "each repo's findings must be told" "$two"; fi
# Catches: the same loss where the proof came in by a merge, or where proof/ is local.
for how in merge local; do
    REPO="$T/later-$how"; mkrepo "$REPO"; run_hook "git status" "$REPO" >/dev/null
    [ $how = local ] && { echo 'proof/' >> "$REPO/.gitignore"; git -C "$REPO" commit -q -a -m "chore: local proof"; }
    git -C "$REPO" commit -q --allow-empty -m "Stage 1 Task 1.1, Task 1.2: only the first is proven, later"; o="$(git -C "$REPO" rev-parse --short=10 HEAD)"
    if [ $how = merge ]; then
        git -C "$REPO" switch -q -c side HEAD~1; prove; git -C "$REPO" add proof; git -C "$REPO" commit -q -m "chore: proof"
        git -C "$REPO" switch -q main; git -C "$REPO" merge -q --no-edit side
    else change; prove; git -C "$REPO" commit -q -m "chore: calc, proven"; fi
    change; git -C "$REPO" commit -q -m "chore: calc moves on"; m="$(run_hook "git commit" "$REPO")"
    if grep -q "$o Task 1.2 claim 1: no record" <<<"$m" && ! grep -q "$o Task 1.1" <<<"$m"; then ok "a proof added later counts: $how"
    else bad "a proof added later must count: $how" "$m"; fi
done
# Catches: a repo with much to say cut to half the message beside one with a single line.
python3 - "$HERE/.." <<'PY' && ok "two repos: the one with little to say leaves its room to the other" || bad "unused room must go to the other repo"
import sys
sys.path.insert(0, sys.argv[1]); sys.dont_write_bytecode = True
import commit_check as cc
big = cc.Verdict("bad", [f"m{i:03} " + "y" * 60 for i in range(100)], "FIX THIS", [], "p.md")
small = cc.Verdict("good", (), "", [(None, ["one line"])], "p.md")
for v in (big, small): v.shown_in = None
for pair in ([("/a", big), ("/b", small)], [("/b", small), ("/a", big)]):
    said = cc.say_all(pair, "s1")
    assert len(said) == 2 and "m099" in "".join(said) and "one line" in "".join(said), said
    assert [r for r, _ in pair] == ["/a" if "(/a)" in t else "/b" for t in said], said
both = cc.say_all([("/a", big), ("/b", big)], "s1")
assert all("FIX THIS" in t and "more)" in t for t in both) and len("\n\n".join(both)) <= cc.TEXT_MAX, both
PY
# A subagent's task commit says its test was seen red. Task 1.3 owes no proof, so nothing
# else speaks. Catches: an `inline` commit judged, whose executor this session watched.
REPO="$T/red"; mkrepo "$REPO"; run_hook "git status" "$REPO" >/dev/null
red_note() {  # $1 = label, $2 = commit message, $3 = want (note|none)
    change; try_commit "git commit -q -F - <<'MSG'
$2
MSG"
    local got=none; grep -q 'no `RED:` line' <<<"$err" && got=note
    if [ $rc -eq 0 ] && [ "$got" = "$3" ]; then ok "$1: $3"; else bad "$1: want $3 (rc=$rc)" "$err"; fi
}
BY='Executor: dispatched — general-purpose'
RED='RED: python3 tests/test_calc.py failed at 2026-10-04T10:12:00Z — AssertionError: add(2, 3)'
red_note "a dispatched task commit with no RED line" "Stage 1 Task 1.3: calc

$BY" note
red_note "the same with its RED line" "Stage 1 Task 1.3: calc

$RED

$BY" none
red_note "a RED line wrapped by the mailer width" "Stage 1 Task 1.3: calc

RED: python3 tests/test_calc.py --with a long selector failed at
2026-10-04T10:12:00Z — AssertionError: add(2, 3)

$BY" none
red_note "a RED line that names no time" "Stage 1 Task 1.3: calc, once more

RED: it failed first

$BY" note
red_note "an inline task commit" "Stage 1 Task 1.3: calc

Executor: inline" none
red_note "an inline commit whose body mentions a dispatched one" "Stage 1 Task 1.3: calc

Task 1.2 was dispatched — see its commit.

Executor: inline (dispatch failed)" none
red_note "a dispatched commit of no task" "Tidy calc

$BY" none

# Catches: anything left behind in a project that has no plan.
REPO="$T/plain"; mkrepo "$REPO"; rm "$REPO/.claude/plan-progress.json"
change; try_commit 'git commit -q -m "Stage 1 Task 1.1: no plan here"'
if [ $rc -eq 0 ] && [ -z "$err" ] && [ ! -e "$(marker "$REPO")" ] && [ -z "$(ls -A "$REPO/.git/hooks" 2>/dev/null)" ]; then
    ok "with no plan in flight: silent, no marker file, nothing in .git/hooks"
else bad "a project with no plan must be left alone (rc=$rc)" "$err"; fi
REPO="$SAVED_REPO"
if [ -z "$(find "$T" -path '*/hooks/reference-transaction')" ]; then ok "no repo in this suite was given a git hook"
else bad "nothing may be written into a git hooks directory"; fi

# ---- the stage's sheet: every stage, sheet, run and place of the plan, each in its own repo.
# The expected answers are the rule's, written before the code. This check reads the run's own
# plan alone: with a run on another plan it has nothing to say of this one (the audit's note
# does), and with none it reports the green commit itself.
echo
echo "the stage's sheet at Stage N green"
sheets="$(python3 - "$T/sheets" "$HOOK" <<'PY'
import itertools, json, os, subprocess, sys, time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
base, hook = Path(sys.argv[1]), sys.argv[2]
LINES = ("- **Decides:** whether it is late — from its date — cannot tell: a moved clock → a note\n"
         "- **Cases:** log: open | closed\n")
PLAN = "# Plan\n\n## Stage 1: one\n\n### Task 1.1: a\n- **Status:** [x]\n" + LINES + "\n### Stage 1 Gate\n\n- [ ] `true`\n"
SHEET = "## Task 1.1: a\n" + LINES + "- log: open — expected: late — test: {0}\n- log: closed — expected: in time — test: {0}\n"
KINDS = {"absent": None, "ready to start": SHEET.format(""), "ready to close": SHEET.format("t.py::a"), "unreadable": 0,
         "a symlink": SHEET.format("t.py::a"), "not attacked": SHEET.format("t.py::a")}


def case(n, stage, kind, whose, where, proof):
    repo = base / str(n)
    (repo / ".claude").mkdir(parents=True)

    def git(*args, ago=0):
        when = f"{int(time.time()) - ago} +0000"
        subprocess.run(["git", "-C", str(repo), *args], check=True, capture_output=True,
                       env={**os.environ, "GIT_AUTHOR_DATE": when, "GIT_COMMITTER_DATE": when})

    def said(command):
        payload = {"hook_event_name": "PostToolUse", "tool_name": "Bash", "tool_input": {"command": command}, "cwd": str(repo)}
        r = subprocess.run(["bash", hook], input=json.dumps(payload), capture_output=True, text=True)
        return json.loads(r.stdout)["hookSpecificOutput"]["additionalContext"] if r.stdout.strip() else ""

    def commit(subject, ago=0):
        with (repo / "m.py").open("a") as f:
            f.write(f"x = {subject!r}\n")
        git("add", "-A")
        git("commit", "-q", "-m", subject, ago=ago)
    home = repo / "plans" if where == "in git" else base / f"{n}-records"
    home.mkdir()
    plan, other = home / "2026-10-05-x-plan.md", home / "2026-10-05-y-plan.md"
    plan.write_text(PLAN)
    other.write_text(PLAN.replace(LINES, "- **Decides:** nothing — a page\n- **Cases:** one — a page\n"))
    (repo / ".gitignore").write_text(".claude/\n" + ("proof/\n" if proof == "local" else ""))
    git("init", "-q", "-b", "main", "--template=")
    commit("base", 3600)
    if stage == "already green":     # from before this run was first seen
        commit("Stage 1 Task 1.1: a", 3500)
        commit("Stage 1 green", 3400)
    if whose != "none":
        (repo / ".claude" / "plan-progress.json").write_text(json.dumps(
            {"plan": str(plan if whose == "on this plan" else other), "phase": "gate", "stage": 1}))
    said("git status")
    sheet = repo / "proof" / plan.stem / "stage-1" / "checks.md"
    if KINDS[kind] is not None:
        sheet.parent.mkdir(parents=True)
        # Unreadable: no read bit where it is read from disk, no text where git holds it.
        sheet.write_bytes(b"\xff\xfe\x00" if kind == "unreadable" else KINDS[kind].encode())
        if kind == "unreadable" and proof == "local":
            sheet.chmod(0)
        if kind == "ready to close":    # ready also means that somebody else tried the check
            sheet.with_name("attack.md").write_text(
                "## Attack\nAgent: a friend — owner, 2026-10-02: \"they tried it\"\nCommit: abc1234\n\n### Task 1.1: a\n"
                "- Case: the log is a folder\n  Came back: exit 0\n  Verdict: holds\n")
        if kind == "a symlink":
            sheet.rename(sheet.with_name("elsewhere.md"))
            sheet.symlink_to("elsewhere.md")
    if stage == "under test":       # the task and its green are often judged together, by one call
        commit("Stage 1 Task 1.1: a")
    commit("Stage 1 Task 1.1: a" if stage == "not begun" else "Stage 1 green")
    text = said("git commit")
    sheet.exists() and sheet.chmod(0o600)
    named, refused = ("Stage 1 attack" if kind == "not attacked" else "Stage 1 sheet") in text, "NOT PROVEN" in text
    if kind == "a symlink" and named:
        named = "symlink" in text      # the reason is said, not only the refusal
    if stage == "not begun" or whose == "on another":
        want = (False, False)
    elif whose == "none":
        want = (False, True)
        refused = "names a plan in flight" in text
    elif kind == "ready to close":
        want = (False, False)
    else:
        want = (True, stage == "under test")
    return None if (named, refused) == want else f"{stage}, {kind}, {whose}, {where}, proof {proof}: {(named, refused)} not {want}: {text[:200]}"


rows = list(itertools.product(("under test", "already green", "not begun"), KINDS, ("on this plan", "on another", "none"),
                              ("in git", "outside git"), ("local", "tracked")))
with ThreadPoolExecutor(8) as pool:
    wrong = [w for w in pool.map(lambda a: case(a[0], *a[1]), enumerate(rows)) if w]
print(f"{len(rows)} forms, {len(wrong)} wrong", *wrong[:5], sep="\n")
PY
)"
if [ "$(head -1 <<<"$sheets")" = "216 forms, 0 wrong" ]; then ok "refused under test, named once green before, silent elsewhere (216 forms)"
else bad "a sheet not ready to close" "$sheets"; fi

echo
echo "passed: $pass   failed: $fail"
[ "$fail" -eq 0 ]
