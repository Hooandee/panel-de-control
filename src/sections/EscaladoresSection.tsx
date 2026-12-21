import { LuCircleCheck, LuClock, LuSlidersHorizontal, LuTriangleAlert } from "react-icons/lu";
import { Focusable } from "@decky/ui";
import { useCallback, useEffect, useMemo, useRef, useState, type FC, type ComponentProps } from "react";

import { getUpscalersOverview, getUpscalersSelectorInstalls, type SelectorInventory } from "../api";
import { FocusableCard } from "../components/FocusableCard";
import { GameCover } from "../components/GameCover";
import { useI18n } from "../i18n";
import { readUpscalersSelection } from "../launch/steamApi";
import { onUpscalersGameRequest, takePendingUpscalersGame } from "../upscalers/deepLink";
import { theme } from "../theme";
import { BulkPanel } from "../upscalers/BulkPanel";
import { GameView } from "../upscalers/GameView";
import { LosslessDrift } from "../upscalers/LosslessDrift";
import { IN_GAME_MODES, publishOverview, readCoverBadges, readInGameMode, setUpscalersSectionOpen, writeCoverBadges, writeInGameMode, type InGameMode } from "../upscalers/overlays";
import { badgeLabel, fallbackLine } from "../upscalers/model";
import { Fold, Label, MOTION_CSS, Note, SegmentRow, Skeleton, statusColor } from "../upscalers/parts";
import { publishSelectorContext, publishSelectorFailure } from "../upscalers/selectorContext";
import { steamLibraryFolders } from "../upscalers/steamLibraries";
import { showGame, takeHeldPage, type PageDraft } from "../upscalers/pageMemory";
import type { UpscalerChoice, UpscalersOverview } from "../upscalers/types";
import { makoName } from "../upscalers/makoName";
import { useGameCompatibility } from "../upscalers/useGameCompatibility";
import { analyticsConsent } from "../system/productAnalytics";

// Unifideck lists every store game it knows, installed or not: those carry nothing to show.
const LIBRARY_ONLY_REASONS = new Set(["unifideck_not_installed"]);

const NavigationGroup = Focusable as FC<ComponentProps<typeof Focusable> & { childFocusDisabled?: boolean }>;

