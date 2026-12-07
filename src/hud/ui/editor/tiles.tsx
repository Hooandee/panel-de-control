import { DialogButton } from "@decky/ui";
import { Children, FC, ReactNode, useMemo } from "react";

import { iconChipStyle } from "../../../components/chipStyle";
import { ChipRow } from "../../../components/editor";
import { theme } from "../../../theme";
import { PREVIEW_BACKDROP } from "../../core/palettes";
import { sampleSnapshot } from "../../core/sample";
import type { Capabilities, HudPiece, Shape } from "../../core/types";
import { PieceView, type LiveSource } from "../pieces";

/** An equal-width choice: its look on top, its name under it. Dimmed (never disabled, to keep the pad focus) with a reason when it cannot be picked. */
export const Tile: FC<{ label: string; onPick: () => void; active?: boolean; reason?: string; children?: ReactNode }> = ({ label, onPick, active = false, reason, children }) => (
  <DialogButton onClick={() => { if (!reason) onPick(); }} aria-label={label} aria-pressed={active} aria-disabled={!!reason}
    style={{ ...iconChipStyle(active), minWidth: 0, width: "auto", height: "auto", minHeight: 34, justifyContent: "center", gap: 3, padding: `${theme.space.xs}px`, opacity: reason ? 0.5 : 1 }}>
    {children}
    <span style={{ fontSize: theme.font.caption, fontWeight: active ? 700 : 500, maxWidth: "100%", overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>{label}</span>
    {reason && <span style={{ fontSize: theme.font.caption, color: theme.color.textMuted, whiteSpace: "normal", lineHeight: 1.25, textAlign: "center" }}>{reason}</span>}
  </DialogButton>
);

/** Tiles in rows of `columns`; each row is its own focus group and the last one is padded so every tile has the same width. */
export const TileGrid: FC<{ columns: number; children: ReactNode }> = ({ columns, children }) => {
  const items = Children.toArray(children);
  const rows: ReactNode[][] = [];
  for (let i = 0; i < items.length; i += columns) rows.push(items.slice(i, i + columns));
  return (
    <div style={{ display: "flex", flexDirection: "column", gap: theme.space.xs }}>
      {rows.map((row, r) => (
        <ChipRow key={r}>
          {row.map((item, i) => <div key={i} style={{ flex: "1 1 0", minWidth: 0, display: "flex", flexDirection: "column" }}>{item}</div>)}
          {Array.from({ length: columns - row.length }, (_, i) => <div key={`pad${i}`} style={{ flex: "1 1 0", minWidth: 0 }} />)}
        </ChipRow>
      ))}
    </div>
  );
};

/** What each shape looks like, drawn by the overlay's own renderer at a small fixed scale. */
const MINI_SIZE: Record<Shape, number> = { text: 3.4, pill: 3.2, ring: 3, bar: 3.2, graph: 3, gauge: 2.6, tape: 1.4, blocks: 3, dial: 1.7 };
const MINI_UNIT_PX = 3;

export const ShapePreview: FC<{ piece: HudPiece; shape: Shape; capabilities: Capabilities; locale: string }> = ({ piece, shape, capabilities, locale }) => {
  const source = useMemo<LiveSource>(() => {
    const snapshot = sampleSnapshot(capabilities);
    return { latest: () => snapshot, subscribe: () => () => undefined };
  }, [capabilities]);
  const sample: HudPiece = { ...piece, id: `preview-${shape}`, shape, style: { ...piece.style, size: MINI_SIZE[shape] } };
  return (
    <div aria-hidden style={{ position: "relative", height: 44, width: "100%", display: "flex", alignItems: "center", justifyContent: "center", overflow: "hidden", pointerEvents: "none", background: PREVIEW_BACKDROP, borderRadius: theme.radius.sm, ["--pdc-hud-u" as string]: `${MINI_UNIT_PX}px` }}>
      <PieceView piece={sample} source={source} locale={locale} />
    </div>
  );
};

/** Three dots with a template's colors, the tell of which look a button applies. */
export const Dots: FC<{ colors: string[] }> = ({ colors }) => (
  <span aria-hidden style={{ display: "flex", gap: 3 }}>
    {colors.slice(0, 4).map((color) => <span key={color} style={{ width: 9, height: 9, borderRadius: "50%", background: color, boxShadow: `inset 0 0 0 1px ${theme.color.outline}` }} />)}
  </span>
);
