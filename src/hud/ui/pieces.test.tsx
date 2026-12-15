// @vitest-environment happy-dom
import { act, cleanup, render } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";

import type { HudPiece, HudSnapshot } from "../core/types";
import { FINISHES } from "../core/types";
import { defaultColorRule } from "../core/colorRules";
import { GroupView, PieceView, plateLook, setText, surfaceOf, type LiveSource } from "./pieces";

const observers: Array<() => void> = [];
class Observer {
  constructor(private readonly callback: () => void) { observers.push(() => this.callback()); }
  observe() { /* driven by the test */ }
  disconnect() { /* nothing held */ }
}
(globalThis as { ResizeObserver?: unknown }).ResizeObserver = Observer;

const graph: HudPiece = {
  id: "ft", kind: "metric", metric: "frametime", shape: "graph", x: 0, y: 0, anchor: "tl",
  style: { font: "inter", size: 3, color: "#ffffff", opacity: 1, radius: 0, shadow: "none", label: false, unit: false },
};
const snapshot: HudSnapshot = { at: 0, appid: null, values: { frametime: 16.7 }, series: { frametime: [16, 17, 25, 16], fps: [] }, sources: { fps: "gamescope" } };
const still: LiveSource = { latest: () => snapshot, subscribe: () => () => undefined };

afterEach(() => {
  cleanup();
  observers.length = 0;
});

describe("graph piece", () => {
  it("draws again at its real size once it has been laid out", () => {
    const { container } = render(<PieceView piece={graph} source={still} locale="es" />);
    const canvas = container.querySelector("canvas")!;
    Object.defineProperty(canvas, "clientWidth", { configurable: true, value: 90 });
    Object.defineProperty(canvas, "clientHeight", { configurable: true, value: 24 });
    act(() => observers.forEach((fire) => fire()));
    expect(canvas.width).toBe(90);
    expect(canvas.height).toBe(24);
  });
});

const base = { font: "inter", size: 3, color: "#ffffff", opacity: 1, radius: 0, shadow: "none", label: true, unit: true } as const;
const piece = (shape: HudPiece["shape"], metric: HudPiece["metric"], style: Partial<HudPiece["style"]> = {}, extra: Partial<HudPiece> = {}): HudPiece => ({
  id: "p", kind: "metric", metric, shape, x: 0, y: 0, anchor: "tl", style: { ...base, ...style }, ...extra,
});
const reading = (values: HudSnapshot["values"]): LiveSource => ({
  latest: () => ({ at: 0, appid: null, values, series: { frametime: [16, 17, 16], fps: [] }, sources: { fps: "gamescope" } }),
  subscribe: () => () => undefined,
});

it("replaces runtime with the charge state in the compact battery", () => {
  const live = (status: string, seconds: number | null): LiveSource => ({
    ...reading({}),
    latest: () => ({ ...reading({ battery_compact: 68 }).latest()!, batteryDetail: { status, seconds } }),
  });
  const battery = piece("pill", "battery_compact");
  const { container, rerender } = render(<PieceView piece={battery} source={live("Discharging", 6120)} locale="es" />);
  expect(container.textContent).toBe("68 %1:42 h");
  rerender(<PieceView piece={battery} source={live("Charging", null)} locale="es" />);
  expect(container.textContent).toBe("68 %⚡ Cargando");
  rerender(<PieceView piece={battery} source={live("Not charging", null)} locale="es" />);
  expect(container.textContent).toBe("68 %Sin cargar");
});

it("colors a frame margin at the same precision it displays", () => {
  const colorRule = defaultColorRule("margin_60");
  const margin = piece("pill", "margin_60", { colorRule });
  const { container, rerender } = render(<PieceView piece={margin} source={reading({ margin_60: -0.003 })} locale="es" />);
  const pill = container.querySelector<HTMLElement>(".pdc-hud-piece")!;
  const colorAtTarget = pill.style.color;
  expect(pill.querySelector("[data-value]")?.textContent).toBe("0,0");
  rerender(<PieceView piece={margin} source={reading({ margin_60: 0.1 })} locale="es" />);
  expect(pill.style.color).toBe(colorAtTarget);
  rerender(<PieceView piece={margin} source={reading({ margin_60: -0.1 })} locale="es" />);
  expect(pill.style.color).not.toBe(colorAtTarget);
});

