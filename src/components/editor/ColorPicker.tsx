import { useMemo } from "react";

import { theme } from "../../theme";
import { hexToHsv, hsvToHex } from "./colorMath";
import { Stepper } from "./Stepper";
import { Swatches } from "./Swatches";

const HUES = Array.from({ length: 12 }, (_, i) => i * 30);
const LEVEL_STEP = 10;

const Row = ({ label, children }: { label: string; children: React.ReactNode }) => (
  <div style={{ display: "flex", flexDirection: "column", gap: theme.space.xs }}>
    <span className="pdc-ed-label" style={theme.ev.sectionLabel}>{label}</span>
    {children}
  </div>
);

/**
 * Pick any color without typing: a row of hues, then saturation and brightness in steps. Every
 * control is a plain button, so the d-pad and A reach all of it. `value` is `#rrggbb`.
 */
export function ColorPicker({ value, onChange, labels }: {
  value: string;
  onChange: (hex: string) => void;
  labels: { hue: string; saturation: string; brightness: string; less: string; more: string };
}) {
  const hsv = useMemo(() => hexToHsv(value), [value]);
  // A grey has no hue of its own: the hue row then paints vivid colors to pick from.
  const shown = { s: hsv.s < 0.15 ? 0.85 : hsv.s, v: hsv.v < 0.3 ? 1 : hsv.v };
  const active = hsv.s < 0.15 || hsv.v < 0.1 ? null : String(HUES.reduce((best, h) => (Math.abs(h - hsv.h) < Math.abs(best - hsv.h) ? h : best), 0));
  const options = HUES.map((h) => ({ id: String(h), color: hsvToHex({ h, ...shown }), label: `${labels.hue} ${h}` }));
  const set = (patch: Partial<typeof hsv>) => onChange(hsvToHex({ ...hsv, ...patch }));
  const levels = (key: "saturation" | "brightness", min: number) => ({
    value: Math.round((key === "saturation" ? hsv.s : hsv.v) * 100), min, max: 100, step: LEVEL_STEP,
    onChange: (percent: number) => set(key === "saturation" ? { s: percent / 100 } : { v: percent / 100 }),
    decrementLabel: `${labels[key]} ${labels.less}`, incrementLabel: `${labels[key]} ${labels.more}`, label: labels[key],
    format: (percent: number) => `${percent} %`,
  });
  return (
    <div style={{ display: "flex", flexDirection: "column", gap: theme.space.sm }}>
      <Row label={labels.hue}>
        <Swatches options={options} value={active} columns={6} onChange={(id) => set({ h: Number(id), s: shown.s, v: shown.v })} />
      </Row>
      <Row label={labels.saturation}><Stepper {...levels("saturation", 0)} /></Row>
      <Row label={labels.brightness}><Stepper {...levels("brightness", 10)} /></Row>
    </div>
  );
}
