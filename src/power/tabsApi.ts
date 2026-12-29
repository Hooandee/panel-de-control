import { callable as deckyCallable } from "@decky/api";
import type { Scope } from "../api";
import type { PowerUnit } from "../tdp/unit";
import { observeCommand } from "../system/featureAnalytics";

export const POWER_TAB_IDS = ["battery", "charger", "low_battery"] as const;
export type PowerTabId = (typeof POWER_TAB_IDS)[number];
export type PowerKind = "tdp" | "cpu" | "gpu" | "fan" | "fps";

export interface BlockOrigin {
  /** The value applied is the game's own. */
  game: boolean;
  /** Low battery takes it from the battery. */
  inherited: boolean;
  /** The game keeps its own values here without applying them. */
  paused: boolean;
}

export interface PowerTabValues {
  tdp: BlockOrigin & { watts: number; auto: boolean; target_fps: number; maximum: boolean; gpu_level?: number | null };
  fps: BlockOrigin & { limit: number | null };
  fan: BlockOrigin & { preset: string };
  cpu: BlockOrigin;
  gpu: BlockOrigin & { manual?: boolean; min?: number | null; max?: number | null };
}

export interface PowerEvent { enabled: boolean; threshold: number }

export interface PowerTabsState {
  has_battery: boolean;
  percent: number | null;
  appid: string | null;
  name: string | null;
  ruling: PowerTabId;
  tabs: Record<PowerTabId, { everyone: PowerTabValues; game: PowerTabValues | null }>;
  event: { everyone: PowerEvent; game: PowerEvent | null };
  charger_maximum: number | null;
  unit: PowerUnit;
  tdp_supported: boolean;
  fps: { chosen: boolean; limit: number | null };
}

export type SteamFps = Record<string, number | boolean>;
/** By screen, the whole limiter as Steam had it (`before`) and as Panel puts it (`written`). `from`: how it was when
 *  that change was asked for, until Steam shows it. */
export type SteamFpsBefore = Record<string, { before: SteamFps; written: SteamFps; from?: SteamFps }>;

const call = <A extends unknown[], R>(route: string) => observeCommand(route, deckyCallable<A, R>(route));

export const getPowerTabs = call<[], PowerTabsState>("get_power_tabs");
const getPowerTabState = call<[tab: PowerTabId, kind: PowerKind, scope: Scope], unknown>("get_power_tab_state");
const editPowerTab = deckyCallable<[tab: PowerTabId, method: string, args: unknown[]], unknown>("edit_power_tab");
export const followPowerTab = call<[tab: PowerTabId, kind: PowerKind, scope: Scope, appid: string | null, own: boolean], PowerTabsState>("follow_power_tab");
export const setChargerMaximum = call<[enabled: boolean, scope: Scope, appid: string | null], PowerTabsState>("set_charger_maximum");
export const setFpsLimit = call<[tab: PowerTabId, fps: number | null, scope: Scope, appid: string | null], PowerTabsState>("set_fps_limit");
export const returnFpsToSteam = call<[], PowerTabsState>("return_fps_to_steam");
export const getSteamFpsBefore = call<[], SteamFpsBefore | null>("get_steam_fps_before");
export const keepSteamFpsBefore = call<[kept: SteamFpsBefore | null], boolean>("keep_steam_fps_before");
export const setPowerEvent = call<[enabled: boolean, threshold: number, scope: Scope, appid: string | null], PowerTabsState>("set_power_event");
export const followPowerEvent = call<[appid: string], PowerTabsState>("follow_power_event");

/** A call that keeps the change in one tab, whichever one rules when it arrives. */
export function inTab<A extends unknown[], R>(tab: PowerTabId | null, method: string, direct: (...args: A) => Promise<R>): (...args: A) => Promise<R> {
  if (tab === null) return direct;
  return observeCommand(method, (...args: A) => editPowerTab(tab, method, args) as Promise<R>);
}

export function readInTab<R>(tab: PowerTabId | null, kind: PowerKind, scope: Scope, direct: () => Promise<R>): Promise<R> {
  return tab === null ? direct() : getPowerTabState(tab, kind, scope) as Promise<R>;
}
