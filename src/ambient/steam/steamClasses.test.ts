import { afterEach, expect, it, vi } from "vitest";
import { clearSteamClassCache, steamClass } from "./steamClasses";

const decky = vi.hoisted(() => ({ findModule: vi.fn(), findClassByName: vi.fn() }));
vi.mock("@decky/ui", () => decky);

afterEach(() => {
  clearSteamClassCache();
  decky.findModule.mockReset();
  decky.findClassByName.mockReset();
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
