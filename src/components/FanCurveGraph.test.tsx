// @vitest-environment happy-dom
import { cleanup, fireEvent, render } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import type { Point } from "../fans/curve";

import { FanCurveGraph } from "./FanCurveGraph";

describe("FanCurveGraph axis", () => {
  afterEach(cleanup);

  const saved: Point[] = [[34, 95], [41, 95], [50, 95], [59, 186], [100, 255], [100, 255], [100, 255], [100, 255]];
  const separated: Point[] = [...saved.slice(0, 4), [69, 195], [80, 205], [90, 220], [100, 235]];

  function drag(points: Point[], index: number) {
    const change = vi.fn();
    const { container } = render(<FanCurveGraph points={points} editable liveTemp={null} onChange={change} />);
    const svg = container.querySelector("svg")!;
    svg.getBoundingClientRect = () => new DOMRect(0, 0, 322, 172);
    const dot = svg.querySelectorAll("circle")[index];
    const input = { pointerId: 7, buttons: 1, clientX: Number(dot.getAttribute("cx")) + 30,
      clientY: Number(dot.getAttribute("cy")) + 10 };
    fireEvent.pointerDown(dot, input);
    return { svg, change, input };
  }

  it("separates all four saved overlapping handles without replacing the curve", () => {
    let points = saved;
    for (const index of [4, 5, 6, 7]) {
      const { svg, input, change } = drag(points, 7);
      const [temp, pwm] = separated[index];
      fireEvent.pointerMove(svg, { ...input, clientX: 30 + (temp - 30) * 4, clientY: 10 + (1 - pwm / 255) * 140 });
      points = change.mock.calls[0][0];
      expect(points).toEqual([...separated.slice(0, index + 1), ...saved.slice(index + 1)]);
      cleanup();
    }
  });

  it("accepts a new drag after capture failed", () => {
    const { svg, input, change } = drag(separated, 4);
    fireEvent.pointerCancel(svg, input);
    svg.setPointerCapture = vi.fn().mockImplementationOnce(() => { throw new Error("pointer gone"); });
    const dot = svg.querySelectorAll("circle")[4];
    fireEvent.pointerDown(dot, input);
    fireEvent.pointerDown(dot, { ...input, pointerId: 9 });
    fireEvent.pointerMove(svg, { ...input, pointerId: 9, clientX: 186 + 8 });
    expect(change).toHaveBeenCalledOnce();
  });

  it("never pushes adjacent handles when the pointer leaves the plot", () => {
    const { svg, input, change } = drag(separated, 4);
    fireEvent.pointerMove(svg, { ...input, clientX: 500, clientY: -10 });
    const next = change.mock.calls[0][0];
    expect(next.slice(5)).toEqual(separated.slice(5));
    expect(next[4][0]).toBeLessThan(80);
    expect(next[4][1]).toBeLessThanOrEqual(205);
  });

  it("ignores stationary input, another pointer and movement after capture is lost", () => {
    const { svg, input, change } = drag(separated, 4);
    fireEvent.pointerMove(svg, input);
    fireEvent.pointerMove(svg, { ...input, pointerId: 8, clientX: 500 });
    fireEvent.lostPointerCapture(svg, input);
    fireEvent.pointerMove(svg, { ...input, clientX: 500 });
    expect(change).not.toHaveBeenCalled();
  });

  it("writes the percent sign on each Y label instead of a stray one over the 100", () => {
    const { container } = render(
      <FanCurveGraph points={[[40, 0], [95, 255]]} liveTemp={null} editable={false} onChange={() => {}} />,
    );
    const texts = Array.from(container.querySelectorAll("text")).map((node) => node.textContent);
    expect(texts).toEqual(expect.arrayContaining(["0%", "50%", "100%", "°C"]));
    expect(texts).not.toContain("%");
  });
});
