// @vitest-environment happy-dom
import { describe, it, expect, vi, beforeEach, afterEach } from "vitest";
import { renderHook, act } from "@testing-library/react";

// Mock the effectful edges so the real hook logic (compose + pending/flush) runs
// against controllable Steam reads/writes.
const writes: Array<{ appid: number; value: string }> = [];
let currentLaunch = "";
let launchKnown: false | undefined;

vi.mock("./steamApi", () => ({
  readAppDetails: vi.fn(async () => ({ launch: currentLaunch, launchKnown, compatName: "", compatDisplay: "" })),
  writeLaunchOptions: vi.fn((appid: number, value: string) => {
    writes.push({ appid, value });
    currentLaunch = value;
    return true;
  }),
}));
vi.mock("../api", () => ({
  getLaunchUsage: vi.fn(async () => ({})),
  bumpLaunchUsage: vi.fn(async () => undefined),
}));
vi.mock("@decky/api", () => ({ toaster: { toast: vi.fn() } }));
vi.mock("../i18n", () => ({ translate: (k: string) => k }));

import { CATALOG } from "./catalog";
import { customVarToPill } from "./customVars";
import { useLaunchEditor } from "./useLaunchEditor";
import { toaster } from "@decky/api";
import { withLosslessLaunch } from "../upscalers/losslessProfile";
import { GameEntry, readAppDetails, writeLaunchOptions } from "./steamApi";

const GAME: GameEntry = {
  liveAppid: 4242,
  stableKey: "4242",
  instanceKey: "4242",
  name: "Test Game",
  isNonSteam: false,
  coverUrls: [],
  lastPlayed: 0,
  playtime: 0,
};

async function settleBaseline() {
  await act(async () => { await vi.advanceTimersByTimeAsync(0); });
}

