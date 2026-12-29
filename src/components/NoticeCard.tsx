import { CSSProperties, FC, ReactNode } from "react";
import { Focusable } from "@decky/ui";

import { theme } from "../theme";

interface Props {
  icon: ReactNode;
  tone: string;
  title: string;
  description: string;
  dismissLabel: string;
  onDismiss: () => void;
}

interface NoticeButtonProps {
  label: string;
  onActivate: () => void;
}

const NoticeButton: FC<NoticeButtonProps & { look: CSSProperties }> = ({ label, onActivate, look }) => (
  <Focusable
    onActivate={onActivate}
    onClick={onActivate}
    noFocusRing
    style={{
      width: "100%",
      boxSizing: "border-box",
      padding: `${theme.space.sm}px ${theme.space.md}px`,
      borderRadius: theme.shape.container,
      fontSize: theme.font.body,
      fontWeight: 650,
      lineHeight: 1.25,
      textAlign: "center",
      whiteSpace: "normal",
      ...look,
    }}
  >
    {label}
  </Focusable>
);

export const NoticeDismissButton: FC<NoticeButtonProps> = (props) => (
  <NoticeButton
    {...props}
    look={{
      marginTop: theme.space.sm,
      background: theme.color.surface,
      boxShadow: `inset 0 0 0 1px ${theme.color.hairline}`,
      color: theme.color.textPrimary,
    }}
  />
);

export const NoticeActionButton: FC<NoticeButtonProps> = (props) => (
  <NoticeButton {...props} look={{ background: theme.color.accent, color: theme.color.onAccent }} />
);

export const NoticeCard: FC<Props> = ({ icon, tone, title, description, dismissLabel, onDismiss }) => (
  <div
    style={{
      ...theme.card,
      padding: theme.space.md,
      marginTop: theme.space.section,
      marginBottom: theme.space.sm,
      overflow: "hidden",
      boxShadow: `inset 0 0 0 1px ${tone}55`,
    }}
  >
    <div
      style={{
        display: "flex",
        alignItems: "center",
        gap: theme.space.xs,
        fontSize: theme.font.body,
        fontWeight: 700,
        color: tone,
      }}
    >
      {icon} {title}
    </div>
    <div
      style={{
        fontSize: theme.font.caption,
        color: theme.color.textMuted,
        marginTop: theme.space.xs,
        lineHeight: 1.4,
      }}
    >
      {description}
    </div>
    <NoticeDismissButton label={dismissLabel} onActivate={onDismiss} />
  </div>
);
