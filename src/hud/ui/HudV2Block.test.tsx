// @vitest-environment happy-dom
import { act, cleanup, fireEvent, render, screen } from "@testing-library/react";
import type { ReactNode } from "react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import type { HudSettings, HudState } from "../core/types";
import { HudRuntime } from "../steam/runtime";
import { HudStream } from "../steam/stream";
import { HudV2Block } from "./HudV2Block";

const platform = vi.hoisted(() => ({ canDraw: true, steamMaster: false as boolean | null }));

vi.mock("@decky/ui", () => ({
  Focusable: ({ children, onActivate, onClick, ...props }: { children?: ReactNode; onActivate?: () => void; onClick?: () => void }) => (
    <div {...props} onClick={() => { onActivate?.(); onClick?.(); }}>{children}</div>
  ),
  DialogButton: ({ children, onClick, ...props }: { children?: ReactNode; onClick?: () => void }) => <button {...props} onClick={onClick}>{children}</button>,
  NavEntryPositionPreferences: { MAINTAIN_X: 2, PREFERRED_CHILD: 4 },
  PanelSectionRow: ({ children }: { children: ReactNode }) => <div>{children}</div>,
  ToggleField: ({ label, checked, disabled, onChange }: { label: string; checked: boolean; disabled?: boolean; onChange: (v: boolean) => void }) => (
    <button disabled={disabled} aria-pressed={checked} onClick={() => onChange(!checked)}>{label}</button>
  ),
}));
vi.mock("../../components/editor/useElementSize", () => ({ useElementSize: () => ({ width: 320, height: 200 }) }));
vi.mock("../../i18n", () => ({ useI18n: () => ({ lang: "es", t: (key: string, vars?: Record<string, string>) => (vars ? `${key}:${Object.values(vars).join(",")}` : key) }) }));
const modal = vi.hoisted(() => ({ open: vi.fn() }));
vi.mock("../../navigation/showModal", () => ({ showModal: modal.open }));
const editor = vi.hoisted(() => ({ open: vi.fn() }));
vi.mock("../../components/ConfirmDialog", () => ({ ConfirmDialog: () => null }));
vi.mock("./editor/openHudEditor", () => ({ openHudEditor: editor.open }));
vi.mock("../../system/collapseState", () => ({ isCollapsed: () => false, setCollapsed: vi.fn() }));
vi.mock("../../platform/overGameComposition", () => ({ canDrawOverGames: () => platform.canDraw }));
const hide = vi.hoisted(() => vi.fn(async () => ({})));
const onUseClassic = vi.fn();
vi.mock("../../mangohud/steamOverlay", () => ({ steamOverlay: { diagnostics: () => ({ master_enabled: platform.steamMaster }), ensureHudHidden: hide } }));

