// @vitest-environment happy-dom
import { afterEach, expect, it, vi } from "vitest";
import { BackgroundLayer } from "./backgroundLayer";
import { clearSteamClassCache, steamClass } from "./steamClasses";
import { createSteamClassBridge } from "../../themes/classTranslation/bridge";

const decky = vi.hoisted(() => ({ findModule: vi.fn(), findClassByName: vi.fn() }));
vi.mock("@decky/ui", () => decky);

afterEach(() => {
  vi.unstubAllGlobals();
  clearSteamClassCache();
  decky.findModule.mockReset();
  decky.findClassByName.mockReset();
  document.body.replaceChildren();
});

it("mounts the trailer on Vite Home when the class bridge arrives after the first lookup", () => {
  document.body.innerHTML = '<div id="GamepadUI_Full_Root" class="Atj4xeM5i3U-"></div>';
  const layer = new BackgroundLayer(() => document);
  const options = { transition: "fade", nativeArt: "hide", motion: "play", visible: true } as const;
  const trailer = { kind: "page", url: "about:blank" } as const;
  expect(layer.apply(trailer, options)).toBe(false);
  vi.stubGlobal("CLSTAMP", "11347972");
  const bridge = createSteamClassBridge(globalThis, { map: {}, aliases: {
    gamepadui_BasicHome_3LYP1: "Atj4xeM5i3U-",
    gamepadhomerecentgames_RecentGamesContainer_2_cRk: "l3JGrIrMK00-",
  } });
  vi.stubGlobal("__pdcSteamClassBridge", bridge);
  try {
    expect(layer.apply(trailer, options)).toBe(true);
    expect(document.querySelector("#GamepadUI_Full_Root #pdc-ambient-layer iframe")).not.toBeNull();
    expect(steamClass("RecentGamesContainer")).toBe("l3JGrIrMK00-");
  } finally {
    layer.dispose();
  }
});

it("finds Steam Home when Decky 4 publishes its Vite CSS map after startup", () => {
  expect(steamClass("BasicHome")).toBeNull();
  decky.findClassByName.mockImplementation(key => key === "BasicHome" ? "Atj4xeM5i3U-" : undefined);
  expect(steamClass("BasicHome")).toBe("Atj4xeM5i3U-");
});

it("retains the module lookup on older Steam clients", () => {
  decky.findModule.mockReturnValue({ BasicHome: "legacy" });
  expect(steamClass("BasicHome")).toBe("legacy");
});
