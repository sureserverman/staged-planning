#!/usr/bin/env python3
"""Fixture suite for the OpenCode fork of context-usage.py — run directly:
    python3 hosts/opencode/tests/test-opencode-context-usage.py

The fork reads OpenCode 2's session store: `session_v2` (sessions), `session_message`
(each message's JSON in `data`, its kind in `type`) and `session_part` (each tool call's
JSON). Asserted on synthetic stores built here (no real store enters
the repo):
  - with no --session, the newest top-level session whose directory is the cwd is read;
    a subagent's session (parent_id set) in the same folder never is, however new;
    --session wins;
  - `now` is the last assistant message with token usage: input + cache.read +
    cache.write; a message with no tokens (an error) is skipped;
  - a finished `shell` part whose command commits `Stage N green` marks a stage
    boundary; one still running, or failed, does not; a completed compaction resets
    the baseline;
  - a store holding only the version 1 tables answers `unknown`, and says why.

Stdlib only.
"""
import base64
import gzip
import json
import os
import sqlite3
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(os.path.dirname(HERE)))
SCRIPT = os.path.join(REPO, "hosts", "opencode", "overrides", "skills", "executing-plans",
                      "scripts", "context-usage.py")

FAILURES = []


def check(cond, msg):
    print(f"  {'ok' if cond else 'FAIL'}: {msg}")
    if not cond:
        FAILURES.append(msg)


V2 = """
create table session_v2 (id text primary key, parent_id text, directory text, time_created integer,
                         time_updated integer);
create table session_message (id text primary key, session_id text, type text, seq integer,
                              time_created integer, time_updated integer, data text);
create table session_part (message_id text, session_id text, ordinal integer, type text,
                           call_id text, time_created integer, time_updated integer, data text);
"""
V1 = """
create table session (id text primary key, parent_id text, directory text, time_updated integer);
create table message (id text primary key, session_id text, time_created integer, data text);
create table part (id text primary key, message_id text, session_id text, time_created integer, data text);
"""

MODEL = {"id": "kimi-k3", "providerID": "ollama-cloud"}


def assistant(inp, read=0, write=0, tokens=True):
    d = {"agent": "build", "model": MODEL, "content": [], "time": {"created": 1}}
    if tokens:
        d["tokens"] = {"input": inp, "output": 10, "reasoning": 0, "cache": {"read": read, "write": write}}
    else:
        d["error"] = {"type": "unknown", "message": "failed"}
    return d


def shell(command, status="completed"):
    return {"type": "tool", "id": "call", "name": "shell", "executed": status == "completed",
            "state": {"status": status, "input": {"command": command}}}


class Store:
    def __init__(self, path, schema=V2):
        self.con = sqlite3.connect(path)
        self.con.executescript(schema)
        self.t = 0

    def session(self, sid, directory, parent=None, updated=None):
        self.t += 1
        self.con.execute("insert into session_v2 values (?, ?, ?, ?, ?)",
                         (sid, parent, directory, self.t, updated if updated is not None else self.t))

    def message(self, sid, kind, data, parts=()):
        self.t += 1
        mid = f"msg_{self.t}"
        self.con.execute("insert into session_message values (?, ?, ?, ?, ?, ?, ?)",
                         (mid, sid, kind, self.t, self.t, self.t, json.dumps(data)))
        for i, p in enumerate(parts):
            self.con.execute("insert into session_part values (?, ?, ?, ?, ?, ?, ?, ?)",
                             (mid, sid, i, p.get("type", "tool"), "call", self.t, self.t, json.dumps(p)))
        return mid

    def catalog(self, provider, model, context):
        """OpenCode 2.5.1's model catalog: the `kv` row `models-dev:v7:catalog`, whose
        `base` is base64 of gzipped JSON, a list of providers each with a models list."""
        base = [{"info": {"id": "other"}, "models": [{"id": model, "limit": {"context": 5}}]},
                {"info": {"id": provider}, "models": [{"id": model, "limit": {"context": context,
                                                                               "output": 1}}]}]
        value = {"updatedAt": 1, "version": "2.5.1",
                 "base": base64.b64encode(gzip.compress(json.dumps(base).encode())).decode()}
        self.con.execute("create table if not exists kv (key text primary key, value text, "
                         "time_created integer, time_updated integer)")
        self.con.execute("insert into kv values (?, ?, 1, 1)", ("models-dev:v7:catalog", json.dumps(value)))

    def close(self):
        self.con.commit()
        self.con.close()


def run(db, cwd, *args):
    env = {k: v for k, v in os.environ.items()
           if k not in ("XDG_DATA_HOME", "XDG_CACHE_HOME", "XDG_CONFIG_HOME")}
    env["HOME"] = cwd
    r = subprocess.run([sys.executable, SCRIPT, "--transcript", db, "--format", "json", *args],
                       cwd=cwd, env=env, capture_output=True, text=True)
    try:
        return r.returncode, json.loads(r.stdout)
    except ValueError:
        return r.returncode, {"_raw": r.stdout + r.stderr}


