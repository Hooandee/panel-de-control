import { FC, ReactNode, useEffect, useMemo, useState } from "react";
import { ModalRoot, Focusable } from "@decky/ui";
import { showModal } from "../navigation/showModal";
import { toaster } from "@decky/api";
import {
  LuCheck, LuTriangleAlert, LuShieldCheck, LuChevronDown, LuChevronRight, LuStar, LuSparkles,
  LuGauge, LuLanguages, LuPlay, LuWrench, LuExpand, LuMonitor, LuImage, LuLibrary, LuTerminal,
  LuSlidersHorizontal, LuEye, LuEyeOff,
} from "react-icons/lu";

import { useI18n } from "../i18n";
import { theme } from "../theme";
import { recordUiEvent } from "../system/uiEvents";
import { Loading } from "./Loading";
import { NoticeRow } from "./NoticeRow";
import { getHudRuntime } from "../hud/ui/useHudRuntime";
import { steamOverlay } from "../mangohud/steamOverlay";
import { LaunchRow, UnavailableFsrRow } from "./LaunchRow";
import { LaunchPreview } from "./LaunchPreview";
import { GameCover } from "./GameCover";
import { FocusableCard } from "./FocusableCard";
import { useRunningGame } from "../tdp/useRunningGame";
import { useHiddenGames } from "../launch/useHiddenGames";
import { GameEntry } from "../launch/steamApi";
import { getDevice, getLaunchTools, LaunchTools } from "../api";
import { useLaunchEditor } from "../launch/useLaunchEditor";
import { useCustomVars } from "../launch/useCustomVars";
import { CATALOG, SUBGROUP_ORDER, Pill, Section, frequentPills, recommendedPills, ownedTokens, pillVisible, selectionForPill } from "../launch/catalog";
import { customPillVisible } from "../launch/customVars";
import { unreadableCause } from "../launch/compose";
import { GpuGen } from "../launch/proton";
import { useProtonCapabilities } from "../launch/useProtonCapabilities";
import { fsrUnavailableReason } from "../launch/fsrAvailability";

function hasPerformanceHud(): boolean {
  const settings = getHudRuntime()?.snapshot().state?.settings;
  return (settings?.mode === "v2" && settings.enabled) || steamOverlay.diagnostics().master_enabled === true;
}

// Icon per sub-group heading so each group is scannable at a glance.
const SUBGROUP_ICONS: Record<string, ReactNode> = {
  "params.sub.perf": <LuGauge size={13} />,
  "params.sub.lang": <LuLanguages size={13} />,
  "params.sub.startup": <LuPlay size={13} />,
  "params.sub.proton": <LuWrench size={13} />,
  "params.sub.upscaling": <LuExpand size={13} />,
  "params.sub.display": <LuMonitor size={13} />,
  "params.sub.render": <LuImage size={13} />,
  "params.sub.dlls": <LuLibrary size={13} />,
  "params.sub.gameArgs": <LuTerminal size={13} />,
  "params.sub.custom": <LuSlidersHorizontal size={13} />,
};

// The user's own variables stay outside the folded Advanced section so they are visible on open.
const CUSTOM_SUBGROUP = "params.sub.custom";

type Editor = ReturnType<typeof useLaunchEditor>;

const TOOLS_FALLBACK: LaunchTools = {
  lsfg: false, makoRun: false, mangohud: false, gamemode: false, gamescope: false,
  distro: "other", locale_reliable: true,
};

const Heading: FC<{ icon?: ReactNode; children: ReactNode }> = ({ icon, children }) => (
  <div style={{ ...theme.sectionLabel, marginBottom: theme.space.sm, display: "flex", alignItems: "center", gap: 6 }}>
    {icon}
    {children}
  </div>
);

