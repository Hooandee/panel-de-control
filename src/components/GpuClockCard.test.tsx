// @vitest-environment happy-dom
import { cleanup, render, screen } from "@testing-library/react";
import type { ReactNode } from "react";
import { afterEach, describe, expect, it, vi } from "vitest";

const profileState = vi.hoisted(() => ({ manual: false, boost: false }));
vi.mock("@decky/ui", () => ({
  Focusable: ({ children }: { children: ReactNode }) => <div>{children}</div>,
  ToggleField: () => <div>gpu-toggle</div>,
}));
vi.mock("../i18n", () => ({ useI18n: () => ({ t: (key: string) => key }) }));
vi.mock("./Collapsible", () => ({ Collapsible: ({ children }: { children: ReactNode }) => <div>{children}</div> }));
vi.mock("./ContainedSlider", () => ({ ContainedSlider: () => null }));
vi.mock("../gpu/useGpuClock", () => ({ useGpuClock: () => ({
  state: { supported: true, range_min: 200, range_max: 1600, min: 200, max: 1600, manual: profileState.manual, cpu_boost_overrides: profileState.boost },
  setManual: vi.fn(), setWindow: vi.fn(),
}) }));
import { GpuClockCard } from "./GpuClockCard";

describe("GPU limit under a CPU boost", () => {
  afterEach(() => { cleanup(); profileState.manual = false; profileState.boost = false; });
  it("warns that the PS5 can exceed a manual limit while boost is on", () => {
    profileState.manual = true;
    profileState.boost = true;
    render(<GpuClockCard />);
    expect(screen.getByText("gpu.clock.boostOverrides")).toBeTruthy();
  });
  it("stays quiet without a manual limit", () => {
    profileState.boost = true;
    render(<GpuClockCard />);
    expect(screen.queryByText("gpu.clock.boostOverrides")).toBeNull();
  });
});
