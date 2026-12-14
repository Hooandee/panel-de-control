import { FC, ReactNode } from "react";
import { LuInfo, LuTriangleAlert } from "react-icons/lu";

import { theme } from "../theme";
import { QamAction } from "./QamAction";

type Tone = "info" | "warn" | "danger";

const TINT: Record<Tone, string> = { info: "", warn: theme.color.warn, danger: theme.color.danger };

/**
 * A compact notice in the QAM: icon, text and, when there is something to do about it, one action on its own line
 * under the text. `warn` and `danger` tint the row and are announced; `info` stays quiet.
 */
export const NoticeRow: FC<{ tone?: Tone; children: ReactNode; action?: { label: string; onPress: () => void | Promise<void> } }> = ({ tone = "info", children, action }) => {
  const tint = TINT[tone];
  const Icon = tone === "info" ? LuInfo : LuTriangleAlert;
  return (
    <div role={tone === "info" ? "note" : "alert"}
      style={{ display: "flex", flexDirection: "column", gap: theme.space.sm, minWidth: 0, padding: theme.space.sm + 2, borderRadius: theme.shape.container,
        background: tint ? `${tint}14` : "transparent", boxShadow: tint ? `inset 0 0 0 1px ${tint}40` : "none", ...(tint ? {} : { padding: `${theme.space.xs}px 0` }) }}>
      <div style={{ display: "flex", gap: theme.space.sm, alignItems: "flex-start", fontSize: theme.font.caption, lineHeight: 1.4, color: tint ? theme.color.textPrimary : theme.color.textMuted }}>
        <Icon aria-hidden size={14} color={tint || theme.color.textMuted} style={{ flex: "0 0 auto", marginTop: 1 }} />
        <span style={{ minWidth: 0, overflowWrap: "anywhere" }}>{children}</span>
      </div>
      {action && (
        <QamAction onPress={action.onPress}
          style={{ alignSelf: "stretch", justifyContent: "center", minHeight: 30, padding: `${theme.space.xs}px ${theme.space.sm}px`, borderRadius: theme.shape.control,
            background: tint ? `${tint}29` : theme.color.surfaceRaised, color: theme.color.textPrimary, fontWeight: 600, fontSize: theme.font.caption, textAlign: "center", display: "flex", alignItems: "center", cursor: "pointer" }}>
          {action.label}
        </QamAction>
      )}
    </div>
  );
};
