// @vitest-environment happy-dom
import { HTMLAttributes, ReactNode } from "react";
import { act, cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

const mocks = vi.hoisted(() => ({
  openReportModal: vi.fn(),
  setModel: vi.fn(),
  setEnabled: vi.fn(),
  resolveConflict: vi.fn(),
  ensureFullHudVisible: vi.fn(async () => ({ master_enabled: true, last_activation: { outcome: "confirmed" } })),
  rememberHiddenLevel: vi.fn(),
  ensureHudHidden: vi.fn(async () => ({ master_enabled: false })),
  reset: vi.fn(),
  showModal: vi.fn(),
  hudEnabled: false,
  steamMasterEnabled: true as boolean | null,
  uniformTextSize: false,
  unavailable: [] as string[],
  conflict: null as null | {
    path: string;
    expectedHash: string | null;
    actualHash: string | null;
  },
}));

vi.mock("@decky/api", () => ({ callable: () => () => Promise.resolve([]) }));
vi.mock("@decky/ui", () => ({
  ButtonItem: ({ children, onClick }: { children?: ReactNode; onClick?: () => void }) => <button onClick={onClick}>{children}</button>,
  Focusable: ({
    children,
    onActivate,
    onClick,
    ...props
  }: {
    children?: ReactNode;
    onActivate?: () => void;
  } & HTMLAttributes<HTMLDivElement>) => (
    <div
      {...props}
      data-testid="focusable"
      onClick={(event) => {
        onActivate?.();
        onClick?.(event);
      }}
    >
      {children}
    </div>
  ),
  NavEntryPositionPreferences: { MAINTAIN_X: 2 },
  DialogButton: ({ children, onClick }: { children?: ReactNode; onClick?: () => void }) => <button onClick={onClick}>{children}</button>,
  PanelSectionRow: ({ children }: { children: ReactNode }) => (
    <div data-panel-section-row>{children}</div>
  ),
  ToggleField: ({
    label,
    checked,
    onChange,
  }: {
    label: string;
    checked: boolean;
    onChange: (checked: boolean) => void;
  }) => <button onClick={() => onChange(!checked)}>{label}</button>,
  TextField: ({ label }: { label: string }) => <div>{label}</div>,
  SliderField: ({ onChange }: { onChange: (value: number) => void }) => (
    <button data-testid="slider" onClick={() => onChange(150)}>slider</button>
  ),
  Spinner: () => <span>spinner</span>,
  showModal: vi.fn(),
}));

vi.mock("../i18n", () => ({
  useI18n: () => ({ t: (key: string) => `copy:${key}` }),
}));

vi.mock("../mangohud/useHud", async () => {
  const { DEFAULT_MODEL } = await vi.importActual<typeof import("../mangohud/model")>(
    "../mangohud/model",
  );
  return {
    useHud: () => ({
      state: {
        capability: "ready",
        applyStatus: mocks.conflict ? "conflict" : "reload_requested",
        conflict: mocks.conflict,
        model: {
          ...DEFAULT_MODEL,
          enabled: mocks.hudEnabled,
          noSmallFont: mocks.uniformTextSize,
          fontSizeSecondary: mocks.uniformTextSize
            ? DEFAULT_MODEL.fontSize
            : DEFAULT_MODEL.fontSizeSecondary,
          items: [
            { kind: "metric", id: "fps" },
            { kind: "metric", id: "ram" },
            { kind: "metric", id: "battery" },
            { kind: "metric", id: "battery_watt" },
            { kind: "separator", id: "separator-test" },
            { kind: "spacer", id: "spacer-test", size: "small" },
          ],
        },
        values: {},
        unavailableMetrics: mocks.unavailable,
        appid: null,
        followsGlobal: true,
        hasGameProfile: false,
      },
      scope: "global",
      game: null,
      onScope: vi.fn(),
      setModel: mocks.setModel,
      setEnabled: mocks.setEnabled,
      reload: vi.fn(),
      reloadStatus: "idle",
      saveStatus: "idle",
      reset: mocks.reset,
      resolveConflict: mocks.resolveConflict,
    }),
    useHudValues: () => ({}),
  };
});

vi.mock("../system/pdcStorage", () => ({ readString: () => null, writeString: vi.fn(), removeString: vi.fn() }));

vi.mock("../system/collapseState", () => ({
  isCollapsed: () => true,
  setCollapsed: vi.fn(),
}));

vi.mock("../mangohud/steamOverlay", () => ({
  steamOverlay: {
    diagnostics: () => ({ master_enabled: mocks.steamMasterEnabled, raw_level: mocks.steamMasterEnabled ? 2 : 0 }),
    rememberHiddenLevel: mocks.rememberHiddenLevel,
    ensureFullHudVisible: mocks.ensureFullHudVisible,
    ensureHudHidden: mocks.ensureHudHidden,
  },
}));

vi.mock("../components/HudPreview", () => ({
  HudPreview: () => <div>preview</div>,
}));

vi.mock("../components/ColorPicker", () => ({
  ColorPicker: ({ label }: { label: string }) => <span>{label}</span>,
}));

vi.mock("../navigation/showModal", () => ({ showModal: mocks.showModal }));
vi.mock("../components/ReportModal", () => ({ openReportModal: mocks.openReportModal }));

vi.mock("../components/ConfirmDialog", () => ({
  ConfirmDialog: () => <div>confirm</div>,
}));

vi.mock("../platform/overGameComposition", () => ({ canDrawOverGames: () => true }));
vi.mock("../hud/ui/editor/openHudEditor", () => ({ openHudEditor: vi.fn() }));

import { HudSection } from "./HudSection";
import { DEFAULT_MODEL } from "../mangohud/model";
import { HudRuntime } from "../hud/steam/runtime";
import { HudStream } from "../hud/steam/stream";
import { setHudRuntime } from "../hud/ui/useHudRuntime";
import type { HudSettings } from "../hud/core/types";

function customHud(mode: HudSettings["mode"], enabled = false, recordPad?: (action: string) => Promise<string | null>, onPadPreview?: (cb: (chord: string) => void) => () => void) {
  const settings: HudSettings = { version: 1, enabled, mode, active: "gallery:cristal", rateHz: 2, layouts: {} };
  const save = vi.fn(async (next: HudSettings) => next);
  const runtime = new HudRuntime({
    gameSessions: { current: () => null, subscribe: () => () => undefined },
    stream: new HudStream({ listen: () => () => undefined, watch: async () => true }),
    rpc: { recordPad, onPadPreview, getState: async () => ({ settings, capabilities: {}, fpsSource: "gamescope" }), save },
  });
  runtime.adopt({ settings, capabilities: {}, fpsSource: "gamescope" });
  setHudRuntime(runtime);
  return save;
}

describe("HudSection mode", () => {
  afterEach(() => {
    cleanup();
    setHudRuntime(null);
    vi.clearAllMocks();
    mocks.hudEnabled = false;
    mocks.steamMasterEnabled = true;
  });

  it("puts the master toggle first and the v2 switch right below it", () => {
    customHud("v2");
    render(<HudSection />);
    const labels = screen.getAllByRole("button").map((button) => button.textContent);
    expect(labels.indexOf("copy:hud.show")).toBe(0);
    expect(labels.indexOf("copy:hud2.switch")).toBe(1);
    expect(screen.queryByText("copy:hud.metric.fps")).toBeNull();
  });

  it("records a shortcut only on request, preserves the design and lets the user clear it", async () => {
    const save = customHud("v2", true);
    const panel = render(<HudSection />);
    const actions = screen.getAllByRole("button");
    expect(actions[actions.length - 1]).toBe(screen.getByRole("button", { name: "copy:hud2.shortcut.record" }));
    const chord = { code: "KeyH", key: "h", ctrlKey: true, shiftKey: true };
    fireEvent.keyDown(window, chord);
    expect(save).not.toHaveBeenCalled();
    fireEvent.click(screen.getByText("copy:hud2.shortcut.record"));
    fireEvent.keyDown(window, { code: "ControlLeft", ctrlKey: true });
    expect(screen.getByText("Ctrl")).toBeTruthy();
    expect(save).not.toHaveBeenCalled();
    fireEvent.keyDown(window, chord);
    expect(screen.getByText("Ctrl + Shift + H")).toBeTruthy();
    expect(save).not.toHaveBeenCalled();
    await act(async () => { fireEvent.keyUp(window, chord); });
    expect(save).toHaveBeenCalledWith(expect.objectContaining({ shortcut: "Ctrl+Shift+H", active: "gallery:cristal", enabled: true }));
    expect(screen.getByText("Ctrl + Shift + H")).toBeTruthy();
    fireEvent.click(screen.getByText("Ctrl + Shift + H"));
    await act(async () => { fireEvent.keyDown(window, { code: "Escape" }); });
    expect(save).toHaveBeenCalledTimes(1);
    await act(async () => { fireEvent.click(screen.getByLabelText("copy:hud2.shortcut.clear")); });
    expect(save).toHaveBeenLastCalledWith(expect.objectContaining({ shortcut: undefined, active: "gallery:cristal" }));
    fireEvent.click(screen.getByText("copy:hud2.shortcut.record"));
    panel.unmount();
    fireEvent.keyDown(window, chord);
    expect(save).toHaveBeenCalledTimes(2);
  });

  it("records rear buttons without navigating, and ignores a late result after cancel", async () => {
    let release!: (value: string) => void;
    const record = vi.fn((action: string) => action === "start"
      ? new Promise<string>((resolve) => { release = resolve; })
      : Promise.resolve(action === "keyboard" ? "busy" : null));
    let preview!: (chord: string) => void;
    const stop = vi.fn();
    const save = customHud("v2", true, record, (cb) => { preview = cb; return stop; });
    render(<HudSection />);
    fireEvent.click(screen.getByText("copy:hud2.shortcut.record"));
    expect(screen.getByText("copy:hud2.shortcut.listening")).toBeTruthy();
    act(() => preview("Pad:L4"));
    expect(screen.getByText("L4")).toBeTruthy();
    act(() => preview("Pad:L4+R4"));
    expect(screen.getByText("L4 + R4")).toBeTruthy();
    expect(save).not.toHaveBeenCalled();
    const button = new CustomEvent("vgp_onbuttondown", { bubbles: true, cancelable: true });
    expect(document.dispatchEvent(button)).toBe(false);
    fireEvent.keyDown(window, { code: "ControlLeft", ctrlKey: true });
    fireEvent.keyDown(window, { code: "KeyH" });
    await act(async () => { fireEvent.keyUp(window, { code: "KeyH" }); });
    expect(screen.getByText("L4 + R4")).toBeTruthy();
    expect(save).not.toHaveBeenCalled();
    await act(async () => { release("Pad:L4+R4"); });
    expect(screen.getByText("L4 + R4")).toBeTruthy();
    expect(save).toHaveBeenCalledWith(expect.objectContaining({ shortcut: "Pad:L4+R4", enabled: true }));
    expect(record).toHaveBeenLastCalledWith("stop");
    expect(stop).toHaveBeenCalledOnce();
    expect(screen.getByText("copy:hud2.shortcut.saved")).toBeTruthy();
    fireEvent.click(screen.getByText("L4 + R4"));
    act(() => preview("Pad:A"));
    await act(async () => { fireEvent.keyDown(window, { code: "Escape" }); });
    await act(async () => { release("Pad:A"); });
    expect(save).toHaveBeenCalledTimes(1);
    expect(document.dispatchEvent(new CustomEvent("vgp_onbuttondown", { cancelable: true }))).toBe(true);
  });

  it("allows a long B to cancel and releases navigation if no pad is available", async () => {
    vi.useFakeTimers();
    try {
      const record = vi.fn(async (_action: string): Promise<string | null> => null);
      let preview!: (value: string) => void;
      const save = customHud("v2", true, record, (cb) => { preview = cb; return () => {}; });
      render(<HudSection />);
      fireEvent.click(screen.getByText("copy:hud2.shortcut.record"));
      document.dispatchEvent(new CustomEvent("vgp_onbuttondown", { detail: { button: 2 } }));
      await act(async () => { await vi.advanceTimersByTimeAsync(1300); });
      expect(record).toHaveBeenLastCalledWith("stop");
      expect(save).not.toHaveBeenCalled();
      let disconnect!: (result: string) => void;
      record.mockReturnValueOnce(new Promise((resolve) => { disconnect = resolve; }));
      fireEvent.click(screen.getByText("copy:hud2.shortcut.record"));
      act(() => preview("Pad:L4"));
      await act(async () => { disconnect("unavailable"); });
      expect(screen.queryByText("L4")).toBeNull();
      expect(screen.getByText("copy:hud2.shortcut.noPad")).toBeTruthy();
      expect(document.dispatchEvent(new CustomEvent("vgp_onbuttondown", { cancelable: true }))).toBe(true);
      fireEvent.keyDown(window, { code: "F10" });
      await act(async () => { fireEvent.keyUp(window, { code: "F10" }); });
      expect(save).toHaveBeenCalledWith(expect.objectContaining({ shortcut: "F10" }));
    } finally {
      vi.useRealTimers();
    }
  });

  it("does not turn AltGr into an unmodified key", async () => {
    const save = customHud("v2", true);
    render(<HudSection />);
    fireEvent.click(screen.getByText("copy:hud2.shortcut.record"));
    const event = new KeyboardEvent("keydown", { code: "KeyH" });
    Object.defineProperty(event, "getModifierState", { value: (key: string) => key === "AltGraph" });
    fireEvent(window, event);
    await act(async () => { fireEvent.keyUp(window, { code: "KeyH" }); });
    expect(save).toHaveBeenCalledWith(expect.objectContaining({ shortcut: "Alt+H" }));
  });

  it("opens a report with the HUD already picked, in either mode", () => {
    for (const mode of ["v2", "classic"] as const) {
      mocks.openReportModal.mockClear();
      customHud(mode);
      const { unmount } = render(<HudSection />);
      fireEvent.click(screen.getByRole("button", { name: "copy:hud2.report" }));
      expect(mocks.openReportModal).toHaveBeenCalledWith(["hud"]);
      unmount();
    }
  });

  it("keeps the classic editor in classic mode", () => {
    customHud("classic");
    render(<HudSection />);
    expect(screen.getByText("copy:hud.metric.fps")).toBeTruthy();
    expect(screen.getByText("copy:hud2.switch")).toBeTruthy();
  });

  it("hides the classic HUD in Steam and carries the master over when v2 is switched on", async () => {
    mocks.hudEnabled = true;
    const save = customHud("classic");
    render(<HudSection />);
    await act(async () => fireEvent.click(screen.getByText("copy:hud2.switch")));
    expect(mocks.ensureHudHidden).toHaveBeenCalledOnce();
    expect(save).toHaveBeenCalledWith(expect.objectContaining({ mode: "v2", enabled: true }));
  });

  it("switches back to the classic HUD with the master of v2 and restores Steam's level", async () => {
    mocks.hudEnabled = false;
    const save = customHud("v2", true);
    render(<HudSection />);
    await act(async () => fireEvent.click(screen.getByText("copy:hud2.switch")));
    expect(mocks.setEnabled).toHaveBeenCalledWith(true);
    expect(save).toHaveBeenCalledWith(expect.objectContaining({ mode: "classic", enabled: true }));
    expect(mocks.ensureFullHudVisible).toHaveBeenCalledOnce();
  });

  it("master off in v2 turns off only v2 and leaves Steam's level alone", async () => {
    const save = customHud("v2", true);
    render(<HudSection />);
    await act(async () => fireEvent.click(screen.getByText("copy:hud.show")));
    expect(save).toHaveBeenCalledWith(expect.objectContaining({ mode: "v2", enabled: false }));
    expect(mocks.ensureHudHidden).not.toHaveBeenCalled();
    expect(mocks.ensureFullHudVisible).not.toHaveBeenCalled();
  });

  it("master off in classic hides Steam's overlay and does not touch v2", async () => {
    mocks.hudEnabled = true;
    const save = customHud("classic", true);
    render(<HudSection />);
    await act(async () => fireEvent.click(screen.getByText("copy:hud.show")));
    expect(mocks.setEnabled).toHaveBeenCalledWith(false);
    expect(mocks.ensureHudHidden).toHaveBeenCalledOnce();
    expect(save).not.toHaveBeenCalled();
  });

  it("shows an error with a retry above the classic controls when the state cannot load", async () => {
    const getState = vi.fn()
      .mockRejectedValueOnce(new Error("offline"))
      .mockResolvedValueOnce({ settings: { version: 1, enabled: false, mode: "v2", active: "gallery:cristal", rateHz: 2, layouts: {} }, capabilities: {}, fpsSource: "gamescope" });
    const runtime = new HudRuntime({
      gameSessions: { current: () => null, subscribe: () => () => undefined },
      stream: new HudStream({ listen: () => () => undefined, watch: async () => true }),
      rpc: { getState, save: async (next) => next },
    });
    setHudRuntime(runtime);
    vi.spyOn(console, "warn").mockImplementation(() => undefined);
    await runtime.reload();
    render(<HudSection />);
    expect(screen.getByText("copy:hud2.loadError")).toBeTruthy();
    expect(screen.getByText("copy:hud.metric.fps")).toBeTruthy();
    await act(async () => fireEvent.click(screen.getByText("copy:hud2.retry")));
    expect(getState).toHaveBeenCalledTimes(2);
    expect(screen.queryByText("copy:hud2.loadError")).toBeNull();
    expect(screen.getByText("copy:hud2.switch")).toBeTruthy();
  });
});

describe("HudSection QAM composition", () => {
  afterEach(() => {
    cleanup();
    vi.useRealTimers();
    vi.clearAllMocks();
    mocks.conflict = null;
    mocks.unavailable = [];
    mocks.hudEnabled = false;
    mocks.steamMasterEnabled = true;
    mocks.uniformTextSize = false;
  });

  it("uses one bounded stack and only exposes editors on configurable rows", () => {
    render(<HudSection />);

    expect(screen.getAllByTestId("hud-stack")).toHaveLength(1);
    expect(document.querySelectorAll("[data-panel-section-row]")).toHaveLength(2);
    expect(screen.getByText("copy:hud.metric.fps").closest("[aria-expanded]")).not.toBeNull();
    expect(screen.getByText("copy:hud.metric.ram").closest("[aria-expanded]")).toBeNull();
    expect(screen.getByText("copy:hud.elem.separator").closest("[aria-expanded]")).toBeNull();
    expect(
      screen
        .getByText("copy:hud.elem.spacer · copy:hud.spacer.small")
        .closest("[aria-expanded]"),
    ).not.toBeNull();
  });

  it("labels the HUD as experimental before the preview", () => {
    render(<HudSection />);

    const badge = screen.getByText("copy:hud.experimental.badge");
    const preview = screen.getByText("preview");
    const position = badge.compareDocumentPosition(preview);

    expect(position & Node.DOCUMENT_POSITION_FOLLOWING).not.toBe(0);
    expect(badge.getAttribute("data-pdc-experimental-badge")).toBe("true");
    expect(badge.style.borderRadius).toBe("999px");
    expect(badge.style.whiteSpace).toBe("nowrap");
    expect(badge.style.boxShadow).not.toBe("");
  });

  it("keeps reading Steam's overlay setting until Steam has loaded it", () => {
    vi.useFakeTimers();
    mocks.hudEnabled = true;
    mocks.steamMasterEnabled = null;
    render(<HudSection />);
    expect(screen.getByText("copy:hud.steam.unavailable")).toBeTruthy();

    mocks.steamMasterEnabled = false;
    act(() => {
      vi.advanceTimersByTime(1_000);
    });

    expect(screen.queryByText("copy:hud.steam.unavailable")).toBeNull();
    expect(screen.getByText("copy:hud.steam.hidden")).toBeTruthy();
  });

  it("activates Steam when the user enables the HUD", () => {
    render(<HudSection />);

    fireEvent.click(screen.getByText("copy:hud.show"));

    expect(mocks.setEnabled).toHaveBeenCalledWith(true);
    expect(mocks.ensureFullHudVisible).toHaveBeenCalledOnce();
  });

  it("hides Steam's HUD when the user disables the HUD", () => {
    mocks.hudEnabled = true;
    render(<HudSection />);

    fireEvent.click(screen.getByText("copy:hud.show"));

    expect(mocks.setEnabled).toHaveBeenCalledWith(false);
    expect(mocks.ensureHudHidden).toHaveBeenCalledOnce();
    expect(mocks.ensureFullHudVisible).not.toHaveBeenCalled();
  });

  it("hides Steam's HUD when a reset switches the HUD off", () => {
    mocks.hudEnabled = true;
    render(<HudSection />);

    const resetButtons = screen.getAllByText("copy:hud.reset");
    fireEvent.click(resetButtons[resetButtons.length - 1]);
    const calls = mocks.showModal.mock.calls;
    const dialog = calls[calls.length - 1][0] as { props: { onConfirm: () => void } };
    dialog.props.onConfirm();

    expect(mocks.reset).toHaveBeenCalledOnce();
    expect(mocks.ensureHudHidden).not.toHaveBeenCalled();
    const onApplied = mocks.reset.mock.calls[0][0] as (remote: { model: { enabled: boolean } }) => void;
    onApplied({ model: { enabled: false } });
    expect(mocks.ensureHudHidden).toHaveBeenCalledOnce();
  });

  it("offers recovery when PdC is enabled but Steam is hidden", () => {
    mocks.hudEnabled = true;
    mocks.steamMasterEnabled = false;
    render(<HudSection />);

    expect(screen.getByText("copy:hud.steam.hidden")).toBeTruthy();
    fireEvent.click(screen.getByText("copy:hud.steam.activate"));

    expect(mocks.ensureFullHudVisible).toHaveBeenCalledOnce();
  });

  it("offers explicit choices when external MangoHud configuration changed", () => {
    mocks.conflict = {
      path: ".config/MangoHud/presets.conf",
      expectedHash: "expected",
      actualHash: "actual",
    };
    render(<HudSection />);

    expect(screen.getByText("copy:hud.conflict.title")).toBeTruthy();
    fireEvent.click(screen.getByText("copy:hud.conflict.keepExternal"));
    fireEvent.click(screen.getByText("copy:hud.conflict.usePdc"));

    expect(mocks.resolveConflict).toHaveBeenNthCalledWith(1, "keep_external");
    expect(mocks.resolveConflict).toHaveBeenNthCalledWith(2, "use_pdc");
  });

  it("keeps the add trigger mounted while the picker opens", () => {
    render(<HudSection />);

    const trigger = screen.getByText("copy:hud.add").closest("[data-testid='focusable']");
    expect(trigger).not.toBeNull();

    fireEvent.click(trigger!);

    expect(screen.getByText("copy:hud.close").closest("[data-testid='focusable']")).toBe(trigger);
  });

  it("renders battery metrics as one bounded checkbox group", () => {
    render(<HudSection />);

    fireEvent.click(
      screen.getByText("copy:hud.group.battery").closest("[data-testid='focusable']")!,
    );

    const required = screen
      .getByText("copy:hud.block.base.battery")
      .closest("[data-hud-required-metric]");
    const metrics = screen.getByRole("group", { name: "copy:hud.block.metrics" });
    const optional = screen
      .getByText("copy:hud.metric.battery_watt")
      .closest("[data-testid='focusable']");
    expect(required?.getAttribute("aria-checked")).toBe("true");
    expect(required?.getAttribute("aria-disabled")).toBe("true");
    expect(screen.getByText("copy:hud.block.required")).toBeTruthy();
    expect(required?.closest("[data-testid='focusable']")).toBeNull();
    expect(optional).not.toBeNull();
    expect(optional?.getAttribute("role")).toBe("checkbox");
    expect(optional?.getAttribute("aria-checked")).toBe("true");
    expect(metrics.contains(required)).toBe(true);
    expect(metrics.contains(optional)).toBe(true);
    expect(metrics.style.width).toBe("100%");
    expect(metrics.style.minWidth).toBe("0");
    expect(metrics.style.boxSizing).toBe("border-box");

    fireEvent.click(optional!);
    expect(mocks.setModel).toHaveBeenCalledTimes(1);
  });

  it("offers only a global size and one honest uniform-size toggle", () => {
    render(<HudSection />);

    expect(screen.getByText("copy:hud.size.section")).toBeTruthy();
    expect(screen.getByText("copy:hud.size.general")).toBeTruthy();
    expect(screen.getByText("copy:hud.size.uniform")).toBeTruthy();
    expect(screen.queryByText("copy:hud.size.main")).toBeNull();
    expect(screen.queryByText("copy:hud.size.secondary")).toBeNull();
    expect(screen.queryByText("copy:hud.size.text")).toBeNull();
    expect(screen.queryByText("copy:hud.size.separateText")).toBeNull();

    const generalRow = screen
      .getByText("copy:hud.size.general")
      .closest("[data-hud-slider-row]");
    fireEvent.click(generalRow!.querySelector("[data-testid='slider']")!);
    expect(mocks.setModel).toHaveBeenCalledWith(
      expect.objectContaining({ fontScale: 1.5 }),
    );

    fireEvent.click(screen.getByText("copy:hud.size.uniform"));
    expect(mocks.setModel).toHaveBeenCalledWith(
      expect.objectContaining({
        noSmallFont: true,
        fontSizeSecondary: DEFAULT_MODEL.fontSize,
      }),
    );
  });

  it("restores MangoHud's compact typography when uniform sizing is disabled", () => {
    mocks.uniformTextSize = true;
    render(<HudSection />);

    fireEvent.click(screen.getByText("copy:hud.size.uniform"));

    expect(mocks.setModel).toHaveBeenCalledWith(
      expect.objectContaining({
        noSmallFont: false,
        fontSizeSecondary: 13,
      }),
    );
  });

  it("persists a HUD-specific language", () => {
    render(<HudSection />);

    fireEvent.click(screen.getByText("copy:hud.style").closest("[data-testid='focusable']")!);
    fireEvent.click(screen.getByText("copy:hud.locale.en").closest("[data-testid='focusable']")!);
    expect(mocks.setModel).toHaveBeenCalledWith(
      expect.objectContaining({ locale: "en" }),
    );

  });

  it("adds a metric with one complete model update", () => {
    render(<HudSection />);

    fireEvent.click(screen.getByText("copy:hud.add").closest("[data-testid='focusable']")!);
    fireEvent.click(
      screen.getByText("copy:hud.metric.time").closest("[data-testid='focusable']")!,
    );

    expect(mocks.setModel).toHaveBeenCalledTimes(1);
  });

  it("does not offer block metrics the machine cannot read", () => {
    mocks.unavailable = ["battery_watt"];
    render(<HudSection />);

    fireEvent.click(
      screen.getByText("copy:hud.group.battery").closest("[data-testid='focusable']")!,
    );
    expect(screen.getByText("copy:hud.block.base.battery")).toBeTruthy();
    expect(screen.queryByText("copy:hud.metric.battery_watt")).toBeNull();
  });
});
