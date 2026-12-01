// Durable set of user-disabled module ids. localStorage cache (pdc:modules,
// auto-mirrored to the backend by pdcStorage → survives reboot, no first-paint
// flash) reconciled against the authoritative RPC on startup. Never throws.
import { useMemo, useSyncExternalStore } from "react";
import { readString, writeString, onPrefsHealed } from "../system/pdcStorage";
import { strArray } from "./layout";
import { getUiModules, setUiModule, resetUiModules } from "../api";

const KEY = "pdc:modules";
const listeners = new Set<() => void>();
let cache: string[] | null = null;
let pendingPower: { disabled: boolean; result: Promise<boolean> } | undefined;

function read(): string[] {
  const raw = readString(KEY);
  if (!raw) return [];
  try {
    return strArray(JSON.parse(raw));
  } catch {
    return [];
  }
}

function emit(next: string[]): void {
  cache = next;
  listeners.forEach((l) => l());
}

/** Current user-disabled ids (stable reference until a change). */
export function getDisabled(): string[] {
  if (!cache) cache = read();
  return cache;
}

function commit(next: string[]): void {
  const sorted = [...new Set(next)].sort();
  if (JSON.stringify(sorted) === JSON.stringify(getDisabled())) return;
  writeString(KEY, JSON.stringify(sorted));
  emit(sorted);
}

async function requestModuleChange(id: string, disabled: boolean): Promise<boolean> {
  try {
    const { disabled: confirmed } = await setUiModule(id, disabled);
    commit(confirmed);
    return confirmed.includes(id) === disabled;
  } catch {
    hydrateModules();
    return false;
  }
}

/** The TDP master switch waits for backend confirmation before changing. */
export function setModuleDisabled(id: string, disabled: boolean): Promise<boolean> {
  if (id === "power") {
    if (pendingPower?.disabled === disabled) return pendingPower.result;
    // Release and reacquire can both touch the hardware. Wait for one to settle
    // before starting the other, and share identical requests from Decky events.
    const request = () => requestModuleChange(id, disabled);
    const result = (pendingPower ? pendingPower.result.then(request) : request()).finally(() => {
      if (pendingPower?.result === result) pendingPower = undefined;
    });
    pendingPower = { disabled, result };
    return result;
  }

  const cur = new Set(getDisabled());
  if (disabled) cur.add(id);
  else cur.delete(id);
  commit([...cur]);
  return requestModuleChange(id, disabled);
}

/** Reset the customization layout (used by the editor reset). One authoritative RPC.
 *  No optimistic pre-commit: the backend keeps the functional folds (power/learning
 *  stay off if their switches are off), so we let the RPC's result drive the set
 *  rather than briefly claiming everything is on. */
export function resetModules(): void {
  resetUiModules()
    .then((r) => commit(r.disabled))
    .catch(() => hydrateModules()); // RPC failed → reconcile with the backend truth
}

export function hydrateModules(): void {
  getUiModules()
    .then((r) => commit(r.disabled))
    .catch(() => {});
}

onPrefsHealed(() => {
  const next = read();
  if (JSON.stringify(next) === JSON.stringify(getDisabled())) return;
  emit(next); // no writeString — the value came from the backend, don't echo it back
});

export function subscribeModules(cb: () => void): () => void {
  listeners.add(cb);
  return () => {
    listeners.delete(cb);
  };
}

/** React binding: the disabled set as a Set (re-renders on any change). The
 *  array snapshot is stable across renders, so the Set is built once per change. */
export function useModules(): Set<string> {
  const arr = useSyncExternalStore(subscribeModules, getDisabled, getDisabled);
  return useMemo(() => new Set(arr), [arr]);
}
