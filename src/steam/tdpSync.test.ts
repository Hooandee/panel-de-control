import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

const mocks = vi.hoisted(() => ({
  sync: vi.fn(), adopt: vi.fn(), restore: vi.fn(), leave: vi.fn(async () => true), prepare: vi.fn(async () => true), game: vi.fn(), profile: vi.fn(), owner: vi.fn(), capabilities: vi.fn(), recall: vi.fn(), keep: vi.fn(),
  listeners: new Map<string, () => void>(), loaded: null as (() => void) | null,
}));
vi.mock("../api", () => ({ getSteamTdpSync: mocks.sync, adoptSteamTdp: mocks.adopt, leaveSteamGameProfile: mocks.leave, restoreTdpAfterSteamSync: mocks.restore, prepareSteamTdpRelease: mocks.prepare, getGamePowerOwner: mocks.owner, getSteamSliderLoans: mocks.recall, keepSteamSliderLoans: mocks.keep }));
vi.mock("@decky/api", () => ({
  addEventListener: (name: string, listener: () => void) => mocks.listeners.set(name, listener),
  removeEventListener: (name: string) => mocks.listeners.delete(name),
}));
vi.mock("../tdp/runningGame", () => ({ readRunningGame: mocks.game }));
vi.mock("./performanceSettings", () => ({ readPerformanceSettings: vi.fn(), writePerformanceSetting: vi.fn() }));
vi.mock("./performanceRuntime", () => ({ readSteamPerformanceProfile: mocks.profile, resolveSteamPerformanceStore: vi.fn() }));
vi.mock("./performanceSettingsRuntime", () => ({ createPerformanceSettingsDeps: () => ({ steamOs: mocks.capabilities }),
  subscribeSteamOsState: (listener: () => void) => { mocks.loaded = listener; return () => { mocks.loaded = null; }; } }));
import { subscribeSteamTdpAdopted } from "../tdp/steamTdpAdoption";
import { editedSetting, startSteamTdpSync } from "./tdpSync";

const VALUE = "steamos_tdp_limit";
const ENABLED = "steamos_tdp_limit_enabled";
/** What Panel's backend keeps, next to what Steam does. */
const LOANS = "loans";
/** As sent by Steam's interface on an 83N6. */
const edits: Record<string, (value: number | boolean) => string> = {
  [VALUE]: (value) => btoa(String.fromCharCode(0x90, 0xdf, 0x0a, value as number)),
  [ENABLED]: (value) => btoa(String.fromCharCode(0x88, 0xdf, 0x0a, value ? 1 : 0)),
};

let steam: Record<string, number | boolean>;
let panel: { active: boolean; appid: string | null; watts: number | null; max: number; release?: boolean; steams_profile: Record<string, unknown> | null };
let storage: Record<string, string>;
let changed: () => void;
let rails: number;
let stop: () => void;
const client = { SetSetting: vi.fn() };
const original = client.SetSetting;

/** What Steam's interface does when the user moves the slider or the switch. */
function set(name: string, value: number | boolean) {
  client.SetSetting(edits[name](value));
  steam[name] = value;
  rails = steam[ENABLED] ? steam[VALUE] as number : 40;
  changed();
}
const settle = () => vi.advanceTimersByTimeAsync(4000);

beforeEach(async () => {
  vi.useFakeTimers(); vi.clearAllMocks();
  steam = { [VALUE]: 40, [ENABLED]: false };
  panel = { active: true, appid: null, watts: 17, max: 33, steams_profile: null };
  rails = 17;
  storage = {};
  vi.stubGlobal("localStorage", {
    getItem: (key: string) => storage[key] ?? null, setItem: (key: string, value: string) => { storage[key] = value; },
    removeItem: (key: string) => { delete storage[key]; },
  });
  mocks.recall.mockImplementation(async () => JSON.parse(storage[LOANS] ?? "{}"));
  mocks.keep.mockImplementation(async (loans: object) => { storage[LOANS] = JSON.stringify(loans); return true; });
  client.SetSetting = original;
  mocks.game.mockReturnValue(null);
  mocks.profile.mockReturnValue("global");
  mocks.capabilities.mockReturnValue({ is_tdp_limit_available: true, tdp_limit_min: 5, tdp_limit_max: 40 });
  mocks.sync.mockImplementation(async () => ({ ...panel }));
  mocks.adopt.mockImplementation(async (watts: number | null) => {
    if (!panel.active) return { ok: false };
    panel.watts = Math.min(panel.max, watts ?? panel.max);
    rails = panel.watts;
    mocks.listeners.get("pdc_tdp_choice")?.();
    return { ok: true, scope: "global" };
  });
  mocks.restore.mockImplementation(async () => { rails = panel.watts ?? rails; return { ok: true }; });
  vi.stubGlobal("SteamClient", { Settings: client, System: { RegisterForSettingsChanges: (listener: () => void) => { changed = listener; return { unregister: () => {} }; } } });
  vi.stubGlobal("window", { settingsStore: { GetClientSetting: (name: string) => [steam[name], (value: number | boolean) => set(name, value)] } });
  stop = startSteamTdpSync();
});
afterEach(() => { stop(); vi.useRealTimers(); vi.unstubAllGlobals(); });

