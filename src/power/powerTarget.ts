import { addEventListener, removeEventListener } from "@decky/api";
import { useCallback, useSyncExternalStore } from "react";
import type { Scope } from "../api";
import { subscribePowerOwnershipChanged } from "../tdp/powerOwnershipInvalidation";
import { subscribeSteamTdpAdopted } from "../tdp/steamTdpAdoption";
import { useRunningGame, type RunningGame } from "../tdp/useRunningGame";
import { getPowerTabs, POWER_TAB_IDS, type PowerTabId, type PowerTabsState, type PowerTabValues } from "./tabsApi";

const POLL_MS = 5000;
/** While a value is being dragged, the tab shown stays put even if the charger is plugged in. */
const HOLD_MS = 1500;
export const POWER_TABS_EVENT = "pdc_power_tabs";

interface Snapshot {
  state: PowerTabsState | null;
  /** The tab picked by hand; null follows the one in use. */
  picked: PowerTabId | null;
  /** The tab on screen; null until the state arrives. */
  tab: PowerTabId | null;
  /** Whom edits are for, by game. Only the running game's entry matters. */
  scopes: Record<string, Scope>;
}

const EMPTY: Snapshot = { state: null, picked: null, tab: null, scopes: {} };
let snapshot = EMPTY;
let epoch = 0;
let held = 0;
let holdTimer: ReturnType<typeof setTimeout> | null = null;
let stopListening: (() => void) | null = null;
let stopPolling: (() => void) | null = null;
const listeners = new Set<() => void>();
/** The listeners on screen; the others live as long as the plugin and only need the changes. */
const views = new Set<() => void>();
const changeListeners = new Set<() => void>();

function publish(next: Snapshot): void {
  snapshot = next;
  for (const listener of [...listeners]) listener();
}

const gameHasOwn = (state: PowerTabsState) => Object.values(state.tabs).some(({ game }) => !!game
  && Object.values(game).some((block) => block.game));

function shownTab(state: PowerTabsState, picked: PowerTabId | null, shown: PowerTabId | null): PowerTabId {
  if (!state.has_battery) return state.ruling;
  if (picked) return picked;
  return shown && Date.now() < held ? shown : state.ruling;
}

export function acceptPowerTabs(state: PowerTabsState | null | undefined): void {
  if (!state?.tabs) return;
  epoch += 1;
  const { picked, tab, scopes, state: last } = snapshot;
  const first = state.appid !== null && !(state.appid in scopes);
  publish({
    state, picked,
    tab: shownTab(state, picked, tab),
    scopes: first ? { ...scopes, [state.appid!]: gameHasOwn(state) ? "game" : "global" } : scopes,
  });
  if (last && last.ruling !== state.ruling) notifyPowerTabsChanged();
}

export function refreshPowerTabs(): void {
  const request = ++epoch;
  try {
    void Promise.resolve(getPowerTabs()).then((state) => { if (request === epoch) acceptPowerTabs(state); }).catch(() => {});
  } catch { /* the backend is not there yet */ }
}

/** What a section shows changed without that section asking for it. */
export function notifyPowerTabsChanged(): void {
  for (const listener of [...changeListeners]) listener();
}
export function subscribePowerTabsChanged(listener: () => void): () => void {
  changeListeners.add(listener);
  return () => { changeListeners.delete(listener); };
}

/** Runs a change that is not one of the sections' own edits and lets every section read again. */
export async function changePowerTabs(change: () => Promise<PowerTabsState>): Promise<void> {
  try { acceptPowerTabs(await change()); } catch { refreshPowerTabs(); }
  notifyPowerTabsChanged();
}

export function holdPowerTab(): void {
  held = Date.now() + HOLD_MS;
  if (holdTimer) clearTimeout(holdTimer);
  holdTimer = setTimeout(() => {
    holdTimer = null;
    if (snapshot.state) publish({ ...snapshot, tab: shownTab(snapshot.state, snapshot.picked, snapshot.tab) });
  }, HOLD_MS + 20);
}

