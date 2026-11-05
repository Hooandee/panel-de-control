import { describe, expect, it } from "vitest";

import { createSteamFocusPort } from "./gameFocus";

describe("Steam focus port", () => {
  it("reports Steam in front only when Steam's window holds focus", () => {
    let emit: ((event: unknown) => void) | null = null;
    let unregistered = false;
    const port = createSteamFocusPort(() => ({
      RegisterForFocusChangeEvents: (cb) => { emit = cb; return { unregister: () => { unregistered = true; } }; },
    }));
    const seen: boolean[] = [];
    const stop = port.subscribe((front) => seen.push(front));
    emit!({ focusedApp: { appid: 769 } });
    emit!({ focusedApp: { appid: 2493334645 } });
    emit!({ focusedApp: { appid: 2493334645 } });
    emit!({ nonsense: true });
    expect(seen).toEqual([true, false]);
    stop();
    expect(unregistered).toBe(true);
  });

  it("is a no-op where Steam has no focus events", () => {
    const port = createSteamFocusPort(() => undefined);
    expect(() => port.subscribe(() => undefined)()).not.toThrow();
  });
});
