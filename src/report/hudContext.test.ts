import { describe, expect, it, vi } from "vitest";

vi.mock("@decky/ui", () => ({ findSP: () => null }));
vi.mock("../platform/overGameComposition", () => ({ canDrawOverGames: () => true, OverGameComposition: () => null, UIComposition: {} }));

import { GALLERY } from "../hud/core/gallery";
import { normalizeSettings } from "../hud/core/normalize";
import type { HudView } from "../hud/steam/runtime";
import { hudV2ReportContext } from "./hudContext";

const DEFAULTS = normalizeSettings({});
const view = (over: Partial<HudView> = {}): HudView => ({
  state: { settings: { ...DEFAULTS, enabled: true, mode: "v2" }, capabilities: { fps: true, fan: false, power: false }, fpsSource: "gamescope" },
  game: { liveAppid: 292030 } as HudView["game"], steamInFront: false, overlayMounted: true, loadFailed: false, ...over,
});

describe("HUD v2 report context", () => {
  it("says why the HUD is not on screen", () => {
    const report = (over: Partial<HudView>) => hudV2ReportContext({ view: view(over), stream: null, host: null, now: 0 }).shown;
    expect(report({})).toBe("shown");
    expect(report({ steamInFront: true })).toBe("steam_in_front");
    expect(report({ game: null })).toBe("no_game");
    expect(report({ state: null })).toBe("loading");
  });

  it("carries ids, counts and timings, never the names of the user's designs", () => {
    const settings = { ...DEFAULTS, enabled: true, mode: "v2" as const, active: "mine-1", layouts: { "mine-1": { ...GALLERY.nitido, name: "Mi Cabina secreta" } } };
    const context = hudV2ReportContext({ view: view({ state: { settings: settings as never, capabilities: { fan: false, fps: true }, fpsSource: "gamescope" } }), stream: { lastReceivedAt: () => 1000 }, host: null, now: 4000 });
    expect(JSON.stringify(context)).not.toContain("Mi Cabina");
    expect(context).toMatchObject({ settings: { active: "mine-1", own_designs: 1 }, missing_sensors: ["fan"], last_snapshot_age_s: 3 });
  });

  it("reports a missing runtime", () => {
    expect(hudV2ReportContext({ view: null, stream: null, host: null, now: 0 })).toEqual({ runtime: false });
  });
});
