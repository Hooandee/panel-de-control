// @vitest-environment happy-dom
import { afterEach, describe, expect, it } from "vitest";

import { clockText, steamHourCycle, type InkContext } from "./screens";

const at = (hour: number, minute: number) =>
  ({ locale: "en", now: new Date(2026, 11, 14, hour, minute) }) as unknown as InkContext;

const steam = (settings: unknown) => {
  (globalThis as unknown as { settingsStore?: unknown }).settingsStore = settings;
};

afterEach(() => { delete (globalThis as unknown as { settingsStore?: unknown }).settingsStore; });

describe("the hour the faceplate prints", () => {
  it("follows Steam's own choice of clock, whichever way the client says it", () => {
    steam({ clientSettings: { b24HourClock: true } });
    expect(clockText(at(20, 47))).toBe("20:47");
    steam({ clientSettings: { b24HourClock: false } });
    expect(clockText(at(20, 47))).toMatch(/8:47\s?PM/i);

    steam({ GetClientSetting: (name: string) => (name === "is24HourClock" ? [true] : [undefined]) });
    expect(steamHourCycle()).toBe("h23");
    expect(clockText(at(20, 47))).toBe("20:47");
  });

  it("leaves it to the language where the client says nothing", () => {
    expect(steamHourCycle()).toBeUndefined();
    steam({ clientSettings: {} });
    expect(steamHourCycle()).toBeUndefined();
    // English puts it at twelve by itself, as it did before anyone asked Steam.
    expect(clockText(at(20, 47))).toMatch(/8:47\s?PM/i);
  });
});
