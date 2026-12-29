// @vitest-environment happy-dom
import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { PowerDraw, TdpState } from "../api";

const captured = vi.hoisted(() => ({
  arc: null as Record<string, unknown> | null,
  slider: null as Record<string, unknown> | null,
}));

vi.mock("@decky/ui", () => ({
  Focusable: ({ children }: any) => <div>{children}</div>,
  PanelSectionRow: ({ children }: any) => <div>{children}</div>,
  SliderField: (props: Record<string, unknown>) => {
    captured.slider = props;
    return <div />;
  },
  ToggleField: ({ label, description, checked, onChange }: any) => (
    <button onClick={() => onChange(!checked)}>
      {label} · {description}
    </button>
  ),
}));

vi.mock("../i18n", () => ({ useI18n: () => ({ t: (key: string) => key }) }));
vi.mock("./PowerArc", () => ({
  PowerArc: (props: Record<string, unknown>) => {
    captured.arc = props;
    return <div />;
  },
}));
vi.mock("./TdpMonitorNotice", () => ({ TdpMonitorNotice: () => <div /> }));
vi.mock("./PowerPresetsModal", () => ({ openPowerPresetsModal: vi.fn() }));
vi.mock("./Presets", () => ({ Presets: () => <div /> }));
vi.mock("./FirmwareModes", () => ({ FirmwareModes: () => <div /> }));
vi.mock("./AdvancedBoost", () => ({ AdvancedBoost: () => <div /> }));
vi.mock("./TdpSuggestionCard", () => ({ TdpSuggestionCard: () => <div /> }));
vi.mock("./TdpOwnershipStatus", () => ({ TdpOwnershipStatus: () => <div data-testid="ownership-status" /> }));

import { TdpSection } from "./TdpSection";

const deckState = {
  supported: true,
  backend: "steamdeck-hwmon",
  limits: { min: 3, default: 12, max: 15, max_ac: 15 },
  request_min: 3,
  on_ac: true,
  appid: null,
  has_game_profile: false,
  follows_global: false,
  watts: 15,
  global_watts: 15,
  applied_w: 15,
  supports_advanced: true,
  supports_auto_tdp: true,
  level_limits: {},
  levels: { pl1: 15, pl2: 22, pl3: 28 },
  requested_levels: { pl1: 15, pl2: 22, pl3: 28 },
  boost_mode: "custom",
  global_levels: { pl1: 15, pl2: 22, pl3: 28 },
  global_requested_levels: { pl1: 15, pl2: 22, pl3: 28 },
  global_boost_mode: "custom",
  firmware_modes: [],
  firmware_mode: "custom",
  low_battery_hold: {
    available: true,
    enabled: false,
    active: false,
    verified: false,
    status: "inactive" as const,
    applied_w: null,
    reason: "disabled",
  },
  presets: {},
  learned: { enough: false, reason: "disabled" },
  ownership: {
    status: "in_sync",
    reason: "",
    requested: {},
    target: {},
    applied: {},
    surfaces: {},
    conflict_persistent: false,
    failures: 0,
  },
  ppt: {
    supported: true,
    source: "sysfs",
    visual_max: 30,
    slow: { min: 3, max: 29 },
    fast: { min: 3, max: 30 },
    requested: { slow: 22, fast: 28 },
    applied: { slow: 18, fast: 27 },
  },
} as unknown as TdpState;

const elevatedFloorState = {
  ...deckState,
  limits: { min: 20, default: 25, max: 35, max_ac: 35 },
  request_min: 20,
  watts: 20,
  global_watts: 20,
  levels: { pl1: 20, pl2: 20, pl3: 20 },
  global_levels: { pl1: 20, pl2: 20, pl3: 20 },
  requested_levels: { pl1: 20, pl2: 20, pl3: 20 },
  global_requested_levels: { pl1: 20, pl2: 20, pl3: 20 },
  ppt: null,
} as unknown as TdpState;

function renderTdpSection(
  tdp: TdpState,
  { power = null, monitorOnly = false }: {
    power?: PowerDraw | null;
    monitorOnly?: boolean;
  } = {},
) {
  return render(
    <TdpSection
      tdp={tdp}
      scope="global"
      power={power}
      onWatts={vi.fn()}
      onSetLevels={vi.fn()}
      onSetMode={vi.fn()}
      onApplySuggestion={vi.fn()}
      onFirmwareMode={vi.fn()}
      onLowBatteryHold={vi.fn()}
      monitorOnly={monitorOnly}
      presets={null}
      refreshPresets={vi.fn()}
      onApplyPreset={vi.fn()}
    />,
  );
}

