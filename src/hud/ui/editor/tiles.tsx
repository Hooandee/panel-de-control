import { FC, ReactNode, useMemo } from "react";

import { theme } from "../../../theme";
import { SCENES } from "../../core/palettes";
import { sampleSnapshot } from "../../core/sample";
import type { Capabilities, HudPiece, Shape } from "../../core/types";
import { PieceView, type LiveSource } from "../pieces";

/** What each shape looks like, drawn by the overlay's own renderer at a small fixed scale. */
const MINI_SIZE: Record<Shape, number> = { text: 3.4, pill: 3.2, ring: 3, bar: 3.2, graph: 3, gauge: 2.6, tape: 1.4, blocks: 2.2, dial: 1.7 };
const MINI_UNIT_PX = 3;

export const ShapePreview: FC<{ piece: HudPiece; shape: Shape; capabilities: Capabilities; locale: string; width: number; height: number }> = ({ piece, shape, capabilities, locale, width, height }) => {
  const source = useMemo<LiveSource>(() => {
    const snapshot = sampleSnapshot(capabilities);
    return { latest: () => snapshot, subscribe: () => () => undefined };
  }, [capabilities]);
  const sample: HudPiece = { ...piece, id: `preview-${shape}`, shape, style: { ...piece.style, size: MINI_SIZE[shape] } };
  return (
    <div aria-hidden style={{ position: "relative", height, width, flex: "0 0 auto", display: "flex", alignItems: "center", justifyContent: "center", overflow: "hidden", pointerEvents: "none", background: SCENES.dark, borderRadius: theme.radius.sm, ["--pdc-hud-u" as string]: `${MINI_UNIT_PX}px` }}>
      <PieceView piece={sample} source={source} locale={locale} />
    </div>
  );
};

/** The signature colors of a template, as dots: the tell of which look a row applies. */
export const Dots: FC<{ colors: string[] }> = ({ colors }) => (
  <span aria-hidden style={{ display: "flex", gap: 3 }}>
    {colors.slice(0, 4).map((color) => <span key={color} style={{ width: 10, height: 10, borderRadius: "50%", background: color, boxShadow: `inset 0 0 0 1px ${theme.color.textMuted}` }} />)}
  </span>
);

/** The leading zone of a design-tab row, one width for icons and dots so every name starts at the same x. */
export const LEAD_WIDTH = 4 * 10 + 3 * 3;
export const Lead: FC<{ children: ReactNode }> = ({ children }) => (
  <span aria-hidden style={{ display: "flex", alignItems: "center", justifyContent: "flex-start", width: LEAD_WIDTH, fontSize: 16 }}>{children}</span>
);