export const EscaladoresSection: FC = () => {
  const { t } = useI18n();
  const [overview, setOverview] = useState<UpscalersOverview | null>(null);
  const [inventory, setInventory] = useState<SelectorInventory | null>(null);
  const [failed, setFailed] = useState(false);
  const [held] = useState(takeHeldPage);
  const [selectorConsent] = useState(analyticsConsent);
  const [selectedAppid, setSelectedAppid] = useState<number | null>(() => held?.appid ?? null);
  const overviewRequest = useRef(0);
  const [optionsOpen, setOptionsOpen] = useState(false);
  const [noticeOpen, setNoticeOpen] = useState(false);
  const [bulkOpen, setBulkOpen] = useState(false);
  const [inGame, setInGame] = useState<InGameMode>(readInGameMode);
  const [coversOpen, setCoversOpen] = useState(false);
  const [covers, setCovers] = useState(readCoverBadges);

  const refresh = useCallback(async () => {
    const request = ++overviewRequest.current;
    try {
      const next = await getUpscalersOverview();
      if (request !== overviewRequest.current) return;
      setOverview(next);
      publishOverview(next);
      setFailed(false);
    } catch {
      if (request === overviewRequest.current) setFailed(true);
    }
  }, []);

  useEffect(() => {
    void refresh();
    return () => { overviewRequest.current++; };
  }, [refresh]);
  useEffect(() => {
    let alive = true;
    let retry: ReturnType<typeof setTimeout> | undefined;
    const read = (again: boolean) => getUpscalersSelectorInstalls(steamLibraryFolders())
      .catch((): SelectorInventory => ({ appids: [], complete: false }))
      .then((result) => {
        if (!alive) return;
        setInventory((previous) => {
          if (previous && previous.appids.length > result.appids.length) return previous;
          // A retry that timed out counted only the libraries it reached: keep the larger count already known.
          const known = previous?.unavailable_libraries ?? 0;
          return !result.complete && known > (result.unavailable_libraries ?? 0) ? { ...result, unavailable_libraries: known } : result;
        });
        // A slow drive can still be scanning: ask once more for what it confirms later.
        if (again && !result.complete) retry = setTimeout(() => void read(false), 2500);
      });
    void read(true);
    return () => { alive = false; clearTimeout(retry); };
  }, []);
  useEffect(() => {
    setUpscalersSectionOpen(true);
    return () => setUpscalersSectionOpen(false);
  }, []);
  const [returnedFrom, setReturnedFrom] = useState<string | null>(null);

  const selection = useMemo(() => readUpscalersSelection(inventory?.appids ?? []), [overview, inventory]);
  const games = useMemo(() => {
    const installs = overview?.installs ?? {};
    return [...selection.games]
      .sort((a, b) => Number(String(b.liveAppid) in installs) - Number(String(a.liveAppid) in installs) || b.lastPlayed - a.lastPlayed);
  }, [overview, selection]);
  useEffect(() => {
    if (!overview) return;
    const open = () => {
      const hasGame = (appid: number) => games.some((game) => game.liveAppid === appid);
      const appid = takePendingUpscalersGame((id) => inventory !== null || hasGame(id));
      if (appid !== null && hasGame(appid)) setSelectedAppid(appid);
    };
    open();
    return onUpscalersGameRequest(open);
  }, [overview, games, inventory]);

  const { compat, checked, status, waited } = useGameCompatibility(games, !!overview);
  const selected = games.find((game) => game.liveAppid === selectedAppid
    && (!compat[String(game.liveAppid)]?.unavailable || String(game.liveAppid) in (overview?.installs ?? {})));
  const closeGame = useCallback(() => {
    showGame(null);
    setReturnedFrom(selected?.instanceKey ?? null);
    setSelectedAppid(null);
  }, [selected]);
  const rows = useMemo(() => games.filter((game) => {
    const id = String(game.liveAppid);
    if (!checked?.has(id)) return !game.isNonSteam;
    const reason = compat[id]?.unavailable;
    return !reason || !LIBRARY_ONLY_REASONS.has(reason);
  }), [games, compat, checked]);
  const listShown = !!overview && !selected;
  useEffect(() => {
    if (!listShown || returnedFrom === null) return;
    if (!rows.some((game) => game.instanceKey === returnedFrom)) { setReturnedFrom(null); return; }
    const timer = setTimeout(() => setReturnedFrom(null), 1000);
    return () => clearTimeout(timer);
  }, [listShown]);
  const listed = useMemo(() => rows.filter((game) => !compat[String(game.liveAppid)]?.unavailable), [rows, compat]);
  const installed = useMemo(() => {
    const ids = new Set(games.map((game) => String(game.liveAppid)));
    return (appid: string) => ids.has(appid);
  }, [games]);

  useEffect(() => {
    if (!overview) {
      if (failed) publishSelectorFailure(selectorConsent);
    } else if (!selected) {
      const reasons: Record<string, number> = {};
      for (const game of games) {
        const reason = compat[String(game.liveAppid)]?.unavailable;
        if (reason) reasons[reason] = (reasons[reason] ?? 0) + 1;
      }
      const hidden = games.filter((game) => !rows.includes(game));
      const filtered = hidden.filter((game) => checked?.has(String(game.liveAppid))).length;
      publishSelectorContext(selection, rows, inventory?.complete ?? null, status, filtered, hidden.length - filtered, inventory?.rejected, reasons, waited, inventory?.unavailable_libraries, selectorConsent);
    }
  }, [overview, failed, selected, games, rows, status, compat, checked, selection, inventory, waited]);

  return (
    <Focusable flow-children="column" style={{ display: "flex", flexDirection: "column", gap: theme.space.xs }}>
      <style>{MOTION_CSS}</style>
      {selected && overview ? (
        <GameView key={selected.liveAppid} game={selected} overview={overview} onBack={closeGame} onChanged={refresh}
          draft={held?.appid === selected.liveAppid ? held.draft as PageDraft<UpscalerChoice> | null : null} />
      ) : (
        <>
          {failed && <span style={{ fontSize: theme.font.caption }}>{t("load.error")}</span>}
          {!overview && !failed && [0, 1, 2, 3].map((i) => <Skeleton key={i} height={64} />)}
          {overview && (
            <>
              <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between" }}>
                <Label>{t("up.games")}</Label>
                <Focusable data-pdc-part="disclosure" role="button" aria-expanded={optionsOpen} onActivate={() => setOptionsOpen(!optionsOpen)} onClick={() => setOptionsOpen(!optionsOpen)}
                  style={{ display: "flex", alignItems: "center", gap: 6, padding: 8, color: theme.color.textPrimary, fontSize: theme.font.caption }}>
                  <LuSlidersHorizontal size={16} />{t("up.list.options")}
                </Focusable>
              </div>
              <NavigationGroup flow-children="column" childFocusDisabled={!optionsOpen} aria-hidden={!optionsOpen} style={{ display: optionsOpen ? "flex" : "none", flexDirection: "column", gap: theme.space.xs }}>
                <Fold label={t("up.inGame.title")} open={noticeOpen} onToggle={() => setNoticeOpen(!noticeOpen)} />
                {noticeOpen && <SegmentRow
                  value={inGame}
                  onChange={(mode) => { setInGame(mode); writeInGameMode(mode); }}
                  options={IN_GAME_MODES.map((mode) => ({ value: mode, label: t(`up.inGame.${mode}`) }))}
                />}
                <Fold label={t("up.covers.title")} open={coversOpen} onToggle={() => setCoversOpen(!coversOpen)} />
                {coversOpen && <SegmentRow
                  value={covers ? "on" : "off"}
                  onChange={(value) => { setCovers(value === "on"); writeCoverBadges(value === "on"); }}
                  options={(["on", "off"] as const).map((value) => ({ value, label: t(`up.covers.${value}`) }))}
                />}
                <Fold label={t("up.list.manage")} open={bulkOpen} onToggle={() => setBulkOpen(!bulkOpen)} />
                <NavigationGroup flow-children="column" childFocusDisabled={!bulkOpen} aria-hidden={!bulkOpen} style={{ display: bulkOpen ? "flex" : "none", flexDirection: "column", gap: theme.space.xs }}>
                  <BulkPanel games={listed} overview={overview} compat={compat} onChanged={() => void refresh()} />
                </NavigationGroup>
              </NavigationGroup>
              <div style={{ display: "flex", flexWrap: "wrap", gap: theme.space.sm, fontSize: theme.font.caption, color: theme.color.textMuted, paddingBottom: 4 }}>
                <span style={{ display: "inline-flex", alignItems: "center", gap: 4 }}><LuCircleCheck color={theme.color.ok} />{t("up.list.checked")}</span>
                <span style={{ display: "inline-flex", alignItems: "center", gap: 4 }}><LuClock color={theme.color.accent} />{t("up.list.unchecked")}</span>
              </div>
            </>
          )}
          {overview && <LosslessDrift installed={installed} onChanged={() => void refresh()} />}
          {overview?.catalog_error && <Note tone="warn">{t("up.catalogError")}</Note>}
          {overview && !!inventory?.unavailable_libraries && (
            <Note tone="warn">{t("up.librariesOffline", { count: inventory.unavailable_libraries })}</Note>
          )}
          {overview && rows.length === 0 && (
            <span style={{ fontSize: theme.font.caption, color: theme.color.textMuted }}>{t("up.empty")}</span>
          )}
          {overview && rows.map((game) => {
            const install = overview.installs[String(game.liveAppid)];
            const build = install && overview.builds.find((b) => b.id === install.build);
            const busy = overview.job?.state === "running" && overview.job.appid === String(game.liveAppid);
            const info = compat[String(game.liveAppid)];
            const engines = overview.engines?.[String(game.liveAppid)];
            const makoLabel = makoName(engines?.mako?.engine === 5 ? 5 : 4, engines?.mako?.version);
            const frameGen = engines?.mako?.fg ? `${makoLabel}${engines.mako.multiplier ? ` ×${engines.mako.multiplier}` : ""}`
              : engines?.lossless ? `Lossless${engines.lossless.generation === 4 ? " 4" : ""}${engines.lossless.multiplier ? ` ×${engines.lossless.multiplier}` : ""}` : null;
            const fallback = install?.fallback ?? null;
            const scaler = install ? (fallback ? (fallback.observed ?? t("up.fallback.coverNone", { from: fallback.requested })) : badgeLabel(build, install.options?.model, install.build).full) : engines?.mako?.spatial ? makoLabel : null;
            const active = scaler === makoLabel && frameGen?.startsWith(makoLabel) ? frameGen : [scaler, frameGen].filter(Boolean).join(" - ");
            return (
              <FocusableCard key={game.instanceKey} focusOnMount={returnedFrom === game.instanceKey} onFocusRestored={() => setReturnedFrom(null)} onActivate={() => { if (!info?.unavailable || install) setSelectedAppid(game.liveAppid); }}>
                <GameCover urls={game.coverUrls} name={game.name} width={30} />
                <div style={{ minWidth: 0, flex: 1 }}>
                  <div style={{ fontSize: theme.font.body, fontWeight: 600, color: theme.color.textPrimary, whiteSpace: "nowrap", overflow: "hidden", textOverflow: "ellipsis" }}>
                    {game.name}
                  </div>
                  <div style={{ display: "flex", alignItems: "center", gap: theme.space.xs, fontSize: theme.font.caption, marginTop: 2, minHeight: 16 }}>
                    {install ? (
                      <>
                        <span title={fallback ? fallbackLine(fallback, t) : t(install.status === "active" ? "up.list.checked" : install.status === "broken" ? "up.list.review" : "up.list.unchecked")}
                          style={{ display: "flex", flexShrink: 0, color: statusColor(fallback ? "loaded" : install.status) }}>
                          {fallback ? <LuTriangleAlert size={14} /> : install.status === "active" ? <LuCircleCheck size={14} /> : install.status === "broken" ? <LuTriangleAlert size={14} /> : <LuClock size={14} />}
                        </span>
                        <span style={{ color: theme.color.textPrimary }}>{active}</span>
                        {info?.unavailable && <span style={{ color: theme.color.textMuted }}>{t(`up.list.unavailable.${info.unavailable}`)}</span>}
                      </>
                    ) : active ? (
                      <span style={{ color: theme.color.textPrimary }}>{active}</span>
                    ) : info?.unavailable ? (
                      <span style={{ color: theme.color.textMuted }}>{t(`up.list.unavailable.${info.unavailable}`)}</span>
                    ) : info ? (
                      <span style={{ color: info.inputs.length ? theme.color.ok : theme.color.textMuted }}>
                        {info.native ? t("up.list.linux") : info.inputs.length ? info.inputs.join(", ") : t("up.list.none")}
                      </span>
                    ) : null}
                  </div>
                  {busy && <div style={{ fontSize: theme.font.caption, color: theme.color.accent }}>{t("up.phase.prepare")}</div>}
                </div>
              </FocusableCard>
            );
          })}
        </>
      )}
    </Focusable>
  );
};
