import { FC, useCallback, useEffect, useRef, useState } from "react";
import { LuCheck } from "react-icons/lu";

import { theme } from "../../theme";
import { useEditorMetrics } from "./metrics";

const TOAST_MS = 2200;

/** A short confirmation: `show(text)` replaces whatever is on screen and clears itself. */
export function useToast(): { text: string | null; show: (text: string) => void } {
  const [text, setText] = useState<string | null>(null);
  const timer = useRef<number>(0);
  const show = useCallback((next: string) => {
    window.clearTimeout(timer.current);
    setText(next);
    timer.current = window.setTimeout(() => setText(null), TOAST_MS);
  }, []);
  useEffect(() => () => window.clearTimeout(timer.current), []);
  return { text, show };
}

/** Floats over the bottom of the editor; announces itself to assistive tech and never takes the focus. */
export const Toast: FC<{ text: string | null }> = ({ text }) => {
  const m = useEditorMetrics();
  return (
    <div role="status" aria-live="polite" style={{ position: "absolute", left: 0, right: 0, bottom: m.hintBar + theme.space.md, display: "flex", justifyContent: "center", pointerEvents: "none", zIndex: 30 }}>
      {text && (
        <div style={{ ...theme.card, background: theme.color.surfaceRaised, boxShadow: `inset 0 0 0 ${theme.stroke}px ${theme.color.accent}`, display: "flex", alignItems: "center", gap: theme.space.sm,
          padding: `${theme.space.sm}px ${theme.space.lg}px`, fontSize: m.body, fontWeight: 700, color: theme.color.textPrimary }}>
          <span style={{ display: "flex", color: theme.color.ok }}><LuCheck /></span>
          {text}
        </div>
      )}
    </div>
  );
};
