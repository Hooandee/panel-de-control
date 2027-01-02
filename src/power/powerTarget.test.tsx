// @vitest-environment happy-dom
import { act, renderHook } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

const mocks = vi.hoisted(() => ({ state: null as any, reads: 0, edits: [] as unknown[][] }));
vi.mock("@decky/api", () => ({
  callable: (route: string) => async (...args: unknown[]) => {
    if (route === "get_power_tabs") mocks.reads += 1;
    else mocks.edits.push([route, ...args]);
    return mocks.state;
  },
  addEventListener: () => {}, removeEventListener: () => {},
}));
vi.mock("../tdp/useRunningGame", () => ({ useRunningGame: () => null }));

import { useDelayedWrites } from "./delayedWrites";
import { acceptPowerTabs, holdPowerTab, pickPowerTab, resetPowerTarget, usePowerTarget, watchPowerTarget } from "./powerTarget";
import { inTab } from "./tabsApi";
import { tabsState } from "./testState";

const settle = () => act(async () => { await vi.advanceTimersByTimeAsync(0); });

describe("power target", () => {
  beforeEach(() => { vi.useFakeTimers(); resetPowerTarget(); mocks.state = tabsState(); mocks.reads = 0; mocks.edits = []; });
  afterEach(() => vi.useRealTimers());

  it("follows the tab in use until one is picked", async () => {
    const { result, unmount } = renderHook(usePowerTarget);
    await settle();
    expect(result.current.tab).toBe("battery");
    act(() => acceptPowerTabs(tabsState({ ruling: "charger" })));
    expect(result.current.tab).toBe("charger");
    act(() => pickPowerTab("battery"));
    expect(result.current.inUse).toBe(false);
    act(() => acceptPowerTabs(tabsState({ ruling: "low_battery" })));
    expect(result.current.tab).toBe("battery");
    unmount();
  });

  it("keeps the tab still while something in it is being changed", async () => {
    const { result, unmount } = renderHook(usePowerTarget);
    await settle();
    act(() => { holdPowerTab(); acceptPowerTabs(tabsState({ ruling: "charger" })); });
    expect(result.current.tab).toBe("battery");
    await act(async () => { await vi.advanceTimersByTimeAsync(1600); });
    expect(result.current.tab).toBe("charger");
    unmount();
  });

  it("asks nothing on its own while the panel is closed, and forgets the picked tab", async () => {
    const stop = watchPowerTarget(() => {});
    const { result, unmount } = renderHook(usePowerTarget);
    await settle();
    act(() => pickPowerTab("charger"));
    unmount();
    await settle();
    const reads = mocks.reads;
    await vi.advanceTimersByTimeAsync(30_000);
    expect(mocks.reads).toBe(reads);
    const again = renderHook(usePowerTarget);
    expect(again.result.current.tab).toBe("battery");
    again.unmount();
    stop();
    expect(result.current.tab).toBe("charger");
  });

  it("sends an edit to the tab it was made in", async () => {
    const direct = vi.fn(async (_watts: number) => ({}));
    await inTab("charger", "set_tdp_watts", direct)(20);
    expect(direct).not.toHaveBeenCalled();
    expect(mocks.edits).toEqual([["edit_power_tab", "charger", "set_tdp_watts", [20]]]);
    await inTab(null, "set_tdp_watts", direct)(20);
    expect(direct).toHaveBeenCalledWith(20);
  });

  it("sends what waits when the tab changes and drops it when the game does", () => {
    const { result, rerender, unmount } = renderHook(({ appid, target }) => useDelayedWrites(appid, target), { initialProps: { appid: "1", target: "battery" } });
    const first = vi.fn(), second = vi.fn();
    result.current.schedule("a", first);
    rerender({ appid: "1", target: "charger" });
    expect(first).toHaveBeenCalledTimes(1);
    result.current.schedule("a", second);
    rerender({ appid: "2", target: "charger" });
    vi.advanceTimersByTime(500);
    expect(second).not.toHaveBeenCalled();
    unmount();
  });
});
