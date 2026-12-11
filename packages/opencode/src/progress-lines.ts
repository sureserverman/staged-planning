// The plan progress bar as text lines, for the TUI slot in tui.tsx.
//
// Everything that can be decided without a screen lives here, so Node's test runner
// covers it: reading what plan-progress.py --json prints (the renderer every host ships)
// and turning it into one line per plan in flight, with the bar, the counts and the
// stage and task. No plan in flight, or a renderer that fails or is slow, gives no
// lines, and the slot then draws nothing.
import { execFile } from "node:child_process";
import { join } from "node:path";

export const BAR_WIDTH = 20;
// plan-progress.py waits up to 3 s for a slow records home before drawing without it
// (its CHILD_DEADLINE_S), so its callers allow 5 s, as statusline-chain.sh does.
export const RENDER_TIMEOUT_MS = 5000;

type Group = { name?: unknown; done?: unknown; total?: unknown; tail?: unknown };

/** One line per plan in `doc` (plan-progress.py --json output, as text or parsed). */
export function progressLines(doc: unknown): string[] {
  let data: any = doc;
  if (typeof doc === "string") {
    try {
      data = JSON.parse(doc);
    } catch {
      return [];
    }
  }
  const groups: Group[] = Array.isArray(data?.groups) ? data.groups : [];
  return groups.map((g) => {
    const done = Number(g.done) || 0;
    const total = Number(g.total) || 0;
    const filled = total ? Math.min(BAR_WIDTH, Math.max(0, Math.round((BAR_WIDTH * done) / total))) : 0;
    const pct = total ? Math.round((100 * done) / total) : 0;
    const bar = "▐" + "█".repeat(filled) + "░".repeat(BAR_WIDTH - filled) + "▌";
    const tail = typeof g.tail === "string" && g.tail.trim() ? " " + g.tail.trim() : "";
    return `⚙ ${String(g.name ?? "plan")} ${bar} ${done}/${total} (${pct}%)${tail}`;
  });
}

/** The renderer inside the installed package. */
export function rendererPath(packageRoot: string): string {
  return join(packageRoot, "skills", "executing-plans", "scripts", "plan-progress.py");
}

/** The lines for `folder`, read from the package's renderer; [] on any failure. */
export function readProgress(folder: string, packageRoot: string,
                             timeoutMs: number = RENDER_TIMEOUT_MS): Promise<string[]> {
  return new Promise((resolve) => {
    try {
      const child = execFile("python3", [rendererPath(packageRoot), "--json"],
        { cwd: folder, timeout: timeoutMs, maxBuffer: 1 << 20 },
        (err, stdout) => resolve(err ? [] : progressLines(stdout)));
      child.stdin?.end(JSON.stringify({ cwd: folder }));
    } catch {
      resolve([]);
    }
  });
}
