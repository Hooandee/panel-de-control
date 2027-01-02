import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
const mocks = vi.hoisted(() => ({ owner: vi.fn(), game: vi.fn(), profile: vi.fn(), controls: vi.fn(), write: vi.fn(), enable: vi.fn(), diagnostic: vi.fn(), capabilities: vi.fn(), save: vi.fn(), external: vi.fn(), toast: vi.fn() }));
vi.mock("@decky/api", () => ({ toaster: { toast: mocks.toast } }));
vi.mock("../i18n", () => ({ translate: (key: string) => key }));
vi.mock("../api", () => ({ getGamePowerOwner: mocks.owner, updateGameSteamSetting: mocks.save }));
vi.mock("../tdp/runningGame", () => ({ readRunningGame: mocks.game }));
vi.mock("./performanceSettingsRuntime", () => ({ createPerformanceSettingsDeps: () => ({ steamOs: mocks.capabilities, externalDisplay: mocks.external }) }));
vi.mock("./performanceSettings", async (original) => ({ ...await original<typeof import("./performanceSettings")>(), readPerformanceSettings: mocks.controls, writePerformanceSetting: mocks.write }));
vi.mock("./performanceRuntime", () => ({ readSteamPerformanceProfile: mocks.profile, resolveSteamPerformanceStore: () => ({ SetGameSpecificProfileEnabled: mocks.enable }) }));
vi.mock("./performanceDiagnostics", () => ({ recordSteamPerformanceDiagnostic: mocks.diagnostic }));
import { forgetSteamReadings, startSteamPerformanceOwnership, runSteamPerformanceTransaction, reapplySteamPowerSettings, reapplyResetPowerSettings } from "./performanceOwnership";
const game = { appid: "42", liveAppid: 42, name: "Game" };
const owned = { supported: true, context_appid: "42", explicit_owner: "pdc", steam_settings: { sharpness: 4, vrr: true } };
async function flush() { for (let i = 0; i < 15; i++) await Promise.resolve(); }
function deferred<T>() { let resolve!: (value: T) => void; const promise = new Promise<T>((done) => { resolve = done; }); return { promise, resolve }; }
let stop: (() => void) | undefined;
beforeEach(() => {
  vi.useFakeTimers(); vi.clearAllMocks();
  mocks.external.mockReturnValue(false);
  mocks.capabilities.mockReturnValue({ is_tdp_limit_available: true, is_manual_gpu_clock_available: true });
  mocks.game.mockReturnValue(game); mocks.owner.mockResolvedValue(owned); mocks.profile.mockReturnValue("game");
  mocks.controls.mockReturnValue([{ id: "sharpness", kind: "slider", value: 5 }, { id: "vrr", kind: "toggle", value: false }, { id: "reset", kind: "action" }]);
  mocks.write.mockResolvedValue({ status: "request_sent" });
});
afterEach(async () => { stop?.(); stop = undefined; await flush(); vi.useRealTimers(); vi.unstubAllGlobals(); });

