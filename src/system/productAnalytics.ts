type ProductEvent = [event: string, value: string];
type Send = (events: ProductEvent[]) => Promise<boolean>;

let enqueue: ((event: ProductEvent) => void) | undefined;

export function startProductAnalytics(enabled: () => Promise<boolean>, send: Send): () => void {
  let stopped = false;
  let pending: ProductEvent[] = [];
  let timer: ReturnType<typeof setTimeout> | undefined;
  let sending = false;

  function schedule() {
    if (stopped || sending || timer !== undefined || !pending.length) return;
    timer = setTimeout(async () => {
      timer = undefined;
      sending = true;
      try {
        if (!await send(pending.splice(0, 32))) stop();
      } catch {
        stop();
      } finally {
        sending = false;
        schedule();
      }
    }, 1000);
  }

  void Promise.resolve().then(enabled).then((active) => {
    if (stopped || active !== true) return;
    enqueue = (event) => {
      if (pending.length < 64) pending.push(event);
      schedule();
    };
  }).catch(() => {});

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
    enqueue?.([event, value]);
  } catch {
    // Product operations must not depend on analytics.
  }
}
