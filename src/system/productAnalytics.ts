import contract from "../../shared/contracts/analytics/v1.json";

const urgentOutcomes = new Set(contract.urgent_feature_outcomes);
type EventName = keyof typeof contract.events;
export interface FeatureMetrics {
  tdp_reason?: string;
  duration_ms?: number;
  previous?: number | boolean;
  requested?: number | boolean;
  observed?: number | boolean;
}
export type ProductEvent =
  | [event: EventName, value: string, ageMs: number]
  | [event: "feature_result", value: string, ageMs: number, metrics: FeatureMetrics];
export type BatchStatus = "queued" | "busy" | "disabled";

const FLUSH_MS = 15_000;
export type Consent = symbol | null;
let consent: Consent = null;
let enqueue: ((event: EventName, value: string, metrics?: FeatureMetrics) => void) | undefined;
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

function isUrgent(event: EventName, value: string) {
  return event === "product_issue" || event.endsWith("_failed")
    || (event === "feature_result" && urgentOutcomes.has(value.split(":")[1]));
}

async function boundedDelivery(request: Promise<BatchStatus>) {
  let deadline: ReturnType<typeof setTimeout> | undefined;
  const timeout = new Promise<undefined>(resolve => {
    deadline = setTimeout(() => resolve(undefined), FLUSH_MS);
  });
  try {
    return await Promise.race([request, timeout]);
  } finally {
    clearTimeout(deadline);
  }
}

function collect(send: (events: ProductEvent[]) => Promise<BatchStatus>) {
  const pending: ProductEvent[] = [];
  let timer: ReturnType<typeof setTimeout> | undefined;
  let sending = false;
  let urgent = false;

  function schedule() {
    if (sending || enqueue !== push || !pending.length) return;
    if (urgent || pending.length >= 32) {
      clearTimeout(timer);
      timer = setTimeout(flush, 0);
    } else timer ??= setTimeout(flush, FLUSH_MS);
  }

  function push(event: EventName, value: string, metrics?: FeatureMetrics) {
    if (event === "product_issue" && pending.some(([name, area]) => name === event && area === value)) return;
    const failure = isUrgent(event, value);
    if (pending.length >= 64) {
      if (!failure) return;
      const normal = pending.findIndex(([name, detail]) => !isUrgent(name, detail));
      pending.splice(Math.max(0, normal), 1);
    }
    const now = Date.now();
    if (event === "feature_result" && metrics) pending.push([event, value, now, sanitize(value, metrics)]);
    else pending.push([event, value, now]);
    urgent ||= failure;
    schedule();
  }

  async function flush(entries = pending.splice(0, 32), retry = false) {
    timer = undefined;
    if (enqueue !== push) return;
    sending = true;
    urgent &&= pending.length > 0;
    try {
      const now = Date.now();
      const batch = entries.map(entry => {
        const copy: ProductEvent = [...entry];
        copy[2] = Math.max(0, now - entry[2]);
        return copy;
      });
      const status = await boundedDelivery(send(batch));
      if (enqueue !== push) return;
      if (status === "disabled") return stop();
      if (status === "busy" && !retry) {
        timer = setTimeout(() => void flush(entries, true), 1000);
        return;
      }
    } catch {
      // Only an explicit busy response rules out delivery.
    }
    sending = false;
    schedule();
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

export function trackProductEvent(event: EventName, value: string, started = analyticsConsent(), metrics?: FeatureMetrics): void {
  if (!started || started !== consent) return;
  try {
    enqueue?.(event, value, metrics);
  } catch {}
}

const measurements = contract.feature_measurements;
const integerRanges = new Map(Object.entries(measurements.integer));

function inRange(value: unknown, bounds: number[]): value is number {
  return typeof value === "number" && Number.isInteger(value) && value >= bounds[0] && value <= bounds[1];
}

function sanitize(value: string, metrics: FeatureMetrics): FeatureMetrics {
  const route = value.split(":")[0];
  const bounds = integerRanges.get(route);
  const safe: FeatureMetrics = {};
  if ((route === "set_tdp_watts" || route === "apply_power_preset") && metrics.tdp_reason) {
    safe.tdp_reason = measurements.tdp_reasons.includes(metrics.tdp_reason) ? metrics.tdp_reason : "other";
  }
  if (inRange(metrics.duration_ms, measurements.duration_ms)) safe.duration_ms = metrics.duration_ms;
  for (const key of ["previous", "requested", "observed"] as const) {
    const n = metrics[key];
    if (bounds && inRange(n, bounds)) safe[key] = n;
    else if (typeof n === "boolean" && measurements.boolean.includes(route)) safe[key] = n;
  }
  return safe;
}
