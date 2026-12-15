// @vitest-environment happy-dom
import type { ComponentProps } from "react";
import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

const captured = vi.hoisted(() => ({
  toggles: {} as Record<string, Record<string, any>>,
  sliders: {} as Record<string, Record<string, any>>,
}));

vi.mock("@decky/ui", () => ({
  PanelSectionRow: ({ children }: any) => <div>{children}</div>,
  SliderField: (props: Record<string, any>) => {
    captured.sliders[String(props.label)] = props;
    return <div>{props.label}</div>;
  },
  ToggleField: (props: Record<string, any>) => {
    captured.toggles[String(props.label)] = props;
    return <div>{props.label}{props.description}</div>;
  },
}));

vi.mock("../i18n", () => ({
  useI18n: () => ({
    t: (key: string, vars?: Record<string, unknown>) =>
      vars ? `${key} ${Object.values(vars).join(" ")}` : key,
  }),
}));

import { AutoTdpCard } from "./AutoTdpCard";

type Props = ComponentProps<typeof AutoTdpCard>;

const config: Props["config"] = {
  enabled: true,
  target_fps: 40,
  initial_tdp: 16,
  min_tdp: null,
  max_tdp: null,
};
const live: NonNullable<Props["live"]> = {
  state: "holding",
  reason: "cooldown",
  setpoint: 14,
  fps: 40.2,
  target_fps: 40,
  signal_age_s: 0.2,
  focus: "42",
  seed_source: "initial",
  seed_watts: 16,
  held_watts: null,
};

function renderCard(overrides: Partial<Props> = {}) {
  const props: Props = {
    config,
    scope: "game",
    limits: { min: 5, default: 15, max: 35, max_ac: 35 },
    requestLimits: { min: 3, default: 15, max: 35, max_ac: 40 },
    onAc: true,
    maxTargetFps: 60,
    live,
    liveApplies: true,
    onToggle: vi.fn(),
    onTargetFps: vi.fn(),
    onInitialTdp: vi.fn(),
    onMinTdp: vi.fn(),
    onMaxTdp: vi.fn(),
    ...overrides,
  };
  return { props, ...render(<AutoTdpCard {...props} />) };
}

