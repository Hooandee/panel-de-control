// @vitest-environment happy-dom
import { render, act } from "@testing-library/react";
import { useRef } from "react";
import { afterEach, beforeEach, expect, it, vi } from "vitest";

const focus = vi.hoisted(() => vi.fn());
vi.mock("../themes/runtime/navigationAccess", () => ({ createThemeNavigationAccess: () => ({ focus }) }));
import { useDeferredFocus } from "./useDeferredFocus";

const Probe = ({ onFocused }: { onFocused: () => void }) => {
  const ref = useRef<HTMLDivElement>(null);
  useDeferredFocus(ref, true, onFocused);
  return <div ref={ref} />;
};
beforeEach(() => { vi.useFakeTimers(); focus.mockReset(); });
afterEach(() => { vi.useRealTimers(); });

it("reports focus only once it really moved", async () => {
  focus.mockReturnValue(true);
  const onFocused = vi.fn();
  render(<Probe onFocused={onFocused} />);
  await act(async () => { await vi.advanceTimersByTimeAsync(10); });
  expect(onFocused).toHaveBeenCalledTimes(1);
});

it("retries a refused focus once and reports after it succeeds", async () => {
  focus.mockReturnValueOnce(false).mockReturnValue(true);
  const onFocused = vi.fn();
  render(<Probe onFocused={onFocused} />);
  await act(async () => { await vi.advanceTimersByTimeAsync(10); });
  expect(onFocused).not.toHaveBeenCalled();
  await act(async () => { await vi.advanceTimersByTimeAsync(200); });
  expect(focus).toHaveBeenCalledTimes(2);
  expect(onFocused).toHaveBeenCalledTimes(1);
});

it("gives up after the retry without reporting", async () => {
  focus.mockReturnValue(false);
  const onFocused = vi.fn();
  render(<Probe onFocused={onFocused} />);
  await act(async () => { await vi.advanceTimersByTimeAsync(1000); });
  expect(focus).toHaveBeenCalledTimes(2);
  expect(onFocused).not.toHaveBeenCalled();
});
