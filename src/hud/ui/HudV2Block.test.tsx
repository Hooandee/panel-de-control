// @vitest-environment happy-dom
import { act, cleanup, fireEvent, render, screen } from "@testing-library/react";
import type { ReactNode } from "react";
import { afterEach, describe, expect, it, vi } from "vitest";

import type { HudSettings, HudState } from "../core/types";
import { HudRuntime } from "../steam/runtime";
import { HudStream } from "../steam/stream";
import { HudV2Block } from "./HudV2Block";

const platform = vi.hoisted(() => ({ canDraw: true, steamMaster: false as boolean | null }));

vi.mock("@decky/ui", () => ({
  Focusable: ({ children, onActivate, onClick, ...props }: { children?: ReactNode; onActivate?: () => void; onClick?: () => void }) => (
    <div {...props} onClick={() => { onActivate?.(); onClick?.(); }}>{children}</div>
  ),
  PanelSectionRow: ({ children }: { children: ReactNode }) => <div>{children}</div>,
  ToggleField: ({ label, checked, disabled, onChange }: { label: string; checked: boolean; disabled?: boolean; onChange: (v: boolean) => void }) => (
    <button disabled={disabled} aria-pressed={checked} onClick={() => onChange(!checked)}>{label}</button>
  ),
}));
vi.mock("../../i18n", () => ({ useI18n: () => ({ lang: "es", t: (key: string, vars?: Record<string, string>) => (vars ? `${key}:${Object.values(vars).join(",")}` : key) }) }));
const modal = vi.hoisted(() => ({ open: vi.fn() }));
vi.mock("../../navigation/showModal", () => ({ showModal: modal.open }));
const editor = vi.hoisted(() => ({ open: vi.fn() }));
vi.mock("./editor/route", () => ({ openHudEditor: editor.open }));
vi.mock("../../components/ConfirmDialog", () => ({ ConfirmDialog: () => null }));
vi.mock("../../platform/overGameComposition", () => ({ canDrawOverGames: () => platform.canDraw }));
const hide = vi.hoisted(() => vi.fn(async () => ({})));
const onUseClassic = vi.fn();
vi.mock("../../mangohud/steamOverlay", () => ({ steamOverlay: { diagnostics: () => ({ master_enabled: platform.steamMaster }), ensureHudHidden: hide } }));

const settings = (overrides: Partial<HudSettings> = {}): HudSettings => ({
  version: 1, enabled: true, mode: "v2", active: "gallery:cristal", rateHz: 2, layouts: {}, ...overrides,
});

function setup(state: HudState) {
  const save = vi.fn(async (next: HudSettings) => next);
  const runtime = new HudRuntime({
    gameSessions: { current: () => null, subscribe: () => () => undefined },
    stream: new HudStream({ listen: () => () => undefined, watch: async () => true }),
    rpc: { getState: async () => state, save },
  });
  runtime.adopt(state);
  return { runtime, save };
}

afterEach(() => {
  cleanup();
  vi.useRealTimers();
  platform.canDraw = true;
  platform.steamMaster = false;
  vi.clearAllMocks();
});