describe("TdpSection Steam Deck PPT arc", () => {
  afterEach(() => {
    captured.arc = null;
    captured.slider = null;
    cleanup();
  });

  it("keeps the requested Slow rail separate from its confirmed readback", () => {
    render(
      <TdpSection
        tdp={deckState}
        scope="game"
        power={null}
        onWatts={vi.fn()}
        onSetLevels={vi.fn()}
        onSetMode={vi.fn()}
        onApplySuggestion={vi.fn()}
        onFirmwareMode={vi.fn()}
        onLowBatteryHold={vi.fn()}
        presets={null}
        refreshPresets={vi.fn()}
        onApplyPreset={vi.fn()}
      />,
    );

    expect(captured.arc).toMatchObject({
      watts: 22,
      appliedWatts: 18,
      baseMarkerWatts: 15,
      slowMarkerWatts: 22,
      fastMarkerWatts: 28,
    });
  });

  it.each([false, true])(
    "uses the stock product ceiling instead of the raw 30 W Deck ABI in monitorOnly=%s",
    (monitorOnly) => {
      renderTdpSection({
        ...deckState,
        boost_mode: "auto",
        global_boost_mode: "auto",
        level_limits: {
          pl2: { min: 3, max: 15 },
          pl3: { min: 3, max: 15 },
        },
        ppt: { ...deckState.ppt!, requested: { slow: 15, fast: 15 }, applied: { slow: 15, fast: 15 } },
      }, { monitorOnly });

      expect(captured.arc).toMatchObject({ visualMax: 15 });
    },
  );

  it("widens the arc only as far as a custom stock Deck rail actually requests", () => {
    renderTdpSection({
      ...deckState,
      ppt: { ...deckState.ppt!, requested: { slow: 15, fast: 20 }, applied: { slow: 15, fast: 20 } },
    });

    expect(captured.arc).toMatchObject({ visualMax: 20 });
  });

  it("uses the detected 25 W product ceiling for an overclocked Deck", () => {
    renderTdpSection({
      ...deckState,
      limits: { min: 3, default: 12, max: 25, max_ac: 25 },
      level_limits: {
        pl2: { min: 3, max: 25 },
        pl3: { min: 3, max: 25 },
      },
      overclock: {
        detected: true,
        max_w: 25,
        source: "live",
        status: "overclocked",
        reason: null,
      },
      ppt: { ...deckState.ppt!, requested: { slow: 25, fast: 25 }, applied: { slow: 25, fast: 25 } },
    });

    expect(captured.arc).toMatchObject({ visualMax: 25 });
  });

  it("offers three watts while keeping the physical minimum visible as information", () => {
    const state = {
      ...deckState,
      backend: "firmware-attr:lenovo-wmi-other",
      limits: { min: 5, default: 15, max: 33, max_ac: 40 },
      request_min: 3,
      watts: 3,
      global_watts: 3,
      levels: { pl1: 5, pl2: 15, pl3: 20 },
      global_levels: { pl1: 5, pl2: 15, pl3: 20 },
      requested_levels: { pl1: 3, pl2: 3, pl3: 3 },
      global_requested_levels: { pl1: 3, pl2: 3, pl3: 3 },
      ppt: null,
    };

    render(
      <TdpSection
        tdp={state}
        scope="global"
        power={null}
        onWatts={vi.fn()}
        onSetLevels={vi.fn()}
        onSetMode={vi.fn()}
        onApplySuggestion={vi.fn()}
        onFirmwareMode={vi.fn()}
        onLowBatteryHold={vi.fn()}
        presets={null}
        refreshPresets={vi.fn()}
        onApplyPreset={vi.fn()}
      />,
    );

    expect(captured.slider).toMatchObject({ min: 3, value: 3 });
    expect(screen.getByText("tdp.extra.low")).toBeTruthy();
    expect(captured.arc).toMatchObject({
      watts: 3,
      limits: { min: 3, default: 15, max: 33, max_ac: 40 },
      appliedWatts: null,
    });
  });

  it("hides the minimum notice once the selected value reaches the physical floor", () => {
    const state = {
      ...deckState,
      limits: { min: 5, default: 15, max: 33, max_ac: 40 },
      request_min: 3,
      watts: 5,
      global_watts: 5,
      ppt: null,
    };

    render(
      <TdpSection
        tdp={state}
        scope="global"
        power={null}
        onWatts={vi.fn()}
        onSetLevels={vi.fn()}
        onSetMode={vi.fn()}
        onApplySuggestion={vi.fn()}
        onFirmwareMode={vi.fn()}
        onLowBatteryHold={vi.fn()}
        presets={null}
        refreshPresets={vi.fn()}
        onApplyPreset={vi.fn()}
      />,
    );

    expect(screen.queryByText("tdp.extra.low")).toBeNull();
  });

  it("explains a request below an elevated firmware floor", () => {
    renderTdpSection({ ...elevatedFloorState, request_min: 3, watts: 3, global_watts: 3 });

    expect(captured.slider).toMatchObject({ min: 3, value: 3 });
    expect(screen.getByText("tdp.extra.low")).toBeTruthy();
  });

  const hiddenFirmwareFloorCases: Array<[
    string,
    TdpState,
    { power?: PowerDraw; monitorOnly?: boolean },
  ]> = [
    ["the selected value is above it", { ...elevatedFloorState, watts: 25, global_watts: 25 }, {}],
    ["the device uses the universal floor", { ...elevatedFloorState, limits: { min: 3, default: 12, max: 15, max_ac: 15 }, request_min: 3, watts: 3, global_watts: 3 }, {}],
    ["automatic TDP owns the control", elevatedFloorState, { power: { auto_tdp: true } as PowerDraw }],
    ["a firmware mode owns the control", { ...elevatedFloorState, firmware_modes: ["balanced"], firmware_mode: "balanced" }, {}],
    ["the section is monitor-only", elevatedFloorState, { monitorOnly: true }],
  ];

  it.each(hiddenFirmwareFloorCases)("hides the elevated firmware-floor explanation when %s", (_case, state, options) => {
    renderTdpSection(state, options);

    expect(screen.queryByText("tdp.extra.low")).toBeNull();
  });

  const extraState = {
    ...elevatedFloorState,
    limits: { min: 7, default: 17, max: 25, max_ac: 30 },
    request_min: 3,
    manual_max_ac: 40,
    on_ac: true,
  } as TdpState;

  it("never marks the Steam Deck boost target as extra", () => {
    renderTdpSection({
      ...deckState,
      boost_mode: "custom",
      global_boost_mode: "custom",
      ppt: { ...deckState.ppt!, requested: { slow: 25, fast: 25 }, applied: { slow: 25, fast: 25 } },
    } as TdpState);

    expect(captured.arc).toMatchObject({ safeMin: null, safeMax: null, manualMax: null });
    expect(screen.queryByText("tdp.extra.high")).toBeNull();
  });

  it("lets the slider reach the extra range on the charger and explains it", () => {
    renderTdpSection({ ...extraState, watts: 36, global_watts: 36 });

    expect(captured.slider).toMatchObject({ max: 40, value: 36 });
    expect(captured.arc).toMatchObject({ safeMin: 7, safeMax: 30, manualMax: 40 });
    expect(screen.getByText("tdp.extra.high")).toBeTruthy();
  });

  it("asks for the external cooling on Strix Halo", () => {
    renderTdpSection({ ...extraState, watts: 36, global_watts: 36, extra_needs_accessory: true });

    expect(screen.getByText("tdp.extra.highAccessory")).toBeTruthy();
  });

  it("keeps the battery slider inside the safe range", () => {
    renderTdpSection({ ...extraState, on_ac: false, watts: 20, global_watts: 20 });

    expect(captured.slider).toMatchObject({ max: 25 });
    expect(screen.queryByText("tdp.extra.high")).toBeNull();
  });

  it("shows no extra note inside the safe range", () => {
    renderTdpSection({ ...extraState, watts: 20, global_watts: 20 });

    expect(screen.queryByText("tdp.extra.high")).toBeNull();
    expect(screen.queryByText("tdp.extra.low")).toBeNull();
  });

  it("shows physical power without an AutoTDP halo in monitor-only mode", () => {
    renderTdpSection(
      { ...elevatedFloorState, applied_w: 18 },
      {
        monitorOnly: true,
        power: { auto_tdp: true, setpoint: 5, applied: 18 } as PowerDraw,
      },
    );

    expect(captured.arc).toMatchObject({ watts: 18 });
    expect(captured.arc).not.toHaveProperty("auto");
  });

  it("follows the live reading on the Deck instead of the one taken with the state", () => {
    renderTdpSection(deckState, { monitorOnly: true, power: { applied: 8 } as PowerDraw });
    expect(captured.arc).toMatchObject({ watts: 8 });
  });

  it.each([
    ["yielded_to_plugin", 8, true], ["yielded_to_plugin", null, true], ["awaiting_first_choice", null, false],
    ["external_owner", 8, false], ["steam_download_mode", 8, false], ["game_power_owner", 8, false],
  ])("shows the power in use, not Panel's target, when the reason is %s and it reads %s", (reason, applied, auto) => {
    renderTdpSection(
      { ...elevatedFloorState, applied_w: null, ownership: { ...elevatedFloorState.ownership, reason } } as unknown as TdpState,
      { power: { auto_tdp: auto, setpoint: 25, applied } as PowerDraw },
    );
    expect(captured.arc).toMatchObject({ watts: applied, setpoint: null, auto: false });
  });

  it.each([["awaiting_first_choice", false], ["in_sync", true]])(
    "says Panel sets the watts on a machine with firmware modes only when it does (%s)", (reason, says) => {
      renderTdpSection({
        ...elevatedFloorState, firmware_modes: ["balanced", "performance"], firmware_mode: "custom",
        ownership: { ...elevatedFloorState.ownership, reason },
      } as unknown as TdpState);
      expect(screen.queryByText("tdp.fwmode.custom") !== null).toBe(says);
    },
  );

  it("never shows Panel's stored watts as the ones in use while it lets go", () => {
    renderTdpSection({ ...elevatedFloorState, applied_w: null }, { monitorOnly: true });
    expect(captured.arc).toMatchObject({ watts: null });
  });

  it("says Panel gave way to another plugin in the extra range too", () => {
    const yielded = { ...elevatedFloorState.ownership, status: "external_conflict", reason: "yielded_to_plugin", conflict_persistent: true };
    renderTdpSection({ ...elevatedFloorState, request_min: 3, watts: 5, global_watts: 5, ownership: yielded } as unknown as TdpState);
    expect(screen.getByTestId("ownership-status")).toBeTruthy();
  });

  it("keeps the physical minimum on the automatic TDP scale", () => {
    const state = {
      ...deckState,
      limits: { min: 20, default: 25, max: 35, max_ac: 35 },
      request_min: 3,
      watts: 25,
      global_watts: 25,
      ppt: null,
    };

    render(
      <TdpSection
        tdp={state}
        scope="global"
        power={{ auto_tdp: true } as never}
        onWatts={vi.fn()}
        onSetLevels={vi.fn()}
        onSetMode={vi.fn()}
        onApplySuggestion={vi.fn()}
        onFirmwareMode={vi.fn()}
        onLowBatteryHold={vi.fn()}
        presets={null}
        refreshPresets={vi.fn()}
        onApplyPreset={vi.fn()}
      />,
    );

    expect(captured.arc).toMatchObject({
      limits: { min: 20, default: 25, max: 35, max_ac: 35 },
    });
  });

  it("uses the configured overclock ceiling and marks the automatic dial", () => {
    const state = {
      ...deckState,
      limits: { min: 3, default: 12, max: 25, max_ac: 25 },
      overclock: {
        detected: true,
        max_w: 25,
        source: "handoff",
        status: "overclocked",
        reason: null,
      },
    } as TdpState;

    renderTdpSection(state, { power: { auto_tdp: true } as PowerDraw });

    expect(captured.arc).toMatchObject({
      limits: { min: 3, default: 12, max: 25, max_ac: 25 },
      overclocked: true,
    });
  });

  it("marks the low-battery switch as experimental and forwards the requested value", () => {
    const onLowBatteryHold = vi.fn();

    render(
      <TdpSection
        tdp={deckState}
        scope="global"
        power={null}
        onWatts={vi.fn()}
        onSetLevels={vi.fn()}
        onSetMode={vi.fn()}
        onApplySuggestion={vi.fn()}
        onFirmwareMode={vi.fn()}
        onLowBatteryHold={onLowBatteryHold}
        presets={null}
        refreshPresets={vi.fn()}
        onApplyPreset={vi.fn()}
      />,
    );

    const toggle = screen.getByText(/tdp.lowBatteryHold.title/).closest("button")!;
    expect(toggle.textContent).toContain("tdp.lowBatteryHold.experimental");
    expect(toggle.textContent).toContain("tdp.lowBatteryHold.hint");
    const badge = screen.getByText("tdp.lowBatteryHold.experimental");
    const label = badge.parentElement!;
    expect(label.style.flexDirection).toBe("column");
    expect(label.style.alignItems).toBe("flex-start");
    expect(label.firstChild).toBe(badge);
    expect(badge.style.whiteSpace).toBe("nowrap");
    fireEvent.click(toggle);
    expect(onLowBatteryHold).toHaveBeenCalledWith(true);
  });

  it("hides the switch when the active backend does not advertise support", () => {
    render(
      <TdpSection
        tdp={{
          ...deckState,
          low_battery_hold: {
            available: false,
            enabled: false,
            active: false,
            verified: false,
            status: "inactive",
            applied_w: null,
            reason: "unsupported",
          },
        }}
        scope="global"
        power={null}
        onWatts={vi.fn()}
        onSetLevels={vi.fn()}
        onSetMode={vi.fn()}
        onApplySuggestion={vi.fn()}
        onFirmwareMode={vi.fn()}
        onLowBatteryHold={vi.fn()}
        presets={null}
        refreshPresets={vi.fn()}
        onApplyPreset={vi.fn()}
      />,
    );

    expect(screen.queryByText(/tdp.lowBatteryHold.title/)).toBeNull();
  });

  it("keeps GPU telemetry out of the automatic radial", () => {
    render(
      <TdpSection
        tdp={{ ...deckState, ppt: null }}
        scope="global"
        power={{ auto_tdp: true, gpu_busy: 99 } as never}
        onWatts={vi.fn()}
        onSetLevels={vi.fn()}
        onSetMode={vi.fn()}
        onApplySuggestion={vi.fn()}
        onFirmwareMode={vi.fn()}
        onLowBatteryHold={vi.fn()}
        presets={null}
        refreshPresets={vi.fn()}
        onApplyPreset={vi.fn()}
      />,
    );

    expect(captured.arc).not.toHaveProperty("gpuBusy");
  });

  it("does not show the generic learned TDP band while AutoTDP is active", () => {
    render(
      <TdpSection
        tdp={{
          ...deckState,
          learned: { ...deckState.learned, enough: true, floor: 3, ceil: 15 },
          ppt: null,
        }}
        scope="global"
        power={{ auto_tdp: true } as never}
        onWatts={vi.fn()}
        onSetLevels={vi.fn()}
        onSetMode={vi.fn()}
        onApplySuggestion={vi.fn()}
        onFirmwareMode={vi.fn()}
        onLowBatteryHold={vi.fn()}
        presets={null}
        refreshPresets={vi.fn()}
        onApplyPreset={vi.fn()}
      />,
    );

    expect(screen.queryByText("tdp.learned.band")).toBeNull();
    expect(screen.queryByText("tdp.learned.learning.title")).toBeNull();
  });
});

