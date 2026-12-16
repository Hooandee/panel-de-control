import type contract from "../../shared/contracts/analytics/v1.json";

type EventName = keyof typeof contract.events;
export type ProductEvent = [event: EventName, value: string, ageMs: number];
export type BatchStatus = "queued" | "busy" | "disabled";

const FLUSH_MS = 15_000;
let enqueue: typeof trackProductEvent | undefined;

export function startProductAnalytics(enabled: () => Promise<boolean>, send: (events: ProductEvent[]) => Promise<BatchStatus>) {
  const pending: [EventName, string, number][] = [];
  let timer: ReturnType<typeof setTimeout> | undefined;
  let active = false;

  function push(event: EventName, value: string) {
    if (event === "product_issue" && pending.some(([name, area]) => name === event && area === value)) return;
    if (pending.length < 64) pending.push([event, value, Date.now()]);
    timer ??= setTimeout(flush, FLUSH_MS);
  }

  async function flush() {
    try {
      if (enqueue !== push) return;
      active ||= await enabled();
      if (!active || enqueue !== push) return stop();
      const now = Date.now();
      const batch = pending.splice(0, 32).map<ProductEvent>(([name, value, at]) => [name, value, now - at]);
      if (await send(batch) === "disabled") return stop();
    } catch {
      // Drop the failed batch; only new activity may trigger another RPC.
      pending.length = 0;
    } finally {
      timer = pending.length && enqueue === push ? setTimeout(flush, FLUSH_MS) : undefined;
    }
  }

  function stop() {
    if (enqueue === push) enqueue = undefined;
    pending.length = 0;
    clearTimeout(timer);
  }
  enqueue = push;
  return stop;
}

export function trackProductEvent(event: EventName, value: string): void {
  try {
    enqueue?.(event, value);
  } catch {}
}
