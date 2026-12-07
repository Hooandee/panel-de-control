import { DialogButton, Focusable } from "@decky/ui";
import { FC, ReactNode, useRef } from "react";

import { theme } from "../../theme";
import { FitSpec, useFitPitch } from "./useFitPitch";

interface Props {
  icon: ReactNode;
  title: string;
  /** Small caption next to the title (the product or surface being edited). */
  subtitle?: string;
  /** Natural size of the stage: it is drawn at the largest whole scale that fits and keeps this aspect. */
  fit: FitSpec;
  stage: (pitch: number) => ReactNode;
  /** One fixed-height strip under the stage (timeline, hint). */
  stageFooter?: ReactNode;
  inspector: ReactNode;
  backLabel: string;
  primaryLabel: string;
  primaryIcon: ReactNode;
  primaryBusy?: boolean;
  onPrimary: () => void;
  onClose: () => void;
  notice?: ReactNode;
  /** The gamepad map, a line above the notice at the bottom left. */
  legend?: ReactNode;
}

/**
 * Layout shared by the full-screen editors: the stage on the left at the largest size that
 * fits, a scrolling inspector on the right and the actions at the bottom. The height leaves
 * room for the dialog's own padding (12px + 2.25vh a side) and the margins Steam keeps around it.
 */
export const EditorShell: FC<Props> = ({
  icon, title, subtitle, fit, stage, stageFooter, inspector, backLabel, primaryLabel, primaryIcon, primaryBusy, onPrimary, onClose, notice, legend,
}) => {
  const area = useRef<HTMLDivElement>(null);
  const pitch = useFitPitch(area, fit);

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: theme.space.md, boxSizing: "border-box",
      width: "min(1180px, 90vw)", maxWidth: "100%", height: "min(760px, calc(95vh - 165px))", minHeight: 360 }}>
      <div style={{ display: "flex", alignItems: "center", gap: theme.space.sm, color: theme.color.textPrimary, flex: "0 0 auto" }}>
        <span style={{ display: "flex", color: theme.color.accent }}>{icon}</span>
        <span style={{ fontSize: 20, fontWeight: 800 }}>{title}</span>
        {subtitle && <span style={{ fontSize: theme.font.body, color: theme.color.textMuted }}>{subtitle}</span>}
      </div>

      <Focusable flow-children="row" style={{ display: "flex", gap: theme.space.lg, flex: "1 1 0", minHeight: 0 }}>
        <Focusable flow-children="column" style={{ display: "flex", flexDirection: "column", gap: theme.space.sm, flex: "1 1 0", minWidth: 0, minHeight: 0 }}>
          <div ref={area} style={{ flex: "1 1 0", minHeight: 0, minWidth: 0, display: "flex", alignItems: "center", justifyContent: "center" }}>
            {stage(pitch)}
          </div>
          {stageFooter && <div style={{ flex: "0 0 auto" }}>{stageFooter}</div>}
        </Focusable>
        <Focusable flow-children="column" style={{ display: "flex", flexDirection: "column", gap: theme.space.lg,
          width: "clamp(220px, 30%, 320px)", flex: "0 0 auto", minHeight: 0, overflowY: "auto", padding: theme.space.xs,
          boxSizing: "border-box" }}>
          {inspector}
        </Focusable>
      </Focusable>

      <Focusable flow-children="row" style={{ display: "flex", alignItems: "center", gap: theme.space.sm, flex: "0 0 auto" }}>
        <div style={{ flex: 1, minWidth: 0, display: "flex", flexDirection: "column", gap: 2 }}>
          {legend}
          {notice && <div style={{ fontSize: theme.font.caption, color: theme.color.warn }}>{notice}</div>}
        </div>
        <DialogButton onClick={onClose} style={{ width: "auto", minWidth: 140 }}>{backLabel}</DialogButton>
        <DialogButton onClick={() => { if (!primaryBusy) onPrimary(); }} aria-disabled={primaryBusy}
          style={{ opacity: primaryBusy ? 0.6 : 1, width: "auto", minWidth: 220, display: "flex", alignItems: "center", justifyContent: "center", gap: theme.space.sm,
            background: theme.color.accent, color: theme.color.onAccent, fontWeight: 800 }}>
          {primaryIcon} {primaryLabel}
        </DialogButton>
      </Focusable>
    </div>
  );
};
