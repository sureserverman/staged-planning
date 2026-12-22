/** @jsxImportSource @opentui/solid */
// The plan progress bar in OpenCode's TUI: one line per plan in flight, directly above
// the prompt (session.composer.top), redrawn every 2 s. Each line is the status line
// Claude Code shows, piece for piece: the tree glyph under a master, the names padded to
// one column, the 20-cell bar, the counts, the stage and task, in the renderer's colours.
//
// Measured on opencode 2.6.4 (scripts/probes/statusline-surfaces-probe.sh): the binary
// serves `@opencode/plugin/tui` itself; every slot below the prompt shares one row with the
// location and OpenCode's hints, which squeezed the bar, while session.composer.top is a
// full-width column of its own. It exists in a session only, so the home screen shows no
// bar. A timer updating a Solid signal redraws the slot, and the box's onSizeChange (the
// hook OpenCode's own components measure with) gives the width a longer line is cut to;
// a shorter line is never stretched. A piece's colour is a <span> style, its `fg` a
// `#rrggbb` and its `attributes` OpenTUI's dim bit. The logic is in progress-lines.ts,
// where Node's test runner can reach it.
import { Plugin } from "@opencode/plugin/tui";
import { createMemo, createSignal, For, Show } from "solid-js";
import { fileURLToPath } from "node:url";
import { progressRows, readProgressDoc, type Span } from "./progress-lines.ts";

const PACKAGE_ROOT = fileURLToPath(new URL("../", import.meta.url)).replace(/\/+$/, "");
const SLOT = "session.composer.top";
const EVERY_MS = 2000;
// OpenTUI's text attribute bits (OT_ATTR_DIM in the 2.6.4 binary).
const DIM = 2;

const styleOf = (s: Span): Record<string, unknown> => {
  const style: Record<string, unknown> = {};
  if (s.color) style.fg = s.color;
  if (s.dim) style.attributes = DIM;
  return style;
};

export default Plugin.define({
  id: "staged-planning.progress",
  setup(context: any) {
    const [doc, setDoc] = createSignal<unknown>(null);
    // 0 until the box is laid out, which cuts nothing.
    const [width, setWidth] = createSignal(0);
    const rows = createMemo(() => progressRows(doc(), width()));
    let busy = false;
    const folder = (): string => {
      const loc = context?.location;
      if (typeof loc === "string" && loc) return loc;
      if (loc && typeof loc.directory === "string") return loc.directory;
      return process.cwd();
    };
    const refresh = async () => {
      if (busy) return;
      busy = true;
      try {
        setDoc(await readProgressDoc(folder(), PACKAGE_ROOT));
      } finally {
        busy = false;
      }
    };
    void refresh();
    const timer = setInterval(() => void refresh(), EVERY_MS);
    // No plan in flight renders no node at all, so the prompt keeps its place.
    context.ui.slot({
      append: SLOT,
      render: () => (
        <Show when={rows().length > 0}>
          <box width="100%" flexDirection="column" onSizeChange={function (this: any) { setWidth(this.width); }}>
            <For each={rows()}>
              {(row) => (
                <text>
                  <For each={row}>{(s) => <span style={styleOf(s)}>{s.text}</span>}</For>
                </text>
              )}
            </For>
          </box>
        </Show>
      ),
    });
    return () => clearInterval(timer);
  },
});
