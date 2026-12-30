// @vitest-environment happy-dom
import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import type { CpuState } from "../api";
import { CpuCard } from "./CpuCard";

vi.mock("@decky/ui", () => ({ ToggleField: () => null }));
vi.mock("./ContainedSlider", () => ({ ContainedSlider: () => null }));
vi.mock("./ProfileSelector", () => ({ ProfileSelector: () => null }));
vi.mock("../i18n", () => ({
  useI18n: () => ({
    lang: "es",
    t: (key: string, params?: { cores: number | string; threads: number | string }) =>
      key === "system.cpu.threads" ? `${params?.cores} núcleos · ${params?.threads} hilos` : key,
  }),
}));

const state: CpuState = {
  chip: "AMD Ryzen AI 9 HX 370",
  cores: 12,
  threads: 24,
  active_cores: 3,
  active_threads: 4,
  core_threads: [2, 0, 1, 0, 0, 1, 0, 0, 0, 0, 0, 0].map((online) => ({ present: 2, online })),
  base_khz: null,
  max_khz: null,
  smt: { supported: false, enabled: true },
  boost: { supported: false, enabled: false },
  cores_supported: false,
  max_cores: null,
  follows_global: true,
  has_game_profile: false,
  frequency: {
    supported: false,
    backend: "unsupported",
    manual: false,
    range_min_khz: null,
    range_max_khz: null,
    requested_min_khz: null,
    requested_max_khz: null,
    applied_min_khz: null,
    applied_max_khz: null,
    status: "unsupported",
    reason: null,
    epoch: 0,
    policy_state: [],
  },
};

function renderCpu(cpu: CpuState) {
  return render(
    <CpuCard
      state={cpu}
      scope="global"
      game={null}
      onScope={vi.fn()}
      onSetSmt={vi.fn()}
      onSetBoost={vi.fn()}
      onSetCores={vi.fn()}
      onSetFrequencyManual={vi.fn()}
      onSetFrequency={vi.fn()}
    />,
  );
}

describe("CpuCard observed topology", () => {
  afterEach(cleanup);

  it("uses active physical cores and online threads with SMT enabled", () => {
    renderCpu(state);
    expect(screen.getByText("3 núcleos · 4 hilos")).toBeTruthy();
  });

  it("shows the known maximum when the chip publishes no base frequency", () => {
    renderCpu({ ...state, max_khz: 4_320_000 });
    expect(screen.getByText("4.3 GHz")).toBeTruthy();
  });

  it("shows the known thread count when physical topology is unavailable", () => {
    renderCpu({ ...state, cores: null, active_cores: null, core_threads: null });
    expect(screen.getByText("— núcleos · 4 hilos")).toBeTruthy();
  });
});
