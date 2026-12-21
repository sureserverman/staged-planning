#!/usr/bin/env python3
"""statusline-provider — the plan progress bar as a Codex status-line provider.

Codex's footer ("Custom status line", experimental) takes its content from a stdio MCP
server the user picks in /statusline. This is that server: one tool, `Plan progress`,
whose `statusline` entrypoint Codex reads with `resources/read`, sending the displayed
thread's snapshot. A provider replaces Codex's own status line, so the provider draws
that line first: the items in the user's `tui.status_line`, which the snapshot lists in
config.statusline_items, in the words and colours Codex uses (measured on codex-cli
0.177.3). Below it come the plans in flight in the thread's folder, one row per plan,
each the line Claude Code's status line shows (tree glyph, name column, bar, counts,
stage and task, in the same colours), from plan-progress.py, the renderer every host
ships. An item the snapshot and git cannot supply is left out; task-progress is
one, since Codex does not send its task list. No items and no plan returns a null tree,
which clears the footer.

Protocol: one JSON-RPC message per line on stdin and stdout, standard library only.
Nothing but replies goes to stdout.

Codex gives each read 5 seconds. The renderer call is bounded well inside that, and a
call that is slow or fails returns the last tree drawn for that folder.

The plugin's .mcp.json starts it with `"cwd": "."`: Codex runs a plugin's server from
the session folder and does not expand ${PLUGIN_ROOT}, but resolves a relative cwd
against the plugin root (measured on codex-cli 0.177.1).
"""
import json
import os
import re
import socket
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RENDERER = ROOT / "skills" / "executing-plans" / "scripts" / "plan-progress.py"
URI = "ui://planning/plan-progress"
STATE_KEY = "com.openai/codex-statusline-state"
# The oldest Codex whose tree is known to take what a row uses (`#RRGGBB` colours and
# text.preserveWhitespace, read from the 0.178.0 and 0.179.0 binaries' own reference);
# an older or unnamed one gets a string.
MIN_VERSION = (0, 178, 0)
# plan-progress.py waits up to 3 s for a slow records home before drawing without it
# (CHILD_DEADLINE_S); 4 s leaves it that and start-up, inside Codex's 5 s per read.
RENDER_TIMEOUT = 4.0
# Codex refuses a tree over 256 nodes. node_count() counts strings too, so the plan
# rows are cut to what fits under the item line.
MAX_NODES = 256
MAX_ROWS = 20
# Each git call for git-branch and branch-changes; a slow one drops the item.
GIT_TIMEOUT = 1.0
SEP = " · "
BAR_WIDTH = 20
# A piece's colour is the renderer's `#rrggbb` (a Color in Codex's tree) or nothing.
HEX = re.compile(r"^#[0-9a-fA-F]{6}$")
# The tree has no dim attribute: a dimmed piece takes the colour Codex gives metadata.
DIM_COLOUR = "status-metadata"
TOOL = {
    "name": "plan_progress",
    "title": "Plan progress",
    "description": "The plan progress bar for runs in flight in this folder.",
    "inputSchema": {"type": "object", "properties": {}},
    "_meta": {"openai/ui": {"entrypoints": [{"type": "statusline", "resourceUri": URI}]}},
}
LAST = {}


class UnknownMethod(Exception):
    pass


def version_tuple(v):
    try:
        return tuple(int(x) for x in str(v).split("-")[0].split("."))
    except ValueError:
        return None


def groups_for(cwd):
    """plan-progress.py --json's groups for `cwd`, or None when the call fails."""
    try:
        r = subprocess.run([sys.executable, str(RENDERER), "--json"],
                           input=json.dumps({"cwd": cwd}), capture_output=True, text=True,
                           timeout=RENDER_TIMEOUT, cwd=cwd)
    except (OSError, subprocess.TimeoutExpired):
        return None
    if r.returncode != 0:
        return None
    try:
        return json.loads(r.stdout or "{}").get("groups") or []
    except ValueError:
        return None


def node_count(node):
    if node is None:
        return 0
    if isinstance(node, str):
        return 1
    return 1 + sum(node_count(c) for c in node.get("children") or [])


def git(cwd, *args):
    """git's stdout, stripped, or None when the call fails or is slow."""
    try:
        r = subprocess.run(["git", "-C", cwd, *args], capture_output=True, text=True,
                           timeout=GIT_TIMEOUT)
    except (OSError, subprocess.TimeoutExpired):
        return None
    return r.stdout.strip() if r.returncode == 0 else None


