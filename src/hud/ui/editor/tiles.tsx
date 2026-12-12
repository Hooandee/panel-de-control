import { FC, ReactNode, useMemo, useState } from "react";
import { createPortal } from "react-dom";

import { theme } from "../../../theme";
import type { Capabilities, HudLayout, HudPiece, Shape } from "../../core/types";
import { TemplateThumb } from "../TemplateThumb";

/** What each shape looks like, drawn by the overlay's own renderer and fitted whole into the box, never cut. */
export const ShapePreview: FC<{ piece: HudPiece; shape: Shape; capabilities: Capabilities; locale: string; width: number; height: number }> = ({ piece, shape, capabilities, locale, width, height }) => {
  const [surface, setSurface] = useState<ShadowRoot | null>(null);
  const layout = useMemo<HudLayout>(() => ({
    id: `preview-${shape}`, name: "", mode: "free",
    pieces: [{ ...piece, id: `preview-${shape}`, shape, anchor: "tl", x: 0.4, y: 0.4, style: { ...piece.style, size: 2 } }],
  }), [piece, shape]);
  // Menu themes force the focused row's text color onto descendants, including the preview's readouts.
  return <span aria-hidden style={{ display: "inline-flex", width, height }} ref={node => {
    if (node) setSurface(node.shadowRoot ?? node.attachShadow({ mode: "open" }));
  }}>{surface && createPortal(<TemplateThumb layout={layout} width={width} height={height} capabilities={capabilities} locale={locale} padding={3} maxScale={8} />, surface)}</span>;
};

/** The leading zone of a design-tab row, one box for template previews and icons so every name starts at the same x. */
export const LEAD = { width: theme.ev.px(56), height: theme.ev.px(30) };
export const Lead: FC<{ children: ReactNode }> = ({ children }) => (
  <span aria-hidden style={{ display: "flex", alignItems: "center", justifyContent: "center", width: LEAD.width, height: LEAD.height, fontSize: theme.ev.px(16) }}>{children}</span>
);
