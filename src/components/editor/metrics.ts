import { createContext, useContext, type CSSProperties } from "react";

import { theme } from "../../theme";

type Sizes = Record<Exclude<keyof typeof theme.editor.compact, "wide">, number>;
/** `scale`: how much the text grows over the compact frame's (`--pdc-editor-scale`). */
export type EditorMetrics = Sizes & { wide: boolean; scale: number };

/**
 * Sizes for a frame `width` CSS px wide. They follow the width from the `compact` sizes (Steam Deck) to the `wide`
 * ones (Steam Machine) and keep growing with it past that, so no screen falls between the two and gets controls
 * sized for a larger one.
 */
export function editorMetrics(width: number): EditorMetrics {
  const { compact, wide, compactWidth, wideWidth, wideFrom } = theme.editor;
  const t = Math.max(0, Math.min(1, (width - compactWidth) / (wideWidth - compactWidth)));
  const grow = Math.max(1, width / wideWidth);
  const sizes = {} as Sizes;
  for (const key of Object.keys(compact) as (keyof typeof compact)[]) {
    if (key === "wide") continue;
    sizes[key] = Math.round((compact[key] + (wide[key] - compact[key]) * t) * grow);
  }
  const scale = ((compact.body + (wide.body - compact.body) * t) * grow) / compact.body;
  return { ...sizes, wide: width >= wideFrom, scale };
}

/** Sizes of the frame the controls sit in: the compact ones outside a full-screen frame, so the modal editors keep their look. */
export const EditorMetricsContext = createContext<EditorMetrics>({ ...theme.editor.compact, scale: 1 });
export const useEditorMetrics = () => useContext(EditorMetricsContext);

/** On a frame's root: its text grows with it (`theme.ev` font sizes). */
export const scaleStyle = (m: EditorMetrics) => ({ "--pdc-editor-scale": m.scale }) as CSSProperties;