def main():
    tmp = tempfile.mkdtemp(prefix="oc-ctx-")
    work = os.path.realpath(os.path.join(tmp, "work"))
    other = os.path.join(tmp, "other")
    os.makedirs(work)
    os.makedirs(other)

    print("the session read: newest top-level of the folder; a subagent's never; --session wins")
    db = os.path.join(tmp, "a.db")
    s = Store(db)
    s.session("ses_old", work, updated=10)
    s.message("ses_old", "assistant", assistant(100))
    s.session("ses_new", work, updated=20)
    s.message("ses_new", "user", {"text": "go", "time": {"created": 1}})
    s.message("ses_new", "assistant", assistant(200, read=50, write=5))
    s.session("ses_child", work, parent="ses_new", updated=99)
    s.message("ses_child", "assistant", assistant(9999))
    s.session("ses_elsewhere", other, updated=50)
    s.message("ses_elsewhere", "assistant", assistant(7777))
    s.close()
    rc, out = run(db, work, "--window", "1000")
    check(rc == 0, "exit 0")
    check(out.get("session") == "ses_new", f"the newest top-level session of the folder (got {out.get('session')})")
    check(out.get("now") == 255, f"now = input + cache.read + cache.write = 255 (got {out.get('now')})")
    check(out.get("verdict") == "continue" and out.get("pct") == 25.5, f"pct 25.5, continue (got {out.get('pct')}, {out.get('verdict')})")
    rc, out = run(db, work, "--window", "1000", "--session", "ses_old")
    check(out.get("session") == "ses_old" and out.get("now") == 100, "--session wins")

    print("now: the last assistant message with usage; one with no tokens is skipped")
    db = os.path.join(tmp, "b.db")
    s = Store(db)
    s.session("ses_1", work)
    s.message("ses_1", "assistant", assistant(300, read=100))
    s.message("ses_1", "assistant", assistant(0, tokens=False))
    s.message("ses_1", "idle", {"outcome": "succeeded", "time": {"created": 1}})
    s.close()
    rc, out = run(db, work, "--window", "1000")
    check(out.get("now") == 400, f"the errored message is skipped (now {out.get('now')})")
    check(out.get("model") == "ollama-cloud/kimi-k3", f"the model is provider/id (got {out.get('model')})")

    print("the window comes from the models cache for that provider/model")
    models = os.path.join(tmp, "models.json")
    with open(models, "w") as fh:
        json.dump({"ollama-cloud": {"models": {"kimi-k3": {"limit": {"context": 800}}}}}, fh)
    rc, out = run(db, work, "--models", models)
    check(out.get("window") == 800 and out.get("verdict") == "continue" and out.get("pct") == 50.0,
          f"window 800 from the cache, pct 50.0 (got {out.get('window')}, {out.get('pct')})")

    print("OpenCode 2.5.1 writes no models cache: the window comes from the store's catalog")
    db = os.path.join(tmp, "cat.db")
    s = Store(db)
    s.session("ses_1", work)
    s.message("ses_1", "assistant", assistant(300, read=100))
    s.catalog("ollama-cloud", "kimi-k3", 1000)
    s.close()
    rc, out = run(db, work)
    check(out.get("window") == 1000 and out.get("pct") == 40.0 and out.get("verdict") == "continue",
          f"window 1000 from the catalog, pct 40.0 (got {out.get('window')}, {out.get('pct')}, {out.get('reason')})")
    check("catalog" in str(out.get("window_source")), f"the source names the catalog ({out.get('window_source')})")

    print("a limit.context the user sets in opencode.json wins, as OpenCode applies it")
    cfg = os.path.join(work, ".config", "opencode")
    os.makedirs(cfg)
    with open(os.path.join(cfg, "opencode.json"), "w") as fh:
        json.dump({"provider": {"ollama-cloud": {"models": {"kimi-k3": {"limit": {"context": 800}}}}}}, fh)
    rc, out = run(db, work)
    check(out.get("window") == 800 and out.get("pct") == 50.0,
          f"the user's config: window 800 (got {out.get('window')}, {out.get('window_source')})")
    with open(os.path.join(work, "opencode.json"), "w") as fh:
        json.dump({"provider": {"ollama-cloud": {"models": {"kimi-k3": {"limit": {"context": 500}}}}}}, fh)
    rc, out = run(db, work)
    check(out.get("window") == 500, f"the project's opencode.json wins over the user's (got {out.get('window')})")
    rc, out = run(db, work, "--window", "2000")
    check(out.get("window") == 2000, f"--window still wins (got {out.get('window')})")
    os.remove(os.path.join(work, "opencode.json"))
    with open(os.path.join(cfg, "opencode.json"), "w") as fh:
        fh.write("{ not json")
    rc, out = run(db, work)
    check(out.get("window") == 1000, f"an unreadable config is passed over (got {out.get('window')})")
    os.remove(os.path.join(cfg, "opencode.json"))

    print("a finished shell part committing `Stage N green` marks a boundary; others do not")
    db = os.path.join(tmp, "c.db")
    s = Store(db)
    s.session("ses_1", work)
    s.message("ses_1", "assistant", assistant(100))
    s.message("ses_1", "assistant", assistant(250), parts=[shell('git commit -q -m "Stage 1 green"')])
    s.message("ses_1", "assistant", assistant(300), parts=[shell('git commit -m "Stage 2 green"', status="running")])
    s.message("ses_1", "assistant", assistant(320), parts=[shell('git commit -m "Stage 2 green"', status="error")])
    s.message("ses_1", "assistant", assistant(330), parts=[shell('git log --grep "Stage 2 green"')])
    s.message("ses_1", "compaction", {"status": "completed", "reason": "auto", "summary": "s",
                                      "tokens": {"input": 999, "output": 1, "reasoning": 0, "cache": {"read": 0, "write": 0}},
                                      "time": {"created": 1}})
    s.message("ses_1", "assistant", assistant(50))
    s.message("ses_1", "assistant", assistant(90), parts=[shell('git add -A && git commit -m "Stage 2 green"')])
    s.close()
    rc, out = run(db, work, "--window", "1000")
    costs = out.get("stage_costs") or []
    check([c.get("stage") for c in costs] == [1, 2], f"stages 1 and 2 are boundaries, once each (got {costs})")
    check(costs[:1] and costs[0].get("cost") == 150, f"Stage 1 cost 250 - 100 = 150 (got {costs[:1]})")
    check(len(costs) > 1 and costs[1].get("cost") == 40 and costs[1].get("after_compaction") is True,
          f"Stage 2 cost 90 - 50 = 40, after the compaction (got {costs[1:]})")
    check(out.get("compactions") == 1, f"one compaction (got {out.get('compactions')})")
    check(out.get("now") == 90, f"a compaction's own tokens are never now (got {out.get('now')})")

    print("dead weight with no --plan: the run state names the plan, found at or above the folder")
    plan = os.path.join(REPO, "core", "skills", "executing-plans", "tests", "fixtures",
                        "context-usage", "plan.md")
    db = os.path.join(tmp, "dw.db")
    s = Store(db)
    s.session("ses_1", work)
    s.message("ses_1", "assistant", assistant(100))
    s.message("ses_1", "assistant", assistant(120), parts=[shell('git commit -m "Stage 1 green"')])
    s.message("ses_1", "assistant", assistant(300))
    s.close()
    rc, out = run(db, work, "--window", "1000")
    check(out.get("disjoint") is None, f"no run state: disjoint null (got {out.get('disjoint')})")
    os.makedirs(os.path.join(work, ".claude"))
    state = os.path.join(work, ".claude", "plan-progress.json")
    with open(state, "w") as fh:
        json.dump({"plan": plan}, fh)
    rc, out = run(db, work, "--window", "1000", "--next-stage", "3")
    check(out.get("disjoint") is True and out.get("verdict") == "handoff",
          f"the run state's plan: Stage 3 disjoint, pct 30 > 25, handoff "
          f"(got {out.get('disjoint')}, {out.get('reason')})")
    with open(state, "w") as fh:
        fh.write("{ not json")
    rc, out = run(db, work, "--window", "1000")
    check(rc == 0 and out.get("disjoint") is None, f"an unreadable run state: disjoint null, exit 0 (rc={rc})")
    os.remove(state)
    os.rmdir(os.path.join(work, ".claude"))

    print("a store with only the version 1 tables is unknown, and says why")
    db = os.path.join(tmp, "v1.db")
    con = sqlite3.connect(db)
    con.executescript(V1)
    con.execute("insert into session values ('ses_v1', null, ?, 1)", (work,))
    con.execute("insert into message values ('m', 'ses_v1', 1, ?)",
                (json.dumps({"role": "assistant", "tokens": {"input": 5, "cache": {"read": 0, "write": 0}}}),))
    con.commit()
    con.close()
    rc, out = run(db, work, "--window", "1000")
    check(rc == 0 and out.get("verdict") == "unknown", f"verdict unknown, exit 0 (got {rc}, {out.get('verdict')})")
    check("session_v2" in str(out.get("reason")) and "version 1" in str(out.get("reason")),
          f"the reason names the missing version 2 tables (got {out.get('reason')!r})")

    print("no session for this folder is unknown")
    os.makedirs(other + "-none")
    rc, out = run(os.path.join(tmp, "a.db"), other + "-none", "--window", "1000")
    check(out.get("verdict") == "unknown" and "directory" in str(out.get("reason")),
          f"unknown, naming the directory (got {out.get('reason')!r})")

    if FAILURES:
        print(f"\n{len(FAILURES)} FAILED")
        return 1
    print("\nall passed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
