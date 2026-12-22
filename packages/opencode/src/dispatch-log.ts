/**
 * dispatch-log — the OpenCode adapter for hooks/dispatch-log.sh.
 *
 * The line writer has one copy: ../hooks/dispatch-log.sh, shipped from core with one key
 * renamed by this host's build (the agent is `agent_name`, an untyped call `general`), so
 * its properties hold here: it never blocks, it is inert unless
 * .claude/plan-progress.json exists, and it writes .claude/dispatch-log.jsonl with
 * O_NOFOLLOW, mode 0600. This adapter reshapes what an OpenCode 2 plugin sees into the
 * payload the script reads, with CLAUDE_PROJECT_DIR set to the location's project
 * directory (else its directory):
 *   dispatch  tool hook `execute.before`, tool `subagent` ->
 *             {"hook_event_name":"PreToolUse","tool_name":"Task",
 *              "tool_input":{"agent_name":input.agent,"description":input.description}}
 *   start     event `session.created` whose data has a parentID ->
 *             {"hook_event_name":"SubagentStart","agent_id":data.sessionID,"agent_type":data.agent}
 *   stop      the first `session.execution.succeeded|failed|interrupted` of a child
 *             session -> {"hook_event_name":"SubagentStop","agent_id":data.sessionID}. One this
 *             process saw starting is known; any other is looked up, as a child outlives a
 *             server restart and its end would else never be written. A child resumed after
 *             a restart can get a second stop line, which pairs with the same start.
 * A V2 subagent always runs in the background: its tool call returns at once with the
 * child's sessionID and status "running", so the call's end is not the child's. The stop
 * is the child's own end. A child resumed in the same process is not logged again, so
 * review-ledger-check.py --unstopped pairs one start with one stop.
 *
 * IT NEVER THROWS OR WAITS. A throw from a tool hook fails the call, and a dispatch must
 * never fail because logging did. Every hook and the event listener return normally on
 * every path: a malformed payload, a missing or failing script, a value JSON cannot
 * encode. The tool hook queues its line and returns; each line waits for the script
 * before the next, so lines keep their order.
 *
 * Erasable TypeScript only, as proof-guard.ts.
 */
import { resolve } from "node:path";
import { fileURLToPath } from "node:url";
import { runScript } from "./proof-guard.ts";

export type Options = { hooksDir?: string; timeoutMs?: number };

const DEFAULT_HOOKS = fileURLToPath(new URL("../hooks/", import.meta.url));
const ENDS = ["session.execution.succeeded", "session.execution.failed", "session.execution.interrupted"];
// Children seen starting and not yet ended. Bounded, as a session can spawn many.
const OPEN_MAX = 1024;

function str(v: unknown): string | undefined {
  return typeof v === "string" && v ? v : undefined;
}

export function createDispatchLog(opts: Options = {}) {
  const hooksDir = opts.hooksDir ?? DEFAULT_HOOKS;
  const timeoutMs = opts.timeoutMs ?? 10000;
  return async (ctx: any): Promise<() => void> => {
    let project = "";
    try {
      project = str(ctx?.location?.project?.directory) ?? str(ctx?.location?.directory) ?? "";
    } catch {
      project = "";
    }
    // One line at a time, in the order they were asked for.
    let chain: Promise<void> = Promise.resolve();
    const feed = (payload: object): Promise<void> => {
      let input = "";
      try {
        input = JSON.stringify(payload);
      } catch {
        return chain;
      }
      chain = chain.then(async () => {
        try {
          await runScript(resolve(hooksDir, "dispatch-log.sh"), input,
            { ...process.env, CLAUDE_PROJECT_DIR: project }, timeoutMs);
        } catch {
          // never surfaces: see the header
        }
      });
      return chain;
    };
    const open = new Set<string>();
    const ended = new Set<string>();
    // Bounded: events are handled one at a time, so a lookup that hangs would stop the log.
    const isChild = async (id: string): Promise<boolean> => {
      let timer: ReturnType<typeof setTimeout> | undefined;
      try {
        const late = new Promise<undefined>((done) => { timer = setTimeout(done, Math.min(timeoutMs, 2000), undefined); });
        return str((await Promise.race([ctx.session.get({ sessionID: id }), late]))?.parentID) !== undefined;
      } finally {
        clearTimeout(timer);
      }
    };
    const onEvent = async (ev: any): Promise<void> => {
      try {
        const data = ev?.data;
        const id = str(data?.sessionID);
        if (!id) return;
        if (ev.type === "session.created") {
          if (!str(data.parentID)) return;
          open.add(id);
          while (open.size > OPEN_MAX) open.delete(open.values().next().value as string);
          await feed({ hook_event_name: "SubagentStart", agent_id: id, agent_type: str(data.agent) });
        } else if (ENDS.includes(ev.type) && !ended.has(id) && (open.delete(id) || await isChild(id))) {
          ended.add(id);
          while (ended.size > OPEN_MAX) ended.delete(ended.values().next().value as string);
          await feed({ hook_event_name: "SubagentStop", agent_id: id });
        }
      } catch {
        // never surfaces
      }
    };

    await ctx.tool.hook("execute.before", async (event: any): Promise<void> => {
      try {
        if (event?.tool !== "subagent") return;
        const input = event.input ?? {};
        if (typeof input !== "object") return;
        // Queued, not awaited: the subagent call never waits on the log. `chain` keeps
        // the lines in order.
        void feed({ hook_event_name: "PreToolUse", tool_name: "Task",
                    tool_input: { agent_name: input.agent, description: input.description } });
      } catch {
        // never surfaces
      }
    });

    const controller = new AbortController();
    try {
      const stream = ctx.event.subscribe({ types: ["session.created", ...ENDS], signal: controller.signal });
      void (async () => {
        try {
          for await (const ev of stream) await onEvent(ev);
        } catch {
          // the stream ended or failed: nothing more to log
        }
      })();
    } catch {
      // no event stream: dispatch lines only
    }
    return () => controller.abort();
  };
}