describe("Steam's TDP slider and Panel's", () => {
  it("shows Panel's value in Steam and keeps Panel's rails", async () => {
    await settle();
    expect(steam).toEqual({ [VALUE]: 17, [ENABLED]: true });
    expect(rails).toBe(17);
    expect(mocks.adopt).not.toHaveBeenCalled();
  });

  it("follows whoever was moved last: 12 in Steam, then 20 in Panel", async () => {
    await settle();
    set(VALUE, 12); await settle();
    expect(panel.watts).toBe(12);
    panel.watts = 20; mocks.listeners.get("pdc_tdp_choice")!(); await settle();
    expect(steam[VALUE]).toBe(20);
    expect(panel.watts).toBe(20);
    expect(mocks.adopt).toHaveBeenCalledExactlyOnceWith(12, null, false, expect.any(Number), false);
  });

  it("follows Panel when it was moved right after Steam", async () => {
    await settle();
    mocks.adopt.mockResolvedValue({ ok: false, detail: "superseded" });
    set(VALUE, 12); await vi.advanceTimersByTimeAsync(150);
    panel.watts = 20; mocks.listeners.get("pdc_tdp_choice")!(); await settle();
    expect(mocks.adopt).toHaveBeenCalledExactlyOnceWith(12, null, false, 0.2, false);
    expect(steam[VALUE]).toBe(20);
  });

  it("does not write one profile's value into another that comes up while the limit switches on", async () => {
    mocks.game.mockReturnValue({ appid: "42", liveAppid: 42 });
    mocks.profile.mockReturnValue("game");
    panel = { ...panel, appid: "42", watts: 10 };
    await vi.advanceTimersByTimeAsync(1650);
    expect(steam[ENABLED]).toBe(true);
    mocks.profile.mockReturnValue("global");
    Object.assign(steam, { [VALUE]: 23, [ENABLED]: true });
    panel = { ...panel, watts: 23 };
    await vi.advanceTimersByTimeAsync(950);
    expect(steam[VALUE]).toBe(23);
  });

  it("follows the global power when the game's own profile goes off right after an edit in it", async () => {
    mocks.game.mockReturnValue({ appid: "42", liveAppid: 42 });
    mocks.profile.mockReturnValue("game");
    panel = { ...panel, appid: "42", watts: 10, steams_profile: { pl1: 10 } };
    mocks.adopt.mockImplementation(async (watts: number | null) => {
      panel = { ...panel, watts, steams_profile: { pl1: watts } };
      mocks.listeners.get("pdc_tdp_choice")?.();
      return { ok: true, scope: "game" };
    });
    mocks.leave.mockImplementationOnce(async () => {
      panel = { ...panel, watts: 23, steams_profile: null };
      return true;
    });
    await settle();
    set(VALUE, 14); await vi.advanceTimersByTimeAsync(300);
    mocks.profile.mockReturnValue("global"); steam[VALUE] = 23; changed();
    await vi.advanceTimersByTimeAsync(30_000);
    expect(mocks.leave).toHaveBeenCalledExactlyOnceWith("42", false, expect.anything());
  });

  it.each([200, 1000, 6000])("gives the slider back when Steam changes profile in the middle for %i ms", async (ms) => {
    mocks.game.mockReturnValue({ appid: "42", liveAppid: 42 });
    mocks.profile.mockReturnValue("global");
    panel = { ...panel, appid: "42" };
    await settle();
    panel = { ...panel, active: false, watts: null, release: true };
    const globalSteam = { ...steam };
    mocks.prepare.mockImplementationOnce(async () => {
      mocks.profile.mockReturnValue("game"); steam = { [VALUE]: 9, [ENABLED]: true };
      setTimeout(() => { mocks.profile.mockReturnValue("global"); steam = globalSteam; changed(); }, ms);
      return true;
    });
    mocks.listeners.get("pdc_tdp_choice")!();
    await vi.advanceTimersByTimeAsync(30_000);
    expect(steam[ENABLED]).toBe(false);
  });

  it("adopts the end of a drag once", async () => {
    await settle();
    for (const watts of [16, 14, 13, 12]) { set(VALUE, watts); await vi.advanceTimersByTimeAsync(200); }
    await settle();
    expect(mocks.adopt).toHaveBeenCalledExactlyOnceWith(12, null, false, expect.any(Number), false);
  });

  it("does not take the settings Steam loads for a game as a choice", async () => {
    await settle();
    steam[VALUE] = 9; rails = 9; changed(); await settle();
    expect(mocks.adopt).not.toHaveBeenCalled();
    expect(steam[VALUE]).toBe(17);
    expect(rails).toBe(17);
  });

  it("brings the slider back when Steam changes profile without a notification", async () => {
    mocks.game.mockReturnValue({ appid: "588650", liveAppid: 588650 });
    panel = { ...panel, appid: "588650", watts: 10 };
    await settle();
    mocks.profile.mockReturnValue("game");
    Object.assign(steam, { [VALUE]: 15, [ENABLED]: false });
    await settle(); await settle();
    expect(steam).toEqual({ [VALUE]: 10, [ENABLED]: true });
    expect(mocks.adopt).not.toHaveBeenCalled();
  });

  it("reads Steam's limit switched off as no limit", async () => {
    await settle();
    set(ENABLED, false); await settle();
    expect(mocks.adopt).toHaveBeenCalledExactlyOnceWith(null, null, false, expect.any(Number), false);
    expect(steam[ENABLED]).toBe(false);
    expect(panel.watts).toBe(33);
  });

  it("returns the slider to what this machine allows", async () => {
    await settle();
    set(VALUE, 40); await settle();
    expect(steam[VALUE]).toBe(33);
  });

  it.each([
    ["another manager is in charge", { active: false }],
    ["Panel picks the power itself", { watts: null }],
  ])("leaves the slider alone while %s", async (_name, state) => {
    Object.assign(panel, state);
    await settle();
    expect(steam).toEqual({ [VALUE]: 40, [ENABLED]: false });
  });

  it("does nothing where Steam has no slider", async () => {
    mocks.capabilities.mockReturnValue({ is_tdp_limit_available: false });
    set(VALUE, 12); await settle();
    expect(mocks.adopt).not.toHaveBeenCalled();
    expect(mocks.sync).not.toHaveBeenCalled();
  });

  it("waits, asking ever less, until Steam says what it supports", async () => {
    mocks.capabilities.mockReturnValue(null);
    await vi.advanceTimersByTimeAsync(600000);
    expect(mocks.sync).not.toHaveBeenCalled();
    expect(mocks.capabilities.mock.calls.length).toBeLessThan(20);
    mocks.capabilities.mockReturnValue({ is_tdp_limit_available: true, tdp_limit_min: 5, tdp_limit_max: 40 });
    await vi.advanceTimersByTimeAsync(60000);
    expect(steam[VALUE]).toBe(17);
  });

  it("answers as soon as the user opens the page that loads Steam's limits", async () => {
    mocks.capabilities.mockReturnValue(null);
    await vi.advanceTimersByTimeAsync(300000);
    mocks.capabilities.mockReturnValue({ is_tdp_limit_available: true, tdp_limit_min: 5, tdp_limit_max: 40 });
    mocks.loaded!(); await settle();
    expect(steam).toEqual({ [VALUE]: 17, [ENABLED]: true });
  });

  it("does not write one game's value into the next one's settings", async () => {
    await vi.advanceTimersByTimeAsync(1600);
    expect(steam).toEqual({ [VALUE]: 40, [ENABLED]: true });
    mocks.game.mockReturnValue({ appid: "42", liveAppid: 42 });
    steam[VALUE] = 9; panel = { ...panel, active: false, appid: "42", watts: 17, max: 33 };
    changed(); await settle();
    expect(steam[VALUE]).toBe(9);
  });

  it.each(["unreachable", "stale-context"])("does not lose an edit when Panel answers %s", async (detail) => {
    await settle();
    if (detail === "unreachable") mocks.adopt.mockRejectedValueOnce(new Error("offline"));
    else mocks.adopt.mockResolvedValueOnce({ ok: false, detail });
    set(VALUE, 12); await settle();
    expect(panel.watts).toBe(12);
    expect(steam[VALUE]).toBe(12);
  });

  it("insists when Steam puts its own value back right away", async () => {
    await vi.advanceTimersByTimeAsync(2500);
    expect(steam[VALUE]).toBe(17);
    steam[VALUE] = 40; changed(); await settle();
    expect(steam[VALUE]).toBe(17);
  });

  it("stops insisting when Steam keeps refusing the value", async () => {
    vi.stubGlobal("window", { settingsStore: { GetClientSetting: (name: string) => [name === ENABLED ? true : 9, () => changed()] } });
    for (let i = 0; i < 10; i += 1) { changed(); await settle(); }
    expect(mocks.restore).toHaveBeenCalledTimes(3);
  });

  it("tries again when Panel's state cannot be read", async () => {
    await settle();
    mocks.sync.mockRejectedValueOnce(new Error("offline"));
    panel.watts = 20;
    mocks.listeners.get("pdc_tdp_choice")!();
    await vi.advanceTimersByTimeAsync(10000);
    expect(steam[VALUE]).toBe(20);
  });

  it("asks Panel nothing when other Steam settings change", async () => {
    await settle();
    mocks.sync.mockClear();
    for (let i = 0; i < 5; i += 1) { changed(); await settle(); }
    expect(mocks.sync).not.toHaveBeenCalled();
  });

  describe("when Panel stops managing the power", () => {
    const release = async () => {
      panel = { ...panel, active: false, watts: null, release: true };
      mocks.listeners.get("pdc_tdp_choice")?.();
      await settle();
    };

    it("puts Steam's limit back as it was, then the machine's own power", async () => {
      panel.watts = 8;
      await settle();
      expect(steam).toEqual({ [VALUE]: 8, [ENABLED]: true });
      await release();
      expect(steam).toEqual({ [VALUE]: 40, [ENABLED]: false });
      expect(mocks.prepare).toHaveBeenCalledOnce();
      expect(Math.max(...mocks.restore.mock.invocationCallOrder)).toBeGreaterThan(mocks.prepare.mock.invocationCallOrder[0]);
    });

    it("keeps moving the slider however often control changes hands", async () => {
      const managed = { ...panel };
      for (let i = 0; i < 5; i += 1) {
        panel = { ...managed };
        mocks.listeners.get("pdc_tdp_choice")?.();
        await settle();
        expect(steam).toEqual({ [VALUE]: 17, [ENABLED]: true });
        await release();
        expect(steam).toEqual({ [VALUE]: 40, [ENABLED]: false });
      }
    });

    it("does so too after Steam restarted with Panel's value in its slider", async () => {
      await settle();
      const kept = { ...storage };
      stop();
      steam = { [VALUE]: 17, [ENABLED]: true };
      Object.assign(storage, kept);
      panel = { ...panel, active: false, watts: null, release: true };
      stop = startSteamTdpSync();
      await settle();
      expect(steam).toEqual({ [VALUE]: 40, [ENABLED]: false });
    });

    it("keeps a value chosen in Steam for the whole machine", async () => {
      await settle();
      set(VALUE, 12);
      await settle();
      rails = 40; // Panel lets go of the rails.
      await release();
      expect(steam).toEqual({ [VALUE]: 12, [ENABLED]: true });
      expect(rails).toBe(12);
    });

    it("does not leave one game's value, chosen in Steam, as everyone's limit", async () => {
      mocks.adopt.mockImplementation(async (watts: number | null) => { panel.watts = watts; return { ok: true, scope: "game" }; });
      await settle();
      set(VALUE, 8);
      await settle();
      await release();
      expect(steam).toEqual({ [VALUE]: 40, [ENABLED]: false });
    });

    it("says when the slider moved is the game's own", async () => {
      mocks.game.mockReturnValue({ appid: "42", liveAppid: 42 });
      mocks.profile.mockReturnValue("game");
      panel = { ...panel, appid: "42" };
      await settle();
      set(VALUE, 10);
      await settle();
      expect(mocks.adopt).toHaveBeenCalledExactlyOnceWith(10, "42", true, expect.any(Number), false);
    });

    describe("a game's own profile switched off", () => {
      const playing = (own: "game" | "global" | "unknown") => {
        mocks.game.mockReturnValue({ appid: "42", liveAppid: 42 });
        mocks.profile.mockReturnValue(own);
      };
      const wait = () => vi.advanceTimersByTimeAsync(10_000);

      beforeEach(() => {
        playing("game");
        panel = { ...panel, appid: "42", watts: 10, steams_profile: { pl1: 10 } };
        mocks.leave.mockImplementation(async () => {
          panel = { ...panel, watts: 17, steams_profile: null };
          return true;
        });
      });

      it("reaches Panel and its open page once", async () => {
        const heard = vi.fn();
        const unsubscribe = subscribeSteamTdpAdopted(heard);
        await settle();
        playing("global");
        await wait();
        unsubscribe();
        expect(mocks.leave).toHaveBeenCalledExactlyOnceWith("42", false, expect.anything());
        expect(heard).toHaveBeenCalledOnce();
        expect(steam[VALUE]).toBe(17);
      });

      it("is not what a closing game looks like for a moment", async () => {
        await settle();
        playing("global");
        await vi.advanceTimersByTimeAsync(4500);
        mocks.game.mockReturnValue(null);
        panel = { ...panel, appid: null, watts: 17, steams_profile: null };
        await wait();
        expect(mocks.leave).not.toHaveBeenCalled();
      });

      it("counts too when the game closed before Panel noticed", async () => {
        await settle();
        playing("global");
        await vi.advanceTimersByTimeAsync(500);
        const own = panel;
        mocks.game.mockReturnValue(null);
        panel = { ...panel, appid: null, watts: 17, steams_profile: null };
        await wait();
        playing("global");
        panel = own;
        mocks.listeners.get("pdc_tdp_choice")!();
        await wait();
        expect(mocks.leave).toHaveBeenCalledExactlyOnceWith("42", false, expect.anything());
      });

      it("counts too when it happened before Panel was loaded", async () => {
        playing("global");
        await wait();
        expect(mocks.leave).toHaveBeenCalledExactlyOnceWith("42", false, expect.anything());
      });

      it.each([["limited", true], ["without a limit", false]])("keeps what was chosen in Panel since, %s", async (_name, enabled) => {
        steam[VALUE] = 10; steam[ENABLED] = enabled;
        await settle();
        playing("global");
        panel = { ...panel, watts: 13, steams_profile: { pl1: 13 } };
        await wait();
        expect(mocks.leave).toHaveBeenCalledExactlyOnceWith("42", true, expect.anything());
      });

      it("is no choice in Panel when only the battery's ceiling changed", async () => {
        await settle();
        playing("global");
        panel = { ...panel, watts: 8, max: 8 };
        await wait();
        expect(mocks.leave).toHaveBeenCalledExactlyOnceWith("42", false, expect.anything());
      });

      it.each([3000, 15_000])("counts too when Steam takes %i ms to say whose settings apply", async (ms) => {
        steam[VALUE] = 10; steam[ENABLED] = true;
        playing("unknown");
        await vi.advanceTimersByTimeAsync(ms);
        playing("global");
        await wait();
        expect(mocks.leave).toHaveBeenCalledExactlyOnceWith("42", false, expect.anything());
        expect(steam[VALUE]).toBe(17);
      });

      it("keeps what was chosen in Panel right after it was loaded", async () => {
        playing("global");
        await vi.advanceTimersByTimeAsync(3000);
        panel = { ...panel, watts: 12, steams_profile: { pl1: 12 } };
        mocks.listeners.get("pdc_tdp_choice")!();
        await wait();
        expect(mocks.leave).toHaveBeenCalledExactlyOnceWith("42", true, expect.anything());
      });

      it("does not keep Panel's value from Steam for ever when Steam never says", async () => {
        playing("unknown");
        await vi.advanceTimersByTimeAsync(15_000);
        expect(steam[VALUE]).toBe(10);
        expect(mocks.leave).not.toHaveBeenCalled();
      });

      it("is not what a game still opening looks like, even if Panel's power changes meanwhile", async () => {
        playing("global");
        await vi.advanceTimersByTimeAsync(3000);
        mocks.listeners.get("pdc_tdp_choice")!();
        await vi.advanceTimersByTimeAsync(1500);
        playing("game");
        await wait();
        expect(mocks.leave).not.toHaveBeenCalled();
      });

      it("starts counting again when Steam stops saying it", async () => {
        for (const [own, ms] of [["global", 3000], ["unknown", 6000], ["global", 3000], ["game", 10_000]] as const) {
          playing(own);
          await vi.advanceTimersByTimeAsync(ms);
        }
        expect(mocks.leave).not.toHaveBeenCalled();
      });

      it("counts too when Panel hears about the game late", async () => {
        playing("global");
        const own = panel;
        mocks.sync.mockImplementationOnce(async () => ({ ...own, appid: null, steams_profile: null }));
        await vi.advanceTimersByTimeAsync(20_000);
        expect(mocks.leave).toHaveBeenCalledExactlyOnceWith("42", false, expect.anything());
      });

      it("means nothing for a profile made in Panel", async () => {
        panel = { ...panel, steams_profile: null };
        await settle();
        playing("global");
        await wait();
        expect(mocks.leave).not.toHaveBeenCalled();
      });
    });

    it("takes at once an edit made before Steam says whose settings apply", async () => {
      await settle();
      mocks.game.mockReturnValue({ appid: "42", liveAppid: 42 });
      mocks.profile.mockReturnValue("unknown");
      panel = { ...panel, appid: "42" };
      set(VALUE, 8);
      await vi.advanceTimersByTimeAsync(1000);
      expect(mocks.adopt).toHaveBeenCalledExactlyOnceWith(8, "42", null, expect.any(Number), false);
      mocks.profile.mockReturnValue("game");
      steam[VALUE] = 25;
      panel = { ...panel, watts: 8 };
      await vi.advanceTimersByTimeAsync(10_000);
      expect(mocks.adopt).toHaveBeenCalledOnce();
      expect(steam[VALUE]).toBe(8);
    });

    it("gives Steam its own limit back after an edit made before it said whose settings apply", async () => {
      steam[VALUE] = 22; steam[ENABLED] = true;
      panel = { ...panel, active: false, watts: null };
      await settle();
      mocks.game.mockReturnValue({ appid: "42", liveAppid: 42 });
      mocks.profile.mockReturnValue("unknown");
      mocks.adopt.mockImplementationOnce(async (watts: number) => {
        panel = { ...panel, active: true, watts };
        return { ok: true, scope: "game" };
      });
      panel = { ...panel, appid: "42" };
      set(VALUE, 12);
      await vi.advanceTimersByTimeAsync(15_000);
      mocks.game.mockReturnValue(null);
      panel = { ...panel, active: false, appid: null, watts: null, release: true };
      await settle();
      expect(steam[VALUE]).toBe(22);
    });

    describe("an edit made before Steam says whose settings apply", () => {
      const own = { [VALUE]: 25, [ENABLED]: true };
      const open = (profile: "game" | "global" | "unknown") => {
        mocks.game.mockReturnValue({ appid: "42", liveAppid: 42 });
        mocks.profile.mockReturnValue(profile);
        panel = { ...panel, appid: "42" };
      };
      const close = () => {
        mocks.game.mockReturnValue(null);
        panel = { ...panel, appid: null };
      };

      beforeEach(async () => {
        steam = { [VALUE]: 22, [ENABLED]: true };
        await settle();
        expect(steam[VALUE]).toBe(17);
      });

      it.each([["the game's", 22], ["the global one", 8]])("leaves the machine its own limit when the slider was %s", async (whose, returned) => {
        open("unknown");
        if (whose === "the game's") steam = { ...own };
        await vi.advanceTimersByTimeAsync(2500);
        set(VALUE, 8);
        await settle();
        mocks.profile.mockReturnValue(whose === "the game's" ? "game" : "global");
        await settle();
        close();
        if (whose === "the game's") steam = { [VALUE]: 17, [ENABLED]: true };
        await settle();
        expect(steam[VALUE]).toBe(8);
        panel = { ...panel, watts: 14 };
        mocks.listeners.get("pdc_tdp_choice")!();
        await settle();
        expect(steam[VALUE]).toBe(14);
        panel = { ...panel, active: false, watts: null, release: true };
        mocks.listeners.get("pdc_tdp_choice")!();
        await settle();
        expect(steam[VALUE]).toBe(returned);
      });

      it.each([true, false])("gives the machine its limit back however long Steam takes to say it was the game's (it does: %s)", async (told) => {
        open("unknown");
        if (told) steam = { ...own };
        await vi.advanceTimersByTimeAsync(2500);
        mocks.adopt.mockImplementationOnce(async (watts: number) => {
          panel = { ...panel, watts };
          return { ok: true, scope: "game" };
        });
        set(VALUE, 8);
        await settle();
        mocks.listeners.get("pdc_tdp_choice")!();
        await vi.advanceTimersByTimeAsync(20_000);
        if (told) {
          mocks.profile.mockReturnValue("game");
          await settle();
          close();
          steam = { [VALUE]: 17, [ENABLED]: true };
          panel = { ...panel, watts: 17 };
          await settle();
        }
        panel = { ...panel, active: false, watts: null, release: true };
        mocks.listeners.get("pdc_tdp_choice")!();
        await vi.advanceTimersByTimeAsync(12_000);
        expect(steam[VALUE]).toBe(22);
      });

      it("goes to the profile it was moved in when another game's value is on screen by then", async () => {
        set(VALUE, 8);
        open("unknown");
        steam = { ...own };
        await vi.advanceTimersByTimeAsync(3000);
        expect(mocks.adopt).toHaveBeenCalledExactlyOnceWith(8, null, false, expect.any(Number), true);
      });

      it("outlives a game's profile switched off in Steam before Panel was loaded", async () => {
        open("unknown");
        panel = { ...panel, watts: 10, steams_profile: { pl1: 10 } };
        mocks.adopt.mockImplementationOnce(async (watts: number) => {
          panel = { ...panel, watts, steams_profile: { pl1: watts } };
          return { ok: true, scope: "game" };
        });
        set(VALUE, 8);
        await settle();
        mocks.profile.mockReturnValue("global");
        await vi.advanceTimersByTimeAsync(12_000);
        expect(mocks.leave).toHaveBeenCalledExactlyOnceWith("42", true, expect.anything());
      });
    });

    it("remembers the machine's limit when the first thing after loading is an edit for one game", async () => {
      stop();
      steam = { [VALUE]: 22, [ENABLED]: true };
      panel = { ...panel, active: false, watts: null };
      stop = startSteamTdpSync();
      mocks.adopt.mockImplementationOnce(async (watts: number) => {
        panel = { ...panel, active: true, watts };
        return { ok: true, scope: "game" };
      });
      set(VALUE, 12);
      await settle();
      panel = { ...panel, active: false, watts: null, release: true };
      mocks.listeners.get("pdc_tdp_choice")!();
      await settle();
      expect(steam[VALUE]).toBe(22);
    });

    it("has Steam set its own limit again when Panel was picking the power by itself since it was loaded", async () => {
      stop();
      steam = { [VALUE]: 12, [ENABLED]: true };
      panel = { ...panel, watts: null };
      stop = startSteamTdpSync();
      await settle();
      expect(mocks.restore).not.toHaveBeenCalled();
      await release();
      expect(steam).toEqual({ [VALUE]: 12, [ENABLED]: true });
      expect(mocks.restore).toHaveBeenCalledWith(true, 40);
    });

    it("writes nothing when it is loaded in a game with its own limit and nobody chose a power", async () => {
      stop();
      steam = { [VALUE]: 9, [ENABLED]: true };
      mocks.game.mockReturnValue({ appid: "42", liveAppid: 42 });
      mocks.profile.mockReturnValue("game");
      panel = { ...panel, appid: "42", active: false, watts: null, release: true };
      stop = startSteamTdpSync();
      await settle();
      expect(mocks.restore).not.toHaveBeenCalled();
      expect(steam[VALUE]).toBe(9);
    });

    it("does not take a game's stored value for the edit made just before it opened", async () => {
      await settle();
      set(VALUE, 20);
      mocks.game.mockReturnValue({ appid: "42", liveAppid: 42 });
      mocks.profile.mockReturnValue("game");
      steam[VALUE] = 9;
      await settle();
      expect(mocks.adopt).toHaveBeenCalledExactlyOnceWith(20, null, false, expect.any(Number), true);
    });

    it("keeps an edit for the game's own profile when Steam goes back to the global one at once", async () => {
      mocks.game.mockReturnValue({ appid: "42", liveAppid: 42 });
      mocks.profile.mockReturnValue("game");
      panel = { ...panel, appid: "42", watts: 10 };
      await settle();
      set(VALUE, 14);
      await vi.advanceTimersByTimeAsync(300);
      mocks.profile.mockReturnValue("global");
      steam[VALUE] = 23;
      changed();
      await settle();
      expect(mocks.adopt).toHaveBeenCalledExactlyOnceWith(14, "42", true, expect.any(Number), false);
    });

    it("nor when the chip could not take that value yet", async () => {
      await settle();
      mocks.adopt.mockImplementation(async (watts: number | null) => { panel.watts = watts; return { ok: false, detail: "low-battery-firmware-limit", scope: "game" }; });
      set(VALUE, 8);
      await settle();
      await release();
      expect(steam).toEqual({ [VALUE]: 40, [ENABLED]: false });
    });

    it("nor when the game closed before Panel heard of it", async () => {
      await settle();
      mocks.adopt.mockResolvedValue({ ok: false, detail: "stale-context" });
      mocks.game.mockReturnValue({ appid: "42", liveAppid: 42 });
      set(VALUE, 8);
      mocks.game.mockReturnValue(null);
      await settle();
      expect(steam[VALUE]).toBe(17);
      await release();
      expect(steam).toEqual({ [VALUE]: 40, [ENABLED]: false });
    });

    it("gives each game with its own Steam settings its limit back, and the global one too", async () => {
      await settle();
      const everywhere = { ...steam };
      const enter = async (appid: string | null, settings: typeof steam, watts: number | null) => {
        mocks.game.mockReturnValue(appid && { appid, liveAppid: Number(appid) });
        mocks.profile.mockReturnValue(appid ? "game" : "global");
        steam = settings;
        panel = { ...panel, appid, watts };
        changed();
        mocks.listeners.get("pdc_tdp_choice")?.();
        await settle();
      };
      await enter("42", { [VALUE]: 25, [ENABLED]: true }, 8);
      expect(steam[VALUE]).toBe(8);
      const game = steam;
      await enter(null, everywhere, 17);
      await release();
      expect(steam).toEqual({ [VALUE]: 40, [ENABLED]: false });
      await enter("42", game, null);
      expect(steam).toEqual({ [VALUE]: 25, [ENABLED]: true });
    });

    it("keeps an edit made while it lets go", async () => {
      await settle();
      mocks.prepare.mockImplementationOnce(async () => { set(VALUE, 22); return true; });
      await release();
      expect(steam[VALUE]).toBe(22);
    });

    it("has SteamOS apply again a limit chosen in Steam when the plugin is unloaded", async () => {
      await settle();
      set(VALUE, 12);
      await settle();
      rails = 30;
      stop();
      expect(rails).toBe(12);
    });

    it("leaves Steam alone while it is still being decided who manages the game", async () => {
      await settle();
      panel = { ...panel, active: false, watts: null, release: false };
      mocks.listeners.get("pdc_tdp_choice")?.();
      await settle();
      expect(steam).toEqual({ [VALUE]: 17, [ENABLED]: true });
    });

    it("gives Steam its limit back with the game, once, and shows Panel's again after it", async () => {
      await settle();
      mocks.game.mockReturnValue({ appid: "42", liveAppid: 42 });
      panel = { ...panel, appid: "42" };
      await release();
      expect(steam).toEqual({ [VALUE]: 40, [ENABLED]: false });
      set(VALUE, 11); set(ENABLED, true);
      await settle();
      expect(steam).toEqual({ [VALUE]: 11, [ENABLED]: true });
      mocks.game.mockReturnValue(null);
      panel = { ...panel, active: true, appid: null, watts: 17, release: false };
      mocks.listeners.get("pdc_tdp_choice")?.();
      await settle();
      expect(steam[VALUE]).toBe(17);
    });

    it("waits to hear that a game Steam managed has closed before it touches the global limit", async () => {
      await settle();
      mocks.game.mockReturnValue({ appid: "42", liveAppid: 42 });
      mocks.profile.mockReturnValue("game");
      steam = { [VALUE]: 10, [ENABLED]: true };
      panel = { ...panel, active: false, appid: "42", watts: null, release: true };
      changed();
      await settle();
      mocks.game.mockReturnValue(null);
      mocks.profile.mockReturnValue("global");
      steam = { [VALUE]: 17, [ENABLED]: true };
      changed();
      await settle();
      expect(steam).toEqual({ [VALUE]: 17, [ENABLED]: true });
      panel = { ...panel, active: true, appid: null, watts: 15, release: false };
      await vi.advanceTimersByTimeAsync(10_000);
      expect(steam).toEqual({ [VALUE]: 15, [ENABLED]: true });
    });

    it("puts it back when unloaded between switching the limit on and moving it", async () => {
      steam[VALUE] = 10;
      await vi.advanceTimersByTimeAsync(2000);
      expect(steam).toEqual({ [VALUE]: 10, [ENABLED]: true });
      stop();
      await settle();
      expect(steam).toEqual({ [VALUE]: 10, [ENABLED]: false });
    });

    it("corrects a late write of SteamOS once no limit is left", async () => {
      await settle();
      mocks.restore.mockClear();
      await release();
      await settle();
      expect(mocks.restore.mock.calls).toEqual([[false, 40], [false, 40]]);
    });

    it("puts it back when the plugin is unloaded", async () => {
      await settle();
      stop();
      expect(steam).toEqual({ [VALUE]: 40, [ENABLED]: false });
    });
  });

  it("waits for a limit Steam offers later", async () => {
    stop();
    steam = { [VALUE]: 40, [ENABLED]: false };
    mocks.capabilities.mockReturnValue({ is_tdp_limit_available: false });
    stop = startSteamTdpSync();
    await settle();
    expect(steam[ENABLED]).toBe(false);
    mocks.capabilities.mockReturnValue({ is_tdp_limit_available: true, tdp_limit_min: 5, tdp_limit_max: 40 });
    mocks.loaded?.();
    await settle();
    expect(steam).toEqual({ [VALUE]: 17, [ENABLED]: true });
  });

  it("keeps correcting Steam's own changes spread over a session, but does not fight one that insists", async () => {
    const steamLoads = async (value: number) => { steam[VALUE] = value; changed(); await settle(); };
    await settle();
    for (let i = 0; i < 6; i += 1) {
      await vi.advanceTimersByTimeAsync(10 * 60_000);
      await steamLoads(9);
      expect(steam[VALUE]).toBe(17);
    }
    for (let i = 0; i < 6; i += 1) await steamLoads(9);
    expect(steam[VALUE]).toBe(9);
  });

  it("puts Steam's client back unless another plugin wrapped it later", () => {
    stop();
    expect(client.SetSetting).toBe(original);
    stop = startSteamTdpSync();
    const wrapper = vi.fn();
    client.SetSetting = wrapper;
    stop();
    expect(client.SetSetting).toBe(wrapper);
  });

  it("never asks Steam for a value outside its range", async () => {
    mocks.capabilities.mockReturnValue({ is_tdp_limit_available: true, tdp_limit_min: 5, tdp_limit_max: 15 });
    steam[VALUE] = 9; steam[ENABLED] = true;
    await settle();
    expect(steam[VALUE]).toBe(15);
  });

  it.each([["kN8KFQ==", { field: 22002, value: 21 }], ["iN8KAA==", { field: 22001, value: 0 }], ["", null], ["%%", null], [42, null]])("decodes %s", (payload, change) => {
    expect(editedSetting(payload)).toEqual(change);
  });
});

