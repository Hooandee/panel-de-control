import { beforeEach, expect, it, vi } from "vitest";
import type { LaunchReceipt } from "./launchOwnership";

const state = vi.hoisted(() => ({ launch: "", receipts: {} as Record<string, LaunchReceipt | null>, refuse: "" }));
vi.mock("../system/productAnalytics", () => ({ analyticsConsent: () => null }));
vi.mock("../system/uiEvents", () => ({ recordUiEvent: vi.fn() }));
vi.mock("../api", () => ({
  getMakoStatus: vi.fn(async () => null), setMakoGame: vi.fn(),
  getUpscalerLaunchReceipt: vi.fn(async (_appid: string, owner: string) => state.receipts[owner] ?? null),
  setUpscalerLaunchReceipt: vi.fn(async (_appid: string, owner: string, receipt: LaunchReceipt) => {
    if (state.refuse === owner) return false;
    state.receipts[owner] = structuredClone(receipt);
    return true;
  }),
}));
vi.mock("../launch/steamApi", () => ({
  readAppDetails: vi.fn(async () => ({ launch: state.launch, launchKnown: true })),
  writeLaunchOptions: vi.fn((_id: number, value: string) => { state.launch = value; return true; }),
}));
import { generatorLaunchBroken } from "./generatorLaunch";
import { losslessLaunch } from "./losslessSwitch";
import { makoLaunch } from "./makoProfile";
import { applyManagedLaunch } from "./managedLaunch";

const WRAPPER = "/home/deck/.local/share/panel-de-control/mako/5/bin/mako-launch";
const ON = {
  lsfg: losslessLaunch({ PDC_LOSSLESS: "1", LSFGVK_PROFILE: "pdc-1", ENABLE_GAMESCOPE_WSI: "1" }),
  mako: makoLaunch({ env: { MAKO_PROFILE: "pdc-1" }, wrappers: [WRAPPER] }),
};
const OFF = { lsfg: losslessLaunch({}), mako: makoLaunch({ env: {}, wrappers: [] }) };
type Owner = keyof typeof ON;
const other = (owner: Owner): Owner => owner === "lsfg" ? "mako" : "lsfg";
const set = (owner: Owner, on: boolean) => applyManagedLaunch("1", 1, owner, on ? ON[owner] : OFF[owner], on ? { requireComplete: true } : {});

beforeEach(() => { state.receipts = {}; state.refuse = ""; });

const ORIGINALS = [
  "%command%",
  "~/lsfg %command% -dx11",
  "MAKO_PROFILE=mine ~/.local/bin/mako-run --fps=60 gamemoderun %command%",
  "bash ~/lsfg %command%",
  "LD_PRELOAD=$HOME/x.so ~/lsfg gamemoderun %command%",
  "~/.local/bin/mako-run --verbose game-performance %command%",
  "ENABLE_GAMESCOPE_WSI=1 LSFGVK_PROFILE=decky-lsfg-vk ~/lsfg ~/.local/bin/mako-run --profile foo %command%",
  "gamescope -f -- ~/lsfg %command%",
  "~/lsfg --profile fast.toml --ratio 1.5 gamemoderun %command%",
];
it.each((["lsfg", "mako"] as const).flatMap((first) => ORIGINALS.map((original) => [first, original] as const)))(
  "switches back and forth starting with %s from `%s`, one generator at a time, and ends where it began", async (first, original) => {
    state.launch = original;
    let current: Owner = first;
    expect((await set(current, true)).ok).toBe(true);
    for (let turn = 0; turn < 3; turn++) {
      const next = other(current);
      expect((await set(next, true)).ok).toBe(true);
      // Any setting changed while both are on writes the options again.
      expect((await set(current, true)).ok).toBe(true);
      expect((await set(next, true)).ok).toBe(true);
      expect((await set(current, false)).ok).toBe(true);
      expect(state.launch).not.toMatch(/~\/lsfg|mako-run|--fps|--profile|bash|--verbose/);
      if (original.includes("game-performance")) expect(state.launch).toContain("game-performance");
      expect(generatorLaunchBroken(state.launch, state.receipts.generator!, next)).toBe(false);
      current = next;
    }
    expect((await set(current, false)).ok).toBe(true);
    expect(state.launch || "%command%").toBe(original);
  });

