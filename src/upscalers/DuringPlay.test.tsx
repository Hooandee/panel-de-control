// @vitest-environment happy-dom
import { act, cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";

vi.mock("@decky/ui", () => ({ Navigation: { CloseSideMenus: vi.fn() } }));
vi.mock("../api", () => ({ getUpscalerLive: vi.fn(), pressUpscalerKey: vi.fn() }));
vi.mock("../i18n", () => ({ useI18n: () => ({ t: (key: string, values?: object) => values ? `${key}:${JSON.stringify(values)}` : key }) }));
const focus = vi.hoisted(() => vi.fn(() => true));
vi.mock("../themes/runtime/navigationAccess", () => ({ createThemeNavigationAccess: () => ({ focus }) }));
vi.mock("./gameHotkey", () => ({ pressUpscalerKeyInGame: vi.fn() }));
vi.mock("./parts", () => ({
  Label: ({ children }: any) => <div>{children}</div>,
  ListCard: ({ children }: any) => <div>{children}</div>,
  Note: ({ children }: any) => <div>{children}</div>,
  ListRow: ({ label, on, busy, disabled, onPress, rowRef }: any) => <button ref={rowRef} role={on === undefined ? "button" : "switch"} aria-checked={on} disabled={busy || disabled} onClick={onPress}>{label}</button>,
}));
import { pressUpscalerKeyInGame } from "./gameHotkey";
import { DuringPlay } from "./LivePanel";
const props = { appid: "548430", optiscaler: true, fg: false, live: { fps: 60, render: 471, output: 800, generating: null, canPause: true, active: true }, onGenerating: vi.fn(), onCompare: vi.fn() };
afterEach(cleanup);

it("keeps an acknowledged FPS toggle when closing the QAM unmounts the caller", async () => {
  let finish!: () => void;
  vi.mocked(pressUpscalerKeyInGame).mockImplementation(() => new Promise((resolve) => { finish = () => resolve({ pressed: "fps" }); }));
  const first = render(<DuringPlay {...props} />);
  fireEvent.click(screen.getByRole("switch"));
  first.unmount();
  const second = render(<DuringPlay {...props} />);
  expect((screen.getByRole("switch") as HTMLButtonElement).disabled).toBe(true);
  expect((screen.getByRole("button", { name: "up.play.menu" }) as HTMLButtonElement).disabled).toBe(true);
  await act(async () => finish());
  expect(screen.getByRole("switch").getAttribute("aria-checked")).toBe("true");
  second.unmount();
  render(<DuringPlay {...props} />);
  expect(screen.getByRole("switch").getAttribute("aria-checked")).toBe("true");
  vi.mocked(pressUpscalerKeyInGame).mockResolvedValue({ pressed: "fps" });
  await act(async () => fireEvent.click(screen.getByRole("switch")));
  expect(screen.getByRole("switch").getAttribute("aria-checked")).toBe("false");
});

it("hides the FPS switch where OptiScaler can't draw its counter", () => {
  render(<DuringPlay {...props} fpsCounter={false} />);
  expect(screen.queryByText("up.play.fps")).toBeNull();
  expect(screen.getByText("up.play.menu")).toBeTruthy();
});

it("shows the XeFG device limit beside a higher requested multiplier", () => {
  render(<DuringPlay {...props} fg live={{ ...props.live, requestedMultiplier: 4, maxMultiplier: 2 }} />);
  expect(screen.getByText('up.fg.xemfg.maxObserved:{"maximum":2,"requested":4}')).toBeTruthy();
});

it("hands the compare row its focus once and reports it so a remount does not take it again", async () => {
  vi.useFakeTimers();
  const onCompareFocused = vi.fn();
  render(<DuringPlay {...props} focusCompare onCompareFocused={onCompareFocused} />);
  await act(async () => { await vi.advanceTimersByTimeAsync(10); });
  vi.useRealTimers();
  expect(focus).toHaveBeenCalledWith(screen.getByRole("button", { name: "up.play.compare" }));
  expect(onCompareFocused).toHaveBeenCalledTimes(1);
});