describe("persistent Steam performance ownership", () => {
  it.each(["steam", null])("does not write without explicit PDC ownership (%s)", async (owner) => {
    mocks.owner.mockResolvedValue({ ...owned, explicit_owner: owner });
    stop = startSteamPerformanceOwnership(); await flush();
    expect(mocks.write).not.toHaveBeenCalled(); expect(mocks.enable).not.toHaveBeenCalled();
  });
  it.each(["global", "game"])("does not reconcile persisted PDC ownership without backend support (%s)", async (profile) => {
    mocks.owner.mockResolvedValue({ ...owned, supported: false });
    mocks.profile.mockReturnValue(profile);
    stop = startSteamPerformanceOwnership();
    await flush();
    await vi.advanceTimersByTimeAsync(2000);
    expect(mocks.enable).not.toHaveBeenCalled();
    expect(mocks.write).not.toHaveBeenCalled();
  });
  it("reapplies only differing stored values and never reset", async () => {
    mocks.controls.mockReturnValue([{ id: "sharpness", kind: "slider", value: 5 }, { id: "vrr", kind: "toggle", value: true }, { id: "reset", kind: "action" }]);
    stop = startSteamPerformanceOwnership(); await flush();
    expect(mocks.write).toHaveBeenCalledExactlyOnceWith({ steamOs: mocks.capabilities, externalDisplay: mocks.external }, { scope: "game", runningGameId: 42 }, "sharpness", 4);
    expect(mocks.diagnostic).toHaveBeenCalledWith("control", { status: "reconcile_request_sent", control_id: "sharpness" });
  });
  it("requests game profile only and waits for readback before settings", async () => {
    mocks.profile.mockReturnValue("global");
    stop = startSteamPerformanceOwnership(); await flush();
    expect(mocks.enable).toHaveBeenCalledExactlyOnceWith(true); expect(mocks.write).not.toHaveBeenCalled();
    mocks.profile.mockReturnValue("game");
    await vi.advanceTimersByTimeAsync(2000);
    expect(mocks.write).toHaveBeenCalledTimes(2);
  });
  describe("when the value is changed from Steam's own menu", () => {
    const rate = (value: number, options = [40, 60, 90]) => [{ id: "appFrameRate", kind: "options", value, options: options.map((option) => ({ value: option })) }];
    beforeEach(() => {
      let saved = { appFrameRate: 60 };
      mocks.owner.mockImplementation(async () => ({ ...owned, revision: 3, steam_settings: saved }));
      mocks.save.mockImplementation(async (_appid, _revision, id, value) => { saved = { ...saved, [id]: value }; return { ok: true }; });
      mocks.controls.mockReturnValue(rate(60));
    });
    it("keeps it and saves it as the game's value", async () => {
      stop = startSteamPerformanceOwnership(); await flush();
      mocks.controls.mockReturnValue(rate(90));
      await vi.advanceTimersByTimeAsync(10_000);
      expect(mocks.write).not.toHaveBeenCalled();
      expect(mocks.save).toHaveBeenCalledExactlyOnceWith("42", 3, "appFrameRate", 90);
    });
    it("does not save a value that only shows up for one poll", async () => {
      stop = startSteamPerformanceOwnership(); await flush();
      mocks.controls.mockReturnValue(rate(90)); await vi.advanceTimersByTimeAsync(2000);
      mocks.controls.mockReturnValue(rate(60)); await vi.advanceTimersByTimeAsync(6000);
      expect(mocks.save).not.toHaveBeenCalled(); expect(mocks.write).not.toHaveBeenCalled();
    });
    it("does not replace the saved value with the one forced by a display that lacks it", async () => {
      stop = startSteamPerformanceOwnership(); await flush();
      mocks.controls.mockReturnValue(rate(50, [40, 50])); await vi.advanceTimersByTimeAsync(10_000);
      expect(mocks.save).not.toHaveBeenCalled();
      mocks.controls.mockReturnValue(rate(40)); await vi.advanceTimersByTimeAsync(2000);
      expect(mocks.write).toHaveBeenLastCalledWith(expect.anything(), expect.anything(), "appFrameRate", 60);
      expect(mocks.save).not.toHaveBeenCalled();
    });
    it("saves a value picked while the available ones changed", async () => {
      stop = startSteamPerformanceOwnership(); await flush();
      mocks.controls.mockReturnValue(rate(40, [40, 41, 60])); await vi.advanceTimersByTimeAsync(10_000);
      expect(mocks.save).toHaveBeenCalledExactlyOnceWith("42", 3, "appFrameRate", 40);
      expect(mocks.write).not.toHaveBeenCalled();
    });
    it("restores the saved value when the game starts again", async () => {
      stop = startSteamPerformanceOwnership(); await flush();
      mocks.game.mockReturnValue(null); await vi.advanceTimersByTimeAsync(2000);
      mocks.game.mockReturnValue(game); mocks.controls.mockReturnValue(rate(40)); await vi.advanceTimersByTimeAsync(2000);
      expect(mocks.write).toHaveBeenCalledExactlyOnceWith(expect.anything(), { scope: "game", runningGameId: 42 }, "appFrameRate", 60);
      expect(mocks.save).not.toHaveBeenCalled();
    });
    it("restores the saved values after Steam leaves the game profile", async () => {
      stop = startSteamPerformanceOwnership(); await flush();
      mocks.profile.mockReturnValue("global"); mocks.controls.mockReturnValue(rate(40)); await vi.advanceTimersByTimeAsync(2000);
      mocks.profile.mockReturnValue("game"); await vi.advanceTimersByTimeAsync(2000);
      expect(mocks.write).toHaveBeenCalledTimes(1); expect(mocks.save).not.toHaveBeenCalled();
    });
  });
  describe("with Steam and the saved values changing for real", () => {
    let steam: Record<string, number>, saved: Record<string, number>, revision: number, readable: boolean;
    let status: string;
    const ms = (value: number) => vi.advanceTimersByTimeAsync(value);
    const begin = async () => { stop = startSteamPerformanceOwnership(); await ms(100); };
    beforeEach(() => {
      steam = { appFrameRate: 60, sharpness: 2 }; saved = { ...steam }; revision = 1; readable = true; status = "request_sent";
      mocks.owner.mockImplementation(async () => ({ ...owned, owner: "pdc", revision, steam_settings: { ...saved } }));
      mocks.controls.mockImplementation(() => !readable ? [] : Object.entries(steam).map(([id, value]) => ({ id, kind: "slider", value, min: 0, max: 240, step: 1 })));
      mocks.write.mockImplementation(async (_deps, _context, id, value) => { if (status === "request_sent") steam[id] = value; return { status }; });
      mocks.save.mockImplementation(async (_appid, expected, id, value) => {
        if (expected !== revision) return { ok: false, revision };
        revision += 1; saved = { ...saved, [id]: value };
        return { ok: true, revision };
      });
    });
    it("saves two settings changed together, each with the revision the last save left", async () => {
      await begin(); steam = { appFrameRate: 40, sharpness: 5 }; await ms(4000);
      expect(mocks.save.mock.calls).toEqual([["42", 1, "appFrameRate", 40], ["42", 2, "sharpness", 5]]);
      await ms(10_000);
      expect(steam).toEqual({ appFrameRate: 40, sharpness: 5 }); expect(saved).toEqual(steam); expect(mocks.write).not.toHaveBeenCalled();
    });
    it("keeps a setting changed while another one is being saved", async () => {
      await begin(); steam.appFrameRate = 40; await ms(2000); steam.sharpness = 5; await ms(12_000);
      expect(saved).toEqual({ appFrameRate: 40, sharpness: 5 }); expect(steam).toEqual(saved); expect(mocks.write).not.toHaveBeenCalled();
    });
    it("keeps a second value chosen right after the first was saved", async () => {
      await begin(); steam.appFrameRate = 40; await ms(4100); expect(saved.appFrameRate).toBe(40);
      steam.appFrameRate = 50; await ms(12_000);
      expect(saved.appFrameRate).toBe(50); expect(steam.appFrameRate).toBe(50); expect(mocks.write).not.toHaveBeenCalled();
    });
    it("restores a control that only becomes readable later", async () => {
      readable = false; steam.appFrameRate = 30; await begin(); await ms(8000); readable = true; await ms(12_000);
      expect(steam.appFrameRate).toBe(60); expect(mocks.save).not.toHaveBeenCalled();
    });
    it.each(["failed", "ignored"])("gives up on a write that never lands without saving Steam's value (%s)", async (result) => {
      status = result === "ignored" ? "request_sent" : "failed";
      if (result === "ignored") mocks.write.mockResolvedValue({ status });
      steam.appFrameRate = 30; await begin(); await ms(40_000);
      expect(mocks.write).toHaveBeenCalledTimes(5); expect(mocks.save).not.toHaveBeenCalled(); expect(saved.appFrameRate).toBe(60);
    });
    it("restores only the value changed from Panel", async () => {
      await begin(); steam.sharpness = 4; await ms(2000);
      saved = { ...saved, appFrameRate: 30 }; revision += 1; await ms(4000);
      expect(mocks.write).toHaveBeenCalledExactlyOnceWith(expect.anything(), expect.anything(), "appFrameRate", 30);
      expect(saved).toEqual({ appFrameRate: 30, sharpness: 4 });
    });
    it("never saves what a television shows and restores the saved value back on the built-in screen", async () => {
      await begin(); mocks.external.mockReturnValue(true); await ms(4000);
      steam = { appFrameRate: 120, sharpness: 5 }; await ms(10_000);
      expect(saved).toEqual({ appFrameRate: 60, sharpness: 5 }); expect(steam.appFrameRate).toBe(120);
      mocks.external.mockReturnValue(false); await ms(4000);
      expect(steam.appFrameRate).toBe(60); expect(saved.appFrameRate).toBe(60);
    });
    it("writes nothing to a television that shows its own value from the start", async () => {
      await begin(); mocks.external.mockReturnValue(true); steam.appFrameRate = 120; await ms(10_000);
      expect(mocks.write).not.toHaveBeenCalled(); expect(mocks.save).not.toHaveBeenCalled();
    });
    it.each(["profile", "owner", "control"])("restores instead of saving what Steam shows after losing the %s, with new attempts", async (lost) => {
      await begin();
      const owner = mocks.owner.getMockImplementation()!;
      const lose = async () => {
        if (lost === "profile") mocks.profile.mockReturnValue("unknown");
        else if (lost === "owner") mocks.owner.mockResolvedValue({ ...owned, owner: "steam", explicit_owner: "steam" });
        else readable = false;
        await ms(2000);
        mocks.profile.mockReturnValue("game"); mocks.owner.mockImplementation(owner); readable = true;
      };
      status = "failed"; steam.appFrameRate = 40; await lose(); await ms(20_000);
      expect(mocks.write).toHaveBeenCalledTimes(5);
      status = "request_sent"; await lose(); await ms(4000);
      expect(steam.appFrameRate).toBe(60); expect(saved.appFrameRate).toBe(60); expect(mocks.save).not.toHaveBeenCalled();
    });
    it.each(["rejected", "thrown"])("stops asking for a save that never lands until another value is chosen (%s)", async (failure) => {
      const save = mocks.save.getMockImplementation()!;
      await begin();
      mocks.save.mockImplementation(async () => { if (failure === "thrown") throw new Error("offline"); return { ok: false }; });
      steam.appFrameRate = 40; await ms(40_000);
      expect(mocks.save).toHaveBeenCalledTimes(5); expect(steam.appFrameRate).toBe(40);
      mocks.save.mockImplementation(save); steam.appFrameRate = 50; await ms(4000);
      expect(saved.appFrameRate).toBe(50);
    });
    it.each(["context", "reset", "offline", "Panel reset"])("restores instead of saving what Steam shows after the backend comes back from: %s", async (lost) => {
      await begin();
      const owner = mocks.owner.getMockImplementation()!;
      if (lost === "Panel reset") forgetSteamReadings();
      else mocks.owner.mockImplementation(async () => {
        if (lost === "offline") throw new Error("offline");
        return { ...await owner(), ...(lost === "context" ? { context_appid: null } : { reset_pending: true }) };
      });
      steam.appFrameRate = 40;
      if (lost !== "Panel reset") await ms(2000);
      mocks.owner.mockImplementation(owner); await ms(6000);
      expect(mocks.save).not.toHaveBeenCalled(); expect(steam.appFrameRate).toBe(60);
    });
    it("stops writing display settings once a television is plugged in halfway", async () => {
      steam = { appFrameRate: 30, refreshRate: 90, sharpness: 5 }; saved = { appFrameRate: 60, refreshRate: 60, sharpness: 2 };
      const write = mocks.write.getMockImplementation()!;
      mocks.write.mockImplementation(async (...args) => { mocks.external.mockReturnValue(true); return write(...args); });
      await begin(); await ms(4000);
      expect(mocks.write.mock.calls.map(([, , id]) => id)).toEqual(["appFrameRate", "sharpness"]);
    });
    it("tries again a while after Steam ignored every write", async () => {
      const write = mocks.write.getMockImplementation()!;
      mocks.write.mockResolvedValue({ status: "request_sent" });
      steam.appFrameRate = 30; await begin(); await ms(20_000);
      mocks.write.mockImplementation(write); await ms(60_000);
      expect(steam.appFrameRate).toBe(60); expect(mocks.write).toHaveBeenCalledTimes(6);
    });
    it("tells the player once when a choice can't be written to disk, and saves it when it can", async () => {
      const save = mocks.save.getMockImplementation()!;
      await begin();
      mocks.save.mockResolvedValue({ ok: false, detail: "steam_setting_save_failed", revision });
      steam.appFrameRate = 40; await ms(150_000);
      expect(mocks.toast).toHaveBeenCalledOnce();
      mocks.save.mockImplementation(save); await ms(70_000);
      expect(saved.appFrameRate).toBe(40);
    });
    it("keeps a choice going while others keep saving first", async () => {
      const save = mocks.save.getMockImplementation()!;
      await begin();
      mocks.save.mockImplementation(async () => ({ ok: false, detail: "stale_revision", revision }));
      steam.appFrameRate = 40; await ms(20_000);
      mocks.save.mockImplementation(save); await ms(4000);
      expect(saved.appFrameRate).toBe(40); expect(mocks.toast).not.toHaveBeenCalled();
    });
    it("does not save a display setting while the screen in use is unknown", async () => {
      await begin(); mocks.external.mockReturnValue(null); steam.appFrameRate = 40; await ms(10_000);
      expect(mocks.save).not.toHaveBeenCalled(); expect(mocks.write).not.toHaveBeenCalled();
    });
  });
  it("does not write while profile is unknown", async () => {
    mocks.profile.mockReturnValue("unknown"); stop = startSteamPerformanceOwnership(); await flush();
    expect(mocks.write).not.toHaveBeenCalled(); expect(mocks.enable).not.toHaveBeenCalled();
  });
  it.each(["context", "unload"])("discards an ownership response after %s changes", async (change) => {
    const pending = deferred<typeof owned>(); mocks.owner.mockReturnValue(pending.promise);
    stop = startSteamPerformanceOwnership(); await flush();
    if (change === "unload") stop(); else mocks.game.mockReturnValue({ appid: "43", liveAppid: 43 });
    pending.resolve(owned); await flush();
    expect(mocks.write).not.toHaveBeenCalled(); expect(mocks.enable).not.toHaveBeenCalled();
  });
  it.each(["context", "unload"])("stops subsequent writes after %s during a write", async (change) => {
    const pending = deferred<{ status: string }>(); mocks.write.mockReturnValueOnce(pending.promise);
    stop = startSteamPerformanceOwnership(); await flush();
    expect(mocks.write).toHaveBeenCalledTimes(1);
    if (change === "unload") stop(); else mocks.game.mockReturnValue({ appid: "43", liveAppid: 43 });
    pending.resolve({ status: "request_sent" }); await flush();
    expect(mocks.write).toHaveBeenCalledTimes(1);
  });
  it("serializes with card work and skips queued lifecycle work after unload", async () => {
    const pending = deferred<void>();
    const card = runSteamPerformanceTransaction(() => pending.promise);
    stop = startSteamPerformanceOwnership(); await flush(); stop();
    expect(mocks.owner).not.toHaveBeenCalled();
    pending.resolve(); await card; await flush();
    expect(mocks.owner).not.toHaveBeenCalled(); expect(mocks.write).not.toHaveBeenCalled();
  });
  it("does not overlap polls while ownership lookup is pending", async () => {
    const pending = deferred<typeof owned>(); mocks.owner.mockReturnValue(pending.promise);
    stop = startSteamPerformanceOwnership(); await flush(); await vi.advanceTimersByTimeAsync(6000);
    expect(mocks.owner).toHaveBeenCalledOnce();
    pending.resolve(owned); await flush(); expect(mocks.write).toHaveBeenCalledTimes(2);
  });
  it("recovers queue processing after a failed ownership lookup", async () => {
    mocks.owner.mockRejectedValueOnce(new Error("offline"));
    stop = startSteamPerformanceOwnership(); await flush();
    expect(mocks.diagnostic).toHaveBeenCalledWith("control", { status: "ownership_unavailable" });
    await vi.advanceTimersByTimeAsync(2000); expect(mocks.write).toHaveBeenCalledTimes(2);
  });
});

