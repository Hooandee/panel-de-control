import { FanCurveState } from "../api";

type Translate = (key: string, params?: Record<string, string | number>) => string;

/**
 * The honest note for a device whose fan curve can't be edited: governed by a
 * firmware mode → name it; custom on a firmware-mode device → point to the TDP modes;
 * otherwise the OS-named generic note.
 */
export function fanCurveNotice(cs: FanCurveState, t: Translate): string {
  if (cs.kernel_pending) return t("fans.curve.kernel_pending");
  if (cs.kernel_locked) return t("fans.curve.kernel_locked");
  if (cs.firmware_mode) return t("fans.curve.governed", { mode: t(`tdp.fwmode.${cs.firmware_mode}`) });
  if (cs.has_firmware_modes) return t("fans.curve.custom_mode");
  return t("fans.curve.unsupported", { os: cs.os_name || t("fans.curve.thisSystem") });
}

/** The system daemon that owns the fan in Auto and hands it over while a curve runs. */
export function fanHandoffNotice(cs: FanCurveState, t: Translate): string | null {
  if (cs.source === "armada-pwm") return t("fans.armadaHandoff");
  if (cs.source === "pocknix-pwm") return t("fans.pocknixHandoff");
  return null;
}
