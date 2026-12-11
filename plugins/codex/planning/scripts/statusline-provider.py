#!/usr/bin/env python3
"""statusline-provider — the plan progress bar as a Codex status-line provider.

Codex's footer ("Custom status line", experimental) takes its content from a stdio MCP
server the user picks in /statusline. This is that server: one tool, `Plan progress`,
whose `statusline` entrypoint Codex reads with `resources/read`, sending the displayed
thread's snapshot. The provider asks the plugin's own plan-progress.py, the renderer
every host ships, for the plans in flight in the thread's folder, and returns one row
per plan: name, bar, counts, and the stage and task. No plan in flight returns a null
tree, which clears the footer.

Protocol: one JSON-RPC message per line on stdin and stdout, standard library only.
Nothing but replies goes to stdout.

Codex gives each read 5 seconds. The renderer call is bounded well inside that, and a
call that is slow or fails returns the last tree drawn for that folder.

The plugin's .mcp.json starts it with `"cwd": "."`: Codex runs a plugin's server from
the session folder and does not expand ${PLUGIN_ROOT}, but resolves a relative cwd
against the plugin root (measured on codex-cli 0.177.1).
"""
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RENDERER = ROOT / "skills" / "executing-plans" / "scripts" / "plan-progress.py"
URI = "ui://planning/plan-progress"
STATE_KEY = "com.openai/codex-statusline-state"
# The first Codex version this was measured on; an older or unnamed one gets a string.
MIN_VERSION = (0, 177, 1)
# plan-progress.py waits up to 3 s for a slow records home before drawing without it
# (CHILD_DEADLINE_S); 4 s leaves it that and start-up, inside Codex's 5 s per read.
RENDER_TIMEOUT = 4.0
# Codex refuses a tree over 256 nodes; a row is at most 9.
MAX_ROWS = 20
BAR_WIDTH = 20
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


def row(g):
    done, total = g.get("done") or 0, g.get("total") or 0
    filled = min(BAR_WIDTH, max(0, round(BAR_WIDTH * done / total))) if total else 0
    pct = round(100 * done / total) if total else 0
    children = [
        {"type": "bold", "children": [str(g.get("name", "plan"))]},
        # One item: in a row, separate elements are split by the gap.
        {"type": "text", "children": [
            {"type": "text", "props": {"color": "status-progress"}, "children": ["█" * filled]},
            {"type": "text", "props": {"color": "status-metadata"}, "children": ["░" * (BAR_WIDTH - filled)]},
        ]},
        {"type": "text", "children": [f"{done}/{total} ({pct}%)"]},
    ]
    if g.get("tail"):
        children.append({"type": "text", "props": {"color": "status-metadata"},
                         "children": [str(g["tail"]).lstrip("· ").strip()]})
    return {"type": "row", "props": {"gap": 1}, "children": children}


def render(state):
    """The UI tree for one read: a literal string, a column of rows, or None."""
    app = state.get("app") or {}
    v = version_tuple(app.get("cli_version")) if app.get("cli_version") else None
    if v is None or v < MIN_VERSION:
        return "Plan progress needs Codex %s or later" % ".".join(map(str, MIN_VERSION))
    cwd = ((state.get("thread") or {}).get("workspace") or {}).get("cwd")
    if not cwd or not Path(cwd).is_dir():
        return None
    groups = groups_for(cwd)
    if groups is None:
        return LAST.get(cwd)
    rows = [row(g) for g in groups[:MAX_ROWS]]
    if len(groups) > MAX_ROWS:
        rows.append({"type": "text", "props": {"color": "status-metadata"},
                     "children": [f"+{len(groups) - MAX_ROWS} more plans"]})
    tree = {"type": "col", "props": {"gap": 0}, "children": rows} if groups else None
    LAST[cwd] = tree
    return tree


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
