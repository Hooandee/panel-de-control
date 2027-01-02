// @vitest-environment happy-dom
import { act, cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { type FC, type ReactNode, useEffect } from "react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

const mocks = vi.hoisted(() => ({ state: null as any, calls: [] as unknown[][], game: null as any, mounted: vi.fn() }));
vi.mock("@decky/api", () => ({
  callable: (route: string) => async (...args: unknown[]) => { mocks.calls.push([route, ...args]); return mocks.state; },
  addEventListener: () => {}, removeEventListener: () => {},
}));
vi.mock("@decky/ui", () => ({
  Focusable: ({ children, onActivate: _a, noFocusRing: _n, ...props }: any) => <div {...props}>{children}</div>,
  ToggleField: ({ label, checked, onChange }: any) => <button aria-pressed={checked} onClick={() => onChange(!checked)}>{label}</button>,
  Router: {}, findModuleByExport: () => undefined, findModuleExport: () => undefined, findSP: () => window,
}));
vi.mock("../i18n", () => ({ useI18n: () => ({ t: (key: string, vars?: Record<string, unknown>) => vars ? `${key}(${Object.values(vars).join(",")})` : key }) }));
vi.mock("../tdp/useRunningGame", () => ({ useRunningGame: () => mocks.game }));
vi.mock("../platform/useQamSideHost", () => ({ useQamSideHost: () => ({ host: document.body, right: 10 }) }));

import type { GamePowerOwnerState } from "../api";
import { registerBlock } from "../customize/blocks";
import { PowerAwareBlocks } from "./PowerAwareBlocks";
import { PowerOrigin } from "./PowerOrigin";
import { usePowerPresence } from "./presence";
import { acceptPowerTabs, resetPowerTarget, setPowerScope } from "./powerTarget";
import { tabsState, values } from "./testState";

const Tdp: FC = () => {
  usePowerPresence("tdp", true);
  useEffect(() => { mocks.mounted(); }, []);
  return <div>tdp-block<PowerOrigin kind="tdp" /></div>;
};
const Plain: FC<{ children?: ReactNode }> = () => <div>plain-block</div>;
registerBlock("tdp", { sectionId: "power", Component: Tdp });
registerBlock("gpu", { sectionId: "power", Component: () => null });
registerBlock("eco", { sectionId: "system", Component: Plain });
registerBlock("steamPerformance", { sectionId: "power", Component: Plain });

const HADES = { appid: "7", liveAppid: 7, name: "Hades" };
const tab = (id: string) => document.querySelector<HTMLElement>(`[data-power-tab="${id}"]`)!;
const frame = () => document.querySelector("[data-power-frame]")?.getAttribute("data-power-frame");
const show = async (ids: string[]) => {
  render(<PowerAwareBlocks ids={ids} />);
  await act(async () => { await Promise.resolve(); });
};

describe("PowerAwareBlocks", () => {
  beforeEach(() => { resetPowerTarget(); mocks.game = null; mocks.calls = []; mocks.mounted.mockReset(); mocks.state = tabsState(); });
  afterEach(cleanup);

  it("frames only what changes with the charger, in the tab in use, without mounting it twice", async () => {
    await show(["tdp", "eco"]);
    expect(frame()).toBe("battery");
    expect(tab("battery").textContent).toContain("power.inUse");
    expect(tab("charger").textContent).toContain("25 W");
    expect(document.querySelector("[data-power-frame]")!.contains(screen.getByText("plain-block"))).toBe(false);
    fireEvent.click(tab("charger"));
    expect(frame()).toBe("charger");
    expect(screen.getByRole("status").textContent).toContain("power.when.charger");
    expect(mocks.mounted).toHaveBeenCalledTimes(1);
  });

  it("shows no tabs without a battery", async () => {
    mocks.state = tabsState({ has_battery: false, ruling: "charger" });
    await show(["tdp"]);
    expect(tab("battery")).toBeNull();
    expect(frame()).toBeUndefined();
    expect(screen.getByText("tdp-block")).toBeTruthy();
  });

  it("shows no tabs when the machine has none of those controls", async () => {
    await show(["gpu", "eco"]);
    expect(tab("battery")).toBeNull();
  });

  it("offers only the switch while low battery is off", async () => {
    mocks.state = tabsState({ event: { everyone: { enabled: false, threshold: 50 }, game: null } });
    await show(["tdp"]);
    fireEvent.click(tab("low_battery"));
    expect(screen.queryByText("tdp-block")).toBeNull();
    fireEvent.click(screen.getByText("power.event.title(50)"));
    await waitFor(() => expect(mocks.calls).toContainEqual(["set_power_event", true, 50, "global", null]));
    fireEvent.click(tab("battery"));
    expect(screen.getByText("tdp-block")).toBeTruthy();
  });

  it("moves the low battery level by steps and for the chosen game", async () => {
    mocks.game = HADES;
    mocks.state = tabsState({ appid: "7", name: "Hades" }, { battery: values(12, { tdp: { ...values(12).tdp, game: true } }) });
    await show(["tdp"]);
    fireEvent.click(tab("low_battery"));
    for (let press = 0; press < 2; press += 1) {
      await act(async () => { fireEvent.click(screen.getByLabelText("power.event.lower")); });
    }
    expect(screen.getByText("40 %")).toBeTruthy();
    await waitFor(() => expect(mocks.calls).toContainEqual(["set_power_event", true, 40, "game", "7"]));
    expect(mocks.calls.filter(([route]) => route === "set_power_event")).toHaveLength(1);
  });

  it("opens on the game when it has its own values and can give one back", async () => {
    mocks.game = HADES;
    mocks.state = tabsState({ appid: "7", name: "Hades" }, { battery: values(12, { tdp: { ...values(12).tdp, game: true } }) });
    await show(["tdp"]);
    expect(screen.getByLabelText("power.scope.label.game(Hades)")).toBeTruthy();
    expect(document.querySelector("[data-power-origin]")!.textContent).toContain("power.origin.game(Hades)");
    await act(async () => { fireEvent.click(screen.getByText("power.origin.useAll")); });
    expect(mocks.calls).toContainEqual(["follow_power_tab", "battery", "tdp", "game", "7", false]);
    fireEvent.click(screen.getByLabelText("power.scope.label.game(Hades)"));
    expect(document.querySelector("[data-power-origin]")!.textContent).toBe("power.origin.hasOwn(Hades)");
  });

  it("says when Steam's own profile is what the game uses", () => {
    mocks.game = HADES;
    acceptPowerTabs(tabsState({ appid: "7", name: "Hades" }));
    setPowerScope("7", "game");
    const owner = { context_appid: "7", revision: 1, supported: true, owner: "steam" } as GamePowerOwnerState;
    const { rerender } = render(<PowerOrigin kind="gpu" owner={owner} />);
    expect(screen.getByText("steam.performance.profile.game")).toBeTruthy();
    rerender(<PowerOrigin kind="gpu" owner={{ ...owner, owner: "pdc" }} />);
    expect(screen.queryByText("steam.performance.profile.game")).toBeNull();
  });

  it("keeps the choice of game next to Steam's own card", async () => {
    mocks.game = HADES;
    mocks.state = tabsState({ appid: "7", name: "Hades" });
    await show(["steamPerformance"]);
    expect(screen.getByLabelText("power.scope.label.all(Hades)")).toBeTruthy();
    expect(tab("battery")).toBeNull();
  });
});