describe("TdpSection ownership row", () => {
  afterEach(cleanup);

  it("stays quiet about an overshoot Panel already corrected", () => {
    renderTdpSection({
      ...deckState,
      ownership: {
        ...deckState.ownership,
        overshoot: { state: "restored", target_w: 20, peak_w: 43, age_s: 3 },
      },
    } as unknown as TdpState);

    expect(screen.queryByTestId("ownership-status")).toBeNull();
  });

  it("shows the row when the device keeps ignoring the limit", () => {
    renderTdpSection({
      ...deckState,
      ownership: {
        ...deckState.ownership,
        overshoot: { state: "unresolved", target_w: 20, peak_w: 43, age_s: 30 },
      },
    } as unknown as TdpState);

    expect(screen.getByTestId("ownership-status")).toBeTruthy();
  });

  it("hides the row while boost rails are held above the request", () => {
    renderTdpSection({
      ...deckState,
      ownership: {
        ...deckState.ownership,
        status: "constrained",
        reason: "safe_min",
        requested: { pl1: 5, pl2: 5, pl3: 5 },
        target: { pl1: 5, pl2: 15, pl3: 20 },
        applied: { pl1: 5, pl2: 15, pl3: 20 },
        menu_floor: true,
      },
    } as unknown as TdpState);

    expect(screen.queryByTestId("ownership-status")).toBeNull();
  });

  it("keeps the row hidden for in-sync rails without a notice", () => {
    renderTdpSection(deckState);

    expect(screen.queryByTestId("ownership-status")).toBeNull();
  });
});
