import { DialogButton, Focusable } from "@decky/ui";
import { FC, ReactNode, useEffect, useRef } from "react";

import { theme } from "../../theme";
import { FocusRoot } from "../FocusRoot";
import { focusControl } from "../../navigation/refocusWhenRemoved";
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
    const before = card.current?.ownerDocument.activeElement as HTMLElement | null;
    // Through Steam's navigation, not a bare DOM focus: themes draw their focus ring only on a control Steam focused.
    const timer = window.setTimeout(() => {
      const first = card.current?.querySelector<HTMLElement>(FIRST_STOP);
      if (first && !focusControl(first)) first.focus();
    }, 30);
    return () => {
      window.clearTimeout(timer);
      if (before?.isConnected) focusControl(before);
    };
  }, []);
  // Steam's gamepad navigation ignores `inert`: a move that lands behind the sheet is taken back.
  const keepFocusInside = () => {
    const doc = card.current?.ownerDocument;
    const from = doc?.activeElement as HTMLElement | null;
    doc?.defaultView?.requestAnimationFrame(() => {
      const panel = card.current?.closest("[role=dialog]");
      if (panel && from?.isConnected && !panel.contains(doc.activeElement)) focusControl(from);
    });
  };
  return (
    <div role="dialog" aria-modal aria-label={title}
      style={{ position: "absolute", inset: 0, zIndex: 20, display: "flex", alignItems: "center", justifyContent: "center", background: theme.editor.scrim, padding: theme.space.lg, boxSizing: "border-box" }}>
      <FocusRoot native style={{ display: "contents" }}>
        <Focusable flow-children="column" onGamepadDirection={keepFocusInside} data-pdc-part="sheet"
          style={{ background: theme.ev.surfaceRaised, borderRadius: theme.ev.radiusLg, width: `min(${m.wide ? Math.round(width * 1.3) : width}px, 100%)`, maxHeight: "100%", overflowY: "auto", boxSizing: "border-box",
            display: "flex", flexDirection: "column", color: theme.ev.text }}>
          <div ref={card} style={{ display: "contents" }}>
            <div data-pdc-part="sheet-title" style={{ padding: `${theme.space.lg}px ${theme.space.lg}px 0`, fontSize: theme.ev.fontTitle, fontWeight: 700, lineHeight: 1.2 }}>{title}</div>
            <div data-pdc-part="sheet-body" style={{ padding: theme.space.lg, display: "flex", flexDirection: "column", gap: theme.space.md, fontSize: theme.ev.fontBody, lineHeight: 1.4, color: theme.ev.text }}>{children}</div>
            {footer}
          </div>
        </Focusable>
      </FocusRoot>
    </div>
  );
};

/**
 * The buttons of a sheet in one row of equal width, passed as the sheet's `footer`. Themes paint the sheet's parts
 * (`data-pdc-part` sheet, sheet-title, sheet-body, sheet-actions) as their own dialog.
 */
export const SheetActions: FC<{ children: ReactNode }> = ({ children }) => (
  <Focusable flow-children="row" data-pdc-part="sheet-actions" style={{ display: "flex", gap: theme.space.sm, padding: `0 ${theme.space.lg}px ${theme.space.lg}px` }}>{children}</Focusable>
);

/** A button of a sheet's action row, left to Steam and the theme to dress. */
export const SheetButton: FC<{ label: string; onPress: () => void; tone?: "primary" | "danger"; disabled?: boolean }> = ({ label, onPress, tone, disabled }) => {
  const m = useEditorMetrics();
  return (
    <DialogButton className="pdc-ed-action" onClick={() => { if (!disabled) onPress(); }} aria-label={label} aria-disabled={disabled}
      style={{ flex: "1 1 0", minWidth: 0, width: "auto", height: "auto", minHeight: m.iconH, padding: `${theme.space.sm}px ${theme.space.md}px`, fontSize: theme.ev.fontBody, lineHeight: 1.2,
        opacity: disabled ? 0.45 : 1, ...(tone === "danger" ? { color: theme.color.danger } : tone === "primary" ? { fontWeight: 700 } : {}) }}>
      {label}
    </DialogButton>
  );
};
