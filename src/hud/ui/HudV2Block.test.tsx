// @vitest-environment happy-dom
import { act, cleanup, fireEvent, render, screen } from "@testing-library/react";
import type { ReactNode } from "react";
import { afterEach, describe, expect, it, vi } from "vitest";

import type { HudSettings, HudState } from "../core/types";
import { HudRuntime } from "../steam/runtime";
import { HudStream } from "../steam/stream";
import { HudV2Block } from "./HudV2Block";

const platform = vi.hoisted(() => ({ canDraw: true, steamMaster: false as boolean | null }));

vi.mock("@decky/ui", () => ({
  Focusable: ({ children, onActivate, onClick, ...props }: { children?: ReactNode; onActivate?: () => void; onClick?: () => void }) => (
    <div {...props} onClick={() => { onActivate?.(); onClick?.(); }}>{children}</div>
  ),
  PanelSectionRow: ({ children }: { children: ReactNode }) => <div>{children}</div>,
  ToggleField: ({ label, checked, disabled, onChange }: { label: string; checked: boolean; disabled?: boolean; onChange: (v: boolean) => void }) => (
    <button disabled={disabled} aria-pressed={checked} onClick={() => onChange(!checked)}>{label}</button>
  ),
}));
vi.mock("../../i18n", () => ({ useI18n: () => ({ lang: "es", t: (key: string) => key }) }));
vi.mock("../../platform/overGameComposition", () => ({ canDrawOverGames: () => platform.canDraw }));
vi.mock("../../mangohud/steamOverlay", () => ({ steamOverlay: { diagnostics: () => ({ master_enabled: platform.steamMaster }) } }));

const settings = (overrides: Partial<HudSettings> = {}): HudSettings => ({
  version: 1, enabled: true, mode: "v2", active: "gallery:cristal", rateHz: 2, layouts: {}, ...overrides,
});

function setup(state: HudState) {
  const save = vi.fn(async (next: HudSettings) => next);
  const runtime = new HudRuntime({
    gameSessions: { current: () => null, subscribe: () => () => undefined },
    stream: new HudStream({ listen: () => () => undefined, watch: async () => true }),
    rpc: { getState: async () => state, save },
  });
  runtime.adopt(state);
  return { runtime, save };
}

afterEach(() => {
  cleanup();
  vi.useRealTimers();
  platform.canDraw = true;
  platform.steamMaster = false;
});

describe("custom HUD block", () => {
  it("saves the chosen built-in design", async () => {
    const { runtime, save } = setup({ settings: settings(), capabilities: { fps: true }, fpsSource: "gamescope" });
    render(<HudV2Block runtime={runtime} />);
    await act(async () => fireEvent.click(screen.getByText("hud2.design.telemetria")));
    expect(save).toHaveBeenCalledWith(expect.objectContaining({ active: "gallery:telemetria" }));
  });

  it("warns and offers the classic HUD when Steam cannot draw over games", async () => {
    platform.canDraw = false;
    const { runtime, save } = setup({ settings: settings(), capabilities: {}, fpsSource: "gamescope" });
    render(<HudV2Block runtime={runtime} />);
    expect(screen.getByText("hud2.noOverlay")).toBeTruthy();
    expect((screen.getByText("hud2.show") as HTMLButtonElement).disabled).toBe(true);
    await act(async () => fireEvent.click(screen.getByText("hud2.useClassic")));
    expect(save).toHaveBeenCalledWith(expect.objectContaining({ mode: "classic" }));
  });

  it("tells when Decky never drew the overlay", () => {
    vi.useFakeTimers();
    const { runtime } = setup({ settings: settings(), capabilities: {}, fpsSource: "gamescope" });
    render(<HudV2Block runtime={runtime} />);
    expect(screen.queryByText("hud2.noGlobals")).toBeNull();
    act(() => vi.advanceTimersByTime(6100));
    expect(screen.getByText("hud2.noGlobals")).toBeTruthy();
  });

  it("does not warn once the overlay has mounted", () => {
    vi.useFakeTimers();
    const { runtime } = setup({ settings: settings(), capabilities: {}, fpsSource: "gamescope" });
    runtime.markOverlayMounted();
    render(<HudV2Block runtime={runtime} />);
    act(() => vi.advanceTimersByTime(6100));
    expect(screen.queryByText("hud2.noGlobals")).toBeNull();
  });

  it("previews missing sensors as a dash and explains missing FPS", () => {
    const { runtime } = setup({ settings: settings({ active: "gallery:telemetria" }), capabilities: { fps: false, gpu_temp: false }, fpsSource: "missing" });
    const { container } = render(<HudV2Block runtime={runtime} />);
    expect(screen.getByText("hud2.noFps")).toBeTruthy();
    expect(container.querySelector('[data-piece="fps"] [data-value]')?.textContent).toBe("—");
    expect(container.querySelector('[data-piece="temp"] [data-value]')?.textContent).toBe("—");
    expect(container.querySelector('[data-piece="cpu"] [data-value]')?.textContent).toBe("42");
  });

  it("points out Steam's own overlay when both would show", () => {
    platform.steamMaster = true;
    const { runtime } = setup({ settings: settings(), capabilities: {}, fpsSource: "gamescope" });
    render(<HudV2Block runtime={runtime} />);
    expect(screen.getByText("hud2.steamHudOn")).toBeTruthy();
  });
});
