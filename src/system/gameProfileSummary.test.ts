import { describe, expect, it } from "vitest";

import type { GameProfileRow } from "../api";
import { profileLines, sectionLine } from "./gameProfileSummary";

const t = (key: string, params?: Record<string, string | number>) =>
  key === "tdp.level.value" ? `Level ${params?.level}` : key;

const row = (unit: "W" | "level"): GameProfileRow =>
  ({
    tdp: { unit, pl1: 6, auto: false, follows_global: false },
  }) as unknown as GameProfileRow;

const of = { game: true, inherited: false, paused: false };

describe("game profile power line", () => {
  it("tells the watts and the frame limit of each tab, also in a game that only has a frame limit", () => {
    const watts = { ...of, watts: 13, auto: false, target_fps: 60, maximum: false };
    expect(profileLines({ appid: "1", power: { has_battery: true, tabs: [
      { tab: "battery", threshold: 50, fps: { ...of, limit: 30 } },
      { tab: "charger", threshold: 50, tdp: watts, fps: { ...of, limit: 0 } },
    ] } }, t).map(({ label, text }) => [label, text])).toEqual([
      ["power.tab.battery", "power.fps.title: 30"], ["power.tab.charger", "13 W, power.fps.title: power.fps.free"],
    ]);
  });

  it("shows watts on PC and levels on ARM", () => {
    expect(sectionLine("tdp", row("W"), t)?.text).toBe("6 W");
    expect(sectionLine("tdp", row("level"), t)?.text).toBe("Level 6");
  });
});

describe("game profile HUD line", () => {
  it("lists a game's own HUD as on or off", () => {
    const on = { appid: "1", hud: { enabled: true, follows_global: false } } as GameProfileRow;
    const off = { appid: "1", hud: { enabled: false, follows_global: true } } as GameProfileRow;
    expect(sectionLine("hud", on, t)).toEqual({
      label: "gameProfiles.sec.hud", text: "gameProfiles.hudOn", dim: false,
    });
    expect(sectionLine("hud", off, t)).toEqual({
      label: "gameProfiles.sec.hud", text: "gameProfiles.hudOff", dim: true,
    });
  });
});
