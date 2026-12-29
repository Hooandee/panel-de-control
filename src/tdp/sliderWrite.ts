import type { TdpScope } from "../api";

type Rail = "watts" | "levels";
type Edit = {
  scope: TdpScope;
  rail: Rail;
  timer?: ReturnType<typeof setTimeout>;
  write: () => Promise<unknown>;
  refresh?: () => void;
  /** Meant for what was being edited before: later edits do not replace it. */
  sent?: boolean;
};

// Longer than any firmware write: past it the answer is lost and the queue must move on.
const WRITE_TIMEOUT_MS = 30000;

// Firmware writes can outlast the debounce. Only replace edits to the same control and profile.
export function sliderWrite() {
  let pending: Edit[] = [];
  let running: Edit | undefined;

  async function drain() {
    if (running) return;
    while (pending.length && pending[0].timer === undefined) {
      const edit = pending.shift()!;
      running = edit;
      await new Promise<void>((done) => {
        const lost = setTimeout(done, WRITE_TIMEOUT_MS);
        // Refresh from the backend after a failed RPC as well.
        void edit.write().catch(() => {}).then(() => {
          clearTimeout(lost);
          if (!running && !pending.length) edit.refresh?.();
          done();
        });
      });
      running = undefined;
      if (!pending.length) edit.refresh?.();
    }
  }

  function cancel(scope?: TdpScope, rail?: Rail) {
    const matches = (edit: Edit) => !edit.sent && (!scope || scope === edit.scope) && (!rail || rail === edit.rail);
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
    /** What is being edited changed: whatever still waits goes out now, to where it was meant. */
    send() {
      for (const edit of running ? [running, ...pending] : pending) {
        clearTimeout(edit.timer);
        Object.assign(edit, { timer: undefined, refresh: undefined, sent: true });
      }
      void drain();
    },
    /** The game changed: a queued edit belongs to the previous one and cannot wait its turn. */
    flush() {
      const edits = pending;
      pending = [];
      for (const edit of edits) {
        if (edit.timer !== undefined) clearTimeout(edit.timer);
        else void edit.write().catch(() => {}).then(edit.refresh);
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