it("changes the playtime unit when a running game passes one hour", () => {
  const listeners = new Set<(snapshot: HudSnapshot) => void>();
  const source: LiveSource = {
    latest: () => reading({ playtime: 45 * 60 }).latest(),
    subscribe: listener => { listeners.add(listener); return () => listeners.delete(listener); },
  };
  const { container } = render(<PieceView piece={piece("pill", "playtime")} source={source} locale="en" />);
  expect(container.textContent).toBe("45min");
  act(() => listeners.forEach(listener => listener(reading({ playtime: 3600 }).latest()!)));
  expect(container.textContent).toBe("1.0h");
});

describe("tape piece", () => {
  it("slides the scale so the value sits under the pointer, and reads it", () => {
    const { container } = render(<PieceView piece={piece("tape", "fps")} source={reading({ fps: 120 })} locale="en" />);
    expect(container.querySelector("[data-value]")?.textContent).toBe("120");
    const scroll = container.querySelector<HTMLElement>("div[style*='will-change']")!;
    expect(scroll.style.transform).toBe("translateY(-14.20em)");
    expect(container.querySelectorAll("[data-tick]").length).toBe(13);
    // Only the numerals wholly inside the strip are shown: the ones within about 25 FPS of 120.
    const shown = [...container.querySelectorAll<HTMLElement>("[data-tick]")].filter((node) => node.parentElement!.style.visibility === "visible").map((node) => node.textContent);
    expect(shown).toEqual(["100", "120", "140"]);
  });

  it("empties the scale when the metric is unavailable", () => {
    const { container } = render(<PieceView piece={piece("tape", "fps")} source={reading({ fps: null })} locale="en" />);
    expect(container.querySelector("[data-value]")?.textContent).toBe("—");
    expect(container.querySelector<HTMLElement>("div[style*='will-change']")!.style.opacity).toBe("0");
  });
});

describe("blocks piece", () => {
  it("fills blocks in proportion to the value and recolors by rule", () => {
    const rule = { stops: [{ at: 0, color: "#00ff00" }, { at: 50, color: "#ff0000" }] };
    const { container } = render(<PieceView piece={piece("blocks", "cpu_load", { colorRule: rule })} source={reading({ cpu_load: 60 })} locale="en" />);
    const cells = [...container.querySelectorAll<HTMLElement>("[data-block]")];
    expect(cells).toHaveLength(10);
    expect(cells.filter((cell) => cell.style.background === "currentcolor").length).toBe(6);
    expect(container.querySelector<HTMLElement>(".pdc-hud-piece")!.style.color).toBe("#ff0000");
  });

  it("shows no filled block and a dash without data", () => {
    const { container } = render(<PieceView piece={piece("blocks", "cpu_load")} source={reading({})} locale="en" />);
    expect([...container.querySelectorAll<HTMLElement>("[data-block]")].some((cell) => cell.style.background === "currentcolor")).toBe(false);
    expect(container.querySelector("[data-value]")?.textContent).toBe("—");
  });
});

