import type { GameProfileRow } from "../api";
import { fpsText, powerText, tabColor, tabName } from "../power/tabLook";
import { configuredSections, type SectionId } from "./gameProfiles";

type T = (key: string, params?: Record<string, string | number>) => string;

export interface SectionLine {
  label: string;
  text: string;
  dim: boolean;
  color?: string;
}

/** Everything a game has of its own. Its watts and frame limit go tab by tab where there is a battery. */
export function profileLines(row: GameProfileRow, t: T): SectionLine[] {
  const { has_battery: byTab = false, tabs = [] } = row.power ?? {};
  const power = tabs.flatMap(({ tab, threshold, tdp, fps }): SectionLine[] => {
    const limit = fps ? fpsText(t, fps.limit) : "";
    if (!byTab) return limit ? [{ label: t("power.fps.title"), text: limit, dim: false }] : [];
    const unit = row.tdp?.unit ?? "W";
    const split = tdp && !tdp.maximum && unit === "level" && tdp.gpu_level != null
      ? t("tdp.split.summary", { cpu: tdp.watts, gpu: tdp.gpu_level }) : "";
    const watts = !tdp ? "" : tdp.auto ? [`${powerText(t, tdp, unit)} ${tdp.target_fps} FPS`, split].filter(Boolean).join(", ")
      : split || powerText(t, tdp, unit);
    return [{
      label: tabName(t, tab, threshold), color: tabColor(tab), dim: false,
      text: [watts, limit && `${t("power.fps.title")}: ${limit}`].filter(Boolean).join(", "),
    }];
  });
  const told = byTab && tabs.some(({ tdp }) => tdp);
  const sections = configuredSections(row).filter((section) => section !== "tdp" || !told);
  return [...power, ...sections.map((section) => sectionLine(section, row, t)).filter((line): line is SectionLine => line !== null)];
}

export function sectionLine(section: SectionId, row: GameProfileRow, t: T): SectionLine | null {
  if (section === "tdp" && row.tdp) {
    if (!row.tdp.auto) {
      const text = row.tdp.unit === "level"
        ? (row.tdp.gpu_level != null
          ? t("tdp.split.summary", { cpu: row.tdp.pl1, gpu: row.tdp.gpu_level })
          : t("tdp.level.value", { level: row.tdp.pl1 }))
        : `${row.tdp.pl1} W`;
      return { label: t("gameProfiles.sec.tdp"), text, dim: row.tdp.follows_global };
    }
    const details = [
      t("gameProfiles.auto"),
      `${row.tdp.target_fps} FPS`,
      ...(row.tdp.unit === "level" && row.tdp.gpu_level != null
        ? [t("tdp.split.summary", { cpu: row.tdp.pl1, gpu: row.tdp.gpu_level })]
        : []),
      `${t("tdp.auto.initial.label")} ${row.tdp.initial_tdp} W`,
    ];
    if (row.tdp.min_tdp != null && row.tdp.max_tdp != null) {
      details.push(`${t("tdp.auto.range.title")} ${row.tdp.min_tdp}–${row.tdp.max_tdp} W`);
    } else if (row.tdp.min_tdp != null) {
      details.push(`${t("tdp.auto.range.min")} ${row.tdp.min_tdp} W`);
    } else if (row.tdp.max_tdp != null) {
      details.push(`${t("tdp.auto.range.max")} ${row.tdp.max_tdp} W`);
    }
    return { label: t("gameProfiles.sec.tdp"), text: details.join(" · "), dim: row.tdp.follows_global };
  }
  if (section === "fan" && row.fan) {
    return { label: t("gameProfiles.sec.fan"), text: t(`fans.preset.${row.fan.preset}`), dim: row.fan.follows_global };
  }
  if (section === "color" && row.color) {
    const extra = [row.color.calibrated ? t("gameProfiles.calibrated") : "", row.color.hdr ? "HDR" : ""].filter(Boolean);
    return { label: t("gameProfiles.sec.color"), text: [t("gameProfiles.sat", { v: row.color.saturation }), ...extra].join(" · "), dim: row.color.follows_global };
  }
  if (section === "cpu" && row.cpu) {
    const parts = [
      `SMT ${row.cpu.smt ? "on" : "off"}`,
      `${t("gameProfiles.boost")} ${row.cpu.boost ? "on" : "off"}`,
    ];
    if (row.cpu.cores != null) parts.push(t("gameProfiles.cores", { n: row.cpu.cores }));
    const frequency = row.cpu.frequency;
    if (frequency?.manual && frequency.min_khz != null && frequency.max_khz != null) {
      parts.push(`${(frequency.min_khz / 1_000_000).toFixed(2)}–${(frequency.max_khz / 1_000_000).toFixed(2)} GHz`);
    }
    return { label: t("gameProfiles.sec.cpu"), text: parts.join(" · "), dim: row.cpu.follows_global };
  }
  if (section === "gpu" && row.gpu) {
    const window = row.gpu.manual && row.gpu.min != null && row.gpu.max != null
      ? `${row.gpu.min}–${row.gpu.max} MHz`
      : t("gameProfiles.auto");
    return { label: t("gameProfiles.sec.gpu"), text: window, dim: row.gpu.follows_global };
  }
  if (section === "mandos" && row.mandos) {
    return { label: t("gameProfiles.sec.mandos"), text: t("gameProfiles.buttons", { n: row.mandos.count }), dim: row.mandos.follows_global };
  }
  if (section === "audio" && row.audio) {
    return { label: t("gameProfiles.sec.audio"), text: t("gameProfiles.audioCustom"), dim: row.audio.follows_global };
  }
  if (section === "hud" && row.hud) {
    return {
      label: t("gameProfiles.sec.hud"),
      text: t(row.hud.enabled ? "gameProfiles.hudOn" : "gameProfiles.hudOff"),
      dim: row.hud.follows_global,
    };
  }
  return null;
}
