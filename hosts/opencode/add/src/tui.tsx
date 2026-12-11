/** @jsxImportSource @opentui/solid */
// The plan progress bar in OpenCode's TUI: one line per plan in flight, in the status
// row under the prompt (prompt.footer.status), redrawn every 2 seconds.
//
// Measured on opencode 2.5.1 (scripts/probes/statusline-surfaces-probe.sh): the binary
// serves `@opencode/plugin/tui` itself; prompt.footer.status, session.composer.top and
// sidebar.content are all on screen in a session, and prompt.footer.status also on the
// home screen; a timer updating a Solid signal redraws the slot. The logic is in
// progress-lines.ts, where Node's test runner can reach it.
import { Plugin } from "@opencode/plugin/tui";
import { createSignal, Show } from "solid-js";
import { fileURLToPath } from "node:url";
import { readProgress } from "./progress-lines.ts";

const PACKAGE_ROOT = fileURLToPath(new URL("../", import.meta.url)).replace(/\/+$/, "");
const SLOT = "prompt.footer.status";
const EVERY_MS = 2000;

export default Plugin.define({
  id: "staged-planning.progress",
  setup(context: any) {
    const [lines, setLines] = createSignal<string[]>([]);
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
        setLines(await readProgress(folder(), PACKAGE_ROOT));
      } finally {
        busy = false;
      }
    };
    void refresh();
    const timer = setInterval(() => void refresh(), EVERY_MS);
    // No plan in flight renders no node at all, so the footer keeps its own height.
    context.ui.slot({
      append: SLOT,
      render: () => (
        <Show when={lines().length > 0}>
          <text>{lines().join("\n")}</text>
        </Show>
      ),
    });
    return () => clearInterval(timer);
  },
});