describe("a SteamOS that refuses to lift its limit", () => {
  const refuseToLift = () => {
    // RC72LA on battery: "Invalid limit" when it goes off, so the last value set while it was on stays.
    const store = (window as unknown as { settingsStore: { GetClientSetting: unknown } }).settingsStore;
    store.GetClientSetting = (name: string) => [steam[name], (value: number | boolean) => {
      steam[name] = value;
      if (steam[ENABLED]) rails = steam[VALUE] as number;
      changed();
    }];
  };

  it("keeps the power Panel gave back when the limit was off", async () => {
    steam = { [VALUE]: 20, [ENABLED]: false };
    await settle();
    refuseToLift();
    mocks.restore.mockResolvedValue({ ok: false, detail: "inactive" });
    panel = { ...panel, active: false, release: true }; rails = 15;
    mocks.listeners.get("pdc_tdp_choice")!(); await settle();
    expect(steam).toEqual({ [VALUE]: 20, [ENABLED]: false });
    expect(rails).toBe(15);
  });

  it("keeps the power in the chip when Panel is unloaded", async () => {
    steam = { [VALUE]: 20, [ENABLED]: false };
    await settle();
    refuseToLift();
    rails = 15;
    mocks.restore.mockRejectedValue(new Error("unloaded"));
    stop(); await settle();
    expect(steam).toEqual({ [VALUE]: 20, [ENABLED]: false });
    expect(rails).toBe(15);
  });
});