function powerSettings() {
  const values: Record<string, unknown> = { steamos_tdp_limit: 15, steamos_tdp_limit_enabled: false,
    steamos_manual_gpu_clock_hz: 1600, steamos_manual_gpu_clock_enabled: false };
  const writes: Array<[string, unknown]> = [];
  vi.stubGlobal("window", { settingsStore: { GetClientSetting: (key: string) => [values[key], (value: unknown) => { writes.push([key, value]); }] } });
  mocks.owner.mockResolvedValue({ ...owned, owner: "steam", supported: true });
  return { values, writes };
}

describe("Steam power handoff", () => {
  it("reissues the existing numeric values before their enable flags, including false", async () => {
    const { writes } = powerSettings();
    expect(await reapplySteamPowerSettings("42", 42)).toBe(true);
    expect(writes).toEqual([["steamos_tdp_limit", 15], ["steamos_tdp_limit_enabled", false],
      ["steamos_manual_gpu_clock_hz", 1600], ["steamos_manual_gpu_clock_enabled", false]]);
  });
  it("does not reissue power settings on each poll or revision", async () => {
    const { writes } = powerSettings();
    stop = startSteamPerformanceOwnership(); await flush();
    expect(writes).toHaveLength(4);
    mocks.owner.mockResolvedValue({ ...owned, owner: "steam", supported: true, revision: 99 });
    await vi.advanceTimersByTimeAsync(6000);
    expect(writes).toHaveLength(4);
    mocks.owner.mockResolvedValue({ ...owned, owner: "pdc", supported: true });
    await vi.advanceTimersByTimeAsync(2000);
    mocks.owner.mockResolvedValue({ ...owned, owner: "steam", supported: true });
    await vi.advanceTimersByTimeAsync(2000);
    expect(writes).toHaveLength(8);
  });
  it.each([{ owner: "pdc", supported: true }, { owner: "steam", supported: false }])("requires supported Steam ownership %j", async (state) => {
    const { writes } = powerSettings();
    mocks.owner.mockResolvedValue({ ...owned, ...state });
    expect(await reapplySteamPowerSettings("42", 42)).toBe(false);
    expect(writes).toEqual([]);
  });
  it("does not enable a malformed setting or write an unconfirmed capability", async () => {
    const { writes, values } = powerSettings();
    values.steamos_tdp_limit = NaN; values.steamos_tdp_limit_enabled = true;
    mocks.capabilities.mockReturnValue({ is_tdp_limit_available: true });
    expect(await reapplySteamPowerSettings("42", 42)).toBe(false);
    expect(writes).toEqual([]);
  });
  it("checks stable and live context again between the value and enable writes", async () => {
    powerSettings();
    const setter = vi.fn(() => { mocks.game.mockReturnValue({ appid: "43", liveAppid: 43 }); });
    vi.stubGlobal("window", { settingsStore: { GetClientSetting: (key: string) => [key.endsWith("enabled") ? false : 15, setter] } });
    expect(await reapplySteamPowerSettings("42", 42)).toBe(true);
    expect(setter).toHaveBeenCalledExactlyOnceWith(15);
  });
});


