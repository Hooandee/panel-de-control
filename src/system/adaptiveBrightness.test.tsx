// @vitest-environment happy-dom
import { act, cleanup, fireEvent, render, renderHook, screen } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";
import { AdaptiveBrightness } from "../components/AdaptiveBrightness";
import { useAdaptiveBrightness } from "./useAdaptiveBrightness";
import { displayReportContext } from "../report/logic";

const h = vi.hoisted(() => ({
  settings: { is_adaptive_brightness_available: true, display_adaptive_brightness_enabled: true },
  set: vi.fn(), notify: () => {}, unregister: vi.fn(),
}));
vi.mock("@decky/ui", () => ({
  findModuleChild: (find: (module: object) => unknown) => find({ store: class {
    static Get() { return new this(); }
    msgSettings = h.settings;
    SetDisplayAdaptiveBrightnessEnabled(value: boolean) { h.set(value); }
  } }),
  ToggleField: ({ checked, onChange }: { checked: boolean; onChange: (v: boolean) => void }) =>
    <button aria-pressed={checked} onClick={() => onChange(!checked)} />,
}));
vi.mock("../i18n", () => ({ useI18n: () => ({ t: (key: string) => key }) }));

afterEach(() => {
  cleanup();
  vi.useRealTimers();
  vi.unstubAllGlobals();
  vi.clearAllMocks();
  h.settings.is_adaptive_brightness_available = true;
  h.settings.display_adaptive_brightness_enabled = true;
});

it("includes Steam's adaptive mode in a report without opening the brightness card", () => {
  vi.stubGlobal("SteamClient", { System: { RegisterForSettingsChanges: () => undefined } });
  const { result } = renderHook(() => useAdaptiveBrightness());
  expect(displayReportContext(["system"], {}, result.current)).toMatchObject({
    display: { brightness: { adaptive_available: true, adaptive: true } },
  });
  expect(h.set).not.toHaveBeenCalled();
});

it("reads back the setting even when Steam sends no change notification", async () => {
  vi.useFakeTimers();
  vi.stubGlobal("SteamClient", { System: { RegisterForSettingsChanges: () => undefined } });
  const { result } = renderHook(() => useAdaptiveBrightness());
  act(() => result.current.setEnabled(false));
  h.settings.display_adaptive_brightness_enabled = false;
  await act(() => vi.advanceTimersByTimeAsync(500));
  expect(result.current.enabled).toBe(false);
});

it("lets the Go S use its saved brightness and follows Steam's confirmation", async () => {
  vi.useFakeTimers();
  vi.stubGlobal("SteamClient", { System: { RegisterForSettingsChanges(cb: () => void) {
    h.notify = cb;
    return { unregister: h.unregister };
  } } });
  const view = render(<AdaptiveBrightness />);
  const toggle = screen.getByRole("button");
  expect(toggle.getAttribute("aria-pressed")).toBe("true");
  fireEvent.click(toggle);
  expect(h.set).toHaveBeenCalledWith(false);
  expect(toggle.getAttribute("aria-pressed")).toBe("true");
  await act(async () => {
    h.notify();
    await Promise.resolve();
    h.settings.display_adaptive_brightness_enabled = false;
    await vi.runOnlyPendingTimersAsync();
  });
  expect(toggle.getAttribute("aria-pressed")).toBe("false");
  await act(async () => {
    h.settings.is_adaptive_brightness_available = false;
    h.notify();
    await vi.runOnlyPendingTimersAsync();
  });
  expect(screen.queryByRole("button")).toBeNull();
  view.unmount();
  expect(h.unregister).toHaveBeenCalledOnce();
});