describe("an edit in Steam while something else changes", () => {
  const inGame = () => {
    mocks.game.mockReturnValue({ appid: "42", liveAppid: 42 });
    mocks.profile.mockReturnValue("game");
    panel = { ...panel, appid: "42", watts: 10 };
  };

  it("takes the value that was moved, not one Steam reads later", async () => {
    await settle();
    set(VALUE, 12); await vi.advanceTimersByTimeAsync(200);
    steam[VALUE] = 17; changed(); await settle();
    expect(mocks.adopt.mock.calls[0][0]).toBe(12);
  });

  it("keeps an edit for the game and the global one made right after it", async () => {
    inGame(); await settle();
    set(VALUE, 14); await vi.advanceTimersByTimeAsync(200);
    mocks.profile.mockReturnValue("global"); steam[VALUE] = 23; changed(); await vi.advanceTimersByTimeAsync(100);
    set(VALUE, 18); await settle();
    expect(mocks.adopt.mock.calls.map(([watts, , game]) => [watts, game])).toEqual([[14, true], [18, false]]);
  });

  it("switches Steam's limit back off after a call to Panel fails once", async () => {
    await settle();
    expect(steam[ENABLED]).toBe(true);
    mocks.prepare.mockRejectedValueOnce(new Error("offline"));
    panel = { ...panel, active: false, watts: null, release: true };
    mocks.listeners.get("pdc_tdp_choice")!(); await vi.advanceTimersByTimeAsync(30000);
    expect(steam[ENABLED]).toBe(false);
  });

  it("writes nothing into a profile that came up while Panel was answering", async () => {
    inGame(); Object.assign(steam, { [ENABLED]: true, [VALUE]: 14 });
    mocks.sync.mockImplementationOnce(async () => {
      mocks.profile.mockReturnValue("global"); steam[VALUE] = 23; changed();
      const before = { ...panel };
      panel.watts = 23;
      return before;
    });
    await vi.advanceTimersByTimeAsync(1650);
    expect(steam[VALUE]).toBe(23);
  });

  it("is still read when Steam's store was missing for a moment", async () => {
    await settle();
    set(VALUE, 12);
    const store = (window as unknown as { settingsStore: unknown }).settingsStore;
    vi.stubGlobal("window", {}); await vi.advanceTimersByTimeAsync(800);
    vi.stubGlobal("window", { settingsStore: store }); await vi.advanceTimersByTimeAsync(30000);
    expect(mocks.adopt.mock.calls.map(([watts]) => watts)).toEqual([12]);
  });

  it("is not a message that carries two settings at once", () => {
    expect(editedSetting(btoa(atob(edits[VALUE](12)) + atob(edits[ENABLED](false))))).toBeNull();
  });
});

