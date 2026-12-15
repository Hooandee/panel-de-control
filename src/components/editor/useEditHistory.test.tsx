// @vitest-environment happy-dom
import { act, renderHook } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { useEditHistory } from "./useEditHistory";

const setup = (limit?: number) => renderHook(() => useEditHistory<number>(0, { limit }));

describe("useEditHistory", () => {
  it("undoes and redoes pushed values", () => {
    const { result } = setup();
    act(() => { result.current.push(1); result.current.push(2); });
    expect(result.current.present).toBe(2);
    expect(result.current.canUndo).toBe(true);
    act(() => result.current.undo());
    expect(result.current.present).toBe(1);
    expect(result.current.canRedo).toBe(true);
    act(() => result.current.redo());
    expect(result.current.present).toBe(2);
    expect(result.current.canRedo).toBe(false);
  });

  it("a push after an undo drops the redo branch", () => {
    const { result } = setup();
    act(() => { result.current.push(1); result.current.push(2); });
    act(() => result.current.undo());
    act(() => result.current.push(9));
    expect(result.current.canRedo).toBe(false);
    act(() => result.current.undo());
    expect(result.current.present).toBe(1);
  });

  it("replace changes the present without a step, and accepts an updater", () => {
    const { result } = setup();
    act(() => { result.current.push(1); result.current.replace(2); result.current.replace((n) => n + 1); });
    expect(result.current.present).toBe(3);
    act(() => result.current.undo());
    expect(result.current.present).toBe(0);
    expect(result.current.canUndo).toBe(false);
  });

  it("a replace after an undo drops the redo branch", () => {
    const { result } = setup();
    act(() => { result.current.push(1); result.current.undo(); });
    act(() => result.current.replace(7));
    expect(result.current.canRedo).toBe(false);
  });

  it("keeps exactly `limit` undo steps", () => {
    for (const limit of [1, 3]) {
      const { result } = setup(limit);
      act(() => { for (let n = 1; n <= 6; n += 1) result.current.push(n); });
      let steps = 0;
      while (result.current.canUndo) { act(() => result.current.undo()); steps += 1; }
      expect(steps).toBe(limit);
    }
  });

  it("a transaction coalesces a whole drag into one step", () => {
    const { result } = setup();
    act(() => {
      result.current.begin();
      for (let n = 1; n <= 20; n += 1) result.current.replace(n);
      result.current.push(21);
      result.current.commit();
    });
    expect(result.current.present).toBe(21);
    act(() => result.current.undo());
    expect(result.current.present).toBe(0);
    expect(result.current.canUndo).toBe(false);
  });

  it("an unchanged transaction records nothing and cancel restores the start", () => {
    const { result } = setup();
    act(() => { result.current.begin(); result.current.commit(); });
    expect(result.current.canUndo).toBe(false);
    act(() => { result.current.push(5); result.current.begin(); result.current.replace(8); result.current.cancel(); });
    expect(result.current.present).toBe(5);
    act(() => result.current.undo());
    expect(result.current.present).toBe(0);
  });

  it("keeps at most `limit` steps", () => {
    const { result } = setup(3);
    act(() => { for (let n = 1; n <= 10; n += 1) result.current.push(n); });
    let steps = 0;
    while (result.current.canUndo) { act(() => result.current.undo()); steps += 1; }
    expect(steps).toBe(3);
    expect(result.current.present).toBe(7);
  });

  it("reset starts over", () => {
    const { result } = setup();
    act(() => { result.current.push(1); });
    act(() => result.current.reset());
    expect(result.current.present).toBe(0);
    expect(result.current.canUndo).toBe(false);
    act(() => result.current.reset(4));
    expect(result.current.present).toBe(4);
  });
});