describe("Steam power reapplication during an authorized reset", () => {
  it.each([false, true])("disables manual limits without replaying stale values while retaining PDC (global=%s)", async (global) => {
    const { writes, values } = powerSettings();
    Object.assign(values, { steamos_tdp_limit: 13, steamos_tdp_limit_enabled: true, steamos_manual_gpu_clock_hz: 800, steamos_manual_gpu_clock_enabled: true });
    const appid = global ? null : "42";
    const liveAppid = global ? null : 42;
    mocks.game.mockReturnValue(global ? null : game);
    mocks.owner.mockResolvedValue({ ...owned, owner: "pdc", context_appid: appid, reset_pending: true });
    expect(await reapplyResetPowerSettings(appid, liveAppid, () => true)).toBe(true);
    expect(writes).toEqual([["steamos_tdp_limit_enabled", false], ["steamos_manual_gpu_clock_enabled", false]]);
    expect(mocks.enable).not.toHaveBeenCalled();
  });

  it.each([
    { reset_pending: false }, { reset_pending: undefined }, { supported: false },
    { context_appid: "43" }, { owner: "unknown", reset_pending: false },
  ])("rejects absent or incompatible reset authority %j", async (state) => {
    const { writes } = powerSettings();
    mocks.owner.mockResolvedValue({ ...owned, owner: "pdc", reset_pending: true, ...state });
    expect(await reapplyResetPowerSettings("42", 42, () => true)).toBe(false);
    expect(writes).toEqual([]);
  });

  it("disables manual limits for an explicit Steam-owned reset without claiming PDC ownership", async () => {
    const { writes } = powerSettings();
    mocks.owner.mockResolvedValue({ ...owned, owner: "steam", explicit_owner: "steam", reset_pending: true });
    expect(await reapplyResetPowerSettings("42", 42, () => true)).toBe(true);
    expect(writes).toEqual([["steamos_tdp_limit_enabled", false], ["steamos_manual_gpu_clock_enabled", false]]);
    expect(mocks.enable).not.toHaveBeenCalled();
    expect(mocks.write).not.toHaveBeenCalled();
  });

  it("rejects a game change while reset authority is being read", async () => {
    const { writes } = powerSettings();
    const pending = deferred<Record<string, unknown>>();
    mocks.owner.mockReturnValue(pending.promise);
    const reset = reapplyResetPowerSettings("42", 42, () => true);
    await flush();
    mocks.game.mockReturnValue({ appid: "43", liveAppid: 43 });
    pending.resolve({ ...owned, owner: "pdc", reset_pending: true });
    expect(await reset).toBe(false);
    expect(writes).toEqual([]);
  });

  it("rejects an expired caller lease before reading authority", async () => {
    const { writes } = powerSettings();
    mocks.owner.mockResolvedValue({ ...owned, owner: "pdc", reset_pending: true });
    expect(await reapplyResetPowerSettings("42", 42, () => false)).toBe(false);
    expect(mocks.owner).not.toHaveBeenCalled();
    expect(writes).toEqual([]);
  });

  it("stops after the first setter if the caller lease expires during that setter", async () => {
    powerSettings();
    mocks.owner.mockResolvedValue({ ...owned, owner: "pdc", reset_pending: true });
    let current = true;
    const setter = vi.fn(() => { current = false; });
    vi.stubGlobal("window", { settingsStore: { GetClientSetting: (key: string) => [key.endsWith("enabled") ? false : 15, setter] } });
    expect(await reapplyResetPowerSettings("42", 42, () => current)).toBe(false);
    expect(setter).toHaveBeenCalledExactlyOnceWith(false);
  });

  it.each(["pdc", "steam"])("pauses normal reconciliation and handoff during reset (owner=%s)", async (owner) => {
    const { writes } = powerSettings();
    mocks.owner.mockResolvedValue({ ...owned, owner, reset_pending: true });
    mocks.profile.mockReturnValue("global");
    stop = startSteamPerformanceOwnership(); await flush();
    await vi.advanceTimersByTimeAsync(4000);
    expect(mocks.write).not.toHaveBeenCalled();
    expect(mocks.enable).not.toHaveBeenCalled();
    expect(writes).toEqual([]);
    mocks.owner.mockResolvedValue({ ...owned, owner, reset_pending: false });
    await vi.advanceTimersByTimeAsync(2000);
    if (owner === "steam") expect(writes).toHaveLength(4);
    else expect(mocks.enable).toHaveBeenCalledExactlyOnceWith(true);
  });
});


