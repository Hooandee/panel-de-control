import { FC, ReactNode } from "react";

import { theme, themed } from "../theme";
import { QamAction } from "./QamAction";

export const iconBtn: React.CSSProperties = themed(() => ({
  display: "flex", alignItems: "center", justifyContent: "center",
  padding: 6, borderRadius: theme.shape.control, cursor: "pointer",
}));

export const IconAction: FC<{ label: string; color: string; disabled?: boolean; onTap: () => void; children: ReactNode }> =
  ({ label, color, disabled, onTap, children }) => (
    <QamAction
      noFocusRing
      part="icon-action"
      onPress={onTap}
      disabled={disabled}
      style={{ ...iconBtn, color, opacity: disabled ? 0.3 : 1, cursor: disabled ? "default" : "pointer" }}
      label={label}
    >
      {children}
    </QamAction>
  );
