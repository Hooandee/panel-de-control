import { DialogButton, Focusable } from "@decky/ui";
import { FC, ReactNode, useEffect, useRef } from "react";

import { theme } from "../../theme";
import { FocusRoot } from "../FocusRoot";
import { useBackGuard } from "./EditorContext";
import { useEditorMetrics } from "./metrics";

const FIRST_STOP = "input, textarea, button:not([aria-disabled='true']), [tabindex]";

/**
 * A centered panel over a dimmed editor, with its own focus root. Opening moves the focus into it
 * (the first field or button) and B closes only the sheet, never the editor behind it.
 */
export const Sheet: FC<{ title: string; onClose: () => void; width?: number; children: ReactNode; footer?: ReactNode }> = ({ title, onClose, width = 440, children, footer }) => {
  const m = useEditorMetrics();
  const card = useRef<HTMLDivElement>(null);
  useBackGuard(true, onClose);
  useEffect(() => {
    const timer = window.setTimeout(() => card.current?.querySelector<HTMLElement>(FIRST_STOP)?.focus(), 30);
    return () => window.clearTimeout(timer);
  }, []);
  return (
    <div role="dialog" aria-modal aria-label={title}
      style={{ position: "absolute", inset: 0, zIndex: 20, display: "flex", alignItems: "center", justifyContent: "center", background: theme.editor.scrim, padding: theme.space.lg, boxSizing: "border-box" }}>
      <FocusRoot style={{ display: "contents" }}>
        <Focusable flow-children="column"
          style={{ ...theme.card, background: theme.color.surface, width: `min(${m.wide ? Math.round(width * 1.3) : width}px, 100%)`, maxHeight: "100%", overflowY: "auto", boxSizing: "border-box",
            padding: theme.space.lg, display: "flex", flexDirection: "column", gap: theme.space.md, color: theme.color.textPrimary }}>
          <div ref={card} style={{ display: "contents" }}>
            <div style={{ fontSize: m.title, fontWeight: 800, lineHeight: 1.2 }}>{title}</div>
            {children}
            {footer}
          </div>
        </Focusable>
      </FocusRoot>
    </div>
  );
};

/** The buttons of a sheet in one row of equal width. */
export const SheetActions: FC<{ children: ReactNode }> = ({ children }) => (
  <Focusable flow-children="row" style={{ display: "flex", gap: theme.space.sm }}>{children}</Focusable>
);

/** A button of a sheet's action row. `tone="primary"` fills it with the accent. */
export const SheetButton: FC<{ label: string; onPress: () => void; tone?: "primary" | "danger"; disabled?: boolean }> = ({ label, onPress, tone, disabled }) => {
  const m = useEditorMetrics();
  return (
    <DialogButton onClick={() => { if (!disabled) onPress(); }} aria-label={label} aria-disabled={disabled}
      style={{ flex: "1 1 0", minWidth: 0, width: "auto", height: "auto", minHeight: m.iconH, padding: `${theme.space.sm}px ${theme.space.md}px`, fontSize: m.body, lineHeight: 1.2,
        opacity: disabled ? 0.45 : 1, ...(tone === "primary" ? { background: theme.color.accent, color: theme.color.onAccent, fontWeight: 800 } : tone === "danger" ? { color: theme.color.danger } : {}) }}>
      {label}
    </DialogButton>
  );
};