describe("useLaunchEditor autosave / flush", () => {
  beforeEach(() => {
    writes.length = 0;
    currentLaunch = "";
    launchKnown = undefined;
    vi.useFakeTimers({ toFake: ["setTimeout", "clearTimeout"] });
  });
  afterEach(() => {
    vi.useRealTimers();
    vi.clearAllMocks();
  });

  it.each(["~/lsfg %command%", '"dxgi', "dxgi=n,b %command%", "~/lsfg", "$1", "a+b=n;dxgi=n"])("never saves %s as libraries", async (typed) => {
    currentLaunch = "mangohud %command%";
    const { result, unmount } = renderHook(() => useLaunchEditor(GAME));
    await settleBaseline();
    act(() => result.current.set("winedll", typed));
    await act(async () => { await vi.advanceTimersByTimeAsync(600); });
    expect(result.current.invalid).toBe(true);
    unmount();
    await settleBaseline();
    expect(writes).toEqual([]);
  });

  it.each(["~/lsfg", "$1"])("saves the other changes while the libraries typed aren't valid: %s", async (typed) => {
    currentLaunch = "WINEDLLOVERRIDES=dxgi=n,b %command%";
    const { result } = renderHook(() => useLaunchEditor(GAME));
    await settleBaseline();
    act(() => result.current.set("winedll", typed));
    act(() => result.current.set("mangohud", true));
    await act(async () => { await vi.advanceTimersByTimeAsync(600); });
    expect(writes.map(({ value }) => value)).toEqual(["WINEDLLOVERRIDES=dxgi=n,b mangohud %command%"]);
    expect(result.current.selections.winedll).toBe(typed);
    expect(result.current.invalid).toBe(true);
    expect(result.current.status).toBe("saved");
  });

  it("says saved only once Steam gives the options back", async () => {
    const { result } = renderHook(() => useLaunchEditor(GAME));
    await settleBaseline();
    vi.mocked(writeLaunchOptions).mockReturnValueOnce(true);
    act(() => result.current.set("mangohud", true));
    await act(async () => { await vi.advanceTimersByTimeAsync(700); });
    expect(result.current.status).toBe("saving");
    currentLaunch = "mangohud %command%";
    await act(async () => { await vi.advanceTimersByTimeAsync(200); });
    expect(result.current.status).toBe("saved");
  });

  it("shows an error when Steam never keeps the options", async () => {
    const { result } = renderHook(() => useLaunchEditor(GAME));
    await settleBaseline();
    vi.mocked(writeLaunchOptions).mockReturnValueOnce(true);
    act(() => result.current.set("mangohud", true));
    await act(async () => { await vi.advanceTimersByTimeAsync(6000); });
    expect(result.current.status).toBe("error");
  });

  it("does not let an older save answer for the one being typed", async () => {
    const { result } = renderHook(() => useLaunchEditor(GAME));
    await settleBaseline();
    vi.mocked(writeLaunchOptions).mockReturnValueOnce(true);
    act(() => result.current.set("mangohud", true));
    await act(async () => { await vi.advanceTimersByTimeAsync(550); });
    act(() => result.current.set("gamemode", true));
    currentLaunch = "mangohud %command%";
    await act(async () => { await vi.advanceTimersByTimeAsync(300); });
    expect(result.current.status).toBe("saving");
    await act(async () => { await vi.advanceTimersByTimeAsync(600); });
    expect(result.current.status).toBe("saved");
    expect(writes.map(({ value }) => value)).toEqual(["mangohud gamemoderun %command%"]);
  });

  it.each(["autosave", "close"])("puts the change on top of what another tool wrote meanwhile on %s", async (way) => {
    currentLaunch = "DXVK_HDR=0 %command%";
    const { result, unmount } = renderHook(() => useLaunchEditor(GAME));
    await settleBaseline();
    currentLaunch = "ENABLE_GAMESCOPE_WSI=1 %command%";
    act(() => result.current.set("noVideo", true));
    if (way === "close") unmount();
    await act(async () => { await vi.advanceTimersByTimeAsync(600); });
    expect(writes.map(({ value }) => value)).toEqual(["ENABLE_GAMESCOPE_WSI=1 %command% -novid"]);
  });

  it.each(["autosave", "close"])("never writes over options Steam did not hand over on %s", async (way) => {
    const { result, unmount } = renderHook(() => useLaunchEditor(GAME));
    await settleBaseline();
    launchKnown = false;
    act(() => result.current.set("mangohud", true));
    if (way === "close") unmount();
    await act(async () => { await vi.advanceTimersByTimeAsync(600); });
    expect(writes).toEqual([]);
    if (way === "close") expect(toaster.toast).toHaveBeenCalledOnce();
    else expect(result.current.status).toBe("error");
  });

  it("waits for a game's other writer", async () => {
    const { result } = renderHook(() => useLaunchEditor(GAME));
    await settleBaseline();
    let finish = () => {};
    const other = withLosslessLaunch("4242", () => new Promise<void>((resolve) => { finish = resolve; }));
    act(() => result.current.set("mangohud", true));
    await act(async () => { await vi.advanceTimersByTimeAsync(600); });
    expect(writes).toEqual([]);
    currentLaunch = "LANG=es %command%";
    await act(async () => { finish(); await other; await vi.advanceTimersByTimeAsync(0); });
    expect(currentLaunch).toBe("LANG=es mangohud %command%");
  });

  it("counts nothing Steam ignored and sends it again on closing", async () => {
    const { result, unmount } = renderHook(() => useLaunchEditor(GAME));
    await settleBaseline();
    vi.mocked(writeLaunchOptions).mockReturnValueOnce(true);
    act(() => result.current.set("mangohud", true));
    await act(async () => { await vi.advanceTimersByTimeAsync(6000); });
    expect(result.current).toMatchObject({ status: "error", usage: {} });
    expect(result.current.selections.mangohud).toBe(true);
    unmount();
    await settleBaseline();
    expect(currentLaunch).toBe("mangohud %command%");
  });

  it("takes back a change Steam had not answered for yet", async () => {
    const { result, unmount } = renderHook(() => useLaunchEditor(GAME));
    await settleBaseline();
    vi.mocked(writeLaunchOptions).mockImplementationOnce((_appid, value) => { setTimeout(() => { currentLaunch = value; }, 300); return true; });
    act(() => result.current.set("mangohud", true));
    await act(async () => { await vi.advanceTimersByTimeAsync(550); });
    act(() => result.current.set("mangohud", false));
    unmount();
    await settleBaseline();
    expect(writes.map(({ value }) => value)).toEqual([]);
    await act(async () => { await vi.advanceTimersByTimeAsync(1000); });
    expect(writes.map(({ value }) => value)).toEqual([""]);
  });

  it("keeps an error on screen when the previous save's notice runs out", async () => {
    const { result } = renderHook(() => useLaunchEditor(GAME));
    await settleBaseline();
    act(() => result.current.set("mangohud", true));
    await act(async () => { await vi.advanceTimersByTimeAsync(500); });
    expect(result.current.status).toBe("saved");
    vi.mocked(writeLaunchOptions).mockReturnValueOnce(false);
    act(() => result.current.set("gamemode", true));
    await act(async () => { await vi.advanceTimersByTimeAsync(600); });
    expect(result.current.status).toBe("error");
    await act(async () => { await vi.advanceTimersByTimeAsync(2000); });
    expect(result.current.status).toBe("error");
  });

  it("gives a repair the time a busy Steam needs", async () => {
    currentLaunch = "mangohud %command% gamemoderun %command%";
    const { result } = renderHook(() => useLaunchEditor(GAME));
    await settleBaseline();
    vi.mocked(writeLaunchOptions).mockImplementationOnce((_appid, value) => { setTimeout(() => { currentLaunch = value; }, 2000); return true; });
    await act(async () => { const done = result.current.repair(); await vi.advanceTimersByTimeAsync(3000); await done; });
    expect(result.current).toMatchObject({ status: null, malformed: false });
  });

  it("counts as used only what was saved", async () => {
    const { result } = renderHook(() => useLaunchEditor(GAME));
    await settleBaseline();
    act(() => result.current.set("winedll", "~/lsfg"));
    act(() => result.current.set("mangohud", true));
    await act(async () => { await vi.advanceTimersByTimeAsync(600); });
    expect(result.current.usage).toEqual({ mangohud: 1 });
  });

  it("shows a failed save even while the libraries typed aren't valid", async () => {
    const { result } = renderHook(() => useLaunchEditor(GAME));
    await settleBaseline();
    vi.mocked(writeLaunchOptions).mockReturnValueOnce(false);
    act(() => result.current.set("winedll", "~/lsfg"));
    act(() => result.current.set("mangohud", true));
    await act(async () => { await vi.advanceTimersByTimeAsync(600); });
    expect(result.current).toMatchObject({ status: "error", invalid: true });
  });

  it.each([
    ['WINEDLLOVERRIDES=d3d11="n, b" %command%', null, 'WINEDLLOVERRIDES=d3d11="n, b" mangohud %command%'],
    ['WINEDLLOVERRIDES="dxgi=n,b;$WINEDLLOVERRIDES" %command%', "dxgi=n,b;$WINEDLLOVERRIDES;d3d11=n", 'WINEDLLOVERRIDES="dxgi=n,b;$WINEDLLOVERRIDES;d3d11=n" mangohud %command%'],
  ])("keeps libraries written by hand: %s", async (launch, typed, expected) => {
    currentLaunch = launch;
    const { result } = renderHook(() => useLaunchEditor(GAME));
    await settleBaseline();
    if (typed) act(() => result.current.set("winedll", typed));
    act(() => result.current.set("mangohud", true));
    await act(async () => { await vi.advanceTimersByTimeAsync(600); });
    expect(writes.map(({ value }) => value)).toEqual([expected]);
  });

  it("shows what another tool wrote meanwhile instead of repairing over it", async () => {
    currentLaunch = "mangohud %command% gamemoderun %command%";
    const { result } = renderHook(() => useLaunchEditor(GAME));
    await settleBaseline();
    currentLaunch = "LANG=es %command%";
    await act(async () => { await result.current.repair(); });
    expect(writes).toEqual([]);
    expect(result.current.raw).toBe("LANG=es %command%");
  });

  it("neither opens nor repairs options Steam did not hand over", async () => {
    currentLaunch = "mangohud %command% gamemoderun %command%";
    const { result } = renderHook(() => useLaunchEditor(GAME));
    await settleBaseline();
    currentLaunch = ""; launchKnown = false;
    await act(async () => { await result.current.repair(); });
    expect(writes).toEqual([]);
    expect(result.current).toMatchObject({ status: "error", raw: "mangohud %command% gamemoderun %command%" });
    const reopened = renderHook(() => useLaunchEditor(GAME));
    await settleBaseline();
    expect(reopened.result.current.error).toBe(true);
    expect(vi.mocked(readAppDetails).mock.calls.every(([, , allowCache]) => allowCache === false)).toBe(true);
  });

  it("does not call repaired what Steam kept as it was", async () => {
    currentLaunch = "mangohud %command% gamemoderun %command%";
    const { result } = renderHook(() => useLaunchEditor(GAME));
    await settleBaseline();
    vi.mocked(writeLaunchOptions).mockReturnValueOnce(true);
    await act(async () => { const done = result.current.repair(); await vi.advanceTimersByTimeAsync(6000); await done; });
    expect(result.current).toMatchObject({ status: "error", malformed: true });
  });

  it.each(["repair", "autosave", "close"])("never logs the player's options on %s", async (way) => {
    currentLaunch = way === "repair" ? "PASS=flor mangohud %command% gamemoderun %command%" : "PASS=flor %command%";
    const { result, unmount } = renderHook(() => useLaunchEditor(GAME));
    await settleBaseline();
    if (way === "repair") await act(async () => { await result.current.repair(); });
    else act(() => result.current.set("mangohud", true));
    if (way === "autosave") await act(async () => { await vi.advanceTimersByTimeAsync(600); });
    unmount();
    await settleBaseline();
    expect(writeLaunchOptions).toHaveBeenCalledExactlyOnceWith(4242, expect.stringContaining("PASS=flor"), false, true);
  });

  it("quotes several libraries and keeps editing them", async () => {
    const { result } = renderHook(() => useLaunchEditor(GAME));
    await settleBaseline();
    act(() => result.current.set("winedll", "d3d12=n,b;dxgi=n"));
    await act(async () => { await vi.advanceTimersByTimeAsync(600); });
    expect(writes[writes.length - 1]?.value).toBe('WINEDLLOVERRIDES="d3d12=n,b;dxgi=n" %command%');
    expect(result.current.malformed).toBe(false);
    act(() => result.current.set("winedll", "d3d12=n,b;dxgi=n,b"));
    await act(async () => { await vi.advanceTimersByTimeAsync(600); });
    expect(writes[writes.length - 1]?.value).toBe('WINEDLLOVERRIDES="d3d12=n,b;dxgi=n,b" %command%');
  });

  it("repairs a repeated command only when asked", async () => {
    currentLaunch = "LANG=es WINEDLLOVERRIDES=~/lsfg %command% ~/lsfg mangohud %command%";
    const { result } = renderHook(() => useLaunchEditor(GAME));
    await settleBaseline();
    expect(result.current.malformed).toBe(true);
    await act(async () => { await vi.advanceTimersByTimeAsync(600); });
    expect(writes).toEqual([]);
    await act(async () => { await result.current.repair(); });
    await act(async () => { await vi.advanceTimersByTimeAsync(600); });
    expect(writes.map(({ value }) => value)).toEqual(["LANG=es ~/lsfg mangohud %command%"]);
    expect(result.current.malformed).toBe(false);
    expect(result.current.selections.mangohud).toBe(true);
  });

  it("keeps an unsaved change when the custom variables change under it", async () => {
    currentLaunch = "DXVK_HUD=0 mangohud %command%";
    const variable = customVarToPill({
      id: "shaders", name: "Hide Shader Compilation", kind: "env", envName: "DXVK_HUD", envValue: "0",
    });
    const { result, rerender } = renderHook(({ catalog }) => useLaunchEditor(GAME, catalog), {
      initialProps: { catalog: CATALOG },
    });
    await settleBaseline();
    act(() => result.current.set("mangohud", false));
    rerender({ catalog: [...CATALOG, variable] });
    await act(async () => { await vi.advanceTimersByTimeAsync(600); });
    expect(writes).toEqual([{ appid: 4242, value: "DXVK_HUD=0 %command%" }]);
    expect(result.current.selections[variable.id]).toBe(true);
  });

  it("keeps a custom variable whose library loads before the game's options", async () => {
    currentLaunch = "MY_VAR=0 %command%";
    const variable = customVarToPill({ id: "mine", name: "Mine", kind: "env", envName: "MY_VAR", envValue: "0" });
    const { result, rerender } = renderHook(({ catalog }) => useLaunchEditor(GAME, catalog), {
      initialProps: { catalog: CATALOG },
    });
    rerender({ catalog: [...CATALOG, variable] });
    await settleBaseline();
    await act(async () => { await vi.advanceTimersByTimeAsync(600); });
    expect(writes).toEqual([]);
    expect(result.current.selections[variable.id]).toBe(true);
  });

  it("stops announcing a save once there is nothing left to save", async () => {
    const { result } = renderHook(() => useLaunchEditor(GAME));
    await settleBaseline();
    act(() => result.current.set("mangohud", true));
    expect(result.current.status).toBe("saving");
    act(() => result.current.set("mangohud", false));
    expect(result.current.status).toBeNull();
  });

  it("does not rewrite options the player only looked at", async () => {
    currentLaunch = "LANG=es_ES.UTF-8 LANG=fr_FR.UTF-8 %command% -high +map x";
    const { result, unmount } = renderHook(() => useLaunchEditor(GAME));
    await settleBaseline();
    await act(async () => { await vi.advanceTimersByTimeAsync(600); });
    act(() => result.current.set("mangohud", true));
    act(() => result.current.set("mangohud", false));
    unmount();
    await settleBaseline();
    expect(writes).toEqual([]);
  });

  it("enable then disable within the debounce, then close, writes nothing stale (issue #272)", async () => {
    const { result, unmount } = renderHook(() => useLaunchEditor(GAME));
    await settleBaseline();
    expect(result.current.loading).toBe(false);

    // Toggle a wrapper on, then off, both well inside the 500ms debounce window.
    act(() => result.current.set("mangohud", true));
    expect(result.current.preview).toBe("mangohud %command%");
    act(() => {
      vi.advanceTimersByTime(150);
    });
    act(() => result.current.set("mangohud", false));
    expect(result.current.preview).toBe("");

    // Close the editor before the debounce fires → the unmount flush runs.
    act(() => {
      unmount();
    });
    await settleBaseline();

    // The bug: the flush wrote back the stale "mangohud %command%" the user turned
    // off. It must never write that, and here (net no change) it writes nothing.
    expect(writes.some((w) => w.value === "mangohud %command%")).toBe(false);
    expect(currentLaunch).toBe("");
  });

  it("enable then close before the debounce still persists the intended change", async () => {
    const { result, unmount } = renderHook(() => useLaunchEditor(GAME));
    await settleBaseline();

    act(() => result.current.set("mangohud", true));
    act(() => {
      vi.advanceTimersByTime(150);
    });
    act(() => {
      unmount();
    });
    await settleBaseline();

    expect(currentLaunch).toBe("mangohud %command%");
  });

  it("disabling the last option clears the launch string on save", async () => {
    currentLaunch = "mangohud %command%";
    const { result } = renderHook(() => useLaunchEditor(GAME));
    await settleBaseline();
    expect(result.current.selections.mangohud).toBe(true);

    act(() => result.current.set("mangohud", false));
    await act(async () => {
      await vi.advanceTimersByTimeAsync(600);
    });

    expect(currentLaunch).toBe("");
  });
});