describe("dial piece", () => {
  it("points the needle along the 270 degree sweep and colors the value by zone", () => {
    const rule = { stops: [{ at: 0, color: "#ff0000" }, { at: 30, color: "#ffffff" }] };
    const low = render(<PieceView piece={piece("dial", "fps", { colorRule: rule })} source={reading({ fps: 24 })} locale="en" />);
    expect(low.container.querySelector("[data-needle]")!.getAttribute("transform")).toBe("rotate(189 50 50)");
    expect(low.container.querySelector<HTMLElement>("[data-value]")!.style.color).toBe("#ff0000");
    cleanup();
    const full = render(<PieceView piece={piece("dial", "fps")} source={reading({ fps: 500 })} locale="en" />);
    expect(full.container.querySelector("[data-needle]")!.getAttribute("transform")).toBe("rotate(405 50 50)");
  });

  it("names what it reads under the hub and numbers round marks, the warning zones in their color", () => {
    const temp = render(<PieceView piece={piece("dial", "cpu_temp")} source={reading({ cpu_temp: 64 })} locale="en" />);
    expect(temp.container.querySelector("[data-caption]")!.textContent).toBe("CPU °C");
    expect([...temp.container.querySelectorAll("[data-tick]")].map((tick) => tick.textContent)).toEqual(["40", "60", "80", "100"]);
    cleanup();
    const fps = render(<PieceView piece={piece("dial", "fps")} source={reading({ fps: 60 })} locale="en" />);
    expect(fps.container.querySelector("[data-caption]")!.textContent).toBe("FPS");
    expect([...fps.container.querySelectorAll("[data-tick]")].map((tick) => tick.textContent)).toEqual(["0", "20", "40", "60", "80", "100", "120"]);
    cleanup();
    const zoned = render(<PieceView piece={piece("dial", "fps", { size: 3, colorRule: { stops: [{ at: 0, color: "#ff0000" }, { at: 30, color: "#ffffff" }] } })} source={reading({ fps: 60 })} locale="en" />);
    expect([...zoned.container.querySelectorAll("[data-zone]")].map((zone) => zone.getAttribute("stroke"))).toEqual(["#ff0000"]);
    expect(zoned.container.querySelector("[data-tick]")!.getAttribute("fill")).toBe("#ff0000");
  });

  it("hides the needle without data", () => {
    const { container } = render(<PieceView piece={piece("dial", "fps")} source={reading({ fps: null })} locale="en" />);
    expect(container.querySelector<SVGGElement>("[data-needle]")!.style.visibility).toBe("hidden");
  });
});

describe("graph history", () => {
  it("a redraw on resize does not add the last reading again", () => {
    const calls: string[] = [];
    const proto = HTMLCanvasElement.prototype as unknown as { getContext: () => unknown };
    const original = proto.getContext;
    const recorder: object = new Proxy({}, { get: (_, name) => (typeof name === "string" ? (...args: unknown[]) => { calls.push(name); return name.startsWith("create") ? recorder : args[0]; } : undefined), set: () => true });
    proto.getContext = () => recorder;
    let push: (s: HudSnapshot) => void = () => undefined;
    const source: LiveSource = { latest: () => null, subscribe: (listener) => { push = listener; return () => undefined; } };
    const at = (cpu_temp: number): HudSnapshot => ({ at: 0, appid: null, values: { cpu_temp }, series: { frametime: [], fps: [] }, sources: { fps: "gamescope" } });
    try {
      render(<PieceView piece={piece("graph", "cpu_temp")} source={source} locale="en" />);
      act(() => { push(at(50)); push(at(55)); push(at(60)); });
      calls.length = 0;
      act(() => observers.forEach((fire) => fire()));
      const redraw = calls.filter((name) => name === "bezierCurveTo" || name === "lineTo").length;
      calls.length = 0;
      act(() => observers.forEach((fire) => fire()));
      expect(redraw).toBeGreaterThan(0);
      expect(calls.filter((name) => name === "bezierCurveTo" || name === "lineTo").length).toBe(redraw);
    } finally {
      proto.getContext = original;
    }
  });
});

describe("graph graticule", () => {
  it("draws the scale before the trace", () => {
    const calls: string[] = [];
    const proto = HTMLCanvasElement.prototype as unknown as { getContext: () => unknown };
    const original = proto.getContext;
    const recorder: object = new Proxy({}, { get: (_, name) => (typeof name === "string" ? (...args: unknown[]) => { calls.push(name); return name.startsWith("create") ? recorder : args[0]; } : undefined), set: () => true });
    proto.getContext = () => recorder;
    try {
      render(<PieceView piece={piece("graph", "frametime", { grid: "graticule" })} source={reading({ frametime: 16 })} locale="en" />);
    } finally {
      proto.getContext = original;
    }
    const firstCurve = calls.indexOf("bezierCurveTo");
    expect(firstCurve).toBeGreaterThan(0);
    // 11 vertical and 9 horizontal scale lines come first.
    expect(calls.slice(0, firstCurve).filter((name) => name === "moveTo").length).toBeGreaterThanOrEqual(20);
  });
});

