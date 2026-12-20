/** @jsxImportSource @opentui/solid */
// The plan progress bar in OpenCode's TUI: one line per plan in flight, directly above
// the prompt (session.composer.top), as wide as the session column, redrawn every 2 s.
//
// Measured on opencode 2.6.4 (scripts/probes/statusline-surfaces-probe.sh): the binary
// serves `@opencode/plugin/tui` itself; every slot under the prompt shares one row with the
// location and OpenCode's hints, which squeezed the bar, while session.composer.top is a
// full-width column of its own. It exists in a session only, so the home screen shows no
// bar. A timer updating a Solid signal redraws the slot, and the box's onSizeChange (the
// hook OpenCode's own components measure with) gives the width the bar fills. The logic
// is in progress-lines.ts, where Node's test runner can reach it.
import { Plugin } from "@opencode/plugin/tui";
import { createMemo, createSignal, Show } from "solid-js";
import { fileURLToPath } from "node:url";
import { progressLines, readProgressDoc } from "./progress-lines.ts";

const PACKAGE_ROOT = fileURLToPath(new URL("../", import.meta.url)).replace(/\/+$/, "");
const SLOT = "session.composer.top";
const EVERY_MS = 2000;

export default Plugin.define({
  id: "staged-planning.progress",
  setup(context: any) {
    const [doc, setDoc] = createSignal<unknown>(null);
    // 0 until the box is laid out, which draws the fixed 20-cell bar.
    const [width, setWidth] = createSignal(0);
    const lines = createMemo(() => progressLines(doc(), width()));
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
        <Show when={lines().length > 0}>
          <box width="100%" onSizeChange={function (this: any) { setWidth(this.width); }}>
            <text>{lines().join("\n")}</text>
          </box>
        </Show>
      ),
    });
    return () => clearInterval(timer);
  },
});
