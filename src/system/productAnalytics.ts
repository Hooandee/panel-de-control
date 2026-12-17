import type contract from "../../shared/contracts/analytics/v1.json";

type EventName = keyof typeof contract.events;
export type ProductEvent = [event: EventName, value: string, ageMs: number];
export type BatchStatus = "queued" | "busy" | "disabled";

const FLUSH_MS = 15_000;
export type Consent = symbol | null;
let consent: Consent = null;
let enqueue: ((event: EventName, value: string) => void) | undefined;
let restart: ((enabled: boolean) => void) | undefined;
let revision = 0;

export function applyAnalyticsPreference(enabled: boolean) {
  revision++;
  restart?.(enabled);
}

export function analyticsConsent(): Consent {
  return consent;
}

export async function saveAnalyticsPreference(next: boolean, save: (enabled: boolean) => Promise<boolean>) {
  applyAnalyticsPreference(false);
  const request = revision;
  const saved = await save(next);
  if (saved !== next) throw new Error("Analytics preference was not saved");
  if (request === revision && saved) applyAnalyticsPreference(true);
  return saved;
}

export function startProductAnalytics(enabled: () => Promise<boolean>, send: (events: ProductEvent[]) => Promise<BatchStatus>) {
  applyAnalyticsPreference(false);
  let stop: (() => void) | undefined;
  const reset = (allowed: boolean) => {
    stop?.();
    stop = allowed ? collect(send) : undefined;
  };
  restart = reset;
  const request = revision;
  void (async () => {
    try {
      if (await enabled() === true && request === revision) reset(true);
    } catch { /* No collection without a confirmed preference. */ }
  })();
  return () => {
    if (restart !== reset) return;
    applyAnalyticsPreference(false);
    restart = undefined;
  };
}

function collect(send: (events: ProductEvent[]) => Promise<BatchStatus>) {
  const pending: [EventName, string, number][] = [];
  let timer: ReturnType<typeof setTimeout> | undefined;

  function push(event: EventName, value: string) {
    if (event === "product_issue" && pending.some(([name, area]) => name === event && area === value)) return;
    const now = Date.now();
    const last = pending[pending.length - 1];
    if ((event === "feature_result" || event === "operation_succeeded" || event === "operation_failed")
      && last?.[0] === event && last[1] === value && now - last[2] < 1000) {
      last[2] = now;
      return;
    }
    if (pending.length < 64) pending.push([event, value, now]);
    timer ??= setTimeout(flush, FLUSH_MS);
  }

  async function flush() {
    try {
      if (enqueue !== push) return;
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
    if (enqueue === push) {
      enqueue = undefined;
      consent = null;
    }
    pending.length = 0;
    clearTimeout(timer);
  }
  enqueue = push;
  consent = Symbol();
  return stop;
}

export function trackProductEvent(event: EventName, value: string, started = analyticsConsent()): void {
  if (!started || started !== consent) return;
  try {
    enqueue?.(event, value);
  } catch {}
}