/** Lightweight collapsible for use inside the modal (no PanelSectionRow chrome). */
const Fold: FC<{ title: ReactNode; summary?: ReactNode; defaultOpen?: boolean; onOpenChange?: (open: boolean) => void; children: ReactNode }> = ({ title, summary, defaultOpen, onOpenChange, children }) => {
  const [open, setOpen] = useState(!!defaultOpen);
  const Chevron = open ? LuChevronDown : LuChevronRight;
  useEffect(() => { onOpenChange?.(open); }, [open, onOpenChange]);
  return (
    <div>
      <Focusable
        style={{ display: "flex", alignItems: "center", gap: theme.space.sm, cursor: "pointer", padding: "9px 2px", borderTop: `1px solid ${theme.color.hairline}` }}
        onActivate={() => setOpen((o) => !o)}
        onClick={() => setOpen((o) => !o)}
      >
        <Chevron size={16} color={theme.color.textMuted} />
        <span style={{ flex: 1, fontSize: theme.font.body, color: theme.color.textPrimary }}>{title}</span>
        {!open && summary && <span style={{ fontSize: theme.font.caption, color: theme.color.textMuted }}>{summary}</span>}
      </Focusable>
      {open && <div style={{ marginTop: theme.space.sm }}>{children}</div>}
    </div>
  );
};

/** Rows for a subgroup within a section, filtered to what the game's Proton build
 *  supports + GPU. */
const Subgroup: FC<{ section: Section; subgroup: string; ed: Editor; tools: LaunchTools; envs: string[]; gpu: GpuGen; catalog: Pill[]; fsrReason?: string }> = ({ section, subgroup, ed, tools, envs, gpu, catalog, fsrReason }) => {
  const { t } = useI18n();
  const pills = catalog.filter(
    (p) =>
      p.section === section &&
      p.subgroup === subgroup &&
      pillVisible(p, envs, gpu) &&
      customPillVisible(p, ed.selections[p.id]),
  );
  const unavailableFsr = section === "advanced" && subgroup === "params.sub.upscaling" ? fsrReason : undefined;
  if (pills.length === 0 && !unavailableFsr) return null;
  return (
    <div>
      <Heading icon={SUBGROUP_ICONS[subgroup]}>{t(subgroup)}</Heading>
      {unavailableFsr && <UnavailableFsrRow reason={t(unavailableFsr)} />}
      {pills.map((p) => (
        <LaunchRow
          key={p.id}
          pill={p}
          ed={ed}
          tools={tools}
          gpu={gpu}
          supportedEnvs={envs}
          catalog={catalog}
          caveat={p.id === "langEs" && tools.locale_reliable === false ? t("params.caveat.locale") : undefined}
        />
      ))}
    </div>
  );
};