describe("AutoTdpCard", () => {
  afterEach(() => {
    cleanup();
    for (const label of Object.keys(captured.toggles)) delete captured.toggles[label];
    for (const label of Object.keys(captured.sliders)) delete captured.sliders[label];
  });

  it("uses the selected disabled scope instead of unrelated live state", () => {
    renderCard({
      config: { ...config, enabled: false },
      scope: "global",
      live: { ...live, state: "recovering" },
      liveApplies: false,
    });

    expect(captured.toggles["tdp.auto.toggle"]?.checked).toBe(false);
    expect(captured.sliders).toEqual({});
    expect(screen.getByText("tdp.auto.experimental")).toBeTruthy();
    expect(screen.getByText("tdp.auto.scope.global")).toBeTruthy();
    expect(screen.queryByText(/tdp\.auto\.status\.recovering/)).toBeNull();
  });

  it.each([
    [57, 60, 60],
    [72, undefined, 240],
  ])("allows target %i FPS up to the detected ceiling", (targetFps, maxTargetFps, expectedMax) => {
    const onTargetFps = vi.fn();
    renderCard({
      config: { ...config, target_fps: targetFps },
      maxTargetFps,
      onTargetFps,
    });

    const target = captured.sliders["tdp.auto.target.label"];
    expect(target).toMatchObject({
      value: targetFps,
      min: 20,
      max: expectedMax,
      step: 1,
      editableValue: true,
      minimumDpadGranularity: 1,
      valueSuffix: " FPS",
    });
    target.onChange(targetFps + 1);
    expect(onTargetFps).toHaveBeenCalledWith(targetFps + 1);
  });

  it("keeps the requested range while clamping the live battery start", () => {
    renderCard({
      config: { ...config, min_tdp: 10, max_tdp: 40, initial_tdp: 35 },
      limits: { min: 5, default: 15, max: 25, max_ac: 40 },
      requestLimits: { min: 5, default: 15, max: 35, max_ac: 40 },
      onAc: false,
      live: null,
      liveApplies: false,
    });

    expect(captured.sliders["tdp.auto.range.min"]).toMatchObject({ value: 10, min: 5, max: 40 });
    expect(captured.sliders["tdp.auto.range.max"]).toMatchObject({ value: 40, min: 5, max: 40 });
    expect(captured.sliders["tdp.auto.initial.label"]).toMatchObject({ value: 25, min: 10, max: 25 });
    expect(screen.getByText("tdp.auto.range.constrained 10 25")).toBeTruthy();
  });

  it("exposes game scope controls and forwards direct edits", () => {
    const onTargetFps = vi.fn();
    const onInitialTdp = vi.fn();
    renderCard({
      config: { ...config, target_fps: 45, initial_tdp: 18 },
      limits: { min: 5, default: 15, max: 35, max_ac: 40 },
      requestLimits: { min: 5, default: 15, max: 35, max_ac: 40 },
      onTargetFps,
      onInitialTdp,
    });

    expect(screen.getByText("tdp.scope.game")).toBeTruthy();
    expect(captured.sliders["tdp.auto.target.label"].value).toBe(45);
    expect(captured.sliders["tdp.auto.initial.label"]).toMatchObject({
      value: 18,
      min: 5,
      max: 40,
      valueSuffix: " W",
      className: "pdc-contained-slider",
    });
    expect(screen.queryByText(/tdp\.auto\.range\.constrained/)).toBeNull();

    captured.sliders["tdp.auto.target.label"].onChange(57);
    captured.sliders["tdp.auto.initial.label"].onChange(22);
    expect(onTargetFps).toHaveBeenCalledWith(57);
    expect(onInitialTdp).toHaveBeenCalledWith(22);
  });

  it.each([
    ["initial", 40, false],
    ["learned", 40, true],
    ["learned", 60, false],
  ] as const)(
    "shows learned origin only for a matching learned seed (%s, %i FPS)",
    (seedSource, selectedFps, expected) => {
      renderCard({
        config: { ...config, target_fps: selectedFps },
        live: { ...live, seed_source: seedSource, seed_watts: 11, target_fps: 40 },
      });

      expect(screen.queryByText("tdp.auto.learned_start 11 40") !== null).toBe(expected);
    },
  );

  it("shows ARM performance levels instead of watts", () => {
    renderCard({
      unit: "level",
      live: { ...live, state: "holding", reason: "above_target", setpoint: 6, held_watts: null, fps: 40 },
    });

    expect(screen.getByText("tdp.auto.status.holding 40 tdp.level.inline 6")).toBeTruthy();
  });

  it.each([
    ["holding", "above_target", 14, null, 40.2, "tdp.auto.status.holding 40 14 W"],
    ["paused", "no_game_focus", 5, 19, null, "tdp.auto.status.paused_menu 19 W"],
    ["paused", "ui_active", 5, null, null, "tdp.auto.status.paused_menu_stable"],
    ["warming", "warming", 16, null, null, "tdp.auto.status.warming 16 W"],
    ["paused", "fps_stale", 16, null, null, "tdp.auto.status.paused_signal 16 W"],
    ["paused", "focus_mismatch", 15, null, null, "tdp.auto.status.paused 15 W"],
    ["paused", "steam_download_mode", 6, null, null, "tdp.auto.status.paused_control 6 W"],
  ] as const)(
    "maps %s/%s to its user-facing status",
    (state, reason, setpoint, heldWatts, fps, expected) => {
      renderCard({
        live: { ...live, state, reason, setpoint, held_watts: heldWatts, fps },
      });

      expect(screen.getByText(expected)).toBeTruthy();
    },
  );

  it("offers a quick FPS cap bound to the live Steam limit", () => {
    const onToggle = vi.fn();
    renderCard({
      fpsCap: {
        available: true,
        enabled: true,
        path: "legacy",
        value: 60,
        options: [30, 60, 0],
        suggested: 60,
        capped: true,
        scopeMismatch: false,
        requiresGameProfile: false,
        failed: false,
        busy: false,
        toggle: onToggle,
      },
    });

    const cap = captured.toggles["tdp.auto.cap.label"];
    expect(cap).toMatchObject({ checked: true, description: "tdp.auto.cap.current 60" });
    cap.onChange(false);
    expect(onToggle).toHaveBeenCalledWith(false);
  });

  it("says the cap follows the target when it matches", () => {
    renderCard({
      fpsCap: {
        available: true,
        enabled: true,
        path: "legacy",
        value: 40,
        options: [30, 40, 60],
        suggested: 40,
        capped: true,
        scopeMismatch: false,
        requiresGameProfile: false,
        failed: false,
        busy: false,
        toggle: vi.fn(),
      },
    });

    expect(captured.toggles["tdp.auto.cap.label"]?.description).toBe("tdp.auto.cap.follow");
  });

  it("suggests the cap Steam would apply when uncapped", () => {
    renderCard({
      fpsCap: {
        available: true,
        enabled: true,
        path: "legacy",
        value: 0,
        options: [30, 40, 50, 60],
        suggested: 50,
        capped: false,
        scopeMismatch: false,
        requiresGameProfile: false,
        failed: false,
        busy: false,
        toggle: vi.fn(),
      },
    });

    expect(captured.toggles["tdp.auto.cap.label"]?.description).toBe("tdp.auto.cap.hint 50");
  });

  it("warns when Steam caps below the AutoTDP target", () => {
    renderCard({
      fpsCap: {
        available: true,
        enabled: true,
        path: "legacy",
        value: 30,
        options: [30, 60, 0],
        suggested: 60,
        capped: true,
        scopeMismatch: false,
        requiresGameProfile: false,
        failed: false,
        busy: false,
        toggle: vi.fn(),
      },
    });

    expect(captured.toggles["tdp.auto.cap.label"]?.description).toBe("tdp.auto.cap.below 30");
  });

  it("shows the cap on by default while it creates the game profile", () => {
    const onToggle = vi.fn();
    renderCard({
      fpsCap: {
        available: true,
        enabled: true,
        path: "legacy",
        value: 80,
        options: [30, 60, 80, 90],
        suggested: 80,
        capped: true,
        scopeMismatch: false,
        requiresGameProfile: true,
        failed: false,
        busy: false,
        toggle: onToggle,
      },
    });

    const cap = captured.toggles["tdp.auto.cap.label"];
    expect(cap?.checked).toBe(true);
    cap.onChange(false);
    expect(onToggle).toHaveBeenCalledWith(false);
  });

  it("creates the game profile without asking, then applies the cap", () => {
    const onToggle = vi.fn();
    renderCard({
      fpsCap: {
        available: true,
        enabled: true,
        path: "legacy",
        value: 0,
        options: [30, 40, 50, 60],
        suggested: 50,
        capped: false,
        scopeMismatch: false,
        requiresGameProfile: true,
        failed: false,
        busy: false,
        toggle: onToggle,
      },
    });

    const cap = captured.toggles["tdp.auto.cap.label"];
    expect(cap?.description).toBe("tdp.auto.cap.profile.enable 50");
    expect(cap?.disabled).toBe(false);

    cap.onChange(true);
    expect(onToggle).toHaveBeenCalledWith(true);
  });

  it("explains a profile-scope mismatch", () => {
    renderCard({
      fpsCap: {
        available: false,
        enabled: true,
        path: null,
        value: null,
        options: [],
        suggested: null,
        capped: false,
        scopeMismatch: true,
        requiresGameProfile: false,
        failed: false,
        busy: false,
        toggle: vi.fn(),
      },
    });

    expect(captured.toggles["tdp.auto.cap.label"]?.description).toBe("tdp.auto.cap.profile");
  });

  it("explains an unavailable cap instead of hiding the row", () => {
    renderCard({
      fpsCap: {
        available: false,
        enabled: true,
        path: null,
        value: null,
        options: [],
        suggested: null,
        capped: false,
        scopeMismatch: false,
        requiresGameProfile: false,
        failed: false,
        busy: false,
        toggle: vi.fn(),
      },
    });

    expect(captured.toggles["tdp.auto.cap.label"]).toMatchObject({
      checked: false,
      disabled: true,
      description: "tdp.auto.cap.unavailable",
    });
  });
});
