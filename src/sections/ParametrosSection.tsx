import { FC, useMemo, useState } from "react";
import { PanelSectionRow, TextField } from "@decky/ui";
import { LuChevronRight, LuPlay, LuInfo, LuSearch, LuArrowDownUp, LuSlidersHorizontal, LuEyeOff } from "react-icons/lu";

import { useI18n } from "../i18n";
import { theme } from "../theme";
import { themeSizeOverride } from "../system/themeTokens";
import { Loading } from "../components/Loading";
import { GameCover } from "../components/GameCover";
import { FocusableCard } from "../components/FocusableCard";
import { useGames, GameListItem } from "../launch/useGames";
import { useRunningGame } from "../tdp/useRunningGame";
import { useHiddenGames } from "../launch/useHiddenGames";
import { useHudGames } from "../mangohud/useHudGames";
import { sortGames, SortMode } from "../launch/sort";
import { openLaunchEditorModal } from "../components/LaunchEditorModal";
import { openCustomVarsManager } from "../components/CustomVarsManager";

const SORT_MODES: SortMode[] = ["recent", "alpha", "played"];

const GameRow: FC<{ game: GameListItem; hidden: boolean; hasHud: boolean; onClosed: () => void }> = ({ game, hidden, hasHud, onClosed }) => {
  const { t } = useI18n();
  return (
    <FocusableCard onActivate={() => openLaunchEditorModal(game, onClosed)} style={{ opacity: hidden ? 0.55 : 1 }}>
      <GameCover urls={game.coverUrls} name={game.name} width={40} />
      <div style={{ flex: 1, minWidth: 0 }}>
        <div style={{ fontSize: theme.font.body, fontWeight: 600, color: theme.color.textPrimary, overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>
          {game.name}
        </div>
        <div style={{ fontSize: theme.font.caption, color: theme.color.textMuted }}>
          {game.isNonSteam ? t("params.badge.nonSteam") : t("params.badge.steam")}
        </div>
      </div>
      {hasHud && (
        <span
          data-pdc-part="hud-badge"
          style={{ fontSize: themeSizeOverride("fontCaption") ?? 10, color: theme.color.accent, borderRadius: theme.shape.chip, padding: "2px 8px", flexShrink: 0, boxShadow: `inset 0 0 0 1px ${theme.color.accent}` }}
        >
          {t("params.hudBadge")}
        </span>
      )}
      {game.activeCount === null ? (
        <span style={{ fontSize: themeSizeOverride("fontCaption") ?? 10, color: theme.color.textMuted, flexShrink: 0 }}>
          {t("params.activeLoading")}
        </span>
      ) : game.activeCount > 0 ? (
        <span style={{ fontSize: themeSizeOverride("fontCaption") ?? 10, color: theme.color.onAccent, background: theme.color.accent, borderRadius: theme.shape.chip, padding: "2px 8px", flexShrink: 0 }}>
          {t("params.activeCount", { n: game.activeCount })}
        </span>
      ) : null}
      <LuChevronRight size={16} color={theme.color.textMuted} style={{ flexShrink: 0 }} />
    </FocusableCard>
  );
};

/** Shortcut to the currently-running game's editor. Launch options are read at
 *  launch, so edits need a game restart (shown on the card). */
const RunningNowCard: FC<{ games: GameListItem[]; onClosed: () => void }> = ({ games, onClosed }) => {
  const { t } = useI18n();
  const running = useRunningGame();
  const game = running ? games.find((g) => g.liveAppid === running.liveAppid) : undefined;
  if (!game) return null;
  return (
    <FocusableCard emphasized onActivate={() => openLaunchEditorModal(game, onClosed)}>
      <GameCover urls={game.coverUrls} name={game.name} width={44} />
      <div style={{ flex: 1, minWidth: 0 }}>
        <div style={{ fontSize: theme.font.caption, color: theme.color.accent, display: "flex", alignItems: "center", gap: 4 }}>
          <LuPlay size={11} /> {t("params.running.now")}
        </div>
        <div style={{ fontSize: theme.font.body, fontWeight: 600, color: theme.color.textPrimary, overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>
          {game.name}
        </div>
        <div style={{ fontSize: theme.font.caption, color: theme.color.textMuted, display: "flex", alignItems: "center", gap: 4 }}>
          <LuInfo size={10} style={{ flexShrink: 0 }} /> {t("params.running.restart")}
        </div>
      </div>
      <LuChevronRight size={16} color={theme.color.textMuted} style={{ flexShrink: 0 }} />
    </FocusableCard>
  );
};

/** Launch-options manager: list installed games (Steam + non-Steam); tap one to
 *  edit its launch parameters full-screen. Sorted by recent play by default. */
export const ParametrosSection: FC = () => {
  const { t } = useI18n();
  const { games, reload } = useGames();
  const { hidden } = useHiddenGames();
  const hudGames = useHudGames();
  const [query, setQuery] = useState("");
  const [searchOpen, setSearchOpen] = useState(false);
  const [showHidden, setShowHidden] = useState(false);
  const [sort, setSort] = useState<SortMode>("recent");

  const shown = useMemo(() => {
    if (!games) return null;
    const needle = query.trim().toLowerCase();
    let f = games.filter((g) => hidden.has(g.instanceKey) === showHidden);
    if (needle) f = f.filter((g) => g.name.toLowerCase().includes(needle));
    return sortGames(f, sort);
  }, [games, query, sort, hidden, showHidden]);
  const hiddenCount = useMemo(() => (games ? games.filter((g) => hidden.has(g.instanceKey)).length : 0), [games, hidden]);

  if (games === null) return <Loading />;

  const cycleSort = () => setSort(SORT_MODES[(SORT_MODES.indexOf(sort) + 1) % SORT_MODES.length]);
  const toggleSearch = () =>
    setSearchOpen((o) => {
      if (o) setQuery("");
      return !o;
    });

  return (
    <PanelSectionRow>
      <div style={{ display: "flex", flexDirection: "column", gap: theme.space.sm }}>
        <RunningNowCard games={games} onClosed={reload} />

        <div style={{ display: "flex", gap: theme.space.sm }}>
          <FocusableCard onActivate={cycleSort} style={{ flex: 1, gap: 8, padding: "7px 12px" }}>
            <LuArrowDownUp size={14} color={theme.color.textMuted} style={{ flexShrink: 0 }} />
            <span style={{ flex: 1, fontSize: theme.font.body, color: theme.color.textPrimary }}>
              {t(`params.sort.${sort}`)}
            </span>
          </FocusableCard>
          <FocusableCard onActivate={toggleSearch} style={{ flexShrink: 0, padding: "7px 12px" }}>
            <LuSearch size={16} color={searchOpen ? theme.color.accent : theme.color.textMuted} />
          </FocusableCard>
          {(hiddenCount > 0 || showHidden) && (
            <FocusableCard onActivate={() => setShowHidden((v) => !v)} style={{ flexShrink: 0, padding: "7px 12px", gap: 6 }}>
              <LuEyeOff size={16} color={showHidden ? theme.color.accent : theme.color.textMuted} />
              {hiddenCount > 0 && (
                <span style={{ fontSize: theme.font.caption, color: showHidden ? theme.color.accent : theme.color.textMuted }}>{hiddenCount}</span>
              )}
            </FocusableCard>
          )}
        </div>

        {searchOpen && (
          <TextField
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder={t("params.search")}
          />
        )}

        <FocusableCard onActivate={() => openCustomVarsManager(reload)}>
          <LuSlidersHorizontal size={16} color={theme.color.accent} style={{ flexShrink: 0 }} />
          <span style={{ flex: 1, fontSize: theme.font.body, color: theme.color.textPrimary }}>{t("customVars.title")}</span>
          <LuChevronRight size={16} color={theme.color.textMuted} style={{ flexShrink: 0 }} />
        </FocusableCard>

        {games.length === 0 ? (
          <div style={{ fontSize: theme.font.body, color: theme.color.textMuted, padding: theme.space.sm }}>{t("params.empty")}</div>
        ) : shown!.length === 0 ? (
          <div style={{ fontSize: theme.font.body, color: theme.color.textMuted, padding: theme.space.sm }}>
            {t(showHidden && !query.trim() ? "params.hiddenEmpty" : "params.noMatch")}
          </div>
        ) : (
          shown!.map((g) => (
            // Key by the unique live appid — two non-Steam shortcuts can share a
            // stableKey (name), which would collide as a React key.
            <GameRow key={g.liveAppid} game={g} hidden={showHidden} hasHud={hudGames.has(g.stableKey)} onClosed={reload} />
          ))
        )}
      </div>
    </PanelSectionRow>
  );
};