describe("custom HUD block", () => {
  it("saves the chosen built-in design", async () => {
    const { runtime, save } = setup({ settings: settings(), capabilities: { fps: true }, fpsSource: "gamescope" });
    render(<HudV2Block runtime={runtime} onUseClassic={onUseClassic} />);
    await act(async () => fireEvent.click(screen.getByText("hud2.design.telemetria")));
    expect(save).toHaveBeenCalledWith(expect.objectContaining({ active: "gallery:telemetria" }));
  });

  it("warns and offers the classic HUD when Steam cannot draw over games", async () => {
    platform.canDraw = false;
    const { runtime, save } = setup({ settings: settings(), capabilities: {}, fpsSource: "gamescope" });
    render(<HudV2Block runtime={runtime} onUseClassic={onUseClassic} />);
    expect(screen.getByText("hud2.noOverlay")).toBeTruthy();
    await act(async () => fireEvent.click(screen.getByText("hud2.useClassic")));
    expect(onUseClassic).toHaveBeenCalledOnce();
    expect(save).not.toHaveBeenCalled();
  });

  it("tells when Decky never drew the overlay", () => {
    vi.useFakeTimers();
    const { runtime } = setup({ settings: settings(), capabilities: {}, fpsSource: "gamescope" });
    render(<HudV2Block runtime={runtime} onUseClassic={onUseClassic} />);
    expect(screen.queryByText("hud2.noGlobals")).toBeNull();
    act(() => vi.advanceTimersByTime(6100));
    expect(screen.getByText("hud2.noGlobals")).toBeTruthy();
  });

  it("does not warn once the overlay has mounted", () => {
    vi.useFakeTimers();
    const { runtime } = setup({ settings: settings(), capabilities: {}, fpsSource: "gamescope" });
    runtime.markOverlayMounted();
    render(<HudV2Block runtime={runtime} onUseClassic={onUseClassic} />);
    act(() => vi.advanceTimersByTime(6100));
    expect(screen.queryByText("hud2.noGlobals")).toBeNull();
  });

  it("previews missing sensors as a dash and explains missing FPS", () => {
    const { runtime } = setup({ settings: settings({ active: "gallery:telemetria" }), capabilities: { fps: false, cpu_temp: false }, fpsSource: "missing" });
    const { container } = render(<HudV2Block runtime={runtime} onUseClassic={onUseClassic} />);
    expect(screen.getByText("hud2.noFps")).toBeTruthy();
    expect(container.querySelector('[data-piece="fps"] [data-value]')?.textContent).toBe("—");
    expect(container.querySelector('[data-piece="temp"] [data-value]')?.textContent).toBe("—");
    expect(container.querySelector('[data-piece="cpu"] [data-value]')?.textContent).toBe("42");
  });

  it("editing a built-in design makes a copy of one's own and opens the editor on it", async () => {
    const { runtime, save } = setup({ settings: settings({ active: "gallery:arcade" }), capabilities: {}, fpsSource: "gamescope" });
    render(<HudV2Block runtime={runtime} onUseClassic={onUseClassic} />);
    await act(async () => fireEvent.click(screen.getByText("hud2.editor.edit")));
    const saved = save.mock.calls[0][0];
    expect(saved.active).toBe("mine-1");
    expect(saved.layouts["mine-1"].name).toBe("hud2.editor.copyName:hud2.design.arcade");
    expect(editor.open).toHaveBeenCalledWith("mine-1");
  });

  it("lists one's own designs, picks and deletes them", async () => {
    const own = { id: "mine-1", name: "Mío", mode: "free" as const, pieces: [] };
    const { runtime, save } = setup({ settings: settings({ active: "mine-1", layouts: { "mine-1": own } }), capabilities: {}, fpsSource: "gamescope" });
    render(<HudV2Block runtime={runtime} onUseClassic={onUseClassic} />);
    expect(screen.getByText("Mío")).toBeTruthy();
    await act(async () => fireEvent.click(screen.getByText("hud2.editor.delete")));
    expect(save).not.toHaveBeenCalled();
    const dialog = modal.open.mock.calls[modal.open.mock.calls.length - 1][0] as { props: { onConfirm: () => void } };
    await act(async () => dialog.props.onConfirm());
    expect(save).toHaveBeenLastCalledWith(expect.objectContaining({ active: "gallery:cristal", layouts: {} }));
  });

  it("points out Steam's own overlay when both would show", () => {
    platform.steamMaster = true;
    const { runtime } = setup({ settings: settings(), capabilities: {}, fpsSource: "gamescope" });
    render(<HudV2Block runtime={runtime} onUseClassic={onUseClassic} />);
    expect(screen.getByText("hud2.steamHudOn")).toBeTruthy();
  });

  it("offers to hide Steam's overlay when the user raised it while v2 is on", async () => {
    platform.steamMaster = true;
    const { runtime } = setup({ settings: settings(), capabilities: {}, fpsSource: "gamescope" });
    render(<HudV2Block runtime={runtime} onUseClassic={onUseClassic} />);
    await act(async () => fireEvent.click(screen.getByText("hud2.hideSteamHud")));
    expect(hide).toHaveBeenCalledOnce();
  });
});