def branch_changes(cwd):
    """Codex's `+a -d`: lines the branch's commits changed since it left the default
    branch; the working tree is not counted. "No changes" when there are none."""
    if git(cwd, "rev-parse", "--verify", "-q", "HEAD") is None:
        return None
    base = None
    for ref in (git(cwd, "symbolic-ref", "-q", "--short", "refs/remotes/origin/HEAD"),
                "main", "master"):
        if ref and git(cwd, "rev-parse", "--verify", "-q", ref + "^{commit}") is not None:
            base = ref
            break
    if base is None:
        return None
    out = git(cwd, "diff", "--numstat", base + "...HEAD")
    if out is None:
        return None
    added = deleted = 0
    for line in out.splitlines():
        a, d = (line.split("\t") + ["", ""])[:2]
        added += int(a) if a.isdigit() else 0
        deleted += int(d) if d.isdigit() else 0
    return f"+{added} -{deleted}" if added or deleted else "No changes"


def limit_left(state, minutes, which):
    """`N% left` for the rate-limit window of `minutes`; else the `which` window."""
    limits = (state.get("account") or {}).get("rate_limits") or []
    limits = sorted(limits, key=lambda l: l.get("limit_id") != "codex")
    for lim in limits:
        for w in (lim.get("primary_limit"), lim.get("secondary_limit")):
            if w and w.get("window_minutes") == minutes and w.get("used_percent") is not None:
                return max(0, round(100 - w["used_percent"]))
    for lim in limits[:1]:
        w = lim.get(which)
        if w and w.get("used_percent") is not None:
            return max(0, round(100 - w["used_percent"]))
    return None


def item_text(item, state, cwd):
    """(text, colour) for one status-line item, or None when it cannot be drawn."""
    thread = state.get("thread") or {}
    model = thread.get("model") or {}
    context = ((thread.get("usage") or {}).get("context")) or {}
    approval = thread.get("approval") or {}
    if item == "model":
        return model.get("display_name"), "status-model"
    if item == "model-with-reasoning":
        name = model.get("display_name")
        return (name and f"{name} {model.get('reasoning_level') or 'default'}"), "status-model"
    if item == "reasoning":
        return model.get("reasoning_level") or "default", "status-model"
    if item == "provider":
        return model.get("provider"), "status-model"
    if item == "current-dir":
        home = os.path.expanduser("~")
        shown = cwd
        if cwd and home not in ("", "/") and (cwd == home or cwd.startswith(home + os.sep)):
            shown = "~" + cwd[len(home):]
        return shown, "status-path"
    if item == "project-name":
        top = git(cwd, "rev-parse", "--show-toplevel") if cwd else None
        return (top or cwd) and os.path.basename(top or cwd), "status-path"
    if item == "hostname":
        return socket.gethostname().split(".")[0], "status-path"
    if item == "git-branch":
        return cwd and git(cwd, "branch", "--show-current"), "status-branch"
    if item == "branch-changes":
        return cwd and branch_changes(cwd), "status-branch"
    if item == "run-state":
        s = (thread.get("agent") or {}).get("state")
        return s and s.capitalize(), "status-state"
    if item == "permissions":
        return (thread.get("permissions") or {}).get("display_name"), "status-mode"
    if item == "approval-mode":
        if approval.get("reviewer") == "auto-review":
            return "Approve for me", "status-mode"
        policy = approval.get("policy")
        return ("Ask for approval" if policy == "on-request" else policy), "status-mode"
    if item in ("context-used", "context-remaining"):
        used = context.get("used_percentage")
        used = 0 if used is None else round(used)
        if item == "context-used":
            return f"Context {used}% used", "status-usage"
        return f"Context {max(0, 100 - used)}% left", "status-usage"
    if item == "five-hour-limit":
        left = limit_left(state, 300, "primary_limit")
        return left is not None and f"5h {left}% left", "status-limit"
    if item == "weekly-limit":
        left = limit_left(state, 10080, "secondary_limit")
        return left is not None and f"weekly {left}% left", "status-limit"
    if item == "codex-version":
        v = (state.get("app") or {}).get("cli_version")
        return v and f"v{v}", "status-metadata"
    if item in ("thread-name", "thread-title"):
        return thread.get("name"), "status-thread"
    if item == "profile":
        return (state.get("config") or {}).get("profile"), "status-metadata"
    return None, None


def items_line(state, cwd):
    """Codex's own status line, as one text element, or None when it would be empty."""
    items = (state.get("config") or {}).get("statusline_items") or []
    children = []
    for item in items:
        if not isinstance(item, str):
            continue
        text, colour = item_text(item, state, cwd)
        if not text:
            continue
        if children:
            children.append(SEP)
        children.append({"type": "text", "props": {"color": colour}, "children": [str(text)]})
    return {"type": "text", "children": children} if children else None


def span_node(text, colour):
    """One piece of a row: a bare string, or a text element when it has a colour."""
    return {"type": "text", "props": {"color": colour}, "children": [text]} if colour else text


