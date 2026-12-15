// @vitest-environment happy-dom
import { beforeEach, describe, expect, it, vi } from "vitest";

import type { InkContext } from "./screens";

const at = (hour: number, minute: number) =>
  ({ locale: "en", now: new Date(2026, 11, 14, hour, minute) }) as unknown as InkContext;

let screens: typeof import("./screens");
let tell: ((settings: string) => void) | undefined;

beforeEach(async () => {
  vi.resetModules();
  tell = undefined;
  (globalThis as unknown as { SteamClient?: unknown }).SteamClient = {
    FriendSettings: { RegisterForSettingsChanges: (callback: (settings: string) => void) => { tell = callback; } },
  };
  screens = await import("./screens");
});

describe("the hour the faceplate prints", () => {
  it("follows Steam's own choice of clock, and its changes", () => {
    screens.steamHourCycle();
    tell?.(JSON.stringify({ b24HourClock: true }));
    expect(screens.clockText(at(20, 47))).toBe("20:47");
    tell?.(JSON.stringify({ b24HourClock: false }));
    expect(screens.clockText(at(20, 47))).toMatch(/8:47\s?PM/i);
  });

  it("leaves it to the language until Steam says", () => {
    expect(screens.steamHourCycle()).toBeUndefined();
    tell?.(JSON.stringify({}));
    expect(screens.steamHourCycle()).toBeUndefined();
    expect(screens.clockText(at(20, 47))).toMatch(/8:47\s?PM/i);
  });
});