it("keeps the launch options as they are when the hand-over can't be recorded, and finishes on the next try", async () => {
  state.launch = "~/lsfg %command%";
  await set("lsfg", true);
  await set("mako", true);
  const before = state.launch;
  state.refuse = "generator";
  expect((await set("lsfg", false)).ok).toBe(false);
  expect(state.launch).toBe(before);
  state.refuse = "";
  expect((await set("lsfg", false)).ok).toBe(true);
  expect((await set("mako", false)).ok).toBe(true);
  expect(state.launch).toBe("~/lsfg %command%");
});

it("takes over from the two records an earlier Panel kept, whichever of them was in charge", async () => {
  const original = "gamescope -f -- ~/lsfg %command% -dx11";
  const old = (applied: Record<string, string>, added: string[], before: string[]): LaunchReceipt => ({
    version: 1, env: Object.entries(applied).map(([name, value]) => ({ name, before: null, applied: value })), wrappers: { before, applied: [...before.filter((token) => token !== "~/lsfg"), ...added], added },
  });
  for (const owner of ["lsfg", "mako"] as const) {
    const lsfg = { PDC_LOSSLESS: "1", LSFGVK_PROFILE: "pdc-1" };
    state.receipts = owner === "lsfg" ? { lsfg: old(lsfg, [], ["gamescope", "-f", "--", "~/lsfg"]) }
      : { mako: old({ MAKO_PROFILE: "pdc-1" }, [WRAPPER], ["gamescope", "-f", "--", "~/lsfg"]) };
    state.launch = owner === "lsfg" ? "PDC_LOSSLESS=1 LSFGVK_PROFILE=pdc-1 gamescope -f -- %command% -dx11" : `MAKO_PROFILE=pdc-1 gamescope -f -- ${WRAPPER} %command% -dx11`;
    expect((await set(other(owner), true)).ok).toBe(true);
    expect((await set(owner, false)).ok).toBe(true);
    expect((await set(other(owner), false)).ok).toBe(true);
    expect(state.launch).toBe(original);
  }
});

it("runs Mako's scaling next to Lossless Scaling, and only one of them once both generate", async () => {
  const scaling = makoLaunch({ env: { MAKO_PROFILE: "pdc-1" }, wrappers: [WRAPPER] }, false);
  state.launch = "~/lsfg %command%";
  await applyManagedLaunch("1", 1, "mako", scaling, { requireComplete: true });
  expect(state.launch).toBe(`MAKO_PROFILE=pdc-1 ~/lsfg ${WRAPPER} %command%`);
  await set("lsfg", true);
  expect(state.launch).toContain("LSFGVK_PROFILE=pdc-1");
  expect(state.launch).toContain(WRAPPER);
  await set("mako", true);
  expect(state.launch).toBe(`MAKO_PROFILE=pdc-1 ${WRAPPER} %command%`);
  await set("mako", false);
  await set("lsfg", false);
  expect(state.launch).toBe("~/lsfg %command%");
});

it("brings a waiting generator's options up to date without taking the place of the one in use", async () => {
  state.launch = "%command%";
  await set("lsfg", true);
  await set("mako", true);
  await applyManagedLaunch("1", 1, "lsfg", losslessLaunch({ ...ON.lsfg.env, ENABLE_GAMESCOPE_WSI: "0" }), { refresh: true });
  expect(state.launch).toBe(`MAKO_PROFILE=pdc-1 ${WRAPPER} %command%`);
  await set("mako", false);
  expect(state.launch).toContain("ENABLE_GAMESCOPE_WSI=0");
});
