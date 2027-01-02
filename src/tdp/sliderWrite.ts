import type { TdpScope } from "../api";

type Rail = "watts" | "levels" | "suggestion";
type Edit = {
  scope?: TdpScope;
  rail?: Rail;
  /** A choice of profile, not an edit to one. */
  choice?: boolean;
  timer?: ReturnType<typeof setTimeout>;
  write: () => Promise<unknown>;
  refresh?: () => void;
};

// Longer than any firmware write: past it the answer is lost and the queue must move on.
const WRITE_TIMEOUT_MS = 30000;

/** What closed sections still have to write, by game: a reopened one writes after it. */
const leftovers = new Map<string | undefined, Promise<void>>();

export const leftToWrite = (appid: string | undefined) => leftovers.get(appid);

// Firmware writes can outlast the debounce. Only replace edits to the same control and profile.
export function sliderWrite() {
  let pending: Edit[] = [];
  let running: Edit | undefined;
  let drained: Promise<void> = Promise.resolve();
  let game: string | undefined;
  let earlier = () => leftovers.get(game);

  async function drain() {
    if (running) return;
    while (pending.length && pending[0].timer === undefined) {
      const edit = pending.shift()!;
      running = edit;
      await new Promise<void>((done) => {
        const lost = setTimeout(done, WRITE_TIMEOUT_MS);
        // Refresh from the backend after a failed RPC as well.
        const before = earlier();
        void (before ? before.then(edit.write) : edit.write()).catch(() => {}).then(() => {
          clearTimeout(lost);
          if (!running && !pending.length) edit.refresh?.();
          done();
        });
      });
      running = undefined;
      if (!pending.length) edit.refresh?.();
    }
  }

  function start() {
    if (!running) drained = drain();
  }

  /** Leaves at once, right behind every edit made before it. */
  function push(edit: Edit) {
    for (const earlier of pending) {
      clearTimeout(earlier.timer);
      earlier.timer = undefined;
    }
    pending.push(edit);
    start();
  }

  function cancel(scope?: TdpScope, rail?: Rail) {
    const matches = (edit: Edit) => !!edit.rail && (!scope || scope === edit.scope) && (!rail || rail === edit.rail);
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
        start();
      }, 200);
    },
    push,
    /** Only the last choice counts. */
    choose(write: Edit["write"], refresh: () => void) {
      pending = pending.filter((edit) => !edit.choice);
      push({ choice: true, write, refresh });
    },
    get choosing() { return [running, ...pending].some((edit) => edit?.choice); },
    cancel,
    /** The game changed: a queued edit belongs to the previous one and cannot wait its turn. */
    flush(next: string | undefined) {
      game = next;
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
      if (!running) return;
      const closed = game;
      const before = earlier();
      earlier = () => before;
      const rest = drained.then(() => {
        if (leftovers.get(closed) === rest) leftovers.delete(closed);
      });
      leftovers.set(closed, rest);
    },
    get busy() { return !!running?.refresh || pending.length > 0; },
  };
}
