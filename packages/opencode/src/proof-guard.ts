/**
 * proof-guard — the OpenCode adapter for hooks/proof-guard.sh.
 *
 * The text rules have one copy: ../hooks/proof-guard.sh, shipped from core unchanged.
 * This adapter only reshapes. It registers two hooks on the OpenCode 2 plugin context:
 *   execute.before   for the `shell` tool, keeps the call's full command and its
 *                    `workdir`, keyed by the call id;
 *   evaluate         for a `shell` permission decision, pipes
 *                    {"tool_input":{"command":…},"cwd":…} to the script and, when the
 *                    script prints a `deny` decision, sets `effect = "deny"` with the
 *                    script's reason as `message`, which the model sees.
 * The command is the one the tool call carried, matched by the request's `source.id`; a
 * request with no such call is checked on its `resources` (the scanner's pieces of the
 * command), joined one per line. `cwd` is the call's `workdir` resolved against the
 * plugin's location when it names one, else the location's directory.
 *
 * It FAILS OPEN, as the script does on its own errors: a script that cannot run, exits
 * non-zero, times out, or prints anything but a deny decides nothing, and the decision
 * OpenCode made stands. OpenCode does not call the hook for a configured deny, which is
 * final anyway.
 *
 * Erasable TypeScript only (no enum, no value namespace, no parameter properties): the
 * package's suite runs this file under Node's type stripping, OpenCode under Bun.
 */
import { spawn } from "node:child_process";
import { resolve } from "node:path";
import { fileURLToPath } from "node:url";

export type Options = { hooksDir?: string; timeoutMs?: number };

const DEFAULT_HOOKS = fileURLToPath(new URL("../hooks/", import.meta.url));
const FALLBACK_REASON = "Denied by the planning commit gate.";

/** Runs `bash <script>` with `input` on stdin. Resolves to {status, stdout}; never rejects. */
export function runScript(
  script: string,
  input: string,
  env: Record<string, string | undefined>,
  timeoutMs: number,
): Promise<{ status: number | null; stdout: string }> {
  return new Promise((done) => {
    let stdout = "";
    let settled = false;
    const finish = (status: number | null) => {
      if (settled) return;
      settled = true;
      clearTimeout(timer);
      done({ status, stdout });
    };
    let child: ReturnType<typeof spawn>;
    try {
      child = spawn("bash", [script], { env, stdio: ["pipe", "pipe", "ignore"] });
    } catch {
      done({ status: null, stdout: "" });
      return;
    }
    const timer = setTimeout(() => {
      try { child.kill("SIGKILL"); } catch { /* already gone */ }
      finish(null);
    }, timeoutMs);
    child.on("error", () => finish(null));
    child.stdout?.on("data", (b: Buffer) => { stdout += b.toString("utf8"); });
    child.on("close", (code: number | null) => finish(code));
    child.stdin?.on("error", () => { /* the script may exit before reading it all */ });
    try {
      child.stdin?.end(input);
    } catch {
      /* the close handler still settles */
    }
  });
}

/** The deny reason the script printed, or "" when it decided nothing. */
export async function guardDecision(
  command: string,
  cwd: string,
  hooksDir: string = DEFAULT_HOOKS,
  timeoutMs = 15000,
): Promise<string> {
  try {
    const r = await runScript(resolve(hooksDir, "proof-guard.sh"),
      JSON.stringify({ tool_input: { command }, cwd }), process.env, timeoutMs);
    const out = r.stdout.trim();
    if (r.status !== 0 || !out) return "";
    const d = JSON.parse(out)?.hookSpecificOutput;
    if (d?.permissionDecision !== "deny") return "";
    return String(d.permissionDecisionReason || FALLBACK_REASON);
  } catch {
    return "";
  }
}

// Calls whose permission request has not come yet. Bounded: a call that never asks
// (denied before the hook, or cancelled) must not hold memory for the session's life.
const PENDING_MAX = 256;

export function createProofGuard(opts: Options = {}) {
  const hooksDir = opts.hooksDir ?? DEFAULT_HOOKS;
  const timeoutMs = opts.timeoutMs ?? 15000;
  return async (ctx: any): Promise<void> => {
    const base = typeof ctx?.location?.directory === "string" && ctx.location.directory
      ? ctx.location.directory : process.cwd();
    const pending = new Map<string, { command: string; workdir?: string }>();
    await ctx.tool.hook("execute.before", (event: any) => {
      try {
        if (event?.tool !== "shell" || typeof event.id !== "string") return;
        const input = event.input ?? {};
        if (typeof input.command !== "string") return;
        pending.delete(event.id);
        pending.set(event.id, { command: input.command,
                                workdir: typeof input.workdir === "string" && input.workdir ? input.workdir : undefined });
        while (pending.size > PENDING_MAX) pending.delete(pending.keys().next().value as string);
      } catch {
        // decides nothing
      }
    });
    await ctx.permission.hook("evaluate", async (event: any) => {
      let reason = "";
      try {
        if (event?.action !== "shell" || event.effect === "deny") return;
        const id = event.source?.type === "tool" && typeof event.source.id === "string" ? event.source.id : "";
        const seen = id ? pending.get(id) : undefined;
        const resources = Array.isArray(event.resources) ? event.resources.filter((r: unknown) => typeof r === "string") : [];
        const command = seen?.command ?? resources.join("\n");
        if (!command) return;
        const cwd = seen?.workdir ? resolve(base, seen.workdir) : base;
        reason = await guardDecision(command, cwd, hooksDir, timeoutMs);
      } catch {
        return;
      }
      if (reason) {
        event.effect = "deny";
        event.message = reason;
      }
    });
  };
}
