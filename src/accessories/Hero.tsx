import { DialogButton } from "@decky/ui";
import { FC, ReactNode, useRef, useState } from "react";
import { LuCheck, LuSend } from "react-icons/lu";

import { useRefocusWhenRemoved } from "../navigation/refocusWhenRemoved";
import { theme } from "../theme";

/**
 * The card at the top of a faceplate's page: what the plate is and how it is doing, the page as it
 * will look on it, whether that page is the one up there, and the button that sends it. Both
 * faceplates use it; each passes its own preview, since one is 64x54 lights and the other is ink.
 */
export const AccessoryHero: FC<{
  title: string;
  subtitle: ReactNode;
  status: ReactNode;
  preview: ReactNode;
  /** The short word over the picture: on the plate, or a preview of what would go there. */
  badge: string | null;
  onPanel: boolean;
  name: string;
  send?: {
    label: string;
    sending: string;
    done: string;
    can: boolean;
    onShow: () => void | Promise<unknown>;
    busy?: boolean;
  } | null;
  footer?: ReactNode;
}> = ({ title, subtitle, status, preview, badge, onPanel, name, send = null, footer }) => {
  const [sending, setSending] = useState(false);
  const show = () => {
    if (!send || onPanel || !send.can || sending) return;
    setSending(true);
    Promise.resolve(send.onShow()).finally(() => setSending(false));
  };
  return (
    <div style={{ ...theme.card, padding: theme.space.md, display: "flex", flexDirection: "column", alignItems: "center",
      gap: theme.space.sm, background: theme.accessory.glow }}>
      <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", width: "100%" }}>
        <div style={{ display: "flex", flexDirection: "column", gap: 2, minWidth: 0 }}>
          <span style={{ fontSize: theme.font.body, fontWeight: 750, color: theme.color.textPrimary, letterSpacing: 0.2 }}>{title}</span>
          <span style={{ fontSize: theme.font.caption, color: theme.color.textMuted }}>{subtitle}</span>
        </div>
        {status}
      </div>
      {preview}
      <div style={{ display: "flex", alignItems: "center", justifyContent: "center", gap: theme.space.sm, maxWidth: "100%" }}>
        {badge && (
          <span style={{ flex: "0 0 auto", whiteSpace: "nowrap", padding: "2px 8px", borderRadius: theme.shape.chip, fontSize: 10, fontWeight: 750,
            letterSpacing: 0.4, textTransform: "uppercase", background: onPanel ? theme.accessory.badgeOn : `rgba(${theme.color.accentRgb},0.92)`,
            color: theme.accessory.badgeText }}>
            {badge}
          </span>
        )}
        <span style={{ minWidth: 0, overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap", fontSize: theme.font.body, fontWeight: 700, color: theme.color.textPrimary }}>
          {name}
        </span>
      </div>
      {/* Stays mounted while the panel is briefly away: an unmounted focused button strands the gamepad. */}
      {send && (
        <DialogButton onClick={show} aria-disabled={!send.can || onPanel}
          style={{ opacity: send.can ? 1 : 0.5, width: "100%", display: "flex", alignItems: "center", justifyContent: "center", gap: 8, fontWeight: 750,
            background: onPanel ? theme.accessory.done : theme.color.accent, color: onPanel ? theme.color.textMuted : theme.color.onAccent }}>
          {onPanel ? <LuCheck /> : <LuSend />}
          {onPanel ? send.done : sending || send.busy ? send.sending : send.label}
        </DialogButton>
      )}
      {footer}
    </div>
  );
};

/** Why there is nothing to show yet, and what can be done about it. */
export const AccessoryEmpty: FC<{ icon: ReactNode; title: string; body: string; children?: ReactNode }> = ({
  icon, title, body, children,
}) => (
  <div style={{ ...theme.card, padding: theme.space.lg, display: "flex", flexDirection: "column", alignItems: "center",
    gap: theme.space.sm, textAlign: "center" }}>
    {icon}
    <span style={{ fontSize: theme.font.body, fontWeight: 700, color: theme.color.textPrimary }}>{title}</span>
    <span style={{ fontSize: theme.font.caption, color: theme.color.textMuted, lineHeight: 1.45 }}>{body}</span>
    {children}
  </div>
);

/**
 * A button that goes away once it has done its work (the plate answered, the app let go). Steam is
 * left with no focus when a focused node unmounts, so it hands the focus on as it leaves.
 */
export const VanishingAction: FC<{ label: string; busyLabel?: string; onPick: () => Promise<unknown> | void }> = ({
  label, busyLabel, onPick,
}) => {
  const root = useRef<HTMLDivElement>(null);
  useRefocusWhenRemoved(root);
  const [busy, setBusy] = useState(false);
  const act = () => {
    if (busy) return;
    setBusy(true);
    void Promise.resolve(onPick()).catch(() => undefined).finally(() => setBusy(false));
  };
  return (
    <div ref={root} style={{ marginTop: theme.space.xs }}>
      <DialogButton onClick={act} aria-disabled={busy} style={{ opacity: busy ? 0.5 : 1 }}>
        {busy && busyLabel ? busyLabel : label}
      </DialogButton>
    </div>
  );
};