export function pickPowerTab(tab: PowerTabId): void {
  if (!snapshot.state) return;
  // Picking the one in use goes back to following it.
  publish({ ...snapshot, picked: tab === snapshot.state.ruling ? null : tab, tab });
}

export function setPowerScope(appid: string, scope: Scope): void {
  publish({ ...snapshot, scopes: { ...snapshot.scopes, [appid]: scope } });
}

/** The panel closed: next time it opens on what is in use. */
function forgetPowerPick(): void {
  if (snapshot.picked) publish({ ...snapshot, picked: null, tab: snapshot.state?.ruling ?? null });
}

/** Back to the start, for tests. */
export function resetPowerTarget(): void {
  held = 0;
  if (holdTimer) clearTimeout(holdTimer);
  holdTimer = null;
  epoch += 1;
  stopPolling?.();
  stopListening?.();
  stopPolling = stopListening = null;
  listeners.clear();
  views.clear();
  snapshot = EMPTY;
}

function listen(): () => void {
  const unsubscribe = [subscribePowerOwnershipChanged(refreshPowerTabs), subscribeSteamTdpAdopted(refreshPowerTabs)];
  try { addEventListener(POWER_TABS_EVENT, refreshPowerTabs); } catch { /* the poll covers it */ }
  return () => {
    unsubscribe.forEach((off) => off());
    try { removeEventListener(POWER_TABS_EVENT, refreshPowerTabs); } catch { /* nothing to remove */ }
  };
}

function poll(): () => void {
  const timer = setInterval(refreshPowerTabs, POLL_MS);
  return () => { clearInterval(timer); forgetPowerPick(); };
}

function subscribe(listener: () => void, view: boolean): () => void {
  listeners.add(listener);
  if (view) views.add(listener);
  stopListening ??= listen();
  if (view ? !stopPolling : !snapshot.state) refreshPowerTabs();
  if (view) stopPolling ??= poll();
  return () => {
    listeners.delete(listener);
    views.delete(listener);
    // A section change unmounts one user and mounts the next in the same turn.
    setTimeout(() => {
      if (views.size === 0) { stopPolling?.(); stopPolling = null; }
      if (listeners.size === 0) { stopListening?.(); stopListening = null; }
    }, 0);
  };
}

const subscribeView = (listener: () => void) => subscribe(listener, true);
/** Told of every change without asking for anything while the panel is closed. */
export const watchPowerTarget = (listener: () => void) => subscribe(listener, false);

export const getPowerTarget = () => snapshot;

export interface PowerTarget {
  state: PowerTabsState | null;
  game: RunningGame | null;
  tab: PowerTabId | null;
  /** Null until it is known whether the game has its own values. */
  scope: Scope | null;
  onScope: (scope: Scope) => void;
  /** Whether edits in the tab on screen reach the machine now. */
  inUse: boolean;
  /** The tabs to offer; empty on a machine without a battery. */
  tabs: readonly PowerTabId[];
  values: PowerTabValues | null;
  event: { enabled: boolean; threshold: number } | null;
}

export function usePowerTarget(): PowerTarget {
  const { state, tab, scopes } = useSyncExternalStore(subscribeView, getPowerTarget, getPowerTarget);
  const game = useRunningGame();
  const appid = game?.appid;
  const scope = !appid ? "global" : scopes[appid] ?? null;
  const onScope = useCallback((next: Scope) => { if (appid) setPowerScope(appid, next); }, [appid]);
  const shown = state && tab ? state.tabs[tab] : null;
  return {
    state, game, tab, scope, onScope,
    inUse: !state || !tab || tab === state.ruling,
    tabs: state?.has_battery ? POWER_TAB_IDS : [],
    values: shown && (scope === "game" && state?.appid === appid ? shown.game : shown.everyone),
    event: state && (scope === "game" ? state.event.game ?? state.event.everyone : state.event.everyone),
  };
}

