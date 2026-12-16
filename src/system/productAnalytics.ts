export type ProductEvent = [event: string, value: string, ageMs: number];
export type BatchStatus = "queued" | "busy" | "disabled";

let enqueue: ((event: string, value: string) => void) | undefined;

export function startProductAnalytics(enabled: () => Promise<boolean>, send: (events: ProductEvent[]) => Promise<BatchStatus>) {
  const pending: [string, string, number][] = [];
  let timer: ReturnType<typeof setTimeout> | undefined;
  let active = false;

  function push(event: string, value: string) {
    if (pending.length < 64) pending.push([event, value, Date.now()]);
    timer ??= setTimeout(flush, 15000);
  }

  async function flush() {
    try {
      if (enqueue !== push) return;
      active ||= await enabled();
      if (!active || enqueue !== push) return stop();
      const now = Date.now();
      const batch = pending.splice(0, 32).map<ProductEvent>(([name, value, at]) => [name, value, now - at]);
      if (await send(batch) === "disabled") return stop();
      timer = pending.length && enqueue === push ? setTimeout(flush, 15000) : undefined;
    } catch {
      stop();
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

export function trackProductEvent(event: string, value: string): void {
  try {
    enqueue?.(event, value);
  } catch {}
}
