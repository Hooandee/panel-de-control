type ProductEvent = [event: string, value: string, milliseconds: number];
type Send = (events: ProductEvent[]) => Promise<"queued" | "busy" | "disabled">;

let enqueue: ((event: ProductEvent) => void) | undefined;

export function startProductAnalytics(enabled: () => Promise<boolean>, send: Send): () => void {
  let stopped = false;
  let pending: ProductEvent[] = [];
  let timer: ReturnType<typeof setTimeout> | undefined;
  let sending = false;
  let active = false;

  function schedule() {
    if (stopped || sending || timer !== undefined || !pending.length) return;
    timer = setTimeout(async () => {
      timer = undefined;
      sending = true;
      try {
        if (!active && !await enabled()) return stop();
        if (stopped) return;
        active = true;
        const now = Date.now();
        const batch = pending.splice(0, 32);
        for (const item of batch) item[2] = now - item[2];
        if (await send(batch) === "disabled") stop();
      } catch {
        stop();
      } finally {
        sending = false;
        schedule();
      }
    }, 15000);
  }

  enqueue = (event) => {
    if (pending.length < 64) pending.push(event);
    schedule();
  };

  function stop() {
    if (stopped) return;
    stopped = true;
    enqueue = undefined;
    pending = [];
    clearTimeout(timer);
  }
  return stop;
}

export function trackProductEvent(event: string, value: string): void {
  try {
    enqueue?.([event, value, Date.now()]);
  } catch {
    // Product operations must not depend on analytics.
  }
}
