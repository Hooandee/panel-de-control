import { nextPoint, type Direction, type MapPoint } from "../../../platform/directional";

export type ControlState = { mode: "idle" } | { mode: "pick" | "grab"; selected: string };

export type ControlEvent =
  | { type: "activate" }
  | { type: "cancel" }
  | { type: "direction"; direction: Direction };

export type ControlAction =
  | { type: "select" | "grab" | "drop"; id: string }
  | { type: "move"; id: string; dx: number; dy: number }
  | { type: "leave" };

export const IDLE: ControlState = { mode: "idle" };
/** One d-pad press moves a piece one percent of the screen. */
export const STEP = 0.01;

const VECTOR: Record<Direction, [number, number]> = { up: [0, -1], down: [0, 1], left: [-1, 0], right: [1, 0] };

interface Step { state: ControlState; action?: ControlAction; consumed: boolean }

/**
 * A picks a piece (the selected one, else the first), A again grabs it, the pad moves it, A drops it.
 * B steps back one level: release, then leave the canvas; once idle it is not consumed, so it closes the editor.
 */
export function controlStep(state: ControlState, event: ControlEvent, points: readonly MapPoint[], current: string | null = null): Step {
  if (state.mode === "idle") {
    if (event.type !== "activate" || points.length === 0) return { state, consumed: false };
    const first = points.find((point) => point.code === current)?.code ?? points[0].code;
    return { state: { mode: "pick", selected: first }, action: { type: "select", id: first }, consumed: true };
  }
  const id = state.selected;
  if (state.mode === "pick") {
    switch (event.type) {
      case "activate": return { state: { mode: "grab", selected: id }, action: { type: "grab", id }, consumed: true };
      case "cancel": return { state: IDLE, action: { type: "leave" }, consumed: true };
      case "direction": {
        const from = points.find((point) => point.code === id);
        const next = from ? nextPoint(from, points, event.direction) : points[0]?.code ?? null;
        if (!next) return { state, consumed: false };
        return { state: { mode: "pick", selected: next }, action: { type: "select", id: next }, consumed: true };
      }
    }
  }
  switch (event.type) {
    case "activate":
    case "cancel": return { state: { mode: "pick", selected: id }, action: { type: "drop", id }, consumed: true };
    default: {
      const [x, y] = VECTOR[event.direction];
      return { state, action: { type: "move", id, dx: x * STEP, dy: y * STEP }, consumed: true };
    }
  }
}
