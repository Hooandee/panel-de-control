// @vitest-environment happy-dom
import { beforeEach, describe, expect, it, vi } from "vitest";

const memory = vi.hoisted(() => ({ store: new Map<string, string>() }));
vi.mock("@decky/ui", () => ({ findModuleExport: vi.fn() }));
vi.mock("../../system/pdcStorage", () => ({
  readString: (key: string) => memory.store.get(key) ?? null,
  writeString: (key: string, value: string) => void memory.store.set(key, value),
  removeString: (key: string) => void memory.store.delete(key),
}));

import { SteamOverlayController } from "../../mangohud/steamOverlay";
import type { HudSettings } from "../core/types";
import { HudRuntime } from "./runtime";
import { HudStream } from "./stream";
import { hideSteamHudForV2, hideSteamHudWhenV2Loaded, switchHudMode } from "./modeSwitch";

const settings = (patch: Partial<HudSettings>): HudSettings => ({
  version: 1, enabled: true, mode: "classic", active: "gallery:cristal", rateHz: 2, layouts: {}, ...patch,
});

function fakeSteam(level: number) {
  const perf = {
    msgSettingsGlobal: { perf_overlay_level: level, perf_overlay_service_state: 2, is_show_perf_overlay_over_steam_enabled: false },
    SetPerfOverlayLevel: vi.fn((next: number) => { perf.msgSettingsGlobal.perf_overlay_level = next; }),
  };
  const controller = () => new SteamOverlayController(() => ({ store: perf, resolver: "global" }), async () => {});
  return { perf, controller };
}

function ports(over: { overlay: SteamOverlayController; settings: HudSettings; classicEnabled: boolean }) {
  const saved: HudSettings[] = [];
  const setClassicEnabled = vi.fn();
  return {
    saved,
    setClassicEnabled,
    ports: {
      overlay: over.overlay,
      settings: over.settings,
      classicEnabled: over.classicEnabled,
      setClassicEnabled,
      save: async (next: HudSettings) => void saved.push(next),
    },
  };
}

beforeEach(() => memory.store.clear());

describe("switching between HUD v1 and v2", () => {
  it("hides the classic HUD through the readback path when v2 takes over", async () => {
    const steam = fakeSteam(3);
    const overlay = steam.controller();
    const hide = vi.spyOn(overlay, "ensureHudHidden");
    const run = ports({ overlay, settings: settings({ enabled: false }), classicEnabled: true });
    await switchHudMode("v2", run.ports);
    expect(hide).toHaveBeenCalledTimes(1);
    expect(steam.perf.msgSettingsGlobal.perf_overlay_level).toBe(0);
    expect(run.saved).toEqual([expect.objectContaining({ mode: "v2", enabled: true })]);
  });

  it("restores the exact Steam level the user had when going back to classic", async () => {
    const steam = fakeSteam(3);
    const first = ports({ overlay: steam.controller(), settings: settings({}), classicEnabled: true });
    await switchHudMode("v2", first.ports);
    // A fresh controller models a plugin reload while v2 was on: only storage remembers the level.
    const back = ports({ overlay: steam.controller(), settings: settings({ mode: "v2", enabled: true }), classicEnabled: true });
    await switchHudMode("classic", back.ports);
    expect(steam.perf.msgSettingsGlobal.perf_overlay_level).toBe(3);
    expect(back.saved).toEqual([expect.objectContaining({ mode: "classic", enabled: true })]);
  });

  it("falls back to the full HUD level when no level was remembered", async () => {
    const steam = fakeSteam(0);
    const run = ports({ overlay: steam.controller(), settings: settings({ mode: "v2", enabled: true }), classicEnabled: false });
    await switchHudMode("classic", run.ports);
    expect(steam.perf.msgSettingsGlobal.perf_overlay_level).toBe(1);
    expect(run.setClassicEnabled).toHaveBeenCalledWith(true);
  });

  it("keeps the master off in both directions and never raises Steam's level", async () => {
    const steam = fakeSteam(0);
    const toV2 = ports({ overlay: steam.controller(), settings: settings({ enabled: true }), classicEnabled: false });
    await switchHudMode("v2", toV2.ports);
    expect(toV2.saved[0]).toMatchObject({ mode: "v2", enabled: false });

    const toClassic = ports({ overlay: steam.controller(), settings: toV2.saved[0], classicEnabled: false });
    await switchHudMode("classic", toClassic.ports);
    expect(toClassic.saved[0]).toMatchObject({ mode: "classic", enabled: false });
    expect(toClassic.setClassicEnabled).not.toHaveBeenCalled();
    expect(steam.perf.SetPerfOverlayLevel).not.toHaveBeenCalled();
  });

  it("does not bring v2 back by itself after a classic round trip with the master off", async () => {
    const steam = fakeSteam(2);
    const toV2 = ports({ overlay: steam.controller(), settings: settings({ enabled: true }), classicEnabled: true });
    await switchHudMode("v2", toV2.ports);
    const toClassic = ports({ overlay: steam.controller(), settings: toV2.saved[0], classicEnabled: true });
    await switchHudMode("classic", toClassic.ports);
    // The user turns the classic master off while in classic, then returns to v2.
    const again = ports({ overlay: steam.controller(), settings: toClassic.saved[0], classicEnabled: false });
    await switchHudMode("v2", again.ports);
    expect(again.saved[0]).toMatchObject({ mode: "v2", enabled: false });
  });

  it("raises Steam's level before the slow save of the way back finishes", async () => {
    const steam = fakeSteam(0);
    memory.store.set("pdc:hud.steamLevelBeforeV2", "2");
    const run = ports({ overlay: steam.controller(), settings: settings({ mode: "v2", enabled: true }), classicEnabled: true });
    let finish!: () => void;
    const slowSave = (next: HudSettings) => new Promise<void>((resolve) => { finish = () => { run.saved.push(next); resolve(); }; });
    const switching = switchHudMode("classic", { ...run.ports, save: slowSave });
    await Promise.resolve();
    expect(steam.perf.msgSettingsGlobal.perf_overlay_level).toBe(2);
    finish();
    await switching;
    expect(run.saved).toEqual([expect.objectContaining({ mode: "classic" })]);
    expect(memory.store.has("pdc:hud.steamLevelBeforeV2")).toBe(false);
  });

  it("lowers a level left on at startup in v2 and restores it when going back to classic", async () => {
    const steam = fakeSteam(3);
    await hideSteamHudForV2(steam.controller());
    expect(steam.perf.msgSettingsGlobal.perf_overlay_level).toBe(0);
    const back = ports({ overlay: steam.controller(), settings: settings({ mode: "v2", enabled: true }), classicEnabled: true });
    await switchHudMode("classic", back.ports);
    expect(steam.perf.msgSettingsGlobal.perf_overlay_level).toBe(3);
  });
});

