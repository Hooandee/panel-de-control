import type { FC } from "react";
import { LuArrowRightLeft, LuGamepad2, LuLayoutGrid } from "react-icons/lu";
import type { Scope } from "../api";
import { useI18n } from "../i18n";
import { theme } from "../theme";
import { MarqueeText } from "./MarqueeText";
import { QamAction } from "./QamAction";

/** Whom the settings are for, the running game or every game: the same in every section. */
export const ProfileStrip: FC<{ gameName: string; scope: Scope; onScope: (scope: Scope) => void }> = ({ gameName, scope, onScope }) => {
  const { t } = useI18n();
  const game = scope === "game";
  return (
    <QamAction
      part="profile-scope"
      label={t(game ? "power.scope.label.game" : "power.scope.label.all", { game: gameName })}
      onPress={() => onScope(game ? "global" : "game")}
      style={{
        ...theme.card, display: "flex", alignItems: "center", gap: theme.space.sm, minWidth: 0,
        padding: `${theme.space.xs}px ${theme.space.xs}px ${theme.space.xs}px ${theme.space.sm}px`, cursor: "pointer",
      }}
    >
      <span style={{ display: "inline-flex", flexShrink: 0, color: theme.color.textPrimary }}>
        {game ? <LuGamepad2 size={15} /> : <LuLayoutGrid size={15} />}
      </span>
      <div style={{ flex: 1, minWidth: 0, fontSize: theme.font.body, fontWeight: 700, color: theme.color.textPrimary }}>
        <MarqueeText key={scope} text={game ? gameName : t("power.scope.all")} />
      </div>
      <span style={{
        display: "inline-flex", alignItems: "center", gap: theme.space.xs, flexShrink: 0,
        padding: `3px ${theme.space.sm}px`, borderRadius: theme.shape.chip, background: theme.color.hairline,
        fontSize: theme.font.caption, color: theme.color.textPrimary,
      }}>
        {t(game ? "power.scope.only" : "power.scope.everyone")} <LuArrowRightLeft size={11} />
      </span>
    </QamAction>
  );
};

interface ProfileSelectorProps {
  scope: Scope;
  gameName: string | null;
  hasGameProfile: boolean;
  inheritHint: string;
  onScope: (scope: Scope) => void;
}

/** The strip where picking the game also puts its own settings to work. Nothing to pick without a game. */
export const ProfileSelector: FC<ProfileSelectorProps> = ({ scope, gameName, hasGameProfile, inheritHint, onScope }) => (gameName ? (
  <div>
    <ProfileStrip gameName={gameName} scope={scope} onScope={onScope} />
    {scope === "game" && !hasGameProfile && (
      <div style={{ fontSize: theme.font.caption, color: theme.color.textMuted, margin: "4px 2px 0" }}>{inheritHint}</div>
    )}
  </div>
) : null);
