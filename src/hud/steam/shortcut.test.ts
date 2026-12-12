// @vitest-environment happy-dom
import { afterEach, expect, it, vi } from "vitest";

import { HudRuntime } from "./runtime";
import { HudStream } from "./stream";
import { bindShortcut } from "./shortcut";

const bridge = vi.hoisted(() => ({ listen: vi.fn(async (_id: number | null) => {}), toggle: (_id: number) => {} }));
vi.mock("@decky/api", () => ({
  callable: () => bridge.listen,
  addEventListener: (_name: string, handler: typeof bridge.toggle) => { bridge.toggle = handler; return handler; },
  removeEventListener: vi.fn(),
}));

afterEach(() => {
  vi.useRealTimers();
  vi.unstubAllGlobals();
});

it("arms only for the focused game and renews the shortcut while the HUD is hidden", async () => {
  vi.useFakeTimers();
  let focusChanged = () => {};
  const focus = { Value: 769, Subscribe: (handler: () => void) => { focusChanged = handler; return { Unregister: vi.fn() }; } };
  vi.stubGlobal("SteamUIStore", { WindowStore: { GamepadUIMainWindowInstance: {
    m_CompositionStateStore: { GetCurrentlyFocusedAppidSubscribableValue: () => focus },
  } } });
  const runtime = new HudRuntime({
    gameSessions: { current: () => ({ appid: "7", liveAppid: 7, name: "test" }), subscribe: () => () => {} },
    stream: new HudStream({ listen: () => () => {}, watch: async () => true }),
    rpc: { getState: vi.fn(), save: async (s) => s },
  });
  const settings = { version: 1, mode: "v2", enabled: true, active: "gallery:nitido", rateHz: 2, layouts: {}, shortcut: "F10" } as const;
  runtime.adopt({ settings, capabilities: {}, fpsSource: "gamescope" });
  const stop = bindShortcut(runtime);
  await vi.advanceTimersByTimeAsync(0);
  expect(bridge.listen).toHaveBeenLastCalledWith(null);
  // Losing the initial reply must not stall renewals or disarming.
  bridge.listen.mockImplementationOnce(() => new Promise<void>(() => {}));
  focus.Value = 7;
  focusChanged();
  await vi.advanceTimersByTimeAsync(0);
  expect(bridge.listen).toHaveBeenLastCalledWith(7);
  bridge.toggle(7);
  expect(runtime.snapshot().hiddenByShortcut).toBe(true);
  bridge.listen.mockClear();
  await vi.advanceTimersByTimeAsync(4000);
  expect(bridge.listen).toHaveBeenCalledWith(7);
  focus.Value = 769;
  bridge.toggle(7);
  expect(runtime.snapshot().hiddenByShortcut).toBe(true);
  focusChanged();
  await vi.advanceTimersByTimeAsync(0);
  expect(bridge.listen).toHaveBeenLastCalledWith(null);
  await runtime.save({ ...settings, shortcut: undefined });
  expect(runtime.snapshot().hiddenByShortcut).toBe(false);
  expect(vi.getTimerCount()).toBe(0);
  stop();
});
