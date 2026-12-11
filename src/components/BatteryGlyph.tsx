import type { CSSProperties } from "react";

import { theme } from "../theme";

interface Props {
  percent?: number;
  limit?: number | null;
  color: string;
  outline?: string;
  fillOpacity?: number;
  style?: CSSProperties;
}

export function BatteryGlyph({ percent, limit, color, outline = theme.color.hairline, fillOpacity, style }: Props) {
  const scale = percent === undefined ? "var(--pdc-battery-fill, 0)" : Math.max(0, Math.min(1, percent / 100));
  const limitX = limit == null ? null : 4 + 88 * limit / 100;
  return (
    <svg aria-hidden width={104} height={40} viewBox="0 0 104 40" preserveAspectRatio="none" style={{ flexShrink: 0, ...style }}>
      <rect x={1} y={1} width={94} height={38} rx={6} fill="none" stroke={outline} strokeWidth={2} />
      <rect x={96} y={13} width={6} height={14} rx={2} fill={outline} />
      <g transform="translate(4 4)">
        <rect width={88} height={32} rx={4} fill={color} opacity={fillOpacity} style={{ transform: `scaleX(${scale})` }} />
      </g>
      {limitX !== null && <line data-pdc-charge-limit-marker="true" x1={limitX} x2={limitX} y1={2} y2={38} stroke={theme.color.textPrimary} strokeWidth={2} strokeDasharray="3 2" />}
    </svg>
  );
}