describe("giving Steam's slider back when something gets in the way", () => {
  /** Every write to Steam's settings goes through `write` from here on. */
  const writes = (write: (name: string, value: number | boolean) => void) => vi.stubGlobal("window", { settingsStore: {
    GetClientSetting: (name: string) => [steam[name], (value: number | boolean) => write(name, value)],
  } });
  const release = () => {
    panel = { ...panel, active: false, release: true, watts: null };
    mocks.listeners.get("pdc_tdp_choice")!();
  };
  const inOwnProfile = () => {
    mocks.game.mockReturnValue({ appid: "42", liveAppid: 42 });
    mocks.profile.mockReturnValue("game");
    panel = { ...panel, appid: "42", watts: 10 };
  };
  const globalComesUp = () => {
    mocks.profile.mockReturnValue("global");
    steam = { [VALUE]: 23, [ENABLED]: true };
  };

  it.each([
    [ENABLED, "is ignored", false], [VALUE, "is ignored", false], [ENABLED, "fails once done", true],
  ])("tries again when the write of %s %s", async (name, _how, done) => {
    await settle();
    let first = true;
    writes((written, value) => {
      const trouble = first && written === name;
      if (trouble) first = false;
      if (!trouble || done) steam[written] = value;
      if (trouble && done) throw new Error("offline");
      changed();
    });
    release();
    await vi.advanceTimersByTimeAsync(32_000);
    expect(steam).toEqual({ [VALUE]: 40, [ENABLED]: false });
  });

  it("goes on after a restart that left only the switch back", async () => {
    await settle();
    const saved = { ...storage };
    stop();
    await settle();
    storage = saved;
    steam = { [VALUE]: 17, [ENABLED]: false };
    panel = { ...panel, active: false, release: true, watts: null };
    stop = startSteamTdpSync();
    await vi.advanceTimersByTimeAsync(30_000);
    expect(steam).toEqual({ [VALUE]: 40, [ENABLED]: false });
  });

  it("leaves alone a profile that comes up between its two writes, and finishes when the first one is back", async () => {
    inOwnProfile();
    await settle();
    let switched = false;
    writes((name, value) => {
      steam[name] = value;
      if (switched || name !== ENABLED) return;
      switched = true;
      globalComesUp();
      changed();
    });
    release();
    await settle();
    expect(steam[VALUE]).toBe(23);
    mocks.profile.mockReturnValue("game");
    steam = { [VALUE]: 10, [ENABLED]: false };
    changed();
    await settle();
    expect(steam[VALUE]).toBe(40);
  });

  it("does not take another profile's slider for its own put back", async () => {
    inOwnProfile();
    await settle();
    let switched = false;
    writes((name, value) => {
      if (switched || name !== VALUE) { steam[name] = value; return; }
      switched = true;
      mocks.profile.mockReturnValue("global");
      steam = { [VALUE]: 40, [ENABLED]: false };
    });
    release();
    await settle();
    mocks.profile.mockReturnValue("game");
    steam = { [VALUE]: 10, [ENABLED]: false };
    changed();
    await settle();
    expect(steam[VALUE]).toBe(40);
  });

  it("stops owing it once the user switches Steam's limit on by hand", async () => {
    await settle();
    mocks.adopt.mockResolvedValue({ ok: false, detail: "inactive" });
    let ignored = true;
    writes((name, value) => { if (name !== VALUE || !ignored) steam[name] = value; });
    release();
    await vi.advanceTimersByTimeAsync(2500);
    expect(steam).toEqual({ [VALUE]: 17, [ENABLED]: false });
    ignored = false;
    set(ENABLED, true);
    await vi.advanceTimersByTimeAsync(65_000);
    expect(steam).toEqual({ [VALUE]: 17, [ENABLED]: true });
  });

  it("leaves alone a profile that comes up while the plugin is unloaded", async () => {
    inOwnProfile();
    await settle();
    writes((name, value) => {
      steam[name] = value;
      if (name === ENABLED) globalComesUp();
    });
    stop();
    await settle();
    expect(steam[VALUE]).toBe(23);
  });

  it("still owes what it lent before Steam said whose settings they were", async () => {
    inOwnProfile();
    mocks.profile.mockReturnValue("unknown");
    await vi.advanceTimersByTimeAsync(16_000);
    mocks.profile.mockReturnValue("game");
    changed();
    await settle();
    release();
    await settle();
    expect(steam).toEqual({ [VALUE]: 40, [ENABLED]: false });
  });
});

