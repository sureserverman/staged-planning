/**
 * commit-check — the OpenCode adapter for hooks/commit-check.sh.
 *
 * The check has one copy: ../hooks/commit-check.sh and commit_check.py beside it, shipped
 * from core unchanged. This adapter registers `execute.after` for the `shell` tool, pipes
 * {"hook_event_name","tool_input":{"command":…},"cwd":…,"session_id":…} to the script once
 * the command has run (a child agent has a session of its own), and adds what the script says to the result the model reads: a text part of a
 * completed call's content, or the end of a failed call's message. `cwd` is the call's
 * `workdir` resolved against the plugin's location when it names one, else the location's
 * directory.
 *
 * It FAILS OPEN: a script that cannot run, times out or prints anything else adds nothing,
 * and the command's own result is never altered or lost.
 *
 * Erasable TypeScript only, as in proof-guard.ts.
 */
import { resolve } from "node:path";
import { fileURLToPath } from "node:url";
import { runScript, type Options } from "./proof-guard.ts";

const DEFAULT_HOOKS = fileURLToPath(new URL("../hooks/", import.meta.url));

/** What the script has to tell the agent, or "". */
export async function commitNote(
  command: string,
  cwd: string,
  hooksDir: string = DEFAULT_HOOKS,
  timeoutMs = 30000,
  session = "",
): Promise<string> {
  try {
    const r = await runScript(resolve(hooksDir, "commit-check.sh"),
      JSON.stringify({ hook_event_name: "PostToolUse", tool_input: { command }, cwd, session_id: session }),
      process.env, timeoutMs);
    const out = r.stdout.trim();
    if (r.status !== 0 || !out) return "";
    const note = JSON.parse(out)?.hookSpecificOutput?.additionalContext;
    return typeof note === "string" ? note : "";
  } catch {
    return "";
  }
}

/** Puts `note` where the model reads this call's outcome. */
export function addNote(event: any, note: string): void {
  if (event.status === "error") {
    if (event.error && typeof event.error.message === "string") event.error.message += `\n\n${note}`;
    return;
  }
  const result = event.result;
  if (!result || typeof result !== "object") return;
  if (Array.isArray(result.content)) result.content = [...result.content, { type: "text", text: note }];
  else if (typeof result.content === "string") result.content += `\n\n${note}`;
  else result.content = [{ type: "text", text: note }];
}

export function createCommitCheck(opts: Options = {}) {
  const hooksDir = opts.hooksDir ?? DEFAULT_HOOKS;
  const timeoutMs = opts.timeoutMs ?? 30000;
  return async (ctx: any): Promise<void> => {
    const base = typeof ctx?.location?.directory === "string" && ctx.location.directory
      ? ctx.location.directory : process.cwd();
    await ctx.tool.hook("execute.after", async (event: any) => {
      try {
        if (event?.tool !== "shell" || typeof event.input?.command !== "string") return;
        const workdir = event.input.workdir;
        const cwd = typeof workdir === "string" && workdir ? resolve(base, workdir) : base;
        const note = await commitNote(event.input.command, cwd, hooksDir, timeoutMs,
          typeof event.sessionID === "string" ? event.sessionID : "");
        if (note) addNote(event, note);
      } catch {
        // adds nothing
      }
    });
  };
}
