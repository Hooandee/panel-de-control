// @vitest-environment happy-dom
import { act, cleanup, fireEvent, render, screen } from "@testing-library/react";
import type { ReactNode } from "react";
import { afterEach, describe, expect, it, vi } from "vitest";

import type { HudSettings } from "../../core/types";
import { HudRuntime } from "../../steam/runtime";
import { HudStream } from "../../steam/stream";
import { HudEditor } from "./HudEditor";

vi.mock("@decky/ui", () => ({
  Focusable: ({ children, style }: { children?: ReactNode; style?: object }) => <div style={style}>{children}</div>,
  DialogButton: ({ children, onClick, disabled, "aria-label": label }: { children?: ReactNode; onClick?: () => void; disabled?: boolean; "aria-label"?: string }) => (
    <button disabled={disabled} aria-label={label} onClick={onClick}>{children}</button>
  ),
  ModalRoot: ({ children }: { children?: ReactNode }) => <div>{children}</div>,
  TextField: ({ value, onChange }: { value: string; onChange: (e: { target: { value: string } }) => void }) => <input value={value} onChange={(e) => onChange({ target: { value: e.target.value } })} />,
  GamepadButton: { DIR_UP: 9, DIR_DOWN: 10, DIR_LEFT: 11, DIR_RIGHT: 12, BUMPER_LEFT: 5, BUMPER_RIGHT: 6 },
}));
vi.mock("../../../i18n", () => ({ useI18n: () => ({ lang: "es", t: (key: string) => key }) }));

class Observer { observe() { /* sized by the test */ } disconnect() { /* nothing to release */ } }
(globalThis as { ResizeObserver?: unknown }).ResizeObserver = Observer;

function setup(capabilities: Record<string, boolean> = {}) {
  const own = { id: "mine-1", name: "Mío", mode: "free" as const, pieces: [] };
  const settings: HudSettings = { version: 1, enabled: true, mode: "v2", active: "mine-1", rateHz: 2, layouts: { "mine-1": own } };
  const save = vi.fn(async (next: HudSettings) => next);
  const runtime = new HudRuntime({
    gameSessions: { current: () => null, subscribe: () => () => undefined },
    stream: new HudStream({ listen: () => () => undefined, watch: async () => true }),
    rpc: { getState: async () => ({ settings, capabilities, fpsSource: "gamescope" }), save },
  });
  runtime.adopt({ settings, capabilities, fpsSource: "gamescope" });
  return { runtime, save };
}

afterEach(() => {
  cleanup();
  vi.useRealTimers();
});

describe("HUD editor", () => {
  it("adds a piece, shows it at once and saves shortly after", async () => {
    vi.useFakeTimers();
    const { runtime, save } = setup();
    const { container } = render(<HudEditor runtime={runtime} layoutId="mine-1" />);
    fireEvent.click(screen.getByText("hud2.metric.fps"));
    expect(container.querySelectorAll(".pdc-hud-piece")).toHaveLength(1);
    expect(save).not.toHaveBeenCalled();
    await act(async () => vi.advanceTimersByTime(700));
    expect(save.mock.calls[0][0].layouts["mine-1"].pieces[0]).toMatchObject({ metric: "fps", shape: "pill" });
  });

  it("closing saves what is still waiting", async () => {
    const { runtime, save } = setup();
    const closeModal = vi.fn();
    render(<HudEditor runtime={runtime} layoutId="mine-1" closeModal={closeModal} />);
    fireEvent.click(screen.getByText("hud2.metric.cpu_temp"));
    fireEvent.click(screen.getByText("hud2.editor.close"));
    expect(save).toHaveBeenCalledTimes(1);
    expect(closeModal).toHaveBeenCalled();
  });

  it("metrics the machine cannot read are offered but disabled", () => {
    const { runtime } = setup({ gpu_temp: false });
    render(<HudEditor runtime={runtime} layoutId="mine-1" />);
    expect((screen.getByText("hud2.metric.gpu_temp") as HTMLButtonElement).disabled).toBe(true);
  });

  it("selecting the new piece opens its style and removing it clears the canvas", () => {
    const { runtime } = setup();
    const { container } = render(<HudEditor runtime={runtime} layoutId="mine-1" />);
    fireEvent.click(screen.getByText("hud2.metric.fps"));
    expect(screen.getByText("hud2.editor.shape")).toBeTruthy();
    fireEvent.click(screen.getByText("hud2.editor.shape.gauge"));
    expect(container.querySelector('[data-piece="fps-1"] svg')).toBeTruthy();
    fireEvent.click(screen.getByText("hud2.editor.remove"));
    expect(container.querySelectorAll(".pdc-hud-piece")).toHaveLength(0);
  });
});