describe("a choice made in Steam at a bad moment", () => {

  it("never asks for more than Steam allows, whatever its own record says", async () => {
    stop();
    storage[LOANS] = JSON.stringify({ global: { before: { enabled: true, value: 92 }, shown: { enabled: true, value: 17 } } });
    steam = { [VALUE]: 17, [ENABLED]: true };
    panel = { ...panel, active: false, watts: null, release: true };
    stop = startSteamTdpSync();
    await vi.advanceTimersByTimeAsync(10_000);
    expect(steam[VALUE]).toBe(17);
  });

  it("starts even when its record holds something else", async () => {
    stop();
    storage[LOANS] = JSON.stringify({ global: { before: 7, shown: null }, unknown: null });
    stop = startSteamTdpSync();
    await settle();
    expect(steam[VALUE]).toBe(17);
    panel = { ...panel, active: false, watts: null, release: true };
    mocks.listeners.get("pdc_tdp_choice")!();
    await settle();
    expect(steam).toEqual({ [VALUE]: 40, [ENABLED]: false });
  });

  it("gives the slider back when it stopped between its switch and its value", async () => {
    stop();
    const [before, from] = [{ enabled: false, value: 40 }, { enabled: true, value: 40 }];
    storage[LOANS] = JSON.stringify({ global: { before, shown: { enabled: true, value: 17 }, from } });
    steam = { [VALUE]: 40, [ENABLED]: true };
    panel = { ...panel, active: false, watts: null, release: true };
    stop = startSteamTdpSync();
    await settle();
    expect(steam).toEqual({ [VALUE]: 40, [ENABLED]: false });
  });

  it.each([12, 17])("keeps the %i W picked right after Panel lets go", async (watts) => {
    stop();
    steam[VALUE] = 12;
    stop = startSteamTdpSync();
    await settle();
    mocks.adopt.mockResolvedValue({ ok: false, detail: "inactive" });
    panel = { ...panel, active: false, watts: null, release: true };
    mocks.listeners.get("pdc_tdp_choice")!();
    set(VALUE, watts);
    await vi.advanceTimersByTimeAsync(65_000);
    expect(steam).toEqual({ [VALUE]: watts, [ENABLED]: true });
  });

  it("takes an edit after a restart that came before Panel had it", async () => {
    await settle();
    set(VALUE, 14);
    await vi.advanceTimersByTimeAsync(100);
    stop();
    await vi.advanceTimersByTimeAsync(1500);
    stop = startSteamTdpSync();
    await settle();
    expect(panel.watts).toBe(14);
    expect(steam[VALUE]).toBe(14);
  });

  it("takes an edit Steam closed on, without its plugins being unloaded", async () => {
    await settle();
    set(VALUE, 12);
    await vi.advanceTimersByTimeAsync(100);
    const [kept, slider] = [{ ...storage }, { ...steam }];
    stop();
    storage = kept; Object.assign(steam, slider);
    mocks.adopt.mockClear();
    stop = startSteamTdpSync();
    await settle();
    expect(mocks.adopt).toHaveBeenCalledExactlyOnceWith(12, null, false, expect.any(Number), false);
  });

  it("takes an edit whose answer never came because the plugin was unloaded", async () => {
    await settle();
    let lose = () => {};
    mocks.adopt.mockReturnValueOnce(new Promise((_, reject) => { lose = () => reject(new Error("unloaded")); }));
    set(VALUE, 12);
    await vi.advanceTimersByTimeAsync(700);
    stop();
    lose();
    stop = startSteamTdpSync();
    await settle();
    expect(panel.watts).toBe(12);
  });

  it("takes an edit made in a game that closed right before a restart", async () => {
    mocks.game.mockReturnValue({ appid: "42", liveAppid: 42 }); mocks.profile.mockReturnValue("game");
    panel = { ...panel, appid: "42" };
    await settle();
    set(VALUE, 11);
    mocks.game.mockReturnValue(null); panel = { ...panel, appid: null };
    steam[VALUE] = 17; changed();
    await vi.advanceTimersByTimeAsync(100);
    stop();
    stop = startSteamTdpSync();
    await settle();
    expect(mocks.adopt).toHaveBeenCalledExactlyOnceWith(11, "42", true, expect.any(Number), true);
  });

  it("puts back a value within what Steam offers from a damaged record of a limit that was off", async () => {
    stop();
    steam = { [VALUE]: 17, [ENABLED]: true };
    panel = { ...panel, active: false, watts: null, release: true };
    storage[LOANS] = JSON.stringify({ global: { before: { enabled: false, value: 1 }, shown: { enabled: true, value: 17 } } });
    stop = startSteamTdpSync();
    await vi.advanceTimersByTimeAsync(65_000);
    expect(steam).toEqual({ [VALUE]: 5, [ENABLED]: false });
  });

  it("ignores a record below what Steam offers", async () => {
    stop();
    steam = { [VALUE]: 25, [ENABLED]: true };
    panel = { ...panel, active: false, watts: null, release: true };
    storage[LOANS] = JSON.stringify({ global: { before: { enabled: true, value: 1 }, shown: { enabled: true, value: 25 } } });
    stop = startSteamTdpSync();
    await vi.advanceTimersByTimeAsync(65_000);
    expect(steam[VALUE]).toBe(25);
  });

  it("does not bring back an edit once the slider shows something else", async () => {
    await settle();
    set(VALUE, 14);
    stop();
    steam[VALUE] = 20;
    stop = startSteamTdpSync();
    await settle();
    expect(mocks.adopt).not.toHaveBeenCalled();
  });

  it("insists until Panel answers", async () => {
    await settle();
    const adopt = mocks.adopt.getMockImplementation()!;
    mocks.adopt.mockRejectedValue(new Error("unreachable"));
    set(VALUE, 14);
    await vi.advanceTimersByTimeAsync(20_000);
    mocks.adopt.mockImplementation(adopt);
    await vi.advanceTimersByTimeAsync(65_000);
    expect(panel.watts).toBe(14);
  });

  it("does not leave a game's profile that is back on by the time Panel answers", async () => {
    mocks.game.mockReturnValue({ appid: "42", liveAppid: 42 });
    mocks.profile.mockReturnValue("game");
    panel = { ...panel, appid: "42", watts: 11, steams_profile: { pl1: 11 } };
    await vi.advanceTimersByTimeAsync(5000);
    mocks.profile.mockReturnValue("global");
    steam[VALUE] = 17; changed();
    await vi.advanceTimersByTimeAsync(1600);
    mocks.sync.mockImplementationOnce(async () => {
      mocks.profile.mockReturnValue("game");
      steam[VALUE] = 11;
      return { ...panel };
    });
    await vi.advanceTimersByTimeAsync(30_000);
    expect(mocks.leave).not.toHaveBeenCalled();
  });
});

