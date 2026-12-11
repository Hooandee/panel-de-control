import { useSyncExternalStore } from "react";

import type { HudRuntime, HudView } from "../steam/runtime";

let current: HudRuntime | null = null;
const holders = new Set<() => void>();

export function setHudRuntime(runtime: HudRuntime | null): void {
  current = runtime;
  for (const listener of holders) listener();
}

const EMPTY: HudView = { state: null, game: null, steamInFront: false, overlayMounted: false, loadFailed: false };

export function getHudRuntime(): HudRuntime | null {
  return current;
}

export function useHudRuntime(): HudRuntime | null {
  return useSyncExternalStore((listener) => { holders.add(listener); return () => holders.delete(listener); }, () => current);
}

export function useHudView(runtime: HudRuntime | null): HudView {
  return useSyncExternalStore(
    (listener) => runtime?.subscribe(listener) ?? (() => undefined),
    () => runtime?.snapshot() ?? EMPTY,
  );
}
