// @vitest-environment happy-dom
import type { ReactNode } from "react";
import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import type { EcoState } from "../api";
import { EcoCard } from "./EcoCard";

vi.mock("@decky/ui", () => ({
  PanelSectionRow: ({ children }: { children: ReactNode }) => <div>{children}</div>,
  ToggleField: ({ label, description }: { label: ReactNode; description: string }) => (
    <div>{label}<p>{description}</p></div>
  ),
}));
vi.mock("../i18n", () => ({ useI18n: () => ({ t: (key: string) => key }) }));

const state: EcoState = {
  enabled: false,
  tdp_min_w: 8,
  affects_boost: true,
  wake_brightness: 40,
  screen_off: true,
  screen_asleep: false,
};

afterEach(cleanup);

describe("download mode effects", () => {
  it("only describes and displays the screen when the power effects are unavailable", () => {
    const screenOnly: EcoState = { ...state, affects_tdp: false, affects_boost: false, screen_off: false };
    render(<EcoCard state={screenOnly} onToggle={vi.fn()} />);

    expect(screen.getByText("system.eco.desc.screenOnly")).toBeTruthy();
    expect(screen.getByText("system.eco.value.screenBlack")).toBeTruthy();
    expect(screen.queryByText("system.eco.row.tdp")).toBeNull();
    expect(screen.queryByText("system.eco.row.turbo")).toBeNull();
  });

  it("shows the available effects with state from older backends", () => {
    render(<EcoCard state={state} onToggle={vi.fn()} />);

    expect(screen.getByText("system.eco.desc")).toBeTruthy();
    expect(screen.getByText("system.eco.row.tdp")).toBeTruthy();
    expect(screen.getByText("system.eco.row.turbo")).toBeTruthy();
    expect(screen.getByText("system.eco.value.screenOff")).toBeTruthy();
  });
});