describe("what Steam or Panel tell late", () => {
  it("shows Panel's power even if nobody announces that it is active", async () => {
    panel.active = false;
    await settle();
    panel.active = true;
    await vi.advanceTimersByTimeAsync(65_000);
    expect(steam).toEqual({ [VALUE]: 17, [ENABLED]: true });
  });

  it("keeps an edit made before Steam knows its maximum", async () => {
    const known = mocks.capabilities();
    mocks.capabilities.mockReturnValue({ ...known, tdp_limit_max: undefined });
    await settle();
    set(ENABLED, true);
    set(VALUE, 12);
    await vi.advanceTimersByTimeAsync(2000);
    mocks.capabilities.mockReturnValue(known);
    mocks.loaded?.();
    await vi.advanceTimersByTimeAsync(65_000);
    expect(mocks.adopt.mock.calls.map(([watts]) => watts)).toEqual([12]);
  });

  it("keeps an edit made while Steam stops offering its limit for a moment", async () => {
    await settle();
    const offered = mocks.capabilities();
    set(VALUE, 12);
    mocks.capabilities.mockReturnValue({ ...offered, is_tdp_limit_available: false });
    await vi.advanceTimersByTimeAsync(2000);
    mocks.capabilities.mockReturnValue(offered);
    mocks.loaded?.();
    await settle();
    expect(panel.watts).toBe(12);
  });

  it("keeps an edit made in a game Panel takes long to hear about", async () => {
    await settle();
    mocks.game.mockReturnValue({ appid: "42", liveAppid: 42 }); mocks.profile.mockReturnValue("game");
    const adopt = mocks.adopt.getMockImplementation()!;
    mocks.adopt.mockResolvedValue({ ok: false, detail: "stale-context" });
    set(VALUE, 12);
    await vi.advanceTimersByTimeAsync(8000);
    mocks.adopt.mockImplementation(adopt);
    panel = { ...panel, appid: "42" };
    await vi.advanceTimersByTimeAsync(20_000);
    expect(panel.watts).toBe(12);
  });

  it("moves Steam's slider even if nothing more can be stored", async () => {
    await settle();
    localStorage.setItem = () => { throw new Error("QuotaExceededError"); };
    mocks.keep.mockRejectedValue(new Error("unreachable"));
    expect(() => set(VALUE, 12)).not.toThrow();
    await settle();
    expect(panel.watts).toBe(12);
    panel = { ...panel, active: false, release: true };
    mocks.listeners.get("pdc_tdp_choice")!();
    await settle();
    expect(steam[ENABLED]).toBe(true);
  });

  it("leaves Steam's slider alone while what it had cannot be stored", async () => {
    const keep = mocks.keep.getMockImplementation()!;
    mocks.keep.mockRejectedValue(new Error("unreachable"));
    await settle();
    expect(steam).toEqual({ [VALUE]: 40, [ENABLED]: false });
    mocks.keep.mockImplementation(keep);
    await vi.advanceTimersByTimeAsync(20_000);
    expect(steam).toEqual({ [VALUE]: 17, [ENABLED]: true });
  });

  it("does not write Panel's watts once its control goes off while Steam's limit switches on", async () => {
    await vi.advanceTimersByTimeAsync(1650);
    expect(steam).toEqual({ [VALUE]: 40, [ENABLED]: true });
    panel = { ...panel, active: false, release: true };
    mocks.listeners.get("pdc_tdp_choice")!();
    await vi.advanceTimersByTimeAsync(1000);
    expect(steam[VALUE]).toBe(40);
    await settle();
    expect(steam).toEqual({ [VALUE]: 40, [ENABLED]: false });
  });

  it("puts back what Steam's slider had even if Steam stops saying its range", async () => {
    steam = { [VALUE]: 30, [ENABLED]: true };
    await settle();
    mocks.capabilities.mockReturnValue(null);
    stop();
    await settle();
    expect(steam[VALUE]).toBe(30);
  });

  it("keeps a limit switched off right before the plugin is unloaded", async () => {
    await settle();
    set(ENABLED, false);
    stop();
    await settle();
    stop = startSteamTdpSync();
    await settle();
    expect(mocks.adopt).toHaveBeenCalledExactlyOnceWith(null, null, false, expect.any(Number), false);
  });

  it("has Panel undo what SteamOS answers when the plugin is unloaded", async () => {
    await settle();
    panel = { ...panel, active: false, release: true };
    stop();
    expect(mocks.prepare).toHaveBeenCalledWith(40, 17);
    await settle();
    expect(mocks.restore).toHaveBeenLastCalledWith(false, 40);
  });

  it("takes an edit even when Steam does not say what its slider shows at that moment", async () => {
    await settle();
    client.SetSetting = ((patched) => function (this: unknown, payload: string) {
      const shown = steam;
      steam = {};
      patched.call(this, payload);
      steam = shown;
    })(client.SetSetting) as typeof client.SetSetting;
    set(VALUE, 13);
    await settle();
    expect([panel.watts, steam[VALUE]]).toEqual([13, 13]);
  });

  it("does not write in a game's profile that comes up while Panel answers", async () => {
    await vi.advanceTimersByTimeAsync(1650);
    expect(steam).toEqual({ [VALUE]: 40, [ENABLED]: true });
    mocks.sync.mockImplementationOnce(async () => {
      mocks.game.mockReturnValue({ appid: "42", liveAppid: 42 });
      mocks.profile.mockReturnValue("game");
      steam = { [VALUE]: 12, [ENABLED]: true };
      return { ...panel };
    });
    await vi.advanceTimersByTimeAsync(950);
    expect(steam[VALUE]).toBe(12);
  });

  it("does not put back an old limit when it could not be crossed out", async () => {
    steam = { [VALUE]: 22, [ENABLED]: true };
    await settle();
    const keep = mocks.keep.getMockImplementation()!;
    mocks.keep.mockRejectedValue(new Error("unreachable"));
    panel = { ...panel, active: false, release: true };
    mocks.listeners.get("pdc_tdp_choice")!();
    await settle();
    expect(steam[VALUE]).toBe(22);
    set(VALUE, 13);
    await settle();
    mocks.keep.mockImplementation(keep);
    panel = { ...panel, active: true, release: false, watts: 17 };
    mocks.listeners.get("pdc_tdp_choice")!();
    await settle();
    expect(steam[VALUE]).toBe(17);
    stop();
    await settle();
    expect(steam[VALUE]).toBe(13);
  });

  it("keeps an edit whose game closes while Panel answers that it has not heard of it", async () => {
    mocks.game.mockReturnValue({ appid: "42", liveAppid: 42 });
    mocks.profile.mockReturnValue("game");
    steam = { [VALUE]: 17, [ENABLED]: true };
    mocks.adopt.mockImplementationOnce(async () => {
      mocks.game.mockReturnValue(null);
      mocks.profile.mockReturnValue("global");
      steam = { [VALUE]: 17, [ENABLED]: true };
      changed();
      return { ok: false, detail: "stale-context" };
    });
    set(VALUE, 11);
    await vi.advanceTimersByTimeAsync(65_000);
    expect(mocks.adopt).toHaveBeenCalledWith(11, "42", true, expect.any(Number), true);
  });

  it("does not leave as the machine's limit what was picked for a game before switching Steam's profile", async () => {
    await settle();
    expect(steam).toEqual({ [ENABLED]: true, [VALUE]: 17 });
    mocks.game.mockReturnValue({ appid: "42", liveAppid: 42 });
    panel = { ...panel, appid: "42", watts: 11 };
    mocks.listeners.get("pdc_tdp_choice")!();
    await settle();
    expect(steam[VALUE]).toBe(11);
    mocks.adopt.mockImplementationOnce(async (watts: number) => {
      panel = { ...panel, watts };
      return { ok: true, scope: "game" };
    });
    set(VALUE, 9);
    await vi.advanceTimersByTimeAsync(150);
    const globalSlider = steam;
    mocks.profile.mockReturnValue("game");
    steam = { [ENABLED]: true, [VALUE]: 20 };
    changed();
    await settle();
    expect(mocks.adopt).toHaveBeenCalledWith(9, "42", false, expect.any(Number), false);
    mocks.game.mockReturnValue(null);
    mocks.profile.mockReturnValue("global");
    steam = globalSlider;
    panel = { ...panel, appid: null, watts: 17 };
    changed();
    await settle();
    expect(steam[VALUE]).toBe(17);
    panel = { ...panel, active: false, release: true, watts: null };
    mocks.listeners.get("pdc_tdp_choice")!();
    await vi.advanceTimersByTimeAsync(60_000);
    expect(steam).toEqual({ [ENABLED]: false, [VALUE]: 40 });
  });

  it("leaves the slider alone when unloaded before Steam says whose it is", async () => {
    await settle();
    expect(steam).toEqual({ [ENABLED]: true, [VALUE]: 17 });
    mocks.game.mockReturnValue({ appid: "42", liveAppid: 42 });
    mocks.profile.mockReturnValue("unknown");
    steam = { [ENABLED]: true, [VALUE]: 17 };
    panel = { ...panel, appid: "42", watts: 11 };
    changed();
    await vi.advanceTimersByTimeAsync(2000);
    stop();
    mocks.profile.mockReturnValue("game");
    await settle();
    expect(steam).toEqual({ [ENABLED]: true, [VALUE]: 17 });
  });

  it("moves Steam's slider only once Panel has kept how it was", async () => {
    let kept: (done: boolean) => void = () => {};
    mocks.keep.mockImplementationOnce(() => new Promise<boolean>((resolve) => { kept = resolve; }));
    await settle();
    expect(mocks.keep).toHaveBeenCalledWith(expect.objectContaining({ global: expect.objectContaining({ before: { enabled: false, value: 40 } }) }));
    expect(steam).toEqual({ [VALUE]: 40, [ENABLED]: false });
    kept(true);
    await settle();
    expect(steam).toEqual({ [VALUE]: 17, [ENABLED]: true });
  });

  it("gives Steam's slider back when Steam restarts before writing its own storage", async () => {
    const written = { ...localStorage, getItem: () => null, setItem: () => {}, removeItem: () => {} };
    await settle();
    expect(steam).toEqual({ [VALUE]: 17, [ENABLED]: true });
    const running = mocks.sync.getMockImplementation()!;
    mocks.capabilities.mockReturnValue(null);
    const left = { ...steam };
    const owed = storage[LOANS];
    stop();
    await settle();
    steam = left;
    storage = { [LOANS]: owed };
    vi.stubGlobal("localStorage", written);
    mocks.sync.mockImplementation(running);
    mocks.capabilities.mockReturnValue({ is_tdp_limit_available: true, tdp_limit_min: 5, tdp_limit_max: 40 });
    stop = startSteamTdpSync();
    await settle();
    panel = { ...panel, active: false, release: true };
    mocks.listeners.get("pdc_tdp_choice")!();
    await settle();
    expect(steam).toEqual({ [VALUE]: 40, [ENABLED]: false });
  });

  it("moves the slider of every game opened in a row", async () => {
    await settle();
    for (const id of [42, 43, 44]) {
      mocks.game.mockReturnValue({ appid: String(id), liveAppid: id });
      mocks.profile.mockReturnValue("game");
      panel = { ...panel, appid: String(id) };
      Object.assign(steam, { [VALUE]: id - 33, [ENABLED]: true }); changed();
      await vi.advanceTimersByTimeAsync(8000);
      expect(steam[VALUE]).toBe(17);
    }
  });

  it("takes a value moved in a game even if the slider could not be read then", async () => {
    panel.watts = 40; panel.max = 40;
    await settle();
    mocks.game.mockReturnValue({ appid: "42", liveAppid: 42 });
    mocks.profile.mockReturnValue("game");
    panel = { ...panel, appid: "42" };
    Object.assign(steam, { [VALUE]: 17, [ENABLED]: true }); changed();
    await vi.advanceTimersByTimeAsync(1200);
    const { settingsStore } = window as unknown as { settingsStore?: object };
    vi.stubGlobal("window", {});
    client.SetSetting(edits[VALUE](12));
    vi.stubGlobal("window", { settingsStore });
    await vi.advanceTimersByTimeAsync(500);
    mocks.game.mockReturnValue(null);
    mocks.profile.mockReturnValue("global");
    panel = { ...panel, appid: null };
    Object.assign(steam, { [VALUE]: 40, [ENABLED]: false }); changed();
    await settle();
    expect(mocks.adopt).toHaveBeenCalledExactlyOnceWith(12, "42", true, expect.any(Number), true);
  });

  it("shows the last watts when they change in Panel while the limit switches on", async () => {
    panel.watts = 10;
    let announced = panel.watts;
    mocks.sync.mockImplementation(async () => { announced = panel.watts!; return { ...panel }; });
    await vi.advanceTimersByTimeAsync(1650);
    expect(steam).toEqual({ [VALUE]: 40, [ENABLED]: true });
    panel.watts = 20;
    await vi.advanceTimersByTimeAsync(1000);
    // Panel only announces what the slider has not asked about yet.
    if (announced !== panel.watts) mocks.listeners.get("pdc_tdp_choice")!();
    await vi.advanceTimersByTimeAsync(20_000);
    expect(steam[VALUE]).toBe(20);
  });

  it("gives back what the user chose in Steam while the plugin was unloaded in a game", async () => {
    stop();
    Object.assign(steam, { [VALUE]: 22, [ENABLED]: true });
    stop = startSteamTdpSync();
    await settle();
    const global = steam;
    mocks.game.mockReturnValue({ appid: "42", liveAppid: 42 });
    mocks.profile.mockReturnValue("game");
    panel = { ...panel, appid: "42" };
    steam = { [VALUE]: 9, [ENABLED]: true }; changed();
    await vi.advanceTimersByTimeAsync(8000);
    stop();
    await vi.advanceTimersByTimeAsync(8000);
    expect(steam[VALUE]).toBe(9);
    mocks.game.mockReturnValue(null);
    mocks.profile.mockReturnValue("global");
    panel = { ...panel, appid: null };
    steam = { ...global, [VALUE]: 13 };
    stop = startSteamTdpSync();
    await vi.advanceTimersByTimeAsync(8000);
    expect(steam[VALUE]).toBe(17);
    panel = { ...panel, active: false, watts: null, release: true };
    mocks.listeners.get("pdc_tdp_choice")!();
    await vi.advanceTimersByTimeAsync(30_000);
    expect(steam[VALUE]).toBe(13);
  });

  it("ignores a stored edit without its watts", async () => {
    stop();
    storage["pdc-steam-tdp-edits"] = JSON.stringify([{
      appid: null, owner: "global", at: Date.now() - 500, retries: 0, shown: { enabled: true, value: 18 }, moved: { value: null },
    }]);
    Object.assign(steam, { [VALUE]: 18, [ENABLED]: true });
    stop = startSteamTdpSync();
    await settle();
    expect(mocks.adopt).not.toHaveBeenCalled();
  });

  it("lets an edit reach Steam when the slider cannot be read at that moment", async () => {
    await settle();
    const { settingsStore } = window as unknown as { settingsStore: { GetClientSetting: unknown } };
    const read = settingsStore.GetClientSetting;
    settingsStore.GetClientSetting = () => { throw new Error("unreadable"); };
    client.SetSetting(edits[VALUE](13));
    settingsStore.GetClientSetting = read;
    expect(original).toHaveBeenLastCalledWith(edits[VALUE](13));
    steam[VALUE] = 13; changed();
    await settle();
    expect(panel.watts).toBe(13);
  });
});