def row(g):
    """One plan's row: the renderer's own text line, piece for piece.

    `line_spans` is the status line Claude Code shows, split at its colour codes: the
    tree glyph under a master, the name padded to the shared column, the 20-cell bar,
    the counts, the stage and task. Each piece keeps the renderer's `#rrggbb`; a dimmed
    piece takes Codex's status-metadata colour, the tree has no dim. The pieces sit in
    one text element with preserveWhitespace, which keeps the padding between the name
    and the bar, so the bars of a master and its sub-plans start on one column.
    """
    children = []
    spans = g.get("line_spans")
    for s in spans if isinstance(spans, list) else []:
        text = s.get("text") if isinstance(s, dict) else None
        if not isinstance(text, str) or not text:
            continue
        colour = s.get("color")
        if not (isinstance(colour, str) and HEX.match(colour)):
            colour = DIM_COLOUR if s.get("dim") is True else None
        children.append(span_node(text, colour))
    if not children:
        # A renderer from before line_spans: the same pieces, with no shared name column.
        done, total = g.get("done") or 0, g.get("total") or 0
        filled = min(BAR_WIDTH, max(0, round(BAR_WIDTH * done / total))) if total else 0
        pct = done * 100 // total if total else 0
        tail = str(g.get("tail") or "").strip()
        children = [
            "\u2699 %s " % g.get("name", "plan"),
            span_node("\u2590", DIM_COLOUR),
            span_node("\u2588" * filled, "status-progress"),
            span_node("\u2591" * (BAR_WIDTH - filled) + "\u258c", DIM_COLOUR),
            " %d/%d (%d%%)%s" % (done, total, pct, " " + tail if tail else ""),
        ]
        children = [c for c in children if not isinstance(c, dict) or c["children"][0]]
    return {"type": "text", "props": {"preserveWhitespace": True}, "children": children}


def render(state):
    """The UI tree for one read: a literal string, a column of rows, or None."""
    app = state.get("app") or {}
    v = version_tuple(app.get("cli_version")) if app.get("cli_version") else None
    if v is None or v < MIN_VERSION:
        return "Plan progress needs Codex %s or later" % ".".join(map(str, MIN_VERSION))
    cwd = ((state.get("thread") or {}).get("workspace") or {}).get("cwd")
    if not cwd or not Path(cwd).is_dir():
        cwd = None
    line = items_line(state, cwd)
    if cwd is None:
        return line
    groups = groups_for(cwd)
    if groups is None:
        rows = LAST.get(cwd, [])
    else:
        rows = [row(g) for g in groups[:MAX_ROWS]]
        # Room for the column, the item line and a "+N more plans" row.
        budget = MAX_NODES - 1 - node_count(line) - 3
        while rows and sum(node_count(r) for r in rows) > budget:
            rows.pop()
        if len(rows) < len(groups):
            rows.append({"type": "text", "props": {"color": "status-metadata"},
                         "children": [f"+{len(groups) - len(rows)} more plans"]})
        LAST[cwd] = rows
    children = ([line] if line else []) + rows
    if not children:
        return None
    return {"type": "col", "props": {"gap": 0}, "children": children}


def respond(method, params):
    if method == "initialize":
        return {"protocolVersion": params.get("protocolVersion") or "2025-06-18",
                "capabilities": {"tools": {}, "resources": {}},
                "serverInfo": {"name": "planning", "version": "1"}}
    if method == "ping":
        return {}
    if method == "tools/list":
        return {"tools": [TOOL]}
    if method == "tools/call":
        if params.get("name") != TOOL["name"]:
            raise ValueError("unknown tool")
        return {"content": [{"type": "text", "text": "Pick Plan progress in /statusline."}]}
    if method == "resources/list":
        return {"resources": [{"name": "plan-progress", "uri": URI, "mimeType": "application/json"}]}
    if method == "resources/templates/list":
        return {"resourceTemplates": []}
    if method == "resources/read":
        if params.get("uri") != URI:
            raise ValueError("unknown resource")
        state = (params.get("_meta") or {}).get(STATE_KEY) or {}
        return {"contents": [{"uri": URI, "mimeType": "application/json",
                              "text": json.dumps(render(state), ensure_ascii=False)}]}
    raise UnknownMethod(method)


def main():
    for line in sys.stdin:
        if not line.strip():
            continue
        reply = {"jsonrpc": "2.0", "id": None}
        try:
            req = json.loads(line)
            if not isinstance(req, dict) or not isinstance(req.get("method"), str):
                reply["error"] = {"code": -32600, "message": "Invalid request"}
            elif "id" not in req:
                continue
            else:
                reply["id"] = req["id"]
                reply["result"] = respond(req["method"], req.get("params") or {})
        except json.JSONDecodeError:
            reply["error"] = {"code": -32700, "message": "Parse error"}
        except UnknownMethod:
            reply["error"] = {"code": -32601, "message": "Method not found"}
        except (TypeError, ValueError, AttributeError, KeyError):
            reply["error"] = {"code": -32602, "message": "Invalid parameters"}
        sys.stdout.write(json.dumps(reply) + "\n")
        sys.stdout.flush()


if __name__ == "__main__":
    main()
