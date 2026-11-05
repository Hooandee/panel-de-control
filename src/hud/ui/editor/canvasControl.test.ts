import { describe, expect, it } from "vitest";

import { IDLE, controlStep, type ControlState } from "./canvasControl";

const points = [
  { code: "a", x: 0.1, y: 0.1 },
  { code: "b", x: 0.5, y: 0.1 },
  { code: "c", x: 0.1, y: 0.8 },
];

const run = (events: Parameters<typeof controlStep>[1][], start: ControlState = IDLE) => {
  let state = start;
  const actions: unknown[] = [];
  for (const event of events) {
    const step = controlStep(state, event, points);
    state = step.state;
    if (step.action) actions.push(step.action);
  }
  return { state, actions };
};

describe("canvas control with a controller", () => {
  it("A enters piece picking on the first piece, the pad picks by direction", () => {
    const { state, actions } = run([{ type: "activate" }, { type: "direction", direction: "right" }]);
    expect(state).toEqual({ mode: "pick", selected: "b" });
    expect(actions).toEqual([{ type: "select", id: "a" }, { type: "select", id: "b" }]);
  });

  it("a direction with nothing that way is not consumed so focus can leave", () => {
    const step = controlStep({ mode: "pick", selected: "b" }, { type: "direction", direction: "right" }, points);
    expect(step.consumed).toBe(false);
  });

  it("A grabs, the pad moves in small steps, shoulders in big ones, A drops", () => {
    const { state, actions } = run([
      { type: "activate" }, { type: "activate" },
      { type: "direction", direction: "down" }, { type: "shoulder" , direction: "right" }, { type: "activate" },
    ]);
    expect(state).toEqual({ mode: "pick", selected: "a" });
    expect(actions).toEqual([
      { type: "select", id: "a" },
      { type: "grab", id: "a" },
      { type: "move", id: "a", dx: 0, dy: 0.01 },
      { type: "move", id: "a", dx: 0.05, dy: 0 },
      { type: "drop", id: "a" },
    ]);
  });

  it("B while holding puts the piece back, B while picking leaves the canvas", () => {
    const { state, actions } = run([{ type: "activate" }, { type: "activate" }, { type: "direction", direction: "left" }, { type: "cancel" }, { type: "cancel" }]);
    expect(state).toEqual(IDLE);
    expect(actions.slice(-2)).toEqual([{ type: "revert", id: "a" }, { type: "leave" }]);
  });

  it("does nothing without pieces", () => {
    const step = controlStep(IDLE, { type: "activate" }, []);
    expect(step.state).toEqual(IDLE);
    expect(step.consumed).toBe(false);
  });
});