describe("readout styles", () => {
  it("replaces the label with the piece text and lowercases it on request", () => {
    const { container } = render(<PieceView piece={piece("pill", "cpu_temp", { lower: true, accent: "#00ffff" }, { text: "TMP" })} source={reading({ cpu_temp: 64 })} locale="en" />);
    const label = [...container.querySelectorAll("span")].find((node) => node.textContent === "TMP")!;
    expect(label.style.textTransform).toBe("lowercase");
    expect(label.style.color).toBe("#00ffff");
  });

  it("slants the plate, keeps the text upright and draws a tag block and accent bar", () => {
    const { container } = render(<PieceView piece={piece("pill", "fps", { skew: -12, tag: "#111111", bg: "#eeeeee", border: "#ffd21a" }, { text: "FPS" })} source={reading({ fps: 87 })} locale="en" />);
    const root = container.querySelector<HTMLElement>(".pdc-hud-piece")!;
    expect(root.style.transform).toBe("skewX(-12deg)");
    expect(root.querySelector<HTMLElement>("[data-value]")!.parentElement!.style.transform).toBe("skewX(12deg)");
    expect([...root.querySelectorAll<HTMLElement>("span")].some((node) => node.style.background === "#111111")).toBe(true);
    expect([...root.querySelectorAll<HTMLElement>("span")].some((node) => node.style.background === "#ffd21a")).toBe(true);
  });

  it("a joined column paints one plate and its pieces none", () => {
    const rows = [piece("pill", "fps", { bg: "#101010", radius: 6 }), { ...piece("pill", "low1", { bg: "#101010", radius: 6 }), id: "q" }];
    const group = { key: "g", x: 0, y: 0, anchor: "tl" as const, flow: "column" as const, gap: 0, pieces: rows };
    const { container } = render(<GroupView group={group} source={reading({ fps: 60, low1: 50 })} locale="en" />);
    const plate = container.querySelector<HTMLElement>("[data-group]")!;
    expect(plate.style.background).toBe("#101010");
    for (const node of container.querySelectorAll<HTMLElement>(".pdc-hud-piece")) expect(node.style.background).toBe("");
    cleanup();
    const apart = render(<GroupView group={{ ...group, gap: 0.4 }} source={reading({ fps: 60, low1: 50 })} locale="en" />);
    expect(apart.container.querySelector<HTMLElement>("[data-group]")!.style.background).toBe("");
    expect(apart.container.querySelector<HTMLElement>(".pdc-hud-piece")!.style.background).toBe("#101010");
  });
});

describe("number marks and scrim", () => {
  it("sets the decimal mark and the degree sign of B612 in a narrow cell", () => {
    const { container } = render(<PieceView piece={piece("pill", "frametime", { font: "b612" })} source={reading({ frametime: 11.5 })} locale="en" />);
    const value = container.querySelector("[data-value]")!;
    expect(value.textContent).toBe("11.5");
    expect(value.querySelector("span")!.style.width).toBe("0.32em");
    cleanup();
    const temp = render(<PieceView piece={piece("pill", "cpu_temp", { font: "b612" })} source={reading({ cpu_temp: 64 })} locale="en" />);
    expect(temp.container.textContent).toContain("°C");
    cleanup();
    const plain = render(<PieceView piece={piece("pill", "frametime")} source={reading({ frametime: 11.5 })} locale="en" />);
    expect(plain.container.querySelector("[data-value] span")).toBeNull();
  });

  it("paints a scrim behind a group whose first piece asks for it, and no plate", () => {
    const rows = [piece("text", "fps", { scrim: true })];
    const group = { key: "g", x: 0, y: 0, anchor: "tl" as const, flow: "row" as const, gap: 1, pieces: rows };
    const { container } = render(<GroupView group={group} source={reading({ fps: 60 })} locale="en" />);
    expect(container.querySelectorAll("[data-scrim]")).toHaveLength(1);
    expect(container.querySelector<HTMLElement>("[data-group]")!.style.background).toBe("");
    cleanup();
    const bare = render(<GroupView group={{ ...group, pieces: [piece("text", "fps")] }} source={reading({ fps: 60 })} locale="en" />);
    expect(bare.container.querySelector("[data-scrim]")).toBeNull();
  });
});

