// @vitest-environment happy-dom
import { cleanup, render } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

vi.mock("@decky/ui", () => ({ findModuleChild: () => undefined }));

const store = {
  AddMinimumCompositionStateRequest: vi.fn(),
  ChangeMinimumCompositionStateRequest: vi.fn(),
  RemoveMinimumCompositionStateRequest: vi.fn(),
};

const load = async () => {
  vi.resetModules();
  return import("./overGameComposition");
};

beforeEach(() => {
  for (const fn of Object.values(store)) fn.mockClear();
});

afterEach(() => {
  cleanup();
  delete (globalThis as { SteamUIStore?: unknown }).SteamUIStore;
});

describe("over-game composition on the Steam beta", () => {
  it("asks the main window to draw over the game when Steam's hook cannot be found", async () => {
    (globalThis as { SteamUIStore?: unknown }).SteamUIStore = { WindowStore: { GamepadUIMainWindowInstance: { CompositionStateStore: store } } };
    const { OverGameComposition, UIComposition, canDrawOverGames } = await load();

    expect(canDrawOverGames()).toBe(true);
    const view = render(<OverGameComposition />);
    expect(store.AddMinimumCompositionStateRequest).toHaveBeenCalledWith(UIComposition.Notification, "PanelDeControl");

    view.rerender(<OverGameComposition level={UIComposition.Overlay} />);
    expect(store.ChangeMinimumCompositionStateRequest).toHaveBeenCalledWith(UIComposition.Notification, UIComposition.Overlay, "PanelDeControl");

    view.unmount();
    expect(store.RemoveMinimumCompositionStateRequest).toHaveBeenCalledWith(UIComposition.Overlay, "PanelDeControl");
  });

  it("finds the main window once Steam has created it", async () => {
    const { canDrawOverGames } = await load();
    expect(canDrawOverGames()).toBe(false);

    (globalThis as { SteamUIStore?: unknown }).SteamUIStore = { WindowStore: { GamepadUIMainWindowInstance: { CompositionStateStore: store } } };
    expect(canDrawOverGames()).toBe(true);
  });
});