const LaunchEditorBody: FC<{ game: GameEntry }> = ({ game }) => {
  const { t } = useI18n();
  const running = useRunningGame();
  const isRunning = !!running && running.liveAppid === game.liveAppid;
  const custom = useCustomVars();
  const [advancedOpen, setAdvancedOpen] = useState(false);
  const { isHidden, hide, unhide } = useHiddenGames();
  const gameHidden = isHidden(game.instanceKey);
  const toggleHidden = async () => {
    const saved = gameHidden ? await unhide(game.instanceKey) : await hide(game.instanceKey);
    if (!saved) toaster.toast({ title: game.name, body: t("params.hiddenSaveError") });
  };
  // Base catalog + the user's library, so custom pills flow through the same engine.
  const catalog = useMemo(() => [...CATALOG, ...custom.pills], [custom.pills]);
  const ed = useLaunchEditor(game, catalog);
  const [tools, setTools] = useState<LaunchTools | null>(null);
  const [gpu, setGpu] = useState<GpuGen>("unknown");
  const capabilities = useProtonCapabilities(ed.compatName, ed.loading);
  const versionLabel = ed.compatDisplay || ed.compatName;

  useEffect(() => {
    let cancelled = false;
    getLaunchTools()
      .then((tt) => !cancelled && setTools(tt))
      .catch(() => !cancelled && setTools(TOOLS_FALLBACK));
    getDevice()
      .then((d) => !cancelled && setGpu((d.gpu_gen as GpuGen) || "unknown"))
      .catch(() => {});
    return () => {
      cancelled = true;
    };
  }, []);

  const customState = custom.error ? "error" : custom.vars === null ? "loading" : "ready";
  const editorState = ed.error ? "error" : ed.loading || tools === null || customState === "loading"
    ? "loading" : ed.malformed ? "malformed" : "ready";
  const customCount = custom.vars === null ? null
    : custom.pills.filter((pill) => customPillVisible(pill, ed.selections[pill.id])).length;
  useEffect(() => {
    recordUiEvent("launch", "editor_state", {
      state: editorState, ...(editorState === "malformed" ? { cause: unreadableCause(ed.raw, game.isNonSteam ? undefined : String(game.liveAppid)), repairable: ed.repaired !== null } : {}), custom_state: customState, custom_count: customCount, advanced_open: advancedOpen,
    }, editorState !== "error" && customState !== "error");
  }, [editorState, customState, customCount, advancedOpen]);

  const supportedEnvs = capabilities.envs;
  const fsrReason = fsrUnavailableReason(gpu, capabilities);
  const advancedCount = catalog.filter((p) =>
    p.section === "advanced" && p.subgroup !== CUSTOM_SUBGROUP && !!selectionForPill(p, ed.selections, gpu, supportedEnvs, catalog) && pillVisible(p, supportedEnvs, gpu)).length;
  const owned = ownedTokens(ed.selections, catalog);
  const frequents: Pill[] = tools ? frequentPills(ed.usage, tools).filter((p) => pillVisible(p, supportedEnvs, gpu)) : [];
  // No usage yet → offer a "Start here" set of safe recommended picks instead.
  const starters: Pill[] = tools && frequents.length === 0 ? recommendedPills(tools, supportedEnvs, gpu) : [];

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: theme.space.md, padding: theme.space.sm, maxWidth: 760, width: "100%", margin: "0 auto" }}>
      <div style={{ display: "flex", alignItems: "center", gap: theme.space.md }}>
        <GameCover urls={game.coverUrls} name={game.name} width={52} />
        <div style={{ flex: 1, minWidth: 0 }}>
          <div style={{ fontSize: theme.font.value, color: theme.color.textPrimary, overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>{game.name}</div>
          <div style={{ fontSize: theme.font.caption, color: theme.color.textMuted }}>
            {game.isNonSteam ? t("params.badge.nonSteam") : t("params.badge.steam")}
          </div>
        </div>
        <FocusableCard
          onActivate={() => void toggleHidden()}
          emphasized={gameHidden}
          style={{ flexShrink: 0, padding: 8, gap: 6 }}
        >
          {gameHidden ? <LuEye size={18} color={theme.color.accent} /> : <LuEyeOff size={18} color={theme.color.textMuted} />}
          <span style={{ fontSize: theme.font.caption, color: gameHidden ? theme.color.accent : theme.color.textMuted }}>
            {t(gameHidden ? "params.unhide" : "params.hide")}
          </span>
        </FocusableCard>
      </div>

      {isRunning && (
        <div style={{ fontSize: theme.font.caption, color: theme.color.warn, display: "flex", alignItems: "center", gap: 6 }}>
          <LuTriangleAlert size={13} style={{ flexShrink: 0 }} /> {t("params.running.restart")}
        </div>
      )}

      {ed.error ? (
        <div style={{ fontSize: theme.font.caption, color: theme.color.warn, display: "flex", gap: 6, alignItems: "flex-start" }}>
          <LuTriangleAlert size={14} style={{ marginTop: 1, flexShrink: 0 }} />
          <span>{t("params.readError")}</span>
        </div>
      ) : ed.loading || tools === null || (custom.vars === null && !custom.error) ? (
        <Loading />
      ) : ed.malformed ? (
        <div>
          {ed.repaired === null && (
            <div style={{ fontSize: theme.font.caption, color: theme.color.warn, display: "flex", gap: 6, alignItems: "flex-start", marginBottom: theme.space.sm }}>
              <LuTriangleAlert size={14} style={{ marginTop: 1, flexShrink: 0 }} />
              <span>{t("params.malformed")}</span>
            </div>
          )}
          <div style={{ ...theme.card, padding: theme.space.md, fontFamily: "monospace", fontSize: theme.font.caption, lineHeight: 1.7, wordBreak: "break-all", color: theme.color.textMuted }}>
            {ed.raw}
          </div>
          {ed.repaired !== null && (
            <div style={{ marginTop: theme.space.md }}>
              <NoticeRow action={{ label: t("params.repair"), onPress: ed.repair }}>
                {t("params.repair.desc")}
                <span style={{ display: "block", marginTop: theme.space.xs, fontFamily: "monospace", wordBreak: "break-all" }}>{ed.repaired || "—"}</span>
              </NoticeRow>
            </div>
          )}
          {ed.status === "error" && <div role="alert" style={{ fontSize: theme.font.caption, color: theme.color.warn, marginTop: theme.space.sm }}>{t("params.saveError")}</div>}
        </div>
      ) : (
        <>
          <div style={{ display: "flex", flexDirection: "column", gap: 4 }}>
            <div style={{ fontSize: theme.font.caption, color: theme.color.ok, display: "flex", alignItems: "center", gap: 6 }}>
              <LuShieldCheck size={14} /> {t("params.reassure")}
            </div>
            {versionLabel && (
              <div style={{ fontSize: theme.font.caption, color: theme.color.textMuted }}>
                {t("params.detectedProton", { name: versionLabel })}
              </div>
            )}
          </div>

          {ed.selections.mangohud === true && hasPerformanceHud() && (
            <NoticeRow action={{ label: t("params.removeMangoHud"), onPress: () => ed.set("mangohud", false) }}>
              {t("params.duplicateHud")}
            </NoticeRow>
          )}

          {frequents.length > 0 && (
            <div>
              <Heading icon={<LuStar size={13} />}>{t("params.frequent")}</Heading>
              {frequents.map((p) => (
                <LaunchRow key={`fav-${p.id}`} pill={p} ed={ed} tools={tools} gpu={gpu} supportedEnvs={supportedEnvs} catalog={catalog} />
              ))}
            </div>
          )}

          {starters.length > 0 && (
            <div>
              <Heading icon={<LuSparkles size={13} />}>{t("params.startHere")}</Heading>
              {starters.map((p) => (
                <LaunchRow key={`start-${p.id}`} pill={p} ed={ed} tools={tools} gpu={gpu} supportedEnvs={supportedEnvs} catalog={catalog} />
              ))}
            </div>
          )}

          {SUBGROUP_ORDER.common.map((sg) => (
            <Subgroup key={sg} section="common" subgroup={sg} ed={ed} tools={tools} envs={supportedEnvs} gpu={gpu} catalog={catalog} />
          ))}

          <Subgroup section="advanced" subgroup={CUSTOM_SUBGROUP} ed={ed} tools={tools} envs={supportedEnvs} gpu={gpu} catalog={catalog} />

          <Fold title={t("params.advanced")} summary={advancedCount > 0 ? `${advancedCount}` : ""} onOpenChange={setAdvancedOpen}>
            {SUBGROUP_ORDER.advanced.filter((sg) => sg !== CUSTOM_SUBGROUP).map((sg) => (
              <Subgroup key={sg} section="advanced" subgroup={sg} fsrReason={fsrReason} ed={ed} tools={tools} envs={supportedEnvs} gpu={gpu} catalog={catalog} />
            ))}
          </Fold>

          <Fold title={t("params.showCommand")}>
            <LaunchPreview preview={ed.preview} owned={owned} />
          </Fold>

          {/* Autosave status — no manual button; changes apply on their own. */}
          <div style={{ display: "flex", alignItems: "center", justifyContent: "center", gap: 6, minHeight: 18, fontSize: theme.font.caption, color: theme.color.textMuted }}>
            {ed.status === "saving" && <span>{t("params.saving")}</span>}
            {ed.status === "saved" && (
              <>
                <LuCheck size={14} color={theme.color.ok} />
                <span style={{ color: theme.color.ok }}>{t("params.saved")}</span>
              </>
            )}
            {ed.status === "invalid" && <span style={{ color: theme.color.warn }}>{t("params.invalidText")}</span>}
            {ed.status === "error" && (
              <>
                <LuTriangleAlert size={14} color={theme.color.warn} />
                <span style={{ color: theme.color.warn }}>{t("params.saveError")}</span>
              </>
            )}
          </div>
        </>
      )}
    </div>
  );
};

const LaunchEditorModal: FC<{ game: GameEntry; closeModal?: () => void }> = ({ game, closeModal }) => (
  <ModalRoot closeModal={closeModal} bAllowFullSize>
    <LaunchEditorBody game={game} />
  </ModalRoot>
);

/** Open the full-screen launch-options editor for a game. `onClosed` re-syncs the list. */
export function openLaunchEditorModal(game: GameEntry, onClosed: () => void): void {
  showModal(<LaunchEditorModal game={game} />, window, { fnOnClose: onClosed }, "launch_editor");
}
