import { useMemo } from "react";

import { qrPath } from "../platform/qrCode";
import { theme } from "../theme";

const QUIET_ZONE = 3;

/** Always black on white, whatever the theme: phones do not read an inverted code reliably. */
export function QrCode({ text, size }: { text: string; size: number }) {
  const code = useMemo(() => qrPath(text), [text]);
  const side = code.size + QUIET_ZONE * 2;
  return (
    <svg role="img" aria-label={text} viewBox={`${-QUIET_ZONE} ${-QUIET_ZONE} ${side} ${side}`} shapeRendering="crispEdges"
      width={size} height={size} style={{ width: size, height: size, flexShrink: 0, background: "#fff", borderRadius: theme.shape.inset }}>
      <path d={code.path} fill="#000" />
    </svg>
  );
}
