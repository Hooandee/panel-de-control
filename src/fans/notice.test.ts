import { describe, it, expect } from "vitest";
import { fanCurveNotice, fanHandoffNotice } from "./notice";
import type { FanCurveState } from "../api";

// Echo translator: returns "key" or "key|param=value" so assertions stay simple.
const t = (key: string, params?: Record<string, string | number>) =>
  params ? `${key}|${Object.entries(params).map(([k, v]) => `${k}=${v}`).join(",")}` : key;

const base = { supported: false, firmware_mode: null, has_firmware_modes: false, os_name: null } as unknown as FanCurveState;

describe("fanCurveNotice", () => {
  it("names the active firmware mode when one governs the fan", () => {
    expect(fanCurveNotice({ ...base, firmware_mode: "performance" }, t))
      .toBe("fans.curve.governed|mode=tdp.fwmode.performance");
  });

  it("points to TDP modes in custom on a firmware-mode device", () => {
    expect(fanCurveNotice({ ...base, has_firmware_modes: true }, t)).toBe("fans.curve.custom_mode");
  });

  it("names Secure Boot instead of sending a locked Legion Go to the TDP modes", () => {
    // PDC-5Q9T: firmware mode null, has_firmware_modes true, lockdown "none [integrity]".
    expect(fanCurveNotice({ ...base, has_firmware_modes: true, kernel_locked: true }, t))
      .toBe("fans.curve.kernel_locked");
  });

  it("falls back to the OS-named note otherwise", () => {
    expect(fanCurveNotice({ ...base, os_name: "CachyOS" }, t)).toBe("fans.curve.unsupported|os=CachyOS");
  });

  it("uses the generic system label when the OS is unknown", () => {
    expect(fanCurveNotice(base, t)).toBe("fans.curve.unsupported|os=fans.curve.thisSystem");
  });

  it("shows the kernel-pending note first (OneXPlayer Apex on SteamOS)", () => {
    // Even with an OS name present, the kernel-pending note wins — it's the actionable one.
    expect(fanCurveNotice({ ...base, kernel_pending: true, os_name: "SteamOS" }, t))
      .toBe("fans.curve.kernel_pending");
  });
});

describe("fanHandoffNotice", () => {
  const t = (key: string) => key;
  it("explains the Armada handoff only on that backend", () => {
    expect(fanHandoffNotice({ source: "armada-pwm" } as never, t)).toBe("fans.armadaHandoff");
    expect(fanHandoffNotice({ source: "pocknix-pwm" } as never, t)).toBe("fans.pocknixHandoff");
    expect(fanHandoffNotice({ source: "generic-pwm" } as never, t)).toBeNull();
  });
});
