import { afterEach, describe, expect, it, vi } from "vitest";

import { createSteamFocusPort } from "./gameFocus";

afterEach(() => vi.useRealTimers());

function setup(menu: { open: number }) {
  let emit: ((event: unknown) => void) | null = null;
  let unregistered = false;
  const port = createSteamFocusPort(() => ({
    RegisterForFocusChangeEvents: (cb) => { emit = cb; return { unregister: () => { unregistered = true; } }; },
  }), () => menu.open);
  const seen: boolean[] = [];
  const stop = port.subscribe((front) => seen.push(front));
  return { emit: (event: unknown) => emit!(event), seen, stop, unregistered: () => unregistered };
}

describe("Steam focus port", () => {
  it("reports Steam in front only when Steam's window holds focus", () => {
    vi.useFakeTimers();
    const focus = setup({ open: 0 });
    focus.emit({ focusedApp: { appid: 769 } });
    vi.advanceTimersByTime(250);
    focus.emit({ focusedApp: { appid: 2493334645 } });
    focus.emit({ focusedApp: { appid: 2493334645 } });
    focus.emit({ nonsense: true });
    expect(focus.seen).toEqual([true, false]);
    focus.stop();
    expect(focus.unregistered()).toBe(true);
  });

  it("keeps the game in front while a side menu is open over it, and not once it leaves for the library", () => {
    vi.useFakeTimers();
    const menu = { open: 0 };
    const focus = setup(menu);
    focus.emit({ focusedApp: { appid: 2493334645 } });
    menu.open = 2;
    focus.emit({ focusedApp: { appid: 769 } });
    vi.advanceTimersByTime(2000);
    expect(focus.seen).toEqual([false]);
    menu.open = 0;
    focus.emit({ focusedApp: { appid: 2493334645 } });
    expect(focus.seen).toEqual([false]);
    menu.open = 2;
    focus.emit({ focusedApp: { appid: 769 } });
    vi.advanceTimersByTime(1000);
    menu.open = 0;
    vi.advanceTimersByTime(250);
    expect(focus.seen).toEqual([false, true]);
  });

  it("is a no-op where Steam has no focus events", () => {
    const port = createSteamFocusPort(() => undefined);
    expect(() => port.subscribe(() => undefined)()).not.toThrow();
  });
});
