// @vitest-environment happy-dom
import { act, cleanup, render } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";

import type { HudPiece, HudSnapshot } from "../core/types";
import { PieceView, type LiveSource } from "./pieces";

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