it.each(["setter", "value", "capability"])("validates both reset controls before writing when GPU %s is malformed", async (broken) => {
  powerSettings();
  mocks.owner.mockResolvedValue({ ...owned, owner: "pdc", reset_pending: true });
  const setter = vi.fn();
  if (broken === "capability") mocks.capabilities.mockReturnValue({ is_tdp_limit_available: true });
  vi.stubGlobal("window", { settingsStore: { GetClientSetting: (key: string) =>
    key === "steamos_manual_gpu_clock_enabled"
      ? [broken === "value" ? undefined : true, broken === "setter" ? undefined : setter]
      : [key.endsWith("enabled") ? true : 13, setter],
  } });
  expect(await reapplyResetPowerSettings("42", 42, () => true)).toBe(false);
  expect(setter).not.toHaveBeenCalled();
});

it("propagates a partial reset write failure so the caller aborts the lease", async () => {
  powerSettings();
  mocks.owner.mockResolvedValue({ ...owned, owner: "pdc", reset_pending: true });
  const tdp = vi.fn();
  const gpu = vi.fn().mockRejectedValue(new Error("GPU reset failed"));
  vi.stubGlobal("window", { settingsStore: { GetClientSetting: (key: string) =>
    [true, key === "steamos_tdp_limit_enabled" ? tdp : gpu],
  } });
  await expect(reapplyResetPowerSettings("42", 42, () => true)).rejects.toThrow("GPU reset failed");
  expect(tdp).toHaveBeenCalledExactlyOnceWith(false);
  expect(gpu).toHaveBeenCalledExactlyOnceWith(false);
});
