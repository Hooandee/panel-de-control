// @vitest-environment happy-dom
import { HTMLAttributes, ReactNode } from "react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { act, cleanup, fireEvent, render, screen } from "@testing-library/react";

vi.mock("@decky/ui", () => ({
  Focusable: ({ children, onActivate, noFocusRing: _noFocusRing, ...props }: { children?: ReactNode; onActivate?: () => void; noFocusRing?: boolean } & HTMLAttributes<HTMLDivElement>) => (
    <div data-focusable={onActivate ? "true" : undefined} {...props}>{children}</div>
  ),
  PanelSectionRow: ({ children }: { children?: ReactNode }) => <div>{children}</div>,
  SliderField: ({ tooltip, onChange }: { tooltip: string; onChange: (value: number) => void }) => (
    <button role="slider" aria-label={tooltip} aria-valuenow={0} onClick={() => onChange(65)} />
  ),
}));

const mocks = vi.hoisted(() => ({ applyLimits: vi.fn(() => Promise.resolve(true)), power: {} as Record<string, unknown> }));

vi.mock("../desktop/useDesktop", () => ({
  useDesktopState: () => ({
    state: {
      enabled: true,
      automatic: true,
      manual_enabled: false,
      power: {
        supported: true,
        cpu_supported: false,
        cpu_policy_supported: true,
        cpu_policy: "balanced",
        gpu_supported: true,
        mode: "free",
        cpu_w: null,
        gpu_w: 110,
        cpu_min_w: 0,
        cpu_max_w: 0,
        gpu_min_w: 55,
        gpu_max_w: 110,
        presets: {},
        ...mocks.power,
      },
      telemetry: {
        cpu_watts: null,
        gpu_watts: 18,
        gpu_busy: 12,
        gpu_clock_mhz: 809,
        gpu_clock_max_mhz: 2500,
        vram_used_mb: 1536,
        vram_total_mb: 8192,
      },
      cpu: null,
    },
    applyMode: vi.fn(),
    applyLimits: mocks.applyLimits,
  }),
}));

vi.mock("../i18n", () => ({
  useI18n: () => ({
    t: (key: string, values?: Record<string, number>) => ({
      "desktop.cpu.policy.balanced": "Equilibrada",
      "desktop.cpu.short": "CPU",
      "desktop.gpu.limit": "Límite gráfico",
      "desktop.power.available": "Límite gráfico",
      "desktop.power.range": `Rango confirmado: ${values?.min}–${values?.max} W`,
      "desktop.metric.unavailable": "No disponible",
    })[key] ?? key,
  }),
}));

import { DesktopPowerCard } from "./DesktopPowerCard";

describe("DesktopPowerCard desktop hierarchy", () => {
  afterEach(() => { cleanup(); vi.useRealTimers(); mocks.power = {}; mocks.applyLimits.mockClear(); });

  it("keeps CPU policy outside the narrow hero and after the power slider", () => {
    render(<DesktopPowerCard />);

    const hero = screen.getByTestId("desktop-power-hero");
    const slider = screen.getByTestId("desktop-slider-viewport");
    const policy = screen.getByTestId("desktop-cpu-policy");

    expect(hero.contains(policy)).toBe(false);
    expect(policy.textContent).toBe("CPU · Equilibrada");
    expect(slider.compareDocumentPosition(policy) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
  });

  it("keeps desktop mode pills compact within their declared height", () => {
    render(<DesktopPowerCard />);

    const free = screen.getByTitle("desktop.mode.free");
    expect(free.style.boxSizing).toBe("border-box");
    expect(free.style.height).toBe("32px");
    expect(free.style.minHeight).toBe("0px");
    expect(free.style.padding).toBe("4px 5px");
  });

  it("uses the short graphics-limit label throughout the narrow card", () => {
    render(<DesktopPowerCard />);

    expect(screen.getAllByText("Límite gráfico")).toHaveLength(2);
    expect(document.body.textContent).not.toContain("Límite de potencia de la gráfica");
  });

  it("uses one compact focus anchor for all telemetry below the power slider", () => {
    render(<DesktopPowerCard />);

    const slider = screen.getByTestId("desktop-slider-viewport");
    const metrics = screen.getByTestId("desktop-power-metrics");
    const gpuDraw = screen.getByTestId("desktop-metric-gpu-draw");

    expect(metrics.dataset.focusable).toBe("true");
    expect(metrics.getAttribute("role")).toBe("group");
    expect(slider.compareDocumentPosition(metrics) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
    expect(gpuDraw.style.justifyContent).toBe("flex-start");
    expect(gpuDraw.style.gap).toBe("2px");
    expect(gpuDraw.style.boxSizing).toBe("border-box");
  });

  it("sends only the limit that was moved", () => {
    vi.useFakeTimers();
    mocks.power = { cpu_supported: true, cpu_w: 88, cpu_min_w: 30, cpu_max_w: 88 };
    render(<DesktopPowerCard />);

    fireEvent.click(screen.getByRole("slider", { name: "desktop.cpu.limit" }));
    vi.advanceTimersByTime(300);
    expect(mocks.applyLimits).toHaveBeenLastCalledWith(65, null);
    fireEvent.click(screen.getByRole("slider", { name: "Límite gráfico" }));
    vi.advanceTimersByTime(300);
    expect(mocks.applyLimits).toHaveBeenLastCalledWith(null, 65);
  });

  it("says why a component has no control and leads with the one that has it", () => {
    mocks.power = { cpu_supported: true, cpu_w: 45, cpu_min_w: 8, cpu_max_w: 54, gpu_supported: false, gpu_w: null, gpu_min_w: null, gpu_max_w: null, gpu_reason: "shared" };
    render(<DesktopPowerCard />);

    expect(screen.getByTestId("desktop-power-dial-value").textContent).toBe("45W");
    expect(screen.getByTestId("desktop-gpu-note").textContent).toBe("desktop.gpu.reason.shared");
    expect(screen.queryByTestId("desktop-cpu-note")).toBeNull();
  });

  it("goes back to the real value and says so when it is not taken", async () => {
    vi.useFakeTimers();
    mocks.power = { cpu_supported: true, cpu_w: 88, cpu_min_w: 30, cpu_max_w: 88 };
    mocks.applyLimits.mockResolvedValueOnce(false);
    render(<DesktopPowerCard />);
    const watts = () => screen.getByRole("group", { name: "desktop.cpu.limit" }).textContent;

    fireEvent.click(screen.getByRole("slider", { name: "desktop.cpu.limit" }));
    expect(watts()).toContain("65 W");
    await act(async () => { await vi.advanceTimersByTimeAsync(300); });
    expect(watts()).not.toContain("65 W");
    expect(screen.getByTestId("desktop-power-failed")).toBeTruthy();
  });

  it("does not claim to hold anything while the processor is free", () => {
    mocks.power = { cpu_supported: true, cpu_averaged: true, cpu_w: null, cpu_min_w: 15, cpu_max_w: 90 };
    render(<DesktopPowerCard />);

    expect(screen.getByRole("group", { name: "desktop.cpu.limit" }).textContent).toContain("desktop.cpu.unlimited");
    expect(screen.queryByTestId("desktop-cpu-note")).toBeNull();
  });
});
