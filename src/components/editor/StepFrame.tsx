import { Focusable } from "@decky/ui";
import { FC, ReactNode, useRef } from "react";

import { theme } from "../../theme";
import { useBackGuard } from "./EditorContext";
import { EditorMetricsContext } from "./metrics";
import { ActionButton, HintBar, type PadHint } from "./parts";
import { Toast } from "./Toast";
import { useElementSize } from "./useElementSize";

/**
 * A full-screen step of an editor that is not the canvas (where to start, a picker): a title, the
 * content filling the screen, an optional footer action and the one-line hint bar. `onBack` makes B
 * return to the previous step instead of leaving the editor.
 */
export const StepFrame: FC<{ title: string; subtitle?: string; hints: PadHint[]; onBack?: () => void; footer?: ReactNode; toast?: string | null; children: ReactNode }> = ({ title, subtitle, hints, onBack, footer, toast, children }) => {
  const root = useRef<HTMLDivElement>(null);
  const { width } = useElementSize(root);
  const m = width >= theme.editor.wideFrom ? theme.editor.wide : theme.editor.compact;
  useBackGuard(!!onBack, () => onBack?.());
  return (
    <EditorMetricsContext.Provider value={m}>
      <div ref={root} style={{ position: "absolute", inset: 0, display: "flex", flexDirection: "column", background: theme.ev.surface, color: theme.ev.text, overflow: "hidden" }}>
        <div style={{ display: "flex", flexDirection: "column", gap: 2, flex: "0 0 auto", padding: `${theme.space.lg}px ${theme.space.lg + theme.space.sm}px ${theme.space.sm}px` }}>
          <div style={{ fontSize: theme.ev.plus(theme.ev.fontTitle, 5), fontWeight: 800, lineHeight: 1.15 }}>{title}</div>
          {subtitle && <div style={{ fontSize: theme.ev.fontBody, color: theme.ev.textMuted }}>{subtitle}</div>}
        </div>
        <Focusable flow-children="column" style={{ display: "flex", flexDirection: "column", gap: theme.space.md, flex: "1 1 0", minHeight: 0, padding: `${theme.space.sm}px ${theme.space.lg + theme.space.sm}px ${theme.space.md}px` }}>
          {children}
          {footer}
        </Focusable>
        <HintBar items={hints} />
        <Toast text={toast ?? null} />
      </div>
    </EditorMetricsContext.Provider>
  );
};

/** A quiet action under a step's content (start blank, skip): the shared quiet action button, centered. */
export const StepAction: FC<{ label: string; icon?: ReactNode; onPress: () => void }> = ({ label, icon, onPress }) => (
  <div style={{ alignSelf: "center", flex: "0 0 auto", maxWidth: "100%", display: "flex" }}>
    <ActionButton label={label} icon={icon} onPress={onPress} />
  </div>
);
