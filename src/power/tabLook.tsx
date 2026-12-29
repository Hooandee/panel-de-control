import type { ReactNode } from "react";
import { LuBatteryLow, LuBatteryMedium, LuPlugZap } from "react-icons/lu";

import { theme } from "../theme";
import { isLevelUnit, type PowerUnit } from "../tdp/unit";
import type { PowerTabId, PowerTabsState, PowerTabValues } from "./tabsApi";

export type Translate = (key: string, vars?: Record<string, string | number>) => string;

/** How far above its level low battery ends; mirrors RECOVERY in power_scenarios.py. */
export const EVENT_MARGIN = 3;

export const tabColor = (tab: PowerTabId): string => ({
  battery: theme.color.ok, charger: theme.color.charger, low_battery: theme.color.warn,
})[tab];

export const tabIcon = (tab: PowerTabId, size: number): ReactNode => ({
  battery: <LuBatteryMedium size={size} />, charger: <LuPlugZap size={size} />, low_battery: <LuBatteryLow size={size} />,
})[tab];

export const tabName = (t: Translate, tab: PowerTabId, threshold: number): string =>
  tab === "low_battery" ? t("power.tab.low", { n: threshold }) : t(`power.tab.${tab}`);

/** "#rrggbb" as "r,g,b", for the focus ring and the tints. */
export const rgbOf = (hex: string): string => [1, 3, 5].map((at) => parseInt(hex.slice(at, at + 2), 16)).join(",");

export function powerText(t: Translate, tdp: PowerTabValues["tdp"], unit: PowerUnit): string {
  if (tdp.maximum) return t("power.maximum.short");
  if (tdp.auto) return "Auto";
  return isLevelUnit(unit) ? t("tdp.level.value", { level: tdp.watts }) : `${tdp.watts} W`;
}

export const fpsText = (t: Translate, limit: number | null): string =>
  limit === null ? "Steam" : limit === 0 ? t("power.fps.free") : String(limit);

export const eventOf = (state: PowerTabsState, game: boolean) => (game ? state.event.game : null) ?? state.event.everyone;
