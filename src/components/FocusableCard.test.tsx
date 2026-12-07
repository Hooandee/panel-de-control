// @vitest-environment happy-dom
import { act, cleanup, fireEvent, render } from "@testing-library/react";
import { forwardRef } from "react";
import { afterEach, expect, it, vi } from "vitest";

const focus = vi.hoisted(() => vi.fn(() => true));
vi.mock("@decky/ui", () => ({ Focusable: forwardRef(({ children, style, onGamepadFocus, onGamepadBlur }: any, ref: any) => <div ref={ref} style={style} data-testid="card" onFocus={onGamepadFocus} onBlur={onGamepadBlur}>{children}</div>) }));
vi.mock("../themes/runtime/navigationAccess", () => ({ createThemeNavigationAccess: () => ({ focus }) }));
import { FocusableCard } from "./FocusableCard";

afterEach(() => { cleanup(); focus.mockClear(); });

it("takes focus and scrolls into view when asked to on mount", async () => {
  vi.useFakeTimers();
  const restored = vi.fn();
  const scroll = vi.fn();
  HTMLElement.prototype.scrollIntoView = scroll;
  render(<FocusableCard onActivate={() => undefined} focusOnMount onFocusRestored={restored}>row</FocusableCard>);
  await act(async () => { vi.runAllTimers(); });
  vi.useRealTimers();
  expect(focus).toHaveBeenCalledOnce();
  expect(scroll).toHaveBeenCalledOnce();
  expect(restored).toHaveBeenCalledOnce();
});

it("leaves focus alone by default", async () => {
  render(<FocusableCard onActivate={() => undefined}>row</FocusableCard>);
  await new Promise((resolve) => setTimeout(resolve, 5));
  expect(focus).not.toHaveBeenCalled();
});

it("focus paints the ring without scaling or resizing the row", () => {
  const { getByTestId } = render(<FocusableCard onActivate={() => undefined}>row</FocusableCard>);
  const card = getByTestId("card");
  const rest = { transform: card.style.transform, padding: card.style.padding, border: card.style.border };
  fireEvent.focus(card);
  expect(card.style.boxShadow).not.toBe("");
  expect(card.style.transform).toBe(rest.transform);
  expect(card.style.transform).not.toContain("scale");
  expect(card.style.padding).toBe(rest.padding);
  expect(card.style.border).toBe(rest.border);
});
