type Rail = "watts" | "levels";
type Edit = {
  /** The tab, game and profile it was made in: only a later edit to the same one replaces it. */
  to: string;
  rail: Rail;
  turn: number;
  timer?: ReturnType<typeof setTimeout>;
  write: () => Promise<unknown>;
  refresh?: () => void;
};

// Longer than any firmware write: past it the answer is lost and the queue must move on.
const WRITE_TIMEOUT_MS = 30000;

// The menu may close and open again while a write waits its turn, so what replaces it can be in another queue.
let turns = 0;
const replaced = new Map<string, number>();
const isReplaced = ({ to, rail, turn }: Edit) => turn < (replaced.get(`${to}|${rail}`) ?? 0);

// Firmware writes can outlast the debounce. Only replace edits to the same control and profile.
export function sliderWrite() {
  let pending: Edit[] = [];
  let running: Edit | undefined;

  async function drain() {
    if (running) return;
    while (pending.length && pending[0].timer === undefined) {
      const edit = pending.shift()!;
      if (isReplaced(edit)) continue;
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

  function cancel(to: string, rail?: Rail) {
    const matches = (edit: Edit) => to === edit.to && (!rail || rail === edit.rail);
    for (const each of rail ? [rail] : ["watts", "levels"]) replaced.set(`${to}|${each}`, ++turns);
    if (running && matches(running)) running.refresh = undefined;
    pending = pending.filter(edit => {
      if (!matches(edit)) return true;
      clearTimeout(edit.timer);
      return false;
    });
  }

  return {
    schedule(to: string, rail: Rail, write: Edit["write"], refresh: () => void) {
      cancel(to, rail);
      const edit: Edit = { to, rail, turn: ++turns, write, refresh };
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
        Object.assign(edit, { timer: undefined, refresh: undefined });
      }
      void drain();
    },
    /** The game changed: a queued edit belongs to the previous one and cannot wait its turn. */
    flush() {
      const edits = pending;
      pending = [];
      for (const edit of edits) {
        if (edit.timer !== undefined) clearTimeout(edit.timer);
        else if (!isReplaced(edit)) void edit.write().catch(() => {}).then(edit.refresh);
      }
    },
    get busy() { return !!running?.refresh || pending.length > 0; },
  };
}
