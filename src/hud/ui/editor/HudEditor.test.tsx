import { accentOf } from "../../core/accent";
import { COLORS } from "./colors";
// @vitest-environment happy-dom
import { act, cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import type { ReactNode } from "react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { EditorContext } from "../../../components/editor";
import { GALLERY } from "../../core/gallery";
import type { HudLayout, HudSettings } from "../../core/types";
import { HudRuntime } from "../../steam/runtime";
import { HudStream } from "../../steam/stream";
import { BackgroundSheet } from "./BackgroundSheet";
import { HudEditor, type EditorSession } from "./HudEditor";
import { finishSession } from "./openHudEditor";

const pad = vi.hoisted(() => ({ focusables: [] as Record<string, any>[] }));

vi.mock("../../steam/screenshots", () => ({ THUMB_WIDTH: 320, STAGE_WIDTH: 1280, listShots: async () => [], loadShot: async () => null }));
vi.mock("../../../api", () => ({ getUiPrefs: async () => ({}), setUiPrefs: async () => true }));

vi.mock("@decky/ui", async () => {
  const { createRoot } = await vi.importActual<typeof import("react-dom/client")>("react-dom/client");
  const { flushSync } = await vi.importActual<typeof import("react-dom")>("react-dom");
  return {
  // Steam's context menu, drawn in the page so a test presses its items by name.
  showContextMenu: (menu: any) => {
    const host = document.body.appendChild(document.createElement("div"));
    const root = createRoot(host);
    flushSync(() => root.render(menu));
    return { Hide: () => queueMicrotask(() => { root.unmount(); host.remove(); }) };
  },
  Menu: ({ children }: any) => <div role="menu">{children}</div>,
  MenuItem: ({ children, onSelected }: any) => {
    const text = (node: any): string => (typeof node === "string" ? node : Array.isArray(node) ? node.map(text).join("") : node?.props?.["aria-hidden"] ? "" : node?.props ? text(node.props.children) : "");
    return <button aria-label={text(children)} onClick={onSelected}>{children}</button>;
  },
  Focusable: ({ children, style, onActivate, onClick, ref, ...rest }: any) => {
    pad.focusables.push({ onActivate, ...rest });
    return <div ref={ref} style={style} data-flow={rest["flow-children"]} onClick={onClick ?? onActivate}>{children}</div>;
  },
  DialogButton: ({ children, onClick, "aria-label": label, "aria-pressed": pressed, "aria-expanded": expanded, "aria-disabled": disabled }: any) => (
    <button aria-label={label} aria-pressed={pressed} aria-expanded={expanded} aria-disabled={disabled} onClick={onClick}>{children}</button>
  ),
  TextField: ({ value, onChange, "aria-label": label }: any) => <input aria-label={label} value={value} onChange={(e) => onChange({ target: { value: e.target.value } })} />,
  GamepadButton: { DIR_UP: 9, DIR_DOWN: 10, DIR_LEFT: 11, DIR_RIGHT: 12, BUMPER_LEFT: 5, BUMPER_RIGHT: 6, TRIGGER_LEFT: 7, TRIGGER_RIGHT: 8 },
  NavEntryPositionPreferences: { MAINTAIN_X: 2 },
  Navigation: { CloseSideMenus: () => undefined },
  ModalRoot: ({ children }: any) => <div>{children}</div>,
  findSP: () => ({ innerWidth: 1280, innerHeight: 800 }),
  };
});
vi.mock("@decky/api", () => ({ callable: () => () => Promise.resolve() }));
vi.mock("../../../i18n", () => ({
  useI18n: () => ({ lang: "es", t: (key: string, vars?: Record<string, string | number>) => (vars ? `${key}:${Object.values(vars).join(",")}` : key) }),
}));
vi.mock("../../../navigation/showModal", () => ({ showModal: () => ({ Close: () => undefined }) }));
vi.mock("../../../ambient/steam/librarySources", () => ({ gameHero: () => ({ url: "hero.png" }), installedGames: () => [], gameName: () => "" }));

class Observer { observe() { /* sized by the test */ } disconnect() { /* nothing to release */ } }
(globalThis as { ResizeObserver?: unknown }).ResizeObserver = Observer;

const FRAME = { left: 0, top: 0, width: 800, height: 500 };
const rect = (box: { left: number; top: number; width: number; height: number }) => ({ ...box, right: box.left + box.width, bottom: box.top + box.height, x: box.left, y: box.top, toJSON: () => ({}) }) as DOMRect;
const realRect = HTMLElement.prototype.getBoundingClientRect;

beforeEach(() => {
  pad.focusables = [];
  // Every piece gets its own box, a group the box of its first piece: enough for snapping, picking and resizing.
  HTMLElement.prototype.getBoundingClientRect = function boxes(this: HTMLElement) {
    const id = this.dataset?.piece ?? this.dataset?.group;
    if (id === undefined) return rect(FRAME);
    const scope = this.closest("[data-hud-stage]") ?? document;
    const all = [...scope.querySelectorAll<HTMLElement>(this.dataset.piece !== undefined ? "[data-piece]" : "[data-group]")];
    const index = Math.max(0, all.indexOf(this));
    return rect({ left: 60 + index * 130, top: 40 + index * 50, width: 100, height: 30 });
  };
});

const settingsWith = (layout: HudLayout, extra: Partial<HudSettings> = {}): HudSettings => ({ version: 1, enabled: true, mode: "v2", active: "gallery:nitido", rateHz: 2, layouts: { [layout.id]: layout }, ...extra });
const horizonte = (): HudLayout => ({ ...structuredClone(GALLERY.horizonte), id: "mine-1", name: "Mi horizonte" });
const blank = (): HudLayout => ({ id: "mine-1", name: "Diseño 1", mode: "free", pieces: [] });

function setup(layout: HudLayout, { created = false, capabilities = {} as Record<string, boolean> } = {}) {
  const settings = settingsWith(layout);
  const save = vi.fn(async (next: HudSettings) => next);
  const runtime = new HudRuntime({
    gameSessions: { current: () => null, subscribe: () => () => undefined },
    stream: new HudStream({ listen: () => () => undefined, watch: async () => true }),
    rpc: { getState: async () => ({ settings, capabilities, fpsSource: "gamescope" }), save },
  });
  runtime.adopt({ settings, capabilities, fpsSource: "gamescope" });
  const original = { layout, rateHz: 2 };
  const session: EditorSession = { runtime, original, latest: original, created, previousActive: "gallery:nitido", used: false };
  const guards: (() => void)[] = [];
  const pushBackGuard = vi.fn((guard: () => void) => { guards.push(guard); return () => { guards.splice(guards.indexOf(guard), 1); }; });
  const controls = { close: vi.fn(), leave: vi.fn(), markDirty: vi.fn(), pushBackGuard, guards };
  const wrap = (children: ReactNode) => <EditorContext.Provider value={controls}>{children}</EditorContext.Provider>;
  return { runtime, save, session, controls, wrap };
}

// Template previews in the inspector draw pieces too: only the stage's count.
const stageOf = (container: HTMLElement) => container.querySelector<HTMLElement>("[data-hud-stage]")!;
const piece = (container: HTMLElement, id: string) => stageOf(container).querySelector<HTMLElement>(`[data-piece="${id}"]`)!;
const outer = () => [...pad.focusables].reverse().find((props) => props.onMenuButton)!;
const canvas = () => [...pad.focusables].reverse().find((props) => props.onGamepadBlur)!;
const press = (props: Record<string, any>, name: string, button?: number) => {
  const event = { detail: { button }, preventDefault: vi.fn(), stopPropagation: vi.fn() };
  act(() => { props[name](event); });
  return event;
};
const label = (key: string) => screen.getByLabelText(key);
// The tab strip comes before the hint bar, which also names the piece tab.
const restyle = (id: string) => {
  fireEvent.click(label("hud2.editor.design.restyle"));
  fireEvent.click(label(`hud2.design.${id}`));
};
const tab = (id: string) => screen.getAllByText(`hud2.editor.tab.${id}`)[0];
const size = () => screen.getByRole("spinbutton", { name: "hud2.editor.piece.size" }).textContent;

afterEach(() => {
  cleanup();
  vi.useRealTimers();
  HTMLElement.prototype.getBoundingClientRect = realRect;
});

describe("HUD editor flows", () => {
  it("offers the three background modes in one row and only Back in the footer", () => {
    const { wrap } = setup(blank());
    const pick = vi.fn(), back = vi.fn();
    const shots = [{ id: "1/570/new.jpg", appid: 570, mtime: 2 }];
    const { container } = render(wrap(<BackgroundSheet shots={shots} games={[]} choice="auto" liveAppid={null} onPick={pick} onBack={back} />));
    const auto = label("hud2.editor.bg.auto");
    const dark = label("hud2.editor.scene.dark");
    const bright = label("hud2.editor.scene.bright");
    const leave = label("hud2.editor.back");
    expect([...auto.parentElement!.children]).toEqual([auto, dark, bright]);
    expect([...leave.parentElement!.children]).toEqual([leave]);
    expect([...container.querySelectorAll('[aria-pressed="true"]')]).toEqual([auto]);
    fireEvent.click(leave);
    expect(pick).not.toHaveBeenCalled();
    for (const tile of [auto, dark, bright]) fireEvent.click(tile);
    expect(pick.mock.calls).toEqual([["auto"], ["dark"], ["bright"]]);
    expect(back).toHaveBeenCalledTimes(4);
  });

  it.each(["cpu_temp", "gpu_temp", "battery_temp"])("adds FPS and %s without load", (metric) => {
    const { session, wrap } = setup(blank(), { created: true });
    const { container } = render(wrap(<HudEditor session={session} start />));
    fireEvent.click(label("hud2.editor.start.blank"));
    fireEvent.click(label("hud2.metric.fps"));
    fireEvent.click(tab("add"));
    fireEvent.click(label(`hud2.metric.${metric}`));
    fireEvent.click(tab("piece"));
    fireEvent.click(label("hud2.editor.piece.shape: hud2.editor.shape.ring"));
    fireEvent.click(label("hud2.editor.shape.text"));
    expect(session.latest.layout.pieces[1].shape).toBe("text");
    expect(session.latest.layout.pieces.map((p) => p.metric)).toEqual(["fps", metric]);
    expect(stageOf(container).querySelectorAll(".pdc-hud-piece")).toHaveLength(2);
    expect(stageOf(container).textContent).toContain("°C");
    expect(stageOf(container).textContent).not.toContain("%");
  });

  it("starts from a template on a new design, and undo never goes back before it", () => {
    const { session, wrap } = setup(blank(), { created: true });
    const { container } = render(wrap(<HudEditor session={session} start />));
    fireEvent.click(label("hud2.design.nitido"));
    expect(stageOf(container).querySelectorAll(".pdc-hud-piece").length).toBeGreaterThan(0);
    expect(label("hud2.editor.undo").getAttribute("aria-disabled")).toBe("true");
    fireEvent.click(label("hud2.editor.undo"));
    expect(stageOf(container).querySelectorAll(".pdc-hud-piece").length).toBeGreaterThan(0);
    expect(session.latest.layout.pieces.length).toBeGreaterThan(0);
  });

  it("Enter and B inside the name field stop the editing and never reach the shell's discard", () => {
    const { session, wrap } = setup(horizonte());
    render(wrap(<HudEditor session={session} />));
    const title = () => [...pad.focusables].reverse().find((props) => props.className === "pdc-hud-title")!;
    const input = label("hud2.editor.design.name") as HTMLInputElement;
    input.focus();
    expect(document.activeElement).toBe(input);
    const enter = { key: "Enter", preventDefault: vi.fn(), stopPropagation: vi.fn() };
    act(() => { title().onKeyDown(enter); });
    expect(enter.stopPropagation).toHaveBeenCalled();
    expect(document.activeElement).not.toBe(input);
    input.focus();
    const back = press(title(), "onCancelButton", 1);
    expect(back.stopPropagation).toHaveBeenCalled();
    expect(document.activeElement).not.toBe(input);
    // B with the focus elsewhere is the shell's.
    const outside = press(title(), "onCancelButton", 1);
    expect(outside.stopPropagation).not.toHaveBeenCalled();
  });

  it("starts from a template on a new design, edits a piece's size, undoes and redoes", () => {
    const { runtime, session, wrap } = setup(blank(), { created: true });
    const { container } = render(wrap(<HudEditor session={session} start />));
    expect(screen.getByText("hud2.editor.start.title")).toBeTruthy();
    fireEvent.click(label("hud2.design.horizonte"));
    expect(screen.queryByText("hud2.editor.start.title")).toBeNull();
    expect(stageOf(container).querySelectorAll(".pdc-hud-piece")).toHaveLength(7);
    expect(runtime.snapshot().state?.settings.layouts["mine-1"].pieces).toHaveLength(0);

    fireEvent.pointerDown(piece(container, "low"), { pointerId: 1, clientX: 70, clientY: 60 });
    fireEvent.pointerUp(piece(container, "low").parentElement!.parentElement!, { pointerId: 1 });
    fireEvent.click(tab("piece"));
    expect(size()).toBe("1,8");
    fireEvent.click(label("hud2.editor.piece.size: hud2.editor.piece.more"));
    expect(size()).toBe("2,0");
    expect(session.latest.layout.pieces.find((p) => p.id === "low")?.style.size).toBe(2);
    fireEvent.click(label("hud2.editor.undo"));
    expect(size()).toBe("1,8");
    fireEvent.click(label("hud2.editor.redo"));
    expect(size()).toBe("2,0");
  });

  it("does not draw pieces of metrics the machine lacks but lists them in Layers as unavailable", () => {
    const { session, wrap } = setup(horizonte(), { capabilities: { tdp: false, battery: false, battery_time: false } });
    const { container } = render(wrap(<HudEditor session={session} />));
    const missing = session.latest.layout.pieces.filter((p) => p.kind === "metric" && p.metric && ["tdp", "battery", "battery_time"].includes(p.metric));
    expect(missing.length).toBeGreaterThan(0);
    for (const p of missing) expect(stageOf(container).querySelector(`[data-piece="${p.id}"]`)).toBeNull();
    fireEvent.click(tab("layers"));
    expect(screen.getAllByText("hud2.editor.layers.unavailable")).toHaveLength(missing.length);
    expect(session.latest.layout.pieces).toHaveLength(GALLERY.horizonte.pieces.length);
  });

  it("keeps the hue controls behind Other color", () => {
    const { session, wrap } = setup(horizonte());
    const { container } = render(wrap(<HudEditor session={session} />));
    fireEvent.pointerDown(piece(container, "low"), { pointerId: 1, clientX: 70, clientY: 60 });
    fireEvent.click(tab("piece"));
    expect(screen.queryByLabelText("hud2.editor.color.saturation")).toBeNull();
    fireEvent.click(label("hud2.editor.piece.colorOther"));
    expect(screen.getByRole("spinbutton", { name: "hud2.editor.color.saturation" })).toBeTruthy();
    expect(label("hud2.editor.piece.colorOther").getAttribute("aria-expanded")).toBe("true");
  });

  it("presses of one stepper in a row are one step of history", () => {
    const { session, wrap } = setup(horizonte());
    const { container } = render(wrap(<HudEditor session={session} />));
    fireEvent.pointerDown(piece(container, "low"), { pointerId: 1, clientX: 70, clientY: 60 });
    fireEvent.click(tab("piece"));
    for (let i = 0; i < 3; i += 1) fireEvent.click(label("hud2.editor.piece.size: hud2.editor.piece.more"));
    expect(size()).toBe("2,4");
    fireEvent.click(label("hud2.editor.undo"));
    expect(size()).toBe("1,8");
    expect(label("hud2.editor.undo").getAttribute("aria-disabled")).toBe("true");
  });

  it("applies a template's style to every piece in one press, keeping what they show", () => {
    const { session, wrap } = setup(horizonte());
    const { container } = render(wrap(<HudEditor session={session} />));
    restyle("fosforo");
    expect(piece(container, "fps").style.fontFamily).toContain("Pixel");
    expect(piece(container, "bat").style.fontFamily).toContain("Pixel");
    expect(session.latest.layout.pieces.map((p) => p.metric)).toEqual(GALLERY.horizonte.pieces.map((p) => p.metric));
    expect(session.latest.layout.gap).toBe(0);
    fireEvent.click(label("hud2.editor.undo"));
    expect(piece(container, "fps").style.fontFamily).toContain("B612");
  });

  it("hides a layer without removing it, reorders and removes from the list", () => {
    const { session, wrap } = setup(horizonte());
    const { container } = render(wrap(<HudEditor session={session} />));
    fireEvent.click(tab("layers"));
    // A touch on the row's eye hides the piece; the rest of the row picks it.
    fireEvent.click(label("hud2.metric.cpu_temp").querySelector("[data-row-trailing]")!);
    expect(session.latest.layout.pieces.find((p) => p.id === "cpu")?.hidden).toBe(true);
    expect(Number(piece(container, "cpu").style.opacity)).toBeLessThan(0.5);
    expect(label("hud2.metric.cpu_temp, hud2.editor.layers.hidden")).toBeTruthy();
    fireEvent.click(label("hud2.metric.fps"));
    fireEvent.click(label("hud2.editor.layers.down"));
    expect(session.latest.layout.pieces[0].id).toBe("low");
    fireEvent.click(label("hud2.metric.battery"));
    fireEvent.click(tab("piece"));
    fireEvent.click(label("hud2.editor.remove"));
    expect(session.latest.layout.pieces.some((p) => p.id === "bat")).toBe(false);
  });

  it("removes the chosen layer from the Layers list", () => {
    const { session, wrap } = setup(horizonte());
    render(wrap(<HudEditor session={session} />));
    fireEvent.click(tab("layers"));
    fireEvent.click(label("hud2.metric.fps"));
    fireEvent.click(label("hud2.editor.remove"));
    expect(session.latest.layout.pieces.some((p) => p.id === "fps")).toBe(false);
  });

  it("hides the inspector for a full-width stage and zooms the stage within its limits", async () => {
    const { session, wrap } = setup(horizonte());
    render(wrap(<HudEditor session={session} />));
    expect(screen.queryAllByText("hud2.editor.tab.layers")).not.toHaveLength(0);
    fireEvent.click(label("hud2.editor.panel.hide"));
    // It slides out first, out of reach of the pad, then leaves.
    await waitFor(() => expect(screen.queryAllByText("hud2.editor.tab.layers")).toHaveLength(0));
    fireEvent.click(label("hud2.editor.panel.show"));
    expect(screen.queryAllByText("hud2.editor.tab.layers")).not.toHaveLength(0);
    expect(label("hud2.editor.zoomOut").getAttribute("aria-disabled")).toBe("true");
    for (let i = 0; i < 6; i++) fireEvent.click(label("hud2.editor.zoomIn"));
    expect(screen.getByText("400 %")).toBeTruthy();
    expect(label("hud2.editor.zoomIn").getAttribute("aria-disabled")).toBe("true");
    // The design is the same at any zoom: the view is not an edit.
    expect(session.latest.layout).toEqual(session.original.layout);
  });

  it("gives a column of pills one size, and spaces an aligned design", () => {
    const { session, wrap } = setup(horizonte());
    render(wrap(<HudEditor session={session} />));
    fireEvent.click(tab("layers"));
    fireEvent.click(label("hud2.metric.cpu_temp"));
    fireEvent.click(tab("piece"));
    fireEvent.click(label("hud2.editor.piece.size: hud2.editor.piece.more"));
    fireEvent.click(label("hud2.editor.piece.sizeAll"));
    const pills = session.latest.layout.pieces.filter((p) => p.shape === "pill");
    expect(new Set(pills.map((p) => p.style.size)).size).toBe(1);
    fireEvent.click(tab("design"));
    fireEvent.click(label("hud2.editor.design.gap: hud2.editor.piece.less"));
    expect(session.latest.layout.gap).toBeLessThan(0.8);
  });

  it("opens the piece tab on the first piece when none is chosen", () => {
    const { session, wrap } = setup(horizonte());
    render(wrap(<HudEditor session={session} />));
    fireEvent.click(tab("piece"));
    expect(label("hud2.editor.remove")).toBeTruthy();
  });

  it("adds a piece next to the selection and selects it", () => {
    const { session, wrap } = setup(horizonte());
    const { container } = render(wrap(<HudEditor session={session} />));
    fireEvent.pointerDown(piece(container, "low"), { pointerId: 1, clientX: 70, clientY: 60 });
    fireEvent.click(tab("add"));
    fireEvent.click(label("hud2.metric.ram"));
    expect(session.latest.layout.pieces.map((p) => p.id).slice(0, 3)).toEqual(["fps", "low", "ram-1"]);
    expect(container.querySelector('[data-handle]')).toBeTruthy();
    expect(screen.getByText("hud2.metric.ram", { selector: "div" })).toBeTruthy();
  });

  it("adds a metric with the shape that suits it", () => {
    const { session, wrap } = setup(blank());
    render(wrap(<HudEditor session={session} />));
    fireEvent.click(tab("add"));
    fireEvent.click(label("hud2.metric.cpu_temp"));
    expect(session.latest.layout.pieces[0].shape).toBe("ring");
  });

  it.each(["gpu_temp", "battery_temp"])("disables %s when its sensor is missing", (metric) => {
    const { session, wrap } = setup(blank(), { capabilities: { battery: true, [metric]: false } });
    render(wrap(<HudEditor session={session} />));
    const tile = label(`hud2.metric.${metric}`);
    expect(tile.getAttribute("aria-disabled")).toBe("true");
    expect(tile.textContent).toContain("hud2.editor.add.unavailable");
    fireEvent.click(tile);
    expect(session.latest.layout.pieces).toHaveLength(0);
  });

  it("changes the metric of a piece without losing its place", () => {
    const { session, wrap } = setup(horizonte());
    const { container } = render(wrap(<HudEditor session={session} />));
    fireEvent.pointerDown(piece(container, "tdp"), { pointerId: 1, clientX: 70, clientY: 60 });
    fireEvent.click(tab("piece"));
    fireEvent.click(label("hud2.editor.piece.what: hud2.metric.tdp"));
    fireEvent.click(label("hud2.metric.power"));
    const changed = session.latest.layout.pieces.find((p) => p.id === "tdp")!;
    expect(changed.metric).toBe("power");
    expect(changed.x).toBe(GALLERY.horizonte.pieces.find((p) => p.id === "tdp")!.x);
  });

  it("repaints the design's accent from the design tab, in one undo step", () => {
    const { session, wrap } = setup(horizonte());
    render(wrap(<HudEditor session={session} />));
    const before = accentOf(session.latest.layout)!;
    const pick = COLORS.find((color) => color.slice(0, 7).toLowerCase() !== before && color.slice(1, 3) !== color.slice(3, 5))!;
    act(() => pad.focusables.find((item) => item["aria-label"] === pick)!.onActivate());
    expect(accentOf(session.latest.layout)).toBe(pick.slice(0, 7).toLowerCase());
    fireEvent.click(label("hud2.editor.undo"));
    expect(accentOf(session.latest.layout)).toBe(before);
  });

  it("saves shortly after a change without making the design the active one", async () => {
    vi.useFakeTimers();
    const { runtime, save, session, controls, wrap } = setup(horizonte());
    render(wrap(<HudEditor session={session} />));
    expect(controls.markDirty).not.toHaveBeenCalledWith(true);
    fireEvent.click(label("hud2.editor.design.scaleMore"));
    expect(controls.markDirty).toHaveBeenLastCalledWith(true);
    expect(save).not.toHaveBeenCalled();
    await act(async () => vi.advanceTimersByTime(700));
    expect(save).toHaveBeenCalledTimes(1);
    const saved = save.mock.calls[0][0];
    expect(saved.active).toBe("gallery:nitido");
    expect(saved.layouts["mine-1"].pieces[0].style.size).toBeGreaterThan(2);
    expect(runtime.snapshot().state?.settings.layouts["mine-1"].pieces[0].style.size).toBeGreaterThan(2);
    // Undoing it all leaves nothing to discard, and the design is stored as it was again.
    fireEvent.click(label("hud2.editor.undo"));
    expect(controls.markDirty).toHaveBeenLastCalledWith(false);
    await act(async () => vi.advanceTimersByTime(700));
    expect(save).toHaveBeenCalledTimes(2);
    expect(save.mock.calls[1][0].layouts["mine-1"]).toEqual(session.original.layout);
  });

  it("Back asks the shell to leave and Use this design closes it with the draft", () => {
    const { session, controls, wrap } = setup(horizonte());
    render(wrap(<HudEditor session={session} />));
    fireEvent.click(label("hud2.editor.back"));
    expect(controls.leave).toHaveBeenCalledTimes(1);
    fireEvent.click(label("hud2.editor.design.scaleLess"));
    fireEvent.click(label("hud2.editor.use"));
    expect(session.used).toBe(true);
    expect(controls.close).toHaveBeenCalledTimes(1);
    expect(session.latest.layout.pieces[0].style.size).toBeLessThan(2);
    fireEvent.click(label("hud2.editor.use"));
    expect(controls.close).toHaveBeenCalledTimes(1);
  });
});

describe("gamepad map", () => {
  it("A picks, A grabs, the d-pad moves a percent, A drops: the whole grab is one undo step", () => {
    const { session, wrap } = setup(horizonte());
    const { container } = render(wrap(<HudEditor session={session} />));
    const x0 = session.latest.layout.pieces[0].x;
    press(canvas(), "onActivate");
    press(canvas(), "onActivate");
    expect(canvas().onGamepadDirection).toBeTypeOf("function");
    expect(canvas().onCancelButton).toBeTypeOf("function");
    for (let i = 0; i < 3; i += 1) press(canvas(), "onGamepadDirection", 12);
    expect(session.latest.layout.pieces[0].x).toBeCloseTo(x0 + 0.03, 5);
    press(canvas(), "onActivate");
    expect(container.querySelector("[data-handle]")).toBeTruthy();
    fireEvent.click(label("hud2.editor.undo"));
    expect(session.latest.layout.pieces[0].x).toBeCloseTo(x0, 5);
  });

  it("B lets go of the piece first, then leaves the canvas, and is left to the editor after that", () => {
    const { session, wrap } = setup(horizonte());
    render(wrap(<HudEditor session={session} />));
    press(canvas(), "onActivate");
    press(canvas(), "onActivate");
    const first = press(canvas(), "onCancelButton");
    expect(first.preventDefault).toHaveBeenCalled();
    const second = press(canvas(), "onCancelButton");
    expect(second.preventDefault).toHaveBeenCalled();
    expect(canvas().onCancelButton).toBeUndefined();
    expect(canvas().onGamepadDirection).toBeUndefined();
  });

  it("L1 and R1 go to the previous and next piece, L2 and R2 undo and redo", () => {
    const { session, wrap } = setup(horizonte());
    const { container } = render(wrap(<HudEditor session={session} />));
    press(outer(), "onButtonDown", 6);
    expect(container.querySelector("[data-handle]")).toBeTruthy();
    fireEvent.click(tab("piece"));
    expect(screen.getByText("hud2.metric.fps", { selector: "div" })).toBeTruthy();
    press(outer(), "onButtonDown", 6);
    expect(screen.getByText("hud2.metric.low1", { selector: "div" })).toBeTruthy();
    press(outer(), "onButtonDown", 5);
    press(outer(), "onButtonDown", 5);
    expect(screen.getByText("hud2.metric.battery", { selector: "div" })).toBeTruthy();
    fireEvent.click(tab("design"));
    fireEvent.click(label("hud2.editor.design.scaleMore"));
    const bigger = session.latest.layout.pieces[0].style.size;
    press(outer(), "onButtonDown", 7);
    expect(session.latest.layout.pieces[0].style.size).toBeLessThan(bigger);
    press(outer(), "onButtonDown", 8);
    expect(session.latest.layout.pieces[0].style.size).toBe(bigger);
    expect(press(outer(), "onButtonDown", 1).preventDefault).not.toHaveBeenCalled();
  });

  it("X duplicates the selection, Y walks its size through the presets, Menu uses the design", () => {
    const { session, controls, wrap } = setup(horizonte());
    render(wrap(<HudEditor session={session} />));
    press(outer(), "onSecondaryButton");
    expect(session.latest.layout.pieces).toHaveLength(7);
    press(outer(), "onButtonDown", 6);
    press(outer(), "onOptionsButton");
    expect(session.latest.layout.pieces[0].style.size).toBe(2.2);
    press(outer(), "onOptionsButton");
    expect(session.latest.layout.pieces[0].style.size).toBe(3);
    press(outer(), "onSecondaryButton");
    expect(session.latest.layout.pieces).toHaveLength(8);
    press(outer(), "onMenuButton");
    expect(session.used).toBe(true);
    expect(controls.close).toHaveBeenCalled();
  });

  it("shows the map for the state of the canvas in the footer", () => {
    const { session, wrap } = setup(horizonte());
    render(wrap(<HudEditor session={session} />));
    const legend = () => screen.getByRole("toolbar").textContent ?? "";
    expect(legend()).toContain("hud2.editor.legend.pick");
    expect(legend()).toContain("hud2.editor.tab.piece");
    press(canvas(), "onActivate");
    expect(legend()).toContain("hud2.editor.legend.grab");
    expect(legend()).toContain("hud2.editor.legend.duplicate");
    press(canvas(), "onActivate");
    expect(legend()).toContain("hud2.editor.legend.drop");
    expect(legend()).toContain("hud2.editor.legend.move");
  });
});

describe("pointer", () => {
  it("a drag is one step of history and the magnet does not leave it half done", () => {
    const { session, wrap } = setup(horizonte());
    const { container } = render(wrap(<HudEditor session={session} />));
    const frame = piece(container, "low").parentElement!.parentElement!;
    const y0 = session.latest.layout.pieces[0].y;
    fireEvent.pointerDown(piece(container, "low"), { pointerId: 1, clientX: 100, clientY: 100 });
    fireEvent.pointerMove(frame, { pointerId: 1, clientX: 101, clientY: 101 });
    expect(label("hud2.editor.undo").getAttribute("aria-disabled")).toBe("true");
    fireEvent.pointerMove(frame, { pointerId: 1, clientX: 140, clientY: 160 });
    fireEvent.pointerMove(frame, { pointerId: 1, clientX: 160, clientY: 200 });
    fireEvent.pointerUp(frame, { pointerId: 1 });
    expect(session.latest.layout.pieces[0].y).not.toBe(y0);
    fireEvent.click(label("hud2.editor.undo"));
    expect(session.latest.layout.pieces[0].y).toBe(y0);
    expect(label("hud2.editor.undo").getAttribute("aria-disabled")).toBe("true");
  });

  it("the corner handle resizes the selected piece, in one step", () => {
    const { session, wrap } = setup(horizonte());
    const { container } = render(wrap(<HudEditor session={session} />));
    const frame = piece(container, "low").parentElement!.parentElement!;
    fireEvent.pointerDown(piece(container, "low"), { pointerId: 1, clientX: 70, clientY: 60 });
    fireEvent.pointerUp(frame, { pointerId: 1 });
    const handle = container.querySelector<HTMLElement>("[data-handle]")!;
    fireEvent.pointerDown(handle, { pointerId: 2, clientX: 500, clientY: 100 });
    fireEvent.pointerMove(frame, { pointerId: 2, clientX: 540, clientY: 110 });
    fireEvent.pointerMove(frame, { pointerId: 2, clientX: 600, clientY: 130 });
    fireEvent.pointerUp(frame, { pointerId: 2 });
    const grown = session.latest.layout.pieces.find((p) => p.id === "low")!.style.size;
    expect(grown).toBeGreaterThan(1.8);
    fireEvent.click(label("hud2.editor.undo"));
    expect(session.latest.layout.pieces.find((p) => p.id === "low")!.style.size).toBe(1.8);
  });
});

describe("what stays saved", () => {
  it("using the design saves it and makes it the active one", () => {
    const { runtime, save, session } = setup(horizonte());
    session.used = true;
    session.latest = { layout: { ...horizonte(), name: "Listo" }, rateHz: 3 };
    finishSession(session, false);
    expect(save).toHaveBeenCalledWith(expect.objectContaining({ active: "mine-1", rateHz: 3 }));
    expect(runtime.snapshot().state?.settings.layouts["mine-1"].name).toBe("Listo");
  });

  it("closing without using restores a design that existed, and takes back one that was created", () => {
    const existing = setup(horizonte());
    existing.session.latest = { layout: { ...horizonte(), name: "Cambiado" }, rateHz: 4 };
    finishSession(existing.session, false);
    expect(existing.save.mock.calls[0][0].layouts["mine-1"].name).toBe("Mi horizonte");
    expect(existing.save.mock.calls[0][0].rateHz).toBe(2);

    const made = setup(horizonte(), { created: true });
    finishSession(made.session, false);
    expect(made.save.mock.calls[0][0].layouts["mine-1"]).toBeUndefined();
    expect(made.save.mock.calls[0][0].active).toBe("gallery:nitido");
  });

  it("a plugin reload keeps the work so far without activating it", () => {
    const { save, session } = setup(horizonte(), { created: true });
    session.latest = { layout: { ...horizonte(), name: "A medias" }, rateHz: 2 };
    finishSession(session, true);
    expect(save.mock.calls[0][0].layouts["mine-1"].name).toBe("A medias");
    expect(save.mock.calls[0][0].active).toBe("gallery:nitido");
  });
});

describe("sheets, feedback and focus order", () => {
  it("confirms restyling with a toast", () => {
    const { session, wrap } = setup(horizonte());
    render(wrap(<HudEditor session={session} />));
    restyle("fosforo");
    expect(screen.getByRole("status").textContent).toBe("hud2.editor.toast.styled");
  });

  it("starting over from Design opens the start step and B returns to the canvas", () => {
    const { session, controls, wrap } = setup(horizonte());
    render(wrap(<HudEditor session={session} />));
    fireEvent.click(label("hud2.editor.design.restart"));
    expect(screen.getByText("hud2.editor.start.title")).toBeTruthy();
    act(() => { controls.guards[0](); });
    expect(screen.queryByText("hud2.editor.start.title")).toBeNull();
    expect(controls.leave).not.toHaveBeenCalled();
  });

  it("lists are one column the d-pad walks top to bottom", () => {
    const { session, wrap } = setup(horizonte());
    const { container } = render(wrap(<HudEditor session={session} />));
    const columnOf = (name: string) => label(name).parentElement!.getAttribute("data-flow");
    fireEvent.click(tab("add"));
    for (const metric of ["fps", "cpu_temp", "tdp", "ram"]) expect(columnOf(`hud2.metric.${metric}`)).toBe("column");
    fireEvent.click(tab("design"));
    expect(columnOf("hud2.editor.design.restart")).toBe("column");
    expect(container.querySelectorAll('[data-flow="row"] > button[aria-label^="hud2.metric"]')).toHaveLength(0);
  });
});
