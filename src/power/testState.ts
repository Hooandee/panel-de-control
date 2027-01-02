import type { PowerTabId, PowerTabsState, PowerTabValues } from "./tabsApi";

const everyone = { game: false, inherited: false, paused: false };

export const values = (watts: number, over: Partial<PowerTabValues> = {}): PowerTabValues => ({
  tdp: { ...everyone, watts, auto: false, target_fps: 40, maximum: false },
  fps: { ...everyone, limit: null },
  fan: { ...everyone, preset: "balanced" },
  cpu: { ...everyone },
  gpu: { ...everyone },
  ...over,
});

export function tabsState(over: Partial<PowerTabsState> = {}, game: Partial<Record<PowerTabId, PowerTabValues>> = {}): PowerTabsState {
  const tab = (id: PowerTabId, watts: number) => ({ everyone: values(watts), game: over.appid ? game[id] ?? values(watts) : null });
  return {
    has_battery: true, percent: 80, appid: null, name: null, ruling: "battery",
    tabs: { battery: tab("battery", 15), charger: tab("charger", 25), low_battery: tab("low_battery", 10) },
    event: { everyone: { enabled: true, threshold: 50 }, game: null },
    charger_maximum: 30, unit: "watts" as PowerTabsState["unit"], tdp_supported: true, fps: { chosen: false, limit: null },
    ...over,
  };
}