const settings = (overrides: Partial<HudSettings> = {}): HudSettings => ({
  version: 1, enabled: true, mode: "v2", active: "gallery:nitido", rateHz: 2, layouts: {}, ...overrides,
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

// happy-dom's IntersectionObserver never reports: without one, previews mount at once.
beforeEach(() => vi.stubGlobal("IntersectionObserver", undefined));

afterEach(() => {
  vi.unstubAllGlobals();
  cleanup();
  vi.useRealTimers();
  platform.canDraw = true;
  platform.steamMaster = false;
  vi.clearAllMocks();
});

describe("custom HUD block", () => {
  it("records a shortcut only on request, preserves the design and lets the user clear it", async () => {
    const { runtime, save } = setup({ settings: settings(), capabilities: { fps: true }, fpsSource: "gamescope" });
    const panel = render(<HudV2Block runtime={runtime} onUseClassic={onUseClassic} />);
    const chord = { code: "KeyH", key: "h", ctrlKey: true, shiftKey: true };
    fireEvent.keyDown(window, chord);
    expect(save).not.toHaveBeenCalled();
    fireEvent.click(screen.getByText("hud2.shortcut.record"));
    fireEvent.keyDown(window, { code: "ControlLeft", ctrlKey: true });
    expect(save).not.toHaveBeenCalled();
    await act(async () => { fireEvent.keyDown(window, chord); });
    expect(save).toHaveBeenCalledWith(settings({ shortcut: "Ctrl+Shift+H" }));
    expect(screen.getByText("Ctrl + Shift + H")).toBeTruthy();
    fireEvent.click(screen.getByText("Ctrl + Shift + H"));
    fireEvent.keyDown(window, { code: "Escape" });
    expect(save).toHaveBeenCalledTimes(1);
    await act(async () => { fireEvent.click(screen.getByLabelText("hud2.shortcut.clear")); });
    expect(save).toHaveBeenLastCalledWith(settings());
    fireEvent.click(screen.getByText("hud2.shortcut.record"));
    panel.unmount();
    fireEvent.keyDown(window, chord);
    expect(save).toHaveBeenCalledTimes(2);
  });

  it("saves the chosen built-in design", async () => {
    const { runtime, save } = setup({ settings: settings(), capabilities: { fps: true }, fpsSource: "gamescope" });
    render(<HudV2Block runtime={runtime} onUseClassic={onUseClassic} />);
    await act(async () => fireEvent.click(screen.getByText("hud2.design.traza")));
    expect(save).toHaveBeenCalledWith(expect.objectContaining({ active: "gallery:traza" }));
  });

  it("an experience is picked in its own look, and a style dresses it without moving it", async () => {
    const { runtime, save } = setup({ settings: settings({ active: "gallery:fluidez", skin: "neon" }), capabilities: { fps: true }, fpsSource: "gamescope" });
    render(<HudV2Block runtime={runtime} onUseClassic={onUseClassic} />);
    await act(async () => fireEvent.click(screen.getByText("hud2.design.estado")));
    expect(save).toHaveBeenLastCalledWith(expect.objectContaining({ active: "gallery:estado", skin: undefined }));
    await act(async () => fireEvent.click(screen.getByText("hud2.design.letrero")));
    expect(save).toHaveBeenLastCalledWith(expect.objectContaining({ active: "gallery:estado", skin: "letrero" }));
    await act(async () => fireEvent.click(screen.getByText("hud2.design.letrero")));
    expect(save).toHaveBeenLastCalledWith(expect.objectContaining({ active: "gallery:estado", skin: undefined }));
  });

  it("picking the experience already in use keeps the style it wears", async () => {
    const { runtime, save } = setup({ settings: settings({ active: "gallery:estado", skin: "letrero" }), capabilities: { fps: true }, fpsSource: "gamescope" });
    render(<HudV2Block runtime={runtime} onUseClassic={onUseClassic} />);
    const cards = screen.getAllByText("hud2.design.estado");
    const card = cards[cards.length - 1];
    await act(async () => fireEvent.click(card));
    expect(save).toHaveBeenLastCalledWith(expect.objectContaining({ active: "gallery:estado", skin: "letrero" }));
  });

  it("a style picked over one's own design is put to use and leaves the design as it was", async () => {
    const own = { id: "mine-1", name: "Mía", mode: "free" as const, pieces: [{ id: "a", kind: "metric" as const, metric: "fps" as const, shape: "text" as const, x: 0.1, y: 0.1, anchor: "tl" as const, style: { font: "inter" as const, size: 3, color: "#ffffff", opacity: 1, radius: 0, shadow: "none" as const, label: true, unit: true } }] };
    const { runtime, save } = setup({ settings: settings({ active: "mine-1", layouts: { "mine-1": own } }), capabilities: {}, fpsSource: "gamescope" });
    render(<HudV2Block runtime={runtime} onUseClassic={onUseClassic} />);
    await act(async () => fireEvent.click(screen.getByText("hud2.design.letrero")));
    const saved = save.mock.lastCall![0];
    expect(saved.active).toBe("gallery:letrero");
    expect(saved.layouts["mine-1"]).toEqual(own);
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

  it("leaves out pieces of missing sensors in the preview and explains missing FPS", () => {
    const { runtime } = setup({ settings: settings({ active: "gallery:nitido" }), capabilities: { fps: false, cpu_temp: false }, fpsSource: "missing" });
    const { container } = render(<HudV2Block runtime={runtime} onUseClassic={onUseClassic} />);
    expect(screen.getByText("hud2.noFps")).toBeTruthy();
    expect(container.querySelector('[data-piece="fps"]')).toBeNull();
    expect(container.querySelector('[data-piece="gpu"] [data-value]')?.textContent).toBe("71");
  });

  it("editing a built-in design hands the editor a copy of one's own, saved only if it is used, even under a retired id", async () => {
    const { runtime, save } = setup({ settings: settings({ active: "gallery:boxes" }), capabilities: {}, fpsSource: "gamescope" });
    render(<HudV2Block runtime={runtime} onUseClassic={onUseClassic} />);
    await act(async () => fireEvent.click(document.querySelector("[data-pdc-part=hud-edit]")!));
    expect(save).not.toHaveBeenCalled();
    const [, opened] = editor.open.mock.calls[0];
    expect(opened).toMatchObject({ created: true, layout: { id: "mine-1", name: "hud2.editor.copyName:hud2.design.sector" } });
    expect(opened.layout.pieces.length).toBeGreaterThan(0);
  });

  it("editing one's own active design opens it as it is", async () => {
    const own = { id: "mine-1", name: "Mío", mode: "free" as const, pieces: [] };
    const { runtime } = setup({ settings: settings({ active: "mine-1", layouts: { "mine-1": own } }), capabilities: {}, fpsSource: "gamescope" });
    render(<HudV2Block runtime={runtime} onUseClassic={onUseClassic} />);
    await act(async () => fireEvent.click(document.querySelector("[data-pdc-part=hud-edit]")!));
    expect(editor.open.mock.calls[0][1]).toEqual(expect.objectContaining({ layout: own, created: false }));
  });

  it("says the limit was reached instead of doing nothing when editing a template with 30 designs", async () => {
    const layouts = Object.fromEntries(Array.from({ length: 30 }, (_, i) => [`m${i}`, { id: `m${i}`, name: `D${i}`, mode: "free" as const, pieces: [] }]));
    const { runtime } = setup({ settings: settings({ layouts }), capabilities: {}, fpsSource: "gamescope" });
    render(<HudV2Block runtime={runtime} onUseClassic={onUseClassic} />);
    const before = screen.getAllByText("hud2.editor.limit").length;
    await act(async () => fireEvent.click(document.querySelector("[data-pdc-part=hud-edit]")!));
    expect(editor.open).not.toHaveBeenCalled();
    expect(screen.getAllByText("hud2.editor.limit").length).toBe(before + 1);
  });

  it("a new design opens the editor on its start sheet", async () => {
    const { runtime, save } = setup({ settings: settings(), capabilities: {}, fpsSource: "gamescope" });
    render(<HudV2Block runtime={runtime} onUseClassic={onUseClassic} />);
    await act(async () => fireEvent.click(screen.getByText("hud2.create")));
    expect(save).not.toHaveBeenCalled();
    expect(editor.open.mock.calls[0][1]).toMatchObject({ created: true, start: true, layout: { mode: "free", pieces: [] } });
  });

  it("lists one's own designs, picks and deletes them", async () => {
    const own = { id: "mine-1", name: "Mío", mode: "free" as const, pieces: [] };
    const { runtime, save } = setup({ settings: settings({ active: "mine-1", layouts: { "mine-1": own } }), capabilities: {}, fpsSource: "gamescope" });
    render(<HudV2Block runtime={runtime} onUseClassic={onUseClassic} />);
    expect(screen.getAllByText("Mío").length).toBeGreaterThan(0);
    await act(async () => fireEvent.click(screen.getByLabelText("hud2.useNamed:Mío")));
    expect(save).toHaveBeenLastCalledWith(expect.objectContaining({ active: "mine-1" }));
    save.mockClear();
    await act(async () => fireEvent.click(screen.getByLabelText("hud2.deleteNamed:Mío")));
    expect(save).not.toHaveBeenCalled();
    const dialog = modal.open.mock.calls[modal.open.mock.calls.length - 1][0] as { props: { onConfirm: () => void } };
    await act(async () => dialog.props.onConfirm());
    expect(save).toHaveBeenLastCalledWith(expect.objectContaining({ active: "gallery:nitido", layouts: {} }));
  });

  it("editing one's own design from its row opens it as it is", async () => {
    const own = { id: "mine-1", name: "Mío", mode: "free" as const, pieces: [] };
    const { runtime } = setup({ settings: settings({ layouts: { "mine-1": own } }), capabilities: {}, fpsSource: "gamescope" });
    render(<HudV2Block runtime={runtime} onUseClassic={onUseClassic} />);
    await act(async () => fireEvent.click(screen.getByLabelText("hud2.editNamed:Mío")));
    expect(editor.open.mock.calls[0][1]).toEqual(expect.objectContaining({ layout: own, created: false }));
  });

  it("invites creating a design when there are none, and marks the template in use", () => {
    const { runtime } = setup({ settings: settings({ active: "gallery:sector" }), capabilities: {}, fpsSource: "gamescope" });
    render(<HudV2Block runtime={runtime} onUseClassic={onUseClassic} />);
    expect(screen.getByText("hud2.empty")).toBeTruthy();
    expect(screen.getByLabelText("hud2.design.sector").getAttribute("aria-pressed")).toBe("true");
    expect(screen.getByLabelText("hud2.design.nitido").getAttribute("aria-pressed")).toBe("false");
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
