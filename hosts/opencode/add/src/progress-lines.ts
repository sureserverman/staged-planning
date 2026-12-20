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
// Given the slot's width, the bar takes what the rest of the line leaves, down to this.
export const MIN_BAR_WIDTH = 10;
// plan-progress.py waits up to 3 s for a slow records home before drawing without it
// (its CHILD_DEADLINE_S), so its callers allow 5 s, as statusline-chain.sh does.
export const RENDER_TIMEOUT_MS = 5000;

type Group = { name?: unknown; done?: unknown; total?: unknown; tail?: unknown };

// Terminal cells a character takes: 2 for East Asian wide and fullwidth characters and
// for emoji drawn as emoji, 0 for combining marks and zero-width joiners, 1 otherwise.
// The bar's own glyphs (⚙ ▐ █ ░ ▌ ▶ …) are 1, as a 2.6.4 pane measured them.
const WIDE = /[\u1100-\u115f\u2e80-\u303e\u3041-\u33ff\u3400-\u4dbf\u4e00-\u9fff\ua000-\ua4cf\uac00-\ud7a3\uf900-\ufaff\ufe30-\ufe4f\uff00-\uff60\uffe0-\uffe6\u{20000}-\u{3fffd}]|\p{Emoji_Presentation}/u;
const ZERO = /\p{M}|[\u200b-\u200f\ufe00-\ufe0f]/u;
const cellOf = (c: string): number => (ZERO.test(c) ? 0 : WIDE.test(c) ? 2 : 1);
const cellsOf = (s: string): number => Array.from(s).reduce((n, c) => n + cellOf(c), 0);

/** `s` cut to at most `n` cells, ending with "…" when anything was cut. */
function cut(s: string, n: number): string {
  if (cellsOf(s) <= n) return s;
  let out = "";
  let used = 0;
  for (const c of Array.from(s)) {
    if (used + cellOf(c) > n - 1) break;
    out += c;
    used += cellOf(c);
  }
  return n <= 0 ? "" : out + "…";
}

function bar(cells: number, done: number, total: number): string {
  const filled = total ? Math.min(cells, Math.max(0, Math.round((cells * done) / total))) : 0;
  return "▐" + "█".repeat(filled) + "░".repeat(cells - filled) + "▌";
}

/**
 * One line per plan in `doc` (plan-progress.py --json output, as text or parsed).
 *
 * With no `width` the bar is BAR_WIDTH cells. With one, each line is `width` cells: the
 * bar stretches to fill what the name, counts and label leave. When they leave less than
 * MIN_BAR_WIDTH, the label is cut with "…" (or dropped), then the name (or dropped); the
 * counts stay. Narrower than "⚙ " + a MIN_BAR_WIDTH bar + the counts (24 cells for
 * "3/8 (38%)"), the line is that wide anyway, so the counts still show.
 */
export function progressLines(doc: unknown, width?: number): string[] {
  let data: any = doc;
  if (typeof doc === "string") {
    try {
      data = JSON.parse(doc);
    } catch {
      return [];
    }
  }
  const fit = typeof width === "number" && Number.isFinite(width) && width > 0 ? Math.floor(width) : 0;
  const groups: Group[] = Array.isArray(data?.groups) ? data.groups : [];
  return groups.map((g) => {
    const done = Number(g.done) || 0;
    const total = Number(g.total) || 0;
    const pct = total ? Math.round((100 * done) / total) : 0;
    const counts = ` ${done}/${total} (${pct}%)`;
    let name = String(g.name ?? "plan");
    let tail = typeof g.tail === "string" && g.tail.trim() ? " " + g.tail.trim() : "";
    if (!fit) return `⚙ ${name} ${bar(BAR_WIDTH, done, total)}${counts}${tail}`;
    // "⚙ " + name + " " + "▐" + bar + "▌" + counts + tail; no name, no space after it.
    const fixed = () => 2 + (name ? cellsOf(name) + 1 : 0) + 2 + cellsOf(counts);
    let room = fit - fixed() - MIN_BAR_WIDTH;
    if (room < cellsOf(tail)) {
      // A label cut to " …" or shorter says nothing: drop it. Likewise a name cut to "…".
      tail = room >= 3 ? cut(tail, room) : "";
      room -= cellsOf(tail);
      if (room < 0) {
        const keep = cellsOf(name) + room;
        name = keep >= 2 ? cut(name, keep) : "";
      }
    }
    const cells = Math.max(MIN_BAR_WIDTH, fit - fixed() - cellsOf(tail));
    return `⚙ ${name ? name + " " : ""}${bar(cells, done, total)}${counts}${tail}`;
  });
}

/** The renderer inside the installed package. */
export function rendererPath(packageRoot: string): string {
  return join(packageRoot, "skills", "executing-plans", "scripts", "plan-progress.py");
}

/** What the package's renderer prints for `folder`, parsed; null on any failure. */
export function readProgressDoc(folder: string, packageRoot: string,
                                timeoutMs: number = RENDER_TIMEOUT_MS): Promise<unknown> {
  return new Promise((resolve) => {
    try {
      const child = execFile("python3", [rendererPath(packageRoot), "--json"],
        { cwd: folder, timeout: timeoutMs, maxBuffer: 1 << 20 },
        (err, stdout) => {
          if (err) return resolve(null);
          try {
            resolve(JSON.parse(stdout));
          } catch {
            resolve(null);
          }
        });
      child.stdin?.end(JSON.stringify({ cwd: folder }));
    } catch {
      resolve(null);
    }
  });
}

/** The lines for `folder`, read from the package's renderer; [] on any failure. */
export async function readProgress(folder: string, packageRoot: string,
                                   timeoutMs: number = RENDER_TIMEOUT_MS): Promise<string[]> {
  return progressLines(await readProgressDoc(folder, packageRoot, timeoutMs));
}