describe("plate finishes", () => {
  it("draws glass as a lit tint over the plate color, with a bright rim and no blur", () => {
    const { container } = render(<PieceView piece={piece("pill", "fps", { bg: "#1b243366", finish: "glass" })} source={reading({ fps: 60 })} locale="en" />);
    const plate = container.querySelector<HTMLElement>(".pdc-hud-piece")!;
    expect(plate.style.background).toContain("linear-gradient");
    expect(plate.style.background).toContain("#1b243366");
    expect(plate.style.boxShadow).toContain("inset");
    expect(plate.style.backdropFilter ?? "").toBe("");
  });

  it("gives a joined column one CRT screen with scanlines", () => {
    expect(String(surfaceOf({ ...base, bg: "#080602f0", finish: "crt" }).background)).toMatch(/^repeating-linear-gradient.*#080602f0$/);
    const rows = [piece("pill", "fps", { bg: "#080602f0", finish: "crt" }), { ...piece("pill", "low1", { bg: "#080602f0", finish: "crt" }), id: "q" }];
    const group = { key: "g", x: 0, y: 0, anchor: "tl" as const, flow: "column" as const, gap: 0, pieces: rows };
    const { container } = render(<GroupView group={group} source={reading({ fps: 60, low1: 50 })} locale="en" />);
    for (const node of container.querySelectorAll<HTMLElement>(".pdc-hud-piece")) expect(node.style.background).toBe("");
  });

  it("draws every material with gradients and shadows only, never a blur or a filter", () => {
    for (const finish of FINISHES) {
      const look = surfaceOf({ ...base, bg: "#123456", finish });
      expect(String(look.background), finish).toMatch(/gradient|url\(/);
      expect(look.filter ?? "", finish).toBe("");
      expect(look.backdropFilter ?? "", finish).toBe("");
    }
  });

  it("frames a plate with corner brackets over its material, or cuts two corners", () => {
    const brackets = String(plateLook({ ...base, bg: "#101010", frame: "brackets", border: "#a9b86a" }).background);
    expect(brackets.match(/linear-gradient\(#a9b86a, #a9b86a\)/g)).toHaveLength(8);
    expect(brackets.endsWith("#101010")).toBe(true);
    const chamfer = plateLook({ ...base, bg: "#101010", frame: "chamfer" });
    expect(chamfer.clipPath).toMatch(/^polygon/);
  });

  it("shows the unlit segments under a seven-segment figure and prints its label in plain type", () => {
    const { container } = render(<PieceView piece={piece("pill", "frametime", { font: "seg7" })} source={reading({ frametime: 16.7 })} locale="es" />);
    expect(container.querySelector("[data-value]")!.textContent).toBe("16.7");
    expect(container.querySelector("[data-unlit]")!.textContent).toBe("88.8");
    const temp = render(<PieceView piece={piece("pill", "cpu_temp", { font: "seg7" })} source={reading({ cpu_temp: 64 })} locale="es" />).container;
    const label = [...temp.querySelectorAll<HTMLElement>("span")].find((node) => node.textContent === "CPU")!;
    expect(label.style.fontFamily).toContain("PdcHud Inter");
  });

  it("sets the caption over the value", () => {
    const { container } = render(<PieceView piece={piece("pill", "cpu_temp", { labelAbove: true })} source={reading({ cpu_temp: 64 })} locale="en" />);
    expect(container.querySelector<HTMLElement>(".pdc-hud-piece")!.style.flexDirection).toBe("column");
  });

  it("leaves a plain plate as its color", () => {
    const { container } = render(<PieceView piece={piece("pill", "fps", { bg: "#101010" })} source={reading({ fps: 60 })} locale="en" />);
    expect(container.querySelector<HTMLElement>(".pdc-hud-piece")!.style.background).toBe("#101010");
  });
});

describe("setText", () => {
  it("rewrites the text node it already has instead of replacing it", () => {
    const node = document.createElement("span");
    setText(node, "60");
    const text = node.firstChild;
    setText(node, "61");
    expect(node.firstChild).toBe(text);
    expect(node.textContent).toBe("61");
  });
});