describe("hideSteamHudWhenV2Loaded", () => {
  const runtimeFor = (mode: HudSettings["mode"]) => {
    const state = { settings: settings({ mode }), capabilities: {}, fpsSource: "gamescope" } as never;
    const runtime = new HudRuntime({
      gameSessions: { current: () => null, subscribe: () => () => undefined },
      stream: new HudStream({ listen: () => () => undefined, watch: async () => true }),
      rpc: { getState: async () => state, save: async (next) => next },
    });
    runtime.start();
    return runtime;
  };

  beforeEach(() => memory.store.clear());

  it("lowers Steam's level as soon as the v2 state loads, before any game report, and remembers it", async () => {
    const steam = fakeSteam(1);
    const runtime = runtimeFor("v2");
    const seen: number[] = [];
    runtime.subscribe(() => seen.push(steam.perf.msgSettingsGlobal.perf_overlay_level));
    await hideSteamHudWhenV2Loaded(runtime, steam.controller());
    expect(steam.perf.msgSettingsGlobal.perf_overlay_level).toBe(0);
    expect(memory.store.get("pdc:hud.steamLevelBeforeV2")).toBe("1");
    expect(seen).toEqual([1]);
  });

  it("leaves Steam alone in classic mode", async () => {
    const steam = fakeSteam(1);
    await hideSteamHudWhenV2Loaded(runtimeFor("classic"), steam.controller());
    expect(steam.perf.SetPerfOverlayLevel).not.toHaveBeenCalled();
  });

  it("decides nothing when the state never loaded", async () => {
    const steam = fakeSteam(1);
    const runtime = new HudRuntime({
      gameSessions: { current: () => null, subscribe: () => () => undefined },
      stream: new HudStream({ listen: () => () => undefined, watch: async () => true }),
      rpc: { getState: async () => { throw new Error("down"); }, save: async (next) => next },
    });
    runtime.start();
    await hideSteamHudWhenV2Loaded(runtime, steam.controller(), { delays: [0], sleep: async () => undefined });
    expect(steam.perf.SetPerfOverlayLevel).not.toHaveBeenCalled();
  });

  it("retries the hide until Steam's store answers, then stops", async () => {
    const steam = fakeSteam(1);
    const overlay = steam.controller();
    const ensure = vi.spyOn(overlay, "ensureHudHidden");
    const unavailable = { ...overlay.diagnostics(), last_deactivation: { outcome: "unavailable", before_level: null, observed_level: null } };
    ensure.mockResolvedValueOnce(unavailable as never).mockResolvedValueOnce(unavailable as never);
    const sleep = vi.fn(async () => undefined);
    await hideSteamHudWhenV2Loaded(runtimeFor("v2"), overlay, { sleep });
    expect(ensure).toHaveBeenCalledTimes(3);
    expect(sleep).toHaveBeenCalledTimes(2);
  });

  it("stops retrying once unloaded", async () => {
    const steam = fakeSteam(1);
    const overlay = steam.controller();
    const ensure = vi.spyOn(overlay, "ensureHudHidden");
    ensure.mockResolvedValue({ ...overlay.diagnostics(), last_deactivation: { outcome: "unavailable", before_level: null, observed_level: null } } as never);
    let unloaded = false;
    await hideSteamHudWhenV2Loaded(runtimeFor("v2"), overlay, { sleep: async () => void (unloaded = true), cancelled: () => unloaded });
    expect(ensure).toHaveBeenCalledOnce();
  });
});
