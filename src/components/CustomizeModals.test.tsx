// @vitest-environment happy-dom
import type { ReactElement, ReactNode } from "react";
import { act, cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { createDefaultLayout } from "../customize/layout";
import type { QamViewDescriptor } from "../qam/viewCatalog";

const state = vi.hoisted(() => ({ presentVersion: 0, emptyFans: false, monitorOnly: false, cappedTdp: false, notify: () => {} }));
vi.mock("@decky/api", () => ({ toaster: { toast: vi.fn() } }));
vi.mock("@decky/ui", () => ({
  showModal: (element: ReactElement) => render(element),
  ModalRoot: ({ children }: { children: ReactNode }) => <div role="dialog">{children}</div>,
  Focusable: ({ children, onClick, "aria-label": label }: { children: ReactNode; onClick?: () => void; "aria-label"?: string }) => (
    onClick ? <button aria-label={label} onClick={onClick}>{children}</button> : <div>{children}</div>
  ),
  ButtonItem: ({ children }: { children: ReactNode }) => <button>{children}</button>,
  TextField: () => <input />,
}));
vi.mock("../i18n", () => ({ useI18n: () => ({ t: (key: string) => key }) }));
vi.mock("../api", () => ({
  getBatteryState: async () => ({ charge_limit: { supported: false } }),
  getKioskState: async () => ({ supported: false }),
}));
vi.mock("../customize/store", () => ({ useLayout: () => layout, saveLayout: vi.fn(), resetLayout: vi.fn() }));
vi.mock("../customize/modules", () => ({ useModules: () => disabled, setModuleDisabled: vi.fn(), resetModules: vi.fn() }));
vi.mock("../customize/homePreference", () => ({ resetHomeMode: vi.fn(), updateShowHome: vi.fn() }));
vi.mock("../customize/present", async () => {
  const { useSyncExternalStore } = await import("react");
  return {
    usePresentVersion: () => useSyncExternalStore((notify) => {
      state.notify = notify;
      return () => {};
    }, () => state.presentVersion),
    getPresent: (id: string) => id === "fans" && state.emptyFans ? [] : null,
  };
});
vi.mock("../customize/viewStore", () => ({ useViews: () => views, createView: vi.fn() }));
vi.mock("../desktop/useDesktop", () => ({ useDesktopState: () => ({ state: { enabled: false } }) }));
vi.mock("../system/useDevice", () => ({
  useDevice: () => state.monitorOnly ? { ...device, monitor_only_power_fans: true, capped_ryzenadj_max_w: state.cappedTdp ? 25 : null } : device,
}));
vi.mock("../system/useAccent", () => ({ useAccent: () => ({ id: "blue" }), setAccent: vi.fn() }));
vi.mock("./FocusRoot", () => ({ FocusRoot: ({ children }: { children: ReactNode }) => <div>{children}</div> }));
vi.mock("./HomeVisibilitySetting", () => ({ HomeVisibilitySetting: () => <div>Internal navigation settings</div> }));
vi.mock("./IconPickerGrid", () => ({ IconPickerGrid: () => null }));
vi.mock("./DisableModuleModal", () => ({ openDisableModuleModal: vi.fn() }));
vi.mock("./IconAction", () => ({
  iconBtn: {},
  IconAction: ({ label, onTap }: { label: string; onTap: () => void }) => <button aria-label={label} onClick={onTap} />,
}));
vi.mock("./QamLayoutEditor", () => ({
  QamLayoutEditor: ({ catalog }: { catalog: QamViewDescriptor[] }) => (
    <div data-testid="qam-editor">{catalog.map((entry) => <div key={entry.token}>{entry.token}</div>)}</div>
  ),
}));

const layout = createDefaultLayout();
const disabled = new Set<string>();
const device = { key: "steam_deck_oled", selective_paddles: true };
const views = [{ id: "test", name: "Test view", icon: "gauge", blocks: [] }];

import { toaster } from "@decky/api";
import { setModuleDisabled } from "../customize/modules";
import { openCustomizeModal } from "./CustomizeModal";
import { openQamCustomizeModal } from "./QamCustomizeModal";
import { openViewEditorModal } from "./ViewEditor";

afterEach(() => { cleanup(); disabled.clear(); state.emptyFans = false; state.monitorOnly = false; state.cappedTdp = false; state.presentVersion = 0; });

describe("customization destinations", () => {
  it("keeps QAM entries separate from internal navigation and appearance", () => {
    openQamCustomizeModal();
    expect(screen.getByText("settings.qamShortcut")).toBeTruthy();
    expect(screen.getByTestId("qam-editor")).toBeTruthy();
    expect(screen.queryByText("Internal navigation settings")).toBeNull();
    expect(screen.queryByText("customize.appearance")).toBeNull();
    expect(screen.queryByText("customize.reset")).toBeNull();
    expect(screen.getByText("pdc:section:mandos")).toBeTruthy();
  });

  it("keeps the interface editor focused on internal settings", () => {
    openCustomizeModal();
    expect(screen.getByText("Internal navigation settings")).toBeTruthy();
    expect(screen.getByText("customize.appearance")).toBeTruthy();
    expect(screen.getByText("customize.reset")).toBeTruthy();
    expect(screen.queryByTestId("qam-editor")).toBeNull();
  });

  it("keeps power and RPM visible without offering hardware controls in monitor-only mode", () => {
    state.monitorOnly = true;
    disabled.add("power");
    openCustomizeModal();

    const power = screen.getByText("nav.power").closest("button")!;
    const powerActions = within(power.parentElement!);
    expect(powerActions.queryByRole("button", { name: "customize.enable" })).toBeNull();
    expect(powerActions.queryByRole("button", { name: "customize.disable" })).toBeNull();
    fireEvent.click(power);
    expect(screen.getByText("steam.performance.title")).toBeTruthy();
    expect(screen.queryByText("tdp.auto.title")).toBeNull();

    const fans = screen.getByText("nav.fans").closest("button")!;
    expect(within(fans.parentElement!).getByRole("button", { name: "customize.disable" })).toBeTruthy();
    fireEvent.click(fans);
    expect(screen.getByText("customize.block.fanRpm")).toBeTruthy();
    expect(screen.queryByText("fans.curve.title")).toBeNull();
  });

  it("blocks learning when fans are disabled on a monitor-only device with power enabled in preferences", () => {
    state.monitorOnly = true;
    disabled.add("fans");
    openCustomizeModal();
    expect(screen.getByText("customize.module.learning.blocked")).toBeTruthy();
  });

  it("keeps the module controls when the backend does not report monitor-only mode", () => {
    openCustomizeModal();

    const power = screen.getByText("nav.power").closest("button")!;
    expect(within(power.parentElement!).getByRole("button", { name: "customize.disable" })).toBeTruthy();

    fireEvent.click(screen.getByText("nav.fans"));
    const curve = screen.getByText("fans.curve.title");
    expect(within(curve.parentElement!).getByRole("button", { name: "customize.disable" })).toBeTruthy();
  });

  it("offers monitoring blocks in a custom view on a monitor-only device", () => {
    state.monitorOnly = true;
    openViewEditorModal("test");

    expect(screen.getByText("customize.block.fanRpm")).toBeTruthy();
    expect(screen.getByText("customize.block.tdp")).toBeTruthy();
    expect(screen.queryByText("fans.curve.title")).toBeNull();
    expect(screen.queryByText("tdp.auto.title")).toBeNull();
    expect(screen.queryByText("customize.block.tdpWatts")).toBeNull();
    expect(screen.queryByText("gpu.clock.title")).toBeNull();
  });

  it.each([false, true])("shows the capped TDP master switch with power disabled=%s", (powerDisabled) => {
    state.monitorOnly = true;
    state.cappedTdp = true;
    disabled.add("fans");
    if (powerDisabled) disabled.add("power");
    openCustomizeModal();

    const power = screen.getByText("nav.power").closest("button")!;
    expect(within(power.parentElement!).getByRole("button", {
      name: powerDisabled ? "customize.enable" : "customize.disable",
    })).toBeTruthy();
    expect(Boolean(screen.queryByText("customize.module.learning.blocked"))).toBe(powerDisabled);
    if (!powerDisabled) {
      fireEvent.click(power);
      expect(screen.getByText("tdp.auto.title")).toBeTruthy();
    }
  });

  it("reports when the backend refuses to re-enable capped TDP in Customize", async () => {
    state.monitorOnly = true;
    state.cappedTdp = true;
    disabled.add("power");
    vi.mocked(setModuleDisabled).mockResolvedValueOnce(false);
    openCustomizeModal();

    const power = screen.getByText("nav.power").closest("button")!;
    const enable = within(power.parentElement!).getByRole("button", { name: "customize.enable" });
    await act(async () => { fireEvent.click(enable); });

    expect(setModuleDisabled).toHaveBeenCalledWith("power", false);
    expect(toaster.toast).toHaveBeenCalledWith({
      title: "settings.tdpcontrol",
      body: "tdp.monitor.reactivateFailed",
    });
  });

  it("offers capped TDP controls while keeping unsupported controls out of custom views", () => {
    state.monitorOnly = true;
    state.cappedTdp = true;
    disabled.add("power");
    openViewEditorModal("test");

    expect(screen.getByText("customize.block.tdpWatts")).toBeTruthy();
    expect(screen.getByText("tdp.auto.title")).toBeTruthy();
    expect(screen.getByText("customize.block.fanRpm")).toBeTruthy();
    expect(screen.queryByText("fans.curve.title")).toBeNull();
    expect(screen.queryByText("gpu.clock.title")).toBeNull();
  });

  it("refreshes QAM availability when the reported blocks change", () => {
    openQamCustomizeModal();
    expect(screen.getByText("pdc:section:fans")).toBeTruthy();
    act(() => {
      state.emptyFans = true;
      state.presentVersion++;
      state.notify();
    });
    expect(screen.queryByText("pdc:section:fans")).toBeNull();
  });
});
