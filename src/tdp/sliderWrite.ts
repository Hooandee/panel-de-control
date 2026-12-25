import type { TdpScope } from "../api";

type Rail = "watts" | "levels";
type Edit = {
  scope: TdpScope;
  rail: Rail;
  timer?: ReturnType<typeof setTimeout>;
  write: () => Promise<unknown>;
  refresh?: () => void;
};

// Firmware writes can outlast the debounce. Only replace edits to the same control and profile.
export function sliderWrite() {
  let pending: Edit[] = [];
  let running: Edit | undefined;

  async function drain() {
    if (running) return;
    while (pending.length && pending[0].timer === undefined) {
      const edit = pending.shift()!;
      running = edit;
      try {
        await edit.write();
      } catch {
        // Refresh from the backend after a failed RPC as well.
      } finally {
        running = undefined;
      }
      if (!pending.length) edit.refresh?.();
    }
  }

  function cancel(scope?: TdpScope, rail?: Rail) {
    const matches = (edit: Edit) => (!scope || scope === edit.scope) && (!rail || rail === edit.rail);
    if (running && matches(running)) running.refresh = undefined;
    pending = pending.filter(edit => {
      if (!matches(edit)) return true;
      clearTimeout(edit.timer);
      return false;
    });
  }

  return {
    schedule(scope: TdpScope, rail: Rail, write: Edit["write"], refresh: () => void) {
      const edit: Edit = { scope, rail, write, refresh };
      cancel(scope, rail);
      pending.push(edit);
      edit.timer = setTimeout(() => {
        edit.timer = undefined;
        void drain();
      }, 200);
    },
    cancel,
    /** The game changed: what is queued belongs to the previous one and cannot wait its turn. */
    flush() {
      if (running) running.refresh = undefined;
      const edits = pending;
      pending = [];
      for (const edit of edits) {
        clearTimeout(edit.timer);
        void edit.write().catch(() => {}).then(edit.refresh);
      }
    },
    detach() {
      // Already debounced intents still carry the backend's game-context guard.
      if (running) running.refresh = undefined;
      for (const edit of pending) {
        edit.refresh = undefined;
        clearTimeout(edit.timer);
      }
      pending = pending.filter(edit => edit.timer === undefined);
    },
    get busy() { return !!running?.refresh || pending.length > 0; },
  };
}
