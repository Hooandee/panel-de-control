import { openFilePicker } from "@decky/api";
import { ConfirmModal, Focusable } from "@decky/ui";
import { useCallback, useEffect, useMemo, useRef, useState, type FC, type ReactNode } from "react";
import { LuArrowLeftRight, LuInfo, LuCircleCheck, LuCircleDashed, LuTriangleAlert } from "react-icons/lu";

import {
  cancelUpscalersJob, configureUpscaler, getUpscalersGame, getUpscalerLaunchReceipt,
  refreshUpscalerWiki, setUpscalersExe, uninstallUpscaler, verifyUpscaler, adoptForeignUpscaler, restoreForeignUpscaler,
} from "../api";
import { CompactBackAction } from "../components/CompactBackAction";
import { recordUiEvent } from "../system/uiEvents";
import { GameCover } from "../components/GameCover";
import { useSectionBack } from "../components/sectionBack";
import { useRunningGame } from "../tdp/useRunningGame";
import { CompareView, isComparing } from "./CompareView";
import { openIdentityModal } from "./IdentityModal";
import { readShortcutHint } from "./shortcutHint";
import { useI18n } from "../i18n";
import type { GameEntry } from "../launch/steamApi";
import { activeDisplayResolution } from "../steam/performanceSettingsRuntime";
import { hasMakoLeftover } from "./makoLeftover";
import { assignedProton, changeTestedProton, movedToWindows, readAppDetails, type AppDetails } from "../launch/steamApi";
import { getEnv, parse } from "../launch/compose";
import { CATALOG, pillVisible } from "../launch/catalog";
import type { GpuGen } from "../launch/proton";
import { useProtonCapabilities } from "../launch/useProtonCapabilities";
import { theme } from "../theme";
import {
  QUALITIES, badgeLabel, buildLabel, defaultChoice, lastOutputHeight, megabytes, renderHeight,
  buildBlocker, gameNotice, gameOutputHeight, protonFsr4Env, restoredChoice, steamMachineStrain,
  fallbackLine, fgAddonRoute,
} from "./model";
import { scalerSwitching } from "./scalerTransition";
import { MakoScaling } from "./MakoScaling";
import { getMakoStatus } from "../api";
import { ImageControls, type ImageControlsHandle } from "./ImageControls";
import { AdvancedIni } from "./AdvancedIni";
import { clearInstallRequest, needsGeFrameGenInstall, onJobUpdate, preflightGe, readInstallJobId, readInstallRequest, startInstallJob, takeJobNotice, trackJob, waitForJobCompletion } from "./jobRunner";
import { scalerFailure, scalerFeature } from "../system/featureAnalytics";
import { analyticsConsent, trackProductEvent } from "../system/productAnalytics";
import { DuringPlay, useUpscalerLive } from "./LivePanel";
import { pressUpscalerKeyInGame } from "./gameHotkey";
import { WikiFacts } from "./WikiFacts";
import { restartGame } from "./restartGame";
import { cancelPendingInstall, holdForRestart, onPendingInstalls, pendingInstall, queueForGameExit, runPendingInstall, takePendingFailure, waitingForWindows } from "./pendingInstall";
import { backToLinux, moveToWindows } from "./windowsVersion";
import { showModal } from "../navigation/showModal";
import type { GeUpgrade } from "./launchOwnership";
import { holdPage, onDraft, showGame, writeDraft, type PageDraft } from "./pageMemory";
import { pendingGamePicks } from "./pickUserFile";
import { configuredLaunchTools } from "./launchTools";
import { JobProgress } from "./JobProgress";
import { FrameGenRow } from "./FrameGenRow";
import { useThemes } from "../themes/useThemes";
import { ModelPicker } from "./ModelPicker";
import { detectedGameInput, gameUpscalerGuidance, initialBuild, needsManualGameConfig, skyrimInitialBuild, testedDefault } from "./testedDefaults";
import { ModFile, modDownload, wikiModName } from "./ModFile";
import { UserFiles } from "./UserFiles";
import { EclipseMod } from "./EclipseMod";
import { MhguRecomp } from "./MhguRecomp";
import { PortFsr4Switch, portStatusLine } from "./PortFsr4";
import { recoverEclipse, standaloneName } from "./eclipseLaunch";
import { markPendingReinstall, onUserFileWatch, takePendingReinstall, updateImportAction } from "./userFileWatch";
import { replaceForeignInstallation } from "./foreignReplacement";
import {
  ActionButton, Fold, Label, ListCard, ListRow, Note, Notice, Row, SegmentRow, Skeleton, Spinner, statusColor,
} from "./parts";
import type { BuildInfo, FgAddonRoute, GameDetail, Quality, UpscalerChoice, UpscalerJob, UpscalerStatus, UpscalersOverview, VerifyResult } from "./types";
import { upscalerErrorCode } from "./errorCode";
import { onAutoRepairFinished } from "./autoRepair";

const INPUT_NAMES: Record<string, string> = { dlss: "DLSS", fsr31: "FSR 3.1", fsr2: "FSR 2", xess: "XeSS" };

// Games whose saved changes wait for the next launch; kept across leaving the page until the game closes.
const savedForNextLaunch = new Set<string>();
const RETRYABLE = new Set(["download_failed", "hash_mismatch", "size_mismatch", "no_space", "helixsr_failed"]);

type Translate = (key: string, params?: Record<string, string | number>) => string;

function errorText(t: Translate, code: string | null | undefined): string {
  const key = `up.error.${code}`;
  const text = t(key);
  return text === key ? t(code?.startsWith("prefix_") ? "up.error.prefix_failed" : "up.error.generic") : text;
}

function jobErrorText(t: Translate, job: UpscalerJob): string {
  const text = job.error === "no_space" && job.detail
    ? t("up.error.no_space", { mb: megabytes(Number(job.detail)) })
    : errorText(t, job.error);
  return job.detail && job.error?.startsWith("helixsr") ? `${text} (${job.detail})` : text;
}

export const GameView: FC<{
  game: GameEntry;
  overview: UpscalersOverview;
  onBack: () => void;
  onChanged: () => void;
  draft?: PageDraft<UpscalerChoice> | null;
}> = ({ game, overview, onBack, onChanged, draft }) => {
  const { t } = useI18n();
  const appid = String(game.liveAppid);
  const steamAppid = game.isNonSteam ? undefined : appid;
  const themes = useThemes();
  const duo = themes.cards.some((card) => card.id === "hooandee-duo" && card.active)
    || themes.snapshot.themes.some((theme) => theme.name === "Hooandee Duo" && theme.enabled);
  const [loaded, setDetail] = useState<GameDetail | null>(null);
  const [waitingWindows, setWaitingWindows] = useState(() => waitingForWindows(appid));
  const [leavingWindows, setLeavingWindows] = useState(false);
  // While Steam swaps one build for the other, the folder says nothing useful about what the game supports.
  const swapping = waitingWindows || leavingWindows;
  const detail = useMemo(() => loaded && swapping ? { ...loaded, native: true } : loaded, [loaded, swapping]);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [advanced, setAdvanced] = useState(draft?.advanced ?? false);
  const [choice, setChoice] = useState<UpscalerChoice>(() => pendingInstall(appid) ?? readInstallRequest(appid) ?? draft?.choice ?? defaultChoice(overview.preferred));
  const [queued, setQueued] = useState(() => pendingInstall(appid));
  useEffect(() => {
    const refresh = () => {
      setQueued(pendingInstall(appid));
      setWaitingWindows(waitingForWindows(appid));
      const failed = takePendingFailure(appid);
      if (failed) setMessage(errorText(t, failed));
    };
    refresh();
    return onPendingInstalls(refresh);
  }, [appid]);
  const [pendingModel, setPendingModel] = useState(false);
  const [switchingScaler, setSwitchingScaler] = useState(() => scalerSwitching(appid));
  useEffect(() => {
    const refresh = () => setSwitchingScaler(scalerSwitching(appid));
    refresh();
    window.addEventListener("pdc-scaler-switch", refresh);
    return () => window.removeEventListener("pdc-scaler-switch", refresh);
  }, [appid]);
  const [spatial, setSpatial] = useState(draft?.spatial ?? false);
  const [makoAvailable, setMakoAvailable] = useState(false);
  const [spatialInstalled, setSpatialInstalled] = useState(false);
  const spatialSelected = useRef(draft?.spatial);
  const panelQuality = useRef<Quality>("native");
  useEffect(() => {
    let alive = true;
    setPendingModel(false);
    setSpatialInstalled(false);
    setMakoAvailable(false);
    const refresh = (initial = false) => { void getMakoStatus(appid).then(status => {
      if (!alive) return;
      const installed = !!status.profiles[appid]?.scaling_enabled;
      setSpatialInstalled(installed);
      setMakoAvailable(status.supported && !status.foreign && status.reason !== "mako_identity_ambiguous");
      if (initial && spatialSelected.current === undefined) setSpatial(installed);
    }).catch(() => {}); };
    const changed = () => refresh();
    refresh(true);
    window.addEventListener("pdc-mako-changed", changed);
    return () => { alive = false; window.removeEventListener("pdc-mako-changed", changed); };
  }, [appid]);
  const selectSpatial = (value: boolean) => {
    spatialSelected.current = value;
    setSpatial(value);
    writeDraft(game.liveAppid, { choice, advanced, edited: hasLocalChoice.current, spatial: value });
  };
  const keepDraft = useRef(false);
  const hasLocalChoice = useRef(draft ? draft.edited !== false : false);
  const [reshadeRedirected, setReshadeRedirected] = useState(false);
  const guidance = gameUpscalerGuidance(detail, appid, overview.device);
  const checkSpatial = guidance?.profiles[overview.device ?? ""]?.mode === "mako" && makoAvailable;
  const [spatialOutput, setSpatialOutput] = useState<[number, number] | null>(null);
  useEffect(() => {
    setSpatialOutput(null);
    if (!checkSpatial) return;
    let generation = 0;
    const refresh = () => {
      const current = ++generation;
      void Promise.all([activeDisplayResolution(), readAppDetails(game.liveAppid), getUpscalerLaunchReceipt(appid, "mako")])
        .then(([output, app, receipt]) => {
          if (current === generation) setSpatialOutput(app && !hasMakoLeftover(app.launch, receipt, steamAppid) ? output : null);
        }).catch(() => { if (current === generation) setSpatialOutput(null); });
    };
    refresh();
    window.addEventListener("resize", refresh);
    window.addEventListener("pdc-mako-changed", refresh);
    return () => { generation++; window.removeEventListener("resize", refresh); window.removeEventListener("pdc-mako-changed", refresh); };
  }, [checkSpatial, appid, game.liveAppid, steamAppid]);
  const tested = testedDefault(detail, appid, overview, checkSpatial ? spatialOutput : null, reshadeRedirected);
  const keepPreferred = !!detail?.install || detail?.analysis.anti_cheat_kind === "signed_only";
  const { build: preferred, model: testedModel } = (!keepPreferred && skyrimInitialBuild(detail, appid, overview))
    || initialBuild(detail?.preferred ?? overview.preferred, tested, keepPreferred);
  const testedSpatial = tested?.mode === "mako";
  useEffect(() => {
    if (!detail || detail.install || spatialSelected.current !== undefined || hasLocalChoice.current || pendingInstall(appid) || readInstallRequest(appid)) return;
    setSpatial(spatialInstalled || testedSpatial);
  }, [appid, detail, spatialInstalled, testedSpatial]);
  useEffect(() => {
    if (!detail || detail.install || hasLocalChoice.current || pendingInstall(appid) || readInstallRequest(appid)) return;
    setChoice({ ...defaultChoice(preferred), model: testedModel });
  }, [appid, detail, preferred, testedModel]);
  const trace = (action: string, next: UpscalerChoice = choice, ok = true) => {
    recordUiEvent("upscalers", action, {
      appid, stage: action === "restart_result" ? "result" : "intent",
      build: next.build, model: next.model, quality: next.quality,
      sharpness: next.sharpness, fg: next.fg, fg_route: next.fg_route, fg_multiplier: next.fg_multiplier,
    }, ok);
  };
  const changeChoice = (next: UpscalerChoice) => {
    hasLocalChoice.current = true;
    trace("select", next);
    setChoice(next);
    writeDraft(game.liveAppid, { choice: next, advanced, edited: true, spatial: spatialSelected.current });
  };
  const toggleAdvanced = () => {
    recordUiEvent("upscalers", "advanced", { appid, open: !advanced });
    setAdvanced(!advanced);
    writeDraft(game.liveAppid, { choice, advanced: !advanced, edited: hasLocalChoice.current, spatial: spatialSelected.current });
  };
  useEffect(() => {
    showGame(game.liveAppid);
    return onDraft(game.liveAppid, (next) => {
      hasLocalChoice.current = next.edited !== false;
      if (next.spatial !== undefined) { spatialSelected.current = next.spatial; setSpatial(next.spatial); }
      setChoice(next.choice as UpscalerChoice);
      setAdvanced(next.advanced);
    });
  }, [game.liveAppid]);
  useEffect(() => { writeDraft(game.liveAppid, { choice, advanced, edited: hasLocalChoice.current, spatial: spatialSelected.current }); }, [game.liveAppid, choice, advanced, spatial]);
  const [trackedJob, setJob] = useState<UpscalerJob | null>(overview.job?.appid === appid ? overview.job : null);
  const job = trackedJob?.appid === appid ? trackedJob : null;
  const [message, setMessage] = useState<string | null>(() => {
    const notice = takeJobNotice(appid);
    if (job?.state === "error" && !job.automatic) return jobErrorText(t, job);
    return notice ? t(notice.key, notice.params) : null;
  });
  const [verify, setVerify] = useState<VerifyResult | null>(null);
  const [applied, setAppliedState] = useState<"now" | "restart" | "restarting" | null>(
    savedForNextLaunch.has(appid) ? "restart" : null);
  const setApplied = (next: "now" | "restart" | "restarting" | null) => {
    if (next === "restart") savedForNextLaunch.add(appid);
    else if (next !== "restarting") savedForNextLaunch.delete(appid);
    setAppliedState(next);
  };
  const imageControls = useRef<ImageControlsHandle | null>(null);
  const [imageDirty, setImageDirty] = useState(false);
  const [verifying, setVerifying] = useState(false);
  const [confirmAntiCheat, setConfirmAntiCheat] = useState(false);
  const [foreignBusy, setForeignBusy] = useState(false);
  const foreignPending = useRef(false);
  const [compat, setCompat] = useState<string | null>(null);
  const [compatPriority, setCompatPriority] = useState<number>();
  const [protonBusy, setProtonBusy] = useState(false);
  const [steamDetails, setSteamDetails] = useState<AppDetails | null>(null);
  const [windowsRefused, setWindowsRefused] = useState(false);
  useEffect(() => {
    if (!waitingWindows) return;
    const timer = setInterval(() => { void readAppDetails(game.liveAppid).then((details) => { if (mounted.current) setSteamDetails(details); }); }, 5000);
    return () => { clearInterval(timer); void load(); };
  }, [waitingWindows, game.liveAppid]);
  const [launchTools, setLaunchTools] = useState<{ appid: number; names: string[] } | null>(null);
  useEffect(() => {
    let generation = 0;
    const refresh = () => {
      const current = ++generation;
      void readAppDetails(game.liveAppid).then((details) => {
        if (current !== generation) return;
        const launch = details?.launch ?? "";
        setSteamDetails(details);
        setCompat(details?.compatName ?? "");
        setCompatPriority(details?.compatPriority);
        setReshadeRedirected(!!getEnv(parse(launch, steamAppid), "RESHADE_BASE_PATH_OVERRIDE"));
        setLaunchTools({ appid: game.liveAppid, names: configuredLaunchTools(launch, steamAppid) });
      }).catch(() => undefined);
    };
    refresh();
    window.addEventListener("pdc-mako-changed", refresh);
    window.addEventListener("pdc-lsfg-changed", refresh);
    return () => {
      generation++;
      window.removeEventListener("pdc-mako-changed", refresh);
      window.removeEventListener("pdc-lsfg-changed", refresh);
    };
  }, [game.liveAppid, steamAppid]);
  const capabilities = useProtonCapabilities(compat ?? "", compat === null);
  const protonEnv = capabilities.status === "ready"
    ? protonFsr4Env(CATALOG, (pill) => pillVisible(pill, capabilities.envs, overview.gpu as GpuGen))
    : null;
  const [comparing, setComparing] = useState(() => isComparing(appid));
  const [compareClosed, setCompareClosed] = useState(false);
  const runningGame = useRunningGame();
  const gameRunning = runningGame?.liveAppid === game.liveAppid;
  const testedProton = detail?.tested_proton;
  const resetProton = compatPriority === 250 && !!compat && assignedProton(game.liveAppid) === compat;
  const protonTool = resetProton ? compat : testedProton?.available && compat && compat !== testedProton.tool &&
    compatPriority != null && compatPriority < 250 ? testedProton.tool : null;
  const switchProton = async () => {
    if (!protonTool || gameRunning || protonBusy) return;
    setProtonBusy(true);
    try {
      const after = await changeTestedProton(game.liveAppid, protonTool, resetProton);
      const current = after ?? await readAppDetails(game.liveAppid);
      setCompat(current?.compatName ?? "");
      setCompatPriority(current?.compatPriority);
      setMessage(after ? null : t("up.proton.error"));
    } catch {
      setMessage(t("up.proton.error"));
    } finally {
      setProtonBusy(false);
    }
  };
  useEffect(() => {
    if (!gameRunning && savedForNextLaunch.has(appid)) {
      savedForNextLaunch.delete(appid);
      setAppliedState((last) => last === "restart" ? null : last);
    }
  }, [gameRunning, appid]);
  const mounted = useRef(true);
  const height = lastOutputHeight(detail?.history ?? []);
  const steamBusy = leavingWindows || !!loaded?.updating;
  useEffect(() => {
    if (leavingWindows && loaded?.native) setLeavingWindows(false);
  }, [leavingWindows, loaded]);
  useEffect(() => {
    if (!steamBusy || waitingWindows) return;
    const timer = setInterval(() => { void load(true); }, 5000);
    return () => clearInterval(timer);
  }, [steamBusy, waitingWindows, appid]);
  const backOverride = useMemo(() => ({ label: t("up.back"), onBack }), [t, onBack]);
  const borrowedBack = useSectionBack(backOverride);

  const load = useCallback(async (background = false) => {
    try {
      let picked: GameDetail | null = null;
      try {
        picked = await pendingGamePicks.get(appid) ?? null;
      } catch (error) {
        if (mounted.current) setMessage(errorText(t, upscalerErrorCode(error)));
      }
      const hint = !picked && game.isNonSteam ? await readShortcutHint(game.liveAppid, game.name) : null;
      const next = picked ?? await getUpscalersGame(appid, hint);
      if (!mounted.current) return;
      setDetail(next);
      setLoadError(null);
      const request = pendingInstall(appid) ?? readInstallRequest(appid);
      if (request) setChoice(request);
      else if (next.install && !keepDraft.current && !(background && hasLocalChoice.current)) {
        hasLocalChoice.current = false;
        const repair = overview.builds.find(b => b.id === next.install?.repair_build && b.available);
        setChoice(restoredChoice(repair?.id ?? next.install.build, next.install.options,
          overview.builds, next.preferred ?? overview.preferred));
      }
      if (!background) keepDraft.current = false;
    } catch (error) {
      if (mounted.current) setLoadError(upscalerErrorCode(error));
    }
  }, [appid, overview.preferred, overview.builds, game.isNonSteam, game.liveAppid, game.name, t]);

  useEffect(() => {
    mounted.current = true;
    void load(true);
    return () => { mounted.current = false; };
  }, [load]);

  useEffect(() => onAutoRepairFinished((repairedAppid) => {
    if (repairedAppid === appid && mounted.current) void load(true);
  }), [appid, load]);

  useEffect(() => onUserFileWatch(event => {
    if (event.appid === appid && event.type === "refresh") void load(true);
  }), [appid, load]);

  const [wikiUpdating, setWikiUpdating] = useState(false);
  useEffect(() => {
    let done = false;
    const slow = setTimeout(() => { if (!done && mounted.current) setWikiUpdating(true); }, 300);
    refreshUpscalerWiki(appid)
      .then((result) => { if (result.updated && mounted.current) void load(true); })
      .catch(() => undefined)
      .finally(() => { done = true; clearTimeout(slow); if (mounted.current) setWikiUpdating(false); });
    return () => clearTimeout(slow);
  }, [load]);

  const shownJob = useRef<string | null>(null);
  useEffect(() => onJobUpdate(({ job: next, finished, notice }) => {
    if (next.appid !== appid || !mounted.current) return;
    setJob(next);
    if (!next.automatic && shownJob.current !== next.id) {
      // Cards that start their own job don't go through start(): what the last one said no longer applies.
      shownJob.current = next.id;
      setMessage(null);
    }
    if (!finished) return;
    if (next.automatic) {
      void load(true);
      onChanged();
      return;
    }
    takeJobNotice(appid);
    if (next.state === "error") {
      setMessage(jobErrorText(t, next));
    } else if (notice) {
      setMessage(t(notice.key, notice.params));
    }
    void load();
    onChanged();
  }), [appid, load, onChanged, t]);

  useEffect(() => {
    if (job && !job.automatic && (job.state === "running" || job.ge_transition)) {
      trackJob(job, { appid, liveAppid: game.liveAppid, isNonSteam: game.isNonSteam });
    }
  }, [job?.id]);

  const start = async (run: () => Promise<UpscalerJob>) => {
    const consent = analyticsConsent();
    setMessage(null);
    setVerify(null);
    try {
      const started = await run();
      setJob(started);
      trackJob(started, { appid, liveAppid: game.liveAppid, isNonSteam: game.isNonSteam, consent });
    } catch (error) {
      if (upscalerErrorCode(error) === "ge_upgrade_cancelled") return;
      recordUiEvent("upscalers", "action_error", { appid, code: upscalerErrorCode(error) }, false);
      setMessage(errorText(t, upscalerErrorCode(error)));
      if (["transition_failed_clean", "transition_restore_failed"].includes(upscalerErrorCode(error))) { void load(); onChanged(); }
    }
  };

  const install = detail?.install ?? null;
  const running = job?.state === "running";
  const builds = detail?.builds ?? overview.builds;
  const status = install?.status ?? null;
  const sameBuild = install?.build === choice.build;
  const solution = detail?.solutions?.[choice.build] ?? (detail?.install?.build === choice.build ? detail.solution : null);
  const nativeVulkanAvailable = !!solution?.vulkan_native_available;
  const nativeVulkan = !!choice.vulkan_native && nativeVulkanAvailable;
  const nativeVulkanChanged = !!install?.options.vulkan_native !== nativeVulkan;
  const enhancedGraphics = appid === "2186680" && detail?.eclipse?.state === "active";
  const modQuality = enhancedGraphics && install?.options.quality == null;
  const qualityMode: QualityControl = modQuality ? { mode: "game" } : qualityControl(detail, solution, sameBuild);
  const qualityChanged = qualityMode.mode === "panel" && install?.options.quality !== choice.quality;
  const modelChanged = (install?.options.model ?? builds.find((build) => build.id === install?.build)?.models?.[0] ?? null)
    !== (choice.model ?? builds.find((build) => build.id === choice.build)?.models?.[0] ?? null);
  const missingMod = !!detail?.recipe_info?.page && !!detail.recipe_info.needs.includes("mod") && !detail.recipe_info.user_files?.length && !detail.mod
    && Object.values(detail.analysis.inputs).every((files) => !files?.length);
  const avoidedFile = detail?.recipe_info?.user_files?.find((file) => file.state === "avoid");
  const awaitingExit = !!queued && !waitingWindows && queued.build === choice.build && (queued.model ?? null) === (choice.model ?? null)
    && !!queued.vulkan_native === nativeVulkan
    && (!detail?.recipe_info?.quality_on_exit || (queued.quality ?? null) === (choice.quality ?? null));
  const dirty = !awaitingExit && (spatialInstalled || !install || !sameBuild || qualityChanged || install.options.sharpness !== choice.sharpness || modelChanged || nativeVulkanChanged);
  const modelNeedsInstall = modelChanged && !!detail?.skyrim_upscaling && choice.build === "fsr-4.1.2-beta";
  const selectedFgPlan = solution ? solution.offered_fg_plan ?? solution.fg_plan : detail?.fg_plan;
  const routes = selectedFgPlan?.routes ?? {};
  const route = choice.fg_route ?? (selectedFgPlan?.route ?? selectedFgPlan?.source ?? "game");
  const selected = builds.find((b) => b.id === choice.build);
  const selectedModels = selected?.models;
  const helix = selected?.engine === "helixsr";
  const replacesFsr = selected?.way === "fsr" || selected?.engine === "proton" || selected?.engine === "dll";
  const installedBuild = builds.find((b) => b.id === install?.build);
  const externalHelix = !install && detail?.analysis.foreign_identity?.engine === "helixsr";
  const installedOptiscaler = !!install && installedBuild?.way !== "fsr" && installedBuild?.engine !== "proton" && installedBuild?.engine !== "dll";
  const installedRoute = install?.options.fg_route ?? detail?.fg_plan?.route ?? detail?.fg_plan?.source ?? null;
  const { optiscaler_release, ...scalerOptions } = choice;
  const scalerChoice = {
    ...scalerOptions,
    ...(detail?.recipe_info?.game_fsr_mako || modQuality ? { quality: null } : {}),
    vulkan_native: nativeVulkan || undefined,
    fg: install?.options.fg ?? "off" as const,
    fg_route: install?.options.fg_route ?? null,
    fg_multiplier: install?.options.fg_multiplier,
  };
  const dropsFgAddon = fgAddonRoute(scalerChoice.fg_route) && !selected?.anr;
  // Accepting the anti-cheat warning sticks to the install it was given for, so reinstalling that game (a new mod or user
  // file, another version) doesn't ask again; installs from before the flag existed only went in after the warning.
  const acceptedBefore = !!install && (install.anti_cheat_accepted
    ?? (installedBuild?.engine !== "proton" && !!detail?.analysis.anti_cheat && detail?.analysis.anti_cheat_kind !== "signed_only"));
  const antiCheatAccepted = confirmAntiCheat || acceptedBefore;
  const antiCheatApplies = !!detail?.analysis.anti_cheat && !(selected?.engine && detail.analysis.anti_cheat_exempt?.includes(selected.engine));
  const jobGame = { appid, liveAppid: game.liveAppid, isNonSteam: game.isNonSteam };
  const confirmGeTakeover = (upgrades: GeUpgrade[]) => new Promise<boolean>((resolve) => {
    holdPage();
    const names = upgrades.map((key) => t(key === "PROTON_FSR4_UPGRADE" ? "up.ge.fsr" : "up.ge.mlfg"));
    showModal(<ConfirmModal
      strTitle={t("up.ge.title")}
      strDescription={t("up.ge.body", { features: names.join(", ") })}
      strOKButtonText={t("up.ge.replace")}
      strCancelButtonText={t("up.bulk.cancel")}
      onOK={() => resolve(true)}
      onCancel={() => resolve(false)}
      onEscKeypress={() => resolve(false)}
    />, window, { strTitle: t("up.ge.title"), fnOnClose: () => queueMicrotask(() => resolve(false)) });
  });
  const interactiveInstall = (next: UpscalerChoice, consent = analyticsConsent()) => startInstallJob({ ...jobGame, consent }, next, confirmGeTakeover);
  const checkGe = async <T,>(next: UpscalerChoice, check: Promise<T>, consent = analyticsConsent()): Promise<T> => {
    try {
      return await check;
    } catch (error) {
      trackProductEvent("feature_result", `${scalerFeature(next, "install_scaler")}:${scalerFailure(upscalerErrorCode(error))}`, consent);
      throw error;
    }
  };
  const requiresReinstall = async (next: UpscalerChoice, consent = analyticsConsent()) => checkGe(next,
    needsGeFrameGenInstall(jobGame, next.fg === "on", next.build).then(required => {
      if (required && gameRunning) throw new Error("ge_upgrade_conflict");
      return required;
    }), consent);
  const selectedInstallChoice = (): UpscalerChoice => ({
    ...scalerChoice, ...(replacesFsr || dropsFgAddon ? { fg: "off" as const } : {}), confirm_anti_cheat: antiCheatAccepted,
    ...(detail?.recipe_info?.game_fsr_mako ? { fg: "off" as const, fg_route: null, fg_multiplier: null } : {}),
    ...(selected?.engine === "proton" && protonEnv ? { env: protonEnv } : {}),
  });
  const installSelected = () => interactiveInstall(selectedInstallChoice());
  const reinstall = (consent = analyticsConsent()) => start(() => interactiveInstall(selectedInstallChoice(), consent));
  // A user file changed (here or while this page was closed): it goes into the installed game once nothing blocks it.
  useEffect(() => {
    // A queued install for this game already carries the new file.
    if (detail?.install && !gameRunning && job?.state !== "running" && !pendingInstall(appid) && takePendingReinstall(appid)) reinstall(null);
  }, [detail?.install, gameRunning, job?.state]);
  const retry = () => {
    const request = job ? readInstallRequest(appid, job.id) : null;
    trace("retry", request ?? choice);
    return start(request
      ? () => interactiveInstall(request)
      : installSelected);
  };
  const adoptAndInstall = async () => {
    const consent = analyticsConsent();
    if (foreignPending.current || running || gameRunning || !selected?.available
      || !detail?.analysis.target || detail.updating || buildBlocker(selected, detail.analysis.inputs, protonEnv)
      || (antiCheatApplies && !antiCheatAccepted)) return;
    foreignPending.current = true;
    setForeignBusy(true);
    try {
      const next = selectedInstallChoice();
      let approved: Awaited<ReturnType<typeof preflightGe>>;
      await replaceForeignInstallation(async () => {
        if (!detail.launcher) approved = await checkGe(next, preflightGe(jobGame, next, confirmGeTakeover));
        await adoptForeignUpscaler(appid);
      }, async () => {
        try {
          return await startInstallJob({ ...jobGame, consent }, next, undefined, approved);
        } catch (error) {
          const code = upscalerErrorCode(error);
          if (["ge_upgrade_conflict", "ge_upgrade_unreadable", "skyrim_dependencies", "mod_launch_conflict"].includes(code)) {
            await restoreForeignUpscaler(appid);
          }
          throw error;
        }
      }, start, async () => {
        await load();
        onChanged();
      });
    } finally {
      foreignPending.current = false;
      if (mounted.current) setForeignBusy(false);
    }
  };

  const apply = async (consent = analyticsConsent()) => {
    trace("apply");
    if (gameRunning && !spatialInstalled && (!install || !sameBuild || modelChanged || nativeVulkanChanged || (qualityChanged && !!detail?.recipe_info?.quality_on_exit))) {
      const next = selectedInstallChoice();
      try {
        if (!detail?.launcher) await checkGe(next, preflightGe(jobGame, next), consent);
      } catch (error) {
        setMessage(errorText(t, upscalerErrorCode(error)));
        return;
      }
      queueForGameExit({ ...jobGame, consent }, next);
      setMessage(null);
      setApplied(null);
      return;
    }
    if (install && sameBuild && !spatialInstalled && !nativeVulkanChanged && !modelNeedsInstall) {
      setMessage(null);
      setApplied(null);
      try {
        if (!detail?.launcher && (scalerChoice.build.startsWith("fsr-4") || scalerChoice.fg === "on")
          && await requiresReinstall(scalerChoice, consent)) {
          await reinstall(consent);
          return;
        }
        const requestId = readInstallJobId(appid);
        const result = await configureUpscaler(appid, scalerChoice, consent);
        if (modelChanged) setVerify(null);
        if (requestId) clearInstallRequest(appid, requestId);
        if (gameRunning) setApplied(result.live ? "now" : "restart");
        await load();
        onChanged();
      } catch (error) {
        setMessage(errorText(t, upscalerErrorCode(error)));
      }
      return;
    }
    await reinstall(consent);
  };

  const applyFrameGeneration = async (fg: "on" | "off", fg_route: UpscalerChoice["fg_route"], multiplier?: 2 | 3 | 4, consent = analyticsConsent()) => {
    const xeOutput = (routes[fg_route ?? "game"] as { output?: string } | undefined)?.output === "xefg";
    const fg_multiplier = fg === "on" && overview.xemfg_available === true && overview.gpu === "intel" && xeOutput
      ? multiplier ?? choice.fg_multiplier ?? install?.options.fg_multiplier ?? 2 : null;
    const xemfgChoice = overview.xemfg_available === true ? { fg_multiplier } : {};
    trace("frame_generation", { ...choice, fg, fg_route, fg_multiplier });
    if (blocked || running) throw new Error("blocked");
    if (fg === "on" && fgAddonRoute(fg_route)) return applyFgAddon(fg_route, consent);
    if (fg_route === "skyrim" || (fg === "off" && install?.options.fg === "on" && installedRoute === "skyrim")) {
      if (!install) throw new Error("not_installed");
      const { optiscaler_release, ...options } = restoredChoice(install.build, install.options, builds, preferred);
      const requestId = readInstallJobId(appid);
      const settings = { fg, fg_route: fg === "on" ? "skyrim" as const : null };
      await configureUpscaler(appid, { ...options, ...settings }, consent);
      if (requestId) clearInstallRequest(appid, requestId);
      keepDraft.current = true;
      changeChoice({ ...choice, ...settings });
      await load();
      onChanged();
      return;
    }
    const configureInstalled = !!install && (sameBuild || fg === "off");
    const fgSolution = detail?.solutions?.[configureInstalled ? install!.build : choice.build];
    const base = configureInstalled ? restoredChoice(install!.build, install!.options, builds, preferred) : choice;
    const { optiscaler_release, ...options } = base;
    const next = { ...options, fg, fg_route, ...xemfgChoice };
    const geReinstall = configureInstalled && !detail?.launcher && await requiresReinstall(next, consent);
    if (configureInstalled && !geReinstall) {
      const requestId = readInstallJobId(appid);
      const recoveryOnly = fg === "off" && install?.options.fg === "on" && !!fgSolution
        && (!!fgSolution.blocked_reason || !installedRoute || !fgSolution.fg_plan?.routes?.[installedRoute]);
      const result = await configureUpscaler(appid, recoveryOnly ? { fg: "off" } : next, consent);
      if (requestId) clearInstallRequest(appid, requestId);
      if (gameRunning) setApplied(result.live ? "now" : "restart");
      keepDraft.current = true;
      changeChoice({ ...choice, fg, fg_route, ...xemfgChoice });
      await load();
      onChanged();
    } else if (fg === "on" || geReinstall) {
      if (gameRunning) {
        if (!detail?.launcher) await checkGe(next, preflightGe(jobGame, next), consent);
        queueForGameExit({ ...jobGame, consent }, { ...next, confirm_anti_cheat: antiCheatAccepted });
        return;
      }
      const started = await interactiveInstall({ ...next, confirm_anti_cheat: antiCheatAccepted }, consent);
      setJob(started);
      await waitForJobCompletion(started.id);
    }
  };

  const applyFgAddon = async (route: FgAddonRoute, consent = analyticsConsent()) => {
    const target = installedBuild?.anr ? installedBuild.id : overview.anr_build;
    if (!target) throw new Error(route === "anr" ? "anr_build" : "helixsr_fg_build");
    const keep = install?.build === target;
    const base = keep ? restoredChoice(install!.build, install!.options, builds, preferred) : { ...choice, build: target, model: null };
    const { optiscaler_release, ...options } = base;
    const next = { ...options, fg: "on" as const, fg_route: route, ...(overview.xemfg_available === true ? { fg_multiplier: null } : {}) };
    keepDraft.current = true;
    changeChoice(next);
    const provider = install?.fg_provider ?? (install?.anr || install?.options.fg_route === "anr" ? "anr" : null);
    if (keep && provider === route && (detail?.launcher || !(await checkGe(next, needsGeFrameGenInstall(jobGame, true, next.build), consent)))) {
      try {
        const result = await configureUpscaler(appid, next, consent);
        if (gameRunning) setApplied(result.live ? "now" : "restart");
        await load();
        onChanged();
        return;
      } catch (error) {
        if (upscalerErrorCode(error) !== (route === "anr" ? "anr_reinstall" : "helixsr_fg_reinstall")) throw error;
      }
    }
    const started = await interactiveInstall({ ...next, confirm_anti_cheat: antiCheatAccepted }, consent);
    setJob(started);
    await waitForJobCompletion(started.id);
  };

  const saveAll = async () => {
    const consent = analyticsConsent();
    // Image settings go first: a new version carries the saved sharpness over into its fresh INI.
    if (imageDirty && !(await imageControls.current?.save())) return;
    if (dirty) await apply(consent);
  };

  const discard = () => {
    trace("discard");
    cancelPendingInstall(appid);
    if (install) changeChoice(restoredChoice(install.build, install.options, builds, preferred));
  };

  const scalerName = badgeLabel(selected, choice.model, choice.build).full;
  const noWindows = !!steamDetails?.platforms && !steamDetails.platforms.includes("windows");
  const windowsOffer = !!detail?.native && !detail.shortcut && !waitingWindows && !windowsRefused
    && !!detail.recipe_info?.inputs?.length && !detail.recipe_info.broken && !!selected?.available && !!steamDetails?.platforms?.includes("windows");
  const askWindows = () => {
    holdPage();
    showModal(
      <ConfirmModal
        strTitle={t("up.windows.title")}
        strDescription={t("up.windows.body", {
          size: steamDetails?.downloadBytes ? t("up.windows.size", { gb: Math.max(1, Math.round(steamDetails.downloadBytes / 1e9)) }) : "",
          name: scalerName,
        })}
        strOKButtonText={t("up.windows.ok")}
        strCancelButtonText={t("up.bulk.cancel")}
        onOK={async () => {
          const ok = await moveToWindows({ ...jobGame, consent: analyticsConsent() }, defaultChoice(choice.build));
          if (!mounted.current) return;
          setWindowsRefused(!ok);
          if (ok) setLeavingWindows(false);
        }}
      />,
      window,
    );
  };
  const returnToLinux = async () => {
    const ok = await backToLinux(jobGame);
    if (!mounted.current) return;
    setLeavingWindows(ok);
    if (!ok) setMessage(t("up.windows.back.failed"));
    void load();
  };

  const askRestart = () => {
    trace("restart_prompt");
    holdPage();
    showModal(
      <ConfirmModal
        strTitle={t("up.restart.title")}
        strDescription={t("up.restart.body", { name: game.name })}
        strOKButtonText={t("up.restart.ok")}
        strCancelButtonText={t("up.bulk.cancel")}
        onOK={async () => {
          setApplied("restarting");
          const release = holdForRestart(appid);
          let ok = false;
          let failure: string | null = null;
          try {
            ok = await restartGame(game.liveAppid, () => runPendingInstall(appid));
          } catch (error) {
            ok = true;
            failure = upscalerErrorCode(error);
          } finally {
            release();
          }
          trace("restart_result", choice, ok);
          if (!mounted.current) return;
          setApplied(null);
          if (failure) setMessage(errorText(t, failure));
          else if (!ok) setMessage(t("up.restart.failed"));
        }}
      />,
      window,
    );
  };

  const foreignAction = async (action: (id: string) => Promise<unknown>) => {
    setMessage(null);
    try {
      await action(appid);
      await load();
      onChanged();
    } catch (error) {
      setMessage(errorText(t, upscalerErrorCode(error)));
    }
  };

  const check = async () => {
    setVerifying(true);
    try {
      setVerify(await verifyUpscaler(appid));
      await load(true);
      onChanged();
    } catch {
      setMessage(t("up.error.generic"));
    } finally {
      if (mounted.current) setVerifying(false);
    }
  };

  const pickExe = async () => {
    if (pendingGamePicks.has(appid)) return;
    holdPage();
    const selection = openFilePicker(0 as never, detail?.analysis.target ?? "/home", true, true, undefined, ["exe"])
      .catch(() => null)
      .then((picked) => {
        if (!picked?.realpath) return null;
        return setUpscalersExe(appid, picked.path?.startsWith("/") ? picked.path : picked.realpath);
      });
    pendingGamePicks.set(appid, selection);
    try {
      const next = await selection;
      if (next && mounted.current) {
        setDetail(next);
        setLoadError(null);
        setMessage(null);
      }
    } catch (error) {
      if (mounted.current) setMessage(errorText(t, upscalerErrorCode(error)));
    } finally {
      pendingGamePicks.delete(appid);
    }
  };

  const clearExe = async () => {
    try {
      const next = await setUpscalersExe(appid, null);
      if (mounted.current) setDetail(next);
    } catch (error) {
      if (!mounted.current) return;
      const code = upscalerErrorCode(error);
      if (code === "not_installed") {
        setDetail(null);
        setLoadError(code);
      } else {
        setMessage(errorText(t, code));
      }
    }
  };

  const [counterStyleFailed, setCounterStyleFailed] = useState(false);
  const nextCounterStyle = async () => {
    setCounterStyleFailed(false);
    try {
      await pressUpscalerKeyInGame(appid, "fps_style");
    } catch {
      setCounterStyleFailed(true);
    }
  };

  const playing = !!install && gameRunning && !running;
  const [live, setGenerating] = useUpscalerLive(appid, playing, status === "pending" ? check : undefined);

  const facts = verify?.facts ?? detail?.history[detail.history.length - 1]?.facts;
  const fallback = (playing ? live.fallback : status === "active" ? facts?.fallback : null) ?? null;
  const render = facts?.resolution?.render[1] ?? null;
  const output = facts?.resolution?.output[1] ?? null;
  const blocked = switchingScaler || foreignBusy || !detail?.analysis.target || !!detail.updating || (detail.analysis.foreign && !install)
    || (antiCheatApplies && !antiCheatAccepted);
  const inputs = solution?.inputs ?? detail?.analysis.inputs ?? {};
  const blockedBuilds = builds.filter((b) => b.available && b.supported && buildBlocker(b, inputs, protonEnv));
  const coming = builds.filter((b) => !b.available && b.supported);
  const preferredBuild = builds.find((b) => b.id === preferred && b.available && b.supported);
  const runs = badgeLabel(installedBuild, install?.options.model, install?.build ?? "", install?.configured_version ?? undefined).full;
  const deactivate = <ActionButton label={t("up.deactivate", { name: runs })} disabled={blocked || gameRunning} onPress={() => start(() => uninstallUpscaler(appid))} />;
  const scaler = install ? runs : detail?.analysis.foreign_identity?.engine === "helixsr" ? "HelixSR" : null;
  const launchNames = detail && launchTools?.appid === game.liveAppid ? launchTools.names : [];
  const combination = [...new Set(scaler ? [scaler, ...launchNames] : launchNames)];
  const launchMix = launchNames.length && combination.length > 1 ? combination.join(", ") : null;
  useEffect(() => {
    if (launchMix) recordUiEvent("upscalers", "launch_mix", { appid: String(game.liveAppid), tools: launchMix });
  }, [game.liveAppid, launchMix]);
  const optiProfile = installedBuild?.engine === "optiscaler" ? t("up.overlay.profile", { profile: runs }) : undefined;
  const uses = [...new Set(Object.keys(inputs).map((k) => INPUT_NAMES[k]).filter(Boolean))];
  // Turning the game's quality off goes back to Panel's last quality, not to Native.
  if (choice.quality && QUALITIES.includes(choice.quality)) panelQuality.current = choice.quality;
  const qualityName = (q: UpscalerChoice["quality"]) => (q ? t(`up.quality.${q}`) : t("up.quality.game"));
  const installedEngine = installedBuild?.engine ?? "optiscaler";
  const selectedEngine = selected?.engine ?? "optiscaler";
  const optiscalerRecipe = !spatial && !pendingModel && !externalHelix && selectedEngine === "optiscaler";
  const finishImport = (next: GameDetail) => {
    if (install || next.install || blocked || gameRunning || running || !optiscalerRecipe || !selected?.available
      || !selected.supported || buildBlocker(selected, inputs, protonEnv) || !next.analysis.target
      || next.updating || next.analysis.foreign || pendingInstall(appid) || next.skyrim_upscaling?.install_ready === false
      || next.recipe_info?.user_files?.some(file => file.state !== "ready")) return;
    const request = selectedInstallChoice();
    if (appid === "2186680") request.quality = null;
    void start(() => interactiveInstall(request));
  };
  useEffect(() => {
    if (detail) updateImportAction(appid, finishImport, !!detail.recipe_info?.needs.includes("mod"));
  });
  const modCard = !!detail && !detail.native && ((!spatial && selectedEngine === "optiscaler" && !detail.recipe_info?.user_files?.length) || !!detail.mod);
  const gameFsrMako = optiscalerRecipe && detail?.recipe_info?.game_fsr_mako;
  const recommendedInputKey = solution ? solution.recommended_input : detail?.recipe_info?.recommended_input;
  const scalerSeenWorking = sameBuild && (status === "active" || (playing && live.active));
  // Locked quality already names the input to pick, right under the selector.
  const inputHintShown = !scalerSeenWorking && qualityMode.mode !== "locked";
  // Bridges supply an internal input that isn't selectable in the game's menu.
  const bridgeInput = !!detail?.recipe_info?.luma_detected || detail?.recipe_info?.automatic?.some(
    name => name === "Luma" || name === "MHW-FSR" || name === "DigimonDLSS");
  const activationInput = guidance && detail && selected && !install && !running && !spatial && !pendingModel && !externalHelix && inputHintShown && !gameFsrMako
    ? detectedGameInput(guidance, detail, selected) : null;
  const recommendedInput = !guidance?.menuName && optiscalerRecipe && !detail?.native && recommendedInputKey && inputHintShown && !bridgeInput && !gameFsrMako
    ? INPUT_NAMES[recommendedInputKey] : null;
  const notice = detail && !detail.native && needsManualGameConfig(detail) ? gameNotice(detail.identity?.steam_appid ?? appid) : null;
  const strain = detail && !detail.native && !spatial ? steamMachineStrain(overview.device, gameOutputHeight(detail?.history ?? [], overview.display), selected, choice.quality) : null;
  const recipeBlocked = !!solution?.blocked_reason || (optiscalerRecipe && !solution && !!detail?.recipe_info?.blocked);
  const automaticLuma = optiscalerRecipe && !detail?.recipe_info?.luma_detected && !!detail?.recipe_info?.automatic?.includes("Luma");
  const modeChanged = installedEngine !== selectedEngine && [installedEngine, selectedEngine].every((engine) => engine === "dll" || engine === "optiscaler");
  const pendingBuildLabel = (build: BuildInfo | undefined, model: string | null | undefined, fallback: string) => {
    if (!build) return fallback;
    const name = buildLabel({ ...build, channel: undefined });
    const variant = build.models?.length ? model ?? build.models[0] : null;
    return variant ? `${name} ${variant === "lite" ? "Lite" : t(`up.model.${variant}`)}` : name;
  };
  const versionChangeLabel = (label: string, engine: string) => modeChanged ? `${label} (${engine === "dll" ? t("up.mode.dll") : "OptiScaler"})` : label;
  const changes = !install ? [] : [
    !sameBuild && t("up.change.version", { from: versionChangeLabel(pendingBuildLabel(installedBuild, install.options.model, install.build), installedEngine), to: versionChangeLabel(pendingBuildLabel(selected, choice.model, choice.build), selectedEngine) }),
    qualityChanged && t("up.change.quality", { from: qualityName(install.options.quality), to: qualityName(choice.quality) }),
    modelChanged && !!installedBuild?.models?.length && !!selectedModels?.length && t("up.change.model", { from: t(`up.model.${install.options.model ?? installedBuild.models[0]}`), to: t(`up.model.${choice.model ?? selectedModels?.[0] ?? "lite"}`) }),
  ].filter((line): line is string => !!line);

  const standalone = detail?.eclipse && detail.eclipse.state !== "off" ? standaloneName(appid) : null;
  // These ports draw their own FSR inside the executable: Panel only switches it to FSR 4, OptiScaler has no hook there.
  const recomp = detail?.mhgu_recomp && detail.mhgu_recomp.state !== "linux_build" ? detail.mhgu_recomp : null;
  const sotc = detail?.sotc_pc && detail.sotc_pc.state !== "linux_build" ? detail.sotc_pc : null;
  const port = recomp ?? sotc;
  const recompLine = recomp ? portStatusLine("mhgu", recomp, t) : sotc ? portStatusLine("sotc", sotc, t) : null;
  const ownRecipe = !!standalone || !!port;
  const modState = detail && !detail.native && !detail.updating ? detail.eclipse?.state ?? "off" : null;
  useEffect(() => {
    if (!modState || running || gameRunning || foreignBusy) return;
    void recoverEclipse(appid, modState).catch(() => setMessage(t("up.error.mod_launch_conflict")));
  }, [appid, modState, running, gameRunning, foreignBusy, t]);
  const subtitle = !detail || ownRecipe ? null
    : detail.native ? null
    : playing ? t("up.sub.playing")
    : install ? (fallback?.observed ?? runs)
    : detail.analysis.foreign ? externalHelix ? "" : t("up.sub.foreign")
    : uses.length ? t(preferredBuild ? "up.sub.usesBetter" : "up.sub.uses", { name: uses.join(", ") })
    : null;

  return (
    <Focusable style={{ display: "flex", flexDirection: "column", gap: theme.space.sm }}>
      {!borrowedBack && <Row><CompactBackAction onBack={onBack} label={t("up.back")} /></Row>}

      <div style={{ display: "flex", gap: theme.space.md, alignItems: "center", animation: "pdc-up-in 200ms ease" }} data-pdc-up-motion>
        <GameCover urls={game.coverUrls} name={game.name} width={48} />
        <div style={{ display: "flex", flexDirection: "column", gap: 2, minWidth: 0 }}>
          <div style={{ fontWeight: 700, fontSize: theme.font.body + 1, lineHeight: 1.2, color: theme.color.textPrimary }}>{game.name}</div>
          {subtitle && <span style={{ fontSize: theme.font.caption + 1, color: theme.color.textMuted }}>{subtitle}</span>}
        </div>
      </div>

      {detail ? (
        <div style={{ ...theme.card, padding: `${theme.space.md}px`, display: "flex", flexDirection: "column", gap: 6 }}>
          {recompLine ? (
            <StatusLine icon={<StatusIcon status={recompLine.ok ? "active" : null} />} title={recompLine.title} sub={recompLine.sub} tone={recompLine.tone} />
          ) : standalone ? (
            <StatusLine title={detail.eclipse?.state === "changed" ? t("up.eclipse.changed") : t("up.state.installed", { name: standalone })} />
          ) : spatialInstalled && (spatial || !install) ? (
            <StatusLine title={t("up.state.installed", { name: "Mako" })} />
          ) : detail.native ? (
            waitingWindows ? (
              <>
                <StatusLine icon={<Spinner size={14} />} title={t("up.windows.waiting")} sub={t("up.windows.waiting.sub")} />
                {!!steamDetails?.updateError && <Notice icon={<LuTriangleAlert size={16} />} tone="warn">{t("up.windows.stuck")}</Notice>}
                <Row><ActionButton label={t("up.bulk.cancel")} onPress={() => void returnToLinux()} /></Row>
              </>
            ) : windowsOffer ? (
              <>
                <StatusLine title={t("up.native.title")} sub={t("up.windows.offer", { name: scalerName })} />
                <Row><ActionButton primary label={t("up.activate", { name: scalerName })} disabled={running || gameRunning || !!detail.updating} onPress={askWindows} /></Row>
              </>
            ) : (
              <>
                <StatusLine tone="warn" icon={<LuTriangleAlert size={16} />} title={t("up.native.title")} sub={(detail.mhgu_recomp ?? detail.sotc_pc)?.state === "linux_build" ? t("up.mhgu.linux")
                  : windowsRefused ? t("up.windows.manual") : noWindows ? t("up.native") : t("up.native.how")} />
              </>
            )
          ) : playing ? (
            <div style={{ display: "flex", alignItems: "center", gap: theme.space.md }}>
              <div style={{ flex: 1, display: "flex", flexDirection: "column", gap: 4, minWidth: 0 }}>
                <StatusLine icon={<StatusIcon status={fallback ? "loaded" : status} />} title={fallback ? fallbackLine(fallback, t) : optiProfile ?? runs} sub={fallback ? t(`up.fallback.reason.${fallback.reason}`) : undefined} tone={fallback ? "warn" : undefined} />
                {live.render !== null && live.output !== null && (
                  <span style={{ fontSize: theme.font.caption + 2, color: theme.color.textMuted, fontVariantNumeric: "tabular-nums" }}>
                    {t("up.res.arrow", { from: live.render, to: live.output })}
                  </span>
                )}
              </div>
              <div style={{
                display: "flex", flexDirection: "column", alignItems: "center", minWidth: 64, padding: `6px ${theme.space.md}px`,
                borderRadius: theme.shape.container, background: "rgba(255,255,255,0.06)",
              }}>
                <span style={{ fontSize: 24, lineHeight: 1, fontWeight: 700, color: theme.color.textPrimary, fontVariantNumeric: "tabular-nums" }}>
                  {live.fps === null ? "–" : Math.round(live.fps)}
                </span>
                <span style={{ fontSize: theme.font.caption, color: theme.color.textMuted, letterSpacing: 0.6, marginTop: 2 }}>{t("up.live.fps")}</span>
              </div>
            </div>
          ) : install ? (
            <StatusLine
              icon={<StatusIcon status={fallback ? "loaded" : status} />}
              title={fallback ? fallbackLine(fallback, t) : status === "active" ? t("up.state.working", { name: optiProfile ? "OptiScaler" : runs }) : status === "broken" ? t("up.status.broken") : t("up.state.installed", { name: runs })}
              sub={fallback ? t(`up.fallback.reason.${fallback.reason}`) : status === "active" && render && output
                ? t(render < output ? "up.state.checked" : "up.state.checkedNative", { from: render, to: output })
                : status === "active" ? optiProfile : installedBuild?.engine === "dll" && status === "not_run"
                  ? t("up.status.dll_not_run") : status === "loaded" && avoidedFile
                    ? t("up.userFile.avoid", { version: avoidedFile.installed_version ?? "", recommended: avoidedFile.version })
                    : status === "loaded" && missingMod
                      ? t("up.status.loadedNeedsMod") : t(`up.status.${status}`)}
              tone={status === "broken" ? "danger" : status === "loaded" || fallback ? "warn" : undefined}
            />
          ) : detail.analysis.foreign ? (
            <StatusLine icon={<LuArrowLeftRight size={17} />} title={detail.analysis.foreign_identity?.engine === "helixsr" ? `HelixSR${detail.analysis.foreign_identity.variant === "unknown" ? "" : ` ${detail.analysis.foreign_identity.variant.toUpperCase()}`}` : t("up.foreign.title")} sub={detail.analysis.foreign_identity?.engine === "helixsr" ? t("up.helix.foreign", { name: "HelixSR" }) : t("up.foreign.body")} />
          ) : (
            <StatusLine
              title={t("up.state.none")}
            />
          )}
          {testedProton && <Note>{t("up.proton.tested", { version: testedProton.label })}</Note>}
          {protonTool && !gameRunning && (
            <Row><ActionButton label={t(resetProton ? "up.proton.reset" : "up.proton.apply")}
              disabled={running || !!detail.updating || protonBusy} busy={protonBusy} onPress={() => void switchProton()} /></Row>
          )}
          {detail.auto_correction?.state === "exhausted" && <Note tone="warn">
            {t(detail.auto_correction.reason === "vulkan_textures" ? "up.autoCorrection.vulkanExhausted" : "up.autoCorrection.exhausted")}
          </Note>}
          {(detail.auto_correction?.state === "testing" || detail.auto_correction?.state === "applied") && (
            <Note>{t(detail.auto_correction.reason === "vulkan_textures" ? "up.autoCorrection.vulkan" : "up.autoCorrection.release")}</Note>
          )}
          {install && status !== "broken" && detail.auto_repair_attempt?.result === "success" && <Note>{t("up.autoRepair.success")}</Note>}
          {!detail.native && !install && movedToWindows(game.liveAppid, compat ?? "") && <ListRow label={t("up.windows.back")} chevron
            disabled={running || gameRunning || !!detail.updating} onPress={() => void returnToLinux()} />}
          {!ownRecipe && !detail.native && !externalHelix && <ModelPicker onPendingChoice={setPendingModel} gpu={overview.gpu} duo={duo} appid={appid} spatial={spatial} onSpatial={selectSpatial} builds={builds} choice={choice} inputs={inputs} protonEnv={protonEnv} dllTargets={detail.analysis.dll_targets}
            disabled={running || foreignBusy} onChange={changeChoice} testedDefault={tested} />}
          {detail.eclipse && <EclipseMod key={appid} appid={appid} mod={detail.eclipse} onDetail={next => {
            setDetail(next);
            if (appid === "2186680" && next.eclipse?.state === "active") finishImport(next);
          }}
            disabled={running || foreignBusy || gameRunning || !!detail.updating || (!!standaloneName(appid) && !!install && !standalone)} />}
          {!detail.native && !spatial && selectedEngine === "optiscaler" && !!detail.recipe_info?.user_files?.length && (
            <UserFiles appid={appid} files={detail.recipe_info.user_files} disabled={running || foreignBusy} ready={finishImport}
              onDetail={(next) => { if (next.install) markPendingReinstall(appid); setDetail(next); }} />
          )}
          {recomp && <MhguRecomp key={appid} game={{ appid, liveAppid: game.liveAppid, isNonSteam: game.isNonSteam }} mod={recomp} onDetail={(next) => { setDetail(next); void onChanged(); }}
            disabled={running || foreignBusy || gameRunning || !!detail.updating} />}
          {sotc && <PortFsr4Switch key={appid} appid={appid} port="sotc" mod={sotc} onDetail={(next) => { setDetail(next); void onChanged(); }}
            disabled={running || foreignBusy || gameRunning || !!detail.updating} />}
          {!ownRecipe && modCard && (
            <ModFile appid={appid} mod={detail.mod ?? null} needed={!!detail.recipe_info?.needs.includes("mod")}
              name={wikiModName(detail.recipe_info?.page)} download={modDownload(detail)} disabled={running || foreignBusy || gameRunning}
              onDetail={(next) => { if (next.install && !next.mod?.applied) markPendingReinstall(appid); setDetail(next); }}
              ready={detail.recipe_info?.needs.includes("mod") ? finishImport : undefined} onApply={install ? reinstall : undefined} />
          )}
          {(detail.native || externalHelix) && !port && <ListRow label="Mako" chevron disabled={running || foreignBusy} onPress={() => selectSpatial(!spatial)} />}
          {wikiUpdating && (
            <span style={{ display: "flex", alignItems: "center", gap: theme.space.xs, fontSize: theme.font.caption, color: theme.color.textMuted }}>
              <Spinner size={10} /> {t("up.wiki.updating")}
            </span>
          )}
          {detail.launcher && <span style={{ fontSize: theme.font.caption, color: theme.color.textMuted }}>{t(`up.launcher.${detail.launcher}`)}</span>}
          {detail.shortcut && !detail.native && !port && (
            <div style={{ display: "flex", alignItems: "center", gap: theme.space.xs, fontSize: theme.font.caption, color: theme.color.textMuted }}>
              <span style={{ flex: 1 }}>
                {detail.identity?.steam_appid
                  ? t("up.identity.known", { name: detail.identity.name ?? String(detail.identity.steam_appid) })
                  : t("up.identity.unknown")}
              </span>
              <span style={{ width: 92 }}>
                <ActionButton label={t("up.identity.change")} onPress={() => openIdentityModal(appid, detail.identity?.name ?? game.name, setDetail)} />
              </span>
            </div>
          )}
        </div>
      ) : !loadError && <Skeleton height={64} />}

      {!detail && !loadError && (
        <div style={{ display: "flex", alignItems: "center", gap: theme.space.xs, fontSize: theme.font.caption, color: theme.color.textMuted }}>
          <Spinner size={12} /> {t("up.detect.analyzing")}
        </div>
      )}
      {loadError === "not_installed" && (
        <>
          <Note tone="warn">{t("up.error.missingFolder")}</Note>
          {!game.isNonSteam && Number.isInteger(game.liveAppid) && game.liveAppid > 0 && game.liveAppid < 2 ** 31 && (
            <Row><ActionButton label={t("up.exe.choose")} disabled={running} onPress={() => void pickExe()} /></Row>
          )}
        </>
      )}
      {loadError && loadError !== "not_installed" && <Row><ActionButton label={t("load.retry")} onPress={() => void load(true)} /></Row>}

      {!ownRecipe && <>
      {detail && !detail.native && (
        <>
          {detail.analysis.foreign && detail.analysis.foreign_identity?.engine !== "helixsr" && !install && (
            <Row><ActionButton label={t("up.foreign.adopt")} busy={foreignBusy} disabled={running || gameRunning || !selected?.available || !detail.analysis.target || !!detail.updating || !!buildBlocker(selected, detail.analysis.inputs, protonEnv) || (antiCheatApplies && !antiCheatAccepted)} onPress={() => void adoptAndInstall()} /></Row>
          )}
          {!detail.analysis.target && <Notice icon={<LuTriangleAlert size={16} />} tone="warn">{t("up.error.no_exe")}</Notice>}
          {detail.updating && <Notice icon={<LuTriangleAlert size={16} />} tone="warn">{t(detail.updating === "running" ? "up.error.updating" : "up.error.update_pending")}</Notice>}
          {detail.analysis.target && !enhancedGraphics && uses.length === 0 && !solution?.input_reconciled && !detail.recipe_info?.needs.includes("mod") && !detail.recipe_info?.user_files?.length && <Notice icon={<LuTriangleAlert size={16} />} tone="warn">{t("up.detect.noinputs")}</Notice>}
          {detail.recipe_info?.broken && <Notice icon={<LuTriangleAlert size={16} />} tone="warn">{t("up.recipe.broken")}</Notice>}
          {detail.recipe_info?.needs.filter((need) => !(need === "mod" && (detail.recipe_info?.user_files?.length || modCard))).filter((need) => need !== "luma" || (optiscalerRecipe && !detail.recipe_info?.luma_detected && !automaticLuma)).map((need) => <Notice key={need} icon={<LuTriangleAlert size={16} />} tone="warn">{t(`up.recipe.need.${need}`)}</Notice>)}
          {!spatial && selectedEngine === "optiscaler" && detail.recipe_info?.game_settings?.map((entry) => (
            <Notice key={entry.setting} icon={<LuTriangleAlert size={16} />} tone="warn">{t("up.recipe.gameSetting", entry)}</Notice>
          ))}
          {!spatial && selectedEngine === "optiscaler" && detail.recipe_info?.quality_on_exit && overview.display && (
            <Notice icon={<LuTriangleAlert size={16} />} tone="warn">{t("up.recipe.fullResolution", { size: `${Math.max(...overview.display)}x${Math.min(...overview.display)}` })}</Notice>
          )}
          {automaticLuma && <Note>{t("up.recipe.automatic.luma")}</Note>}
          {install && optiscalerRecipe && !running && ["missing", "pending"].includes(detail.recipe_info?.windows_components ?? "") && (
            <>
              <Notice icon={<LuTriangleAlert size={16} />} tone="warn">{t(detail.recipe_info?.windows_components_error === "prefix_tool_unavailable" ? "up.recipe.windowsComponentsTool" : "up.recipe.windowsComponents")}</Notice>
              <Row><ActionButton label={t("load.retry")} disabled={blocked || gameRunning} onPress={reinstall} /></Row>
            </>
          )}
          {recipeBlocked && <Notice icon={<LuTriangleAlert size={16} />} tone="warn">{t("up.recipe.blocked")}</Notice>}
          {detail.recipe_info && (
            <WikiFacts appid={appid} info={detail.recipe_info} installed={!!install} onApplied={() => void load()} />
          )}
          {antiCheatApplies && !acceptedBefore && (
            <>
              <Notice icon={<LuTriangleAlert size={16} />} tone="danger">{t("up.error.anti_cheat")}</Notice>
              <SegmentRow
                value={confirmAntiCheat ? "yes" : null}
                onChange={() => setConfirmAntiCheat(!confirmAntiCheat)}
                options={[{ value: "yes", label: t("up.error.anti_cheat.confirm") }]}
              />
            </>
          )}
        </>
      )}


      {detail && spatial && <MakoScaling key={appid} appid={appid} liveAppid={game.liveAppid} isNonSteam={game.isNonSteam}
        testedResolution={tested?.mode === "mako" ? tested.render?.join(" × ") : undefined}
        disabled={running || foreignBusy || gameRunning || switchingScaler || !!detail.updating} gameRunning={gameRunning} mixed={!install && detail.analysis.foreign} onChanged={() => { void load(); onChanged(); }} />}

      {detail && !pendingModel && !spatial && !detail.native && !externalHelix && !replacesFsr && qualityMode.mode !== "game" && (
        <>
          <Label>{t("up.section.quality")}</Label>
          <SegmentRow compact disabled={qualityMode.mode === "locked"}
            value={choice.quality && QUALITIES.includes(choice.quality) ? choice.quality : null}
            onChange={(quality) => changeChoice({ ...choice, quality })}
            options={QUALITIES.map((q) => ({ value: q, label: t(`up.quality.${q}`), caption: height === undefined ? undefined : `${renderHeight(height, q)}p` }))}
          />
          {/* Ratio override off: the game's preset and OptiScaler's menu set the size. Not under REFramework's PureDark path. */}
          {qualityMode.mode === "panel" && !detail.recipe_info?.quality_on_exit && <ListCard>
            <ListRow first label={t("up.quality.useGame")} caption={t(choice.quality === null ? "up.quality.useGameCaption" : "up.quality.panelCaption")} on={choice.quality === null}
              onPress={() => changeChoice({ ...choice, quality: choice.quality === null ? panelQuality.current : null })} />
          </ListCard>}
        </>
      )}
      {detail && !pendingModel && !spatial && !detail.native && !externalHelix && (qualityMode.mode === "game" || replacesFsr) && <Note>{t("up.quality.inGame")}</Note>}
      {detail && !pendingModel && !spatial && qualityMode.mode === "locked" && <Note>{t("up.quality.useInput", { input: qualityMode.input })}</Note>}
      {notice && (notice !== "up.notice.rdr2Dx12" || optiscalerRecipe) && (notice === "up.notice.dx11Launch"
        ? <Notice icon={<LuInfo size={16} />}>{t(notice)}</Notice>
        : <Notice icon={<LuTriangleAlert size={16} />} tone="warn">{t(notice)}</Notice>)}
      {strain && <Notice icon={<LuTriangleAlert size={16} />} tone="warn">{t(`up.steamMachine.${strain}`)}</Notice>}
      {gameFsrMako && <Notice icon={<LuInfo size={16} />}>{t("up.input.gameFsrMako")}</Notice>}
      {recommendedInput && notice !== "up.notice.dx11Launch" && <Notice icon={<LuInfo size={16} />}>
        {t("up.input.recommended", { input: recommendedInput, name: badgeLabel(selected, choice.model, choice.build).full })}
      </Notice>}
      {detail && !spatial && !detail.native && (installedOptiscaler || detail.analysis.foreign_identity?.engine === "helixsr") && (
        <ImageControls key={`${appid}:${detail.analysis.target}:${install?.build ?? "foreign"}`}
          appid={appid} disabled={running || foreignBusy || (gameRunning && !installedOptiscaler) || switchingScaler || !!detail.updating}
          gameRunning={gameRunning} revision={JSON.stringify(install?.options ?? null)}
          ref={imageControls} onDirty={setImageDirty}
          onSavedForNextLaunch={() => setApplied("restart")} />
      )}
      {detail && !detail.native && helix && <Note>{t("up.helix.pick.fsr")}</Note>}
      {detail && !detail.native && selected?.engine === "proton" && <Note>{t("up.proton.note")}</Note>}

      {detail && !pendingModel && !spatial && !detail.native && !externalHelix && !running && (status === "broken" || dirty || imageDirty || install) && (
        <div style={{ display: "flex", flexDirection: "column", gap: theme.space.sm, paddingTop: theme.space.sm, borderTop: `1px solid ${theme.color.hairline}` }}>
          {status === "broken" || (install?.repair_build && choice.build === install.repair_build) ? (
            <Row>
              {install?.repair_build && deactivate}
              <ActionButton primary label={t("up.repair")} onPress={reinstall} disabled={blocked || gameRunning} />
            </Row>
          ) : !install ? (
            <>
              {activationInput && <Note>{t("up.input.activate", { input: guidance?.fixedQuality ? activationInput + " (" + t("up.quality.quality") + ")" : activationInput })}</Note>}
              <Row>
                <ActionButton primary label={t("up.activate", { name: badgeLabel(selected, choice.model, choice.build).full })} onPress={() => apply()} disabled={blocked} />
              </Row>
            </>
          ) : dirty || imageDirty ? (
            <>
              {dirty && changes.map((line) => (
                <span key={line} style={{ fontSize: theme.font.caption + 1, color: theme.color.textMuted, textAlign: "center" }}>{line}</span>
              ))}
              <Row>
                <ActionButton label={t("up.discard")} onPress={() => { discard(); imageControls.current?.discard(); }} />
                <ActionButton primary label={t("up.save")} onPress={saveAll} disabled={blocked} />
              </Row>
            </>
          ) : (
            <Row>{deactivate}</Row>
          )}
        </div>
      )}

      {applied === "now" && !message && <Note>{t("up.live.appliedNow")}</Note>}
      {(applied === "restart" || awaitingExit) && !message && gameRunning && (
        <InView>
          <Note>{t(awaitingExit ? "up.live.appliedOnExit" : "up.live.appliedNext")}</Note>
          <Row>
            {awaitingExit && <ActionButton label={t("up.discard")} onPress={discard} />}
            <ActionButton primary={awaitingExit} label={t("up.restart.button")} onPress={askRestart} />
          </Row>
        </InView>
      )}
      {applied === "restarting" && <Note>{t("up.restart.doing")}</Note>}
      {detail && playing && !comparing && (
        <DuringPlay
          appid={appid}
          optiscaler={installedOptiscaler}
          fpsCounter={detail.recipe_info?.fps_counter !== false}
          fg={installedOptiscaler && install?.options.fg === "on"}
          live={live}
          onGenerating={setGenerating}
          focusCompare={compareClosed}
          onCompareFocused={() => setCompareClosed(false)}
          onCompare={() => { setCompareClosed(false); setComparing(true); }}
        />
      )}
      {detail && install && comparing && (
        <CompareView appid={appid} gameRunning={gameRunning} onClose={() => { setCompareClosed(true); setComparing(false); }} />
      )}

      </>}
      {detail && !recomp && (!standalone || appid === "12210") && (
        <FrameGenRow duo={duo} disabled={running || foreignBusy}
          onApplyOptiscaler={(fg, route, consent) => applyFrameGeneration(fg, route, undefined, consent)} optiscalerDisabled={blocked || !!standalone || !!port}
          appid={appid}
          liveAppid={game.liveAppid}
          isNonSteam={game.isNonSteam}
          gameRunning={gameRunning}
          recommendedRoutes={solution ? solution.fg_plan?.routes ?? {} : undefined}
          routes={detail.native || !selectedFgPlan || replacesFsr || port ? {} : routes}
          canConfigureModFg={installedOptiscaler}
          inputs={detail.native || gameFsrMako || port ? {} : inputs}
          optiscaler={{ fg: choice.fg ?? "off", route }}
          fgMultiplier={choice.fg_multiplier ?? install?.options.fg_multiplier ?? 2}
          installedRoute={install?.options.fg === "on" ? install.options.fg_route ?? detail.fg_plan?.route ?? detail.fg_plan?.source ?? "game" : null}
          gpu={overview.gpu}
          xemfgAvailable={overview.xemfg_available === true}
          anrSettings={detail.recipe_info?.anr_settings}
          onOptiscaler={(fg, fg_route) => changeChoice({ ...choice, fg, fg_route: fg_route ?? choice.fg_route ?? null })}
          onMultiplier={(fg_multiplier) => changeChoice({ ...choice, fg_multiplier })}
          onApplyMultiplier={(fg_multiplier) => applyFrameGeneration("on", route, fg_multiplier)}
          renderAdvanced={(restore) => detail.native ? restore && (
            <>
              <div role="separator" style={{ borderTop: `1px solid ${theme.color.hairline}`, marginTop: theme.space.md, paddingTop: theme.space.sm }} />
              <Fold label={t("up.advanced")} open={advanced} onToggle={toggleAdvanced} />
              {advanced && <ListCard>{restore}</ListCard>}
            </>
          ) : (
            <>
              <div role="separator" style={{ borderTop: `1px solid ${theme.color.hairline}`, marginTop: theme.space.md, paddingTop: theme.space.sm }} />
              <Fold label={t("up.advanced")} open={advanced} onToggle={toggleAdvanced} />
              {advanced && (
                <>
                  <ListCard>
                    {restore}
                    {detail.foreign_backup && !install && !detail.analysis.foreign && (
                      <ListRow label={t("up.foreign.restore")} disabled={foreignBusy || running || gameRunning} onPress={() => void foreignAction(restoreForeignUpscaler)} />
                    )}
                    {playing && installedOptiscaler && detail.recipe_info?.fps_counter !== false && (
                      <ListRow label={t("up.play.fpsStyle")} chevron onPress={() => void nextCounterStyle()} />
                    )}
                    {nativeVulkanAvailable && <ListRow label={t("up.vulkan.native")} caption={t("up.vulkan.native.caption")}
                      on={nativeVulkan} disabled={running || foreignBusy} onPress={() => changeChoice({ ...choice, vulkan_native: !nativeVulkan })} />}
                    {installedOptiscaler && !running && <AdvancedIni appid={appid} />}
                    <ListRow
                      label={t("up.exe")}
                      detail={detail.analysis.manual && detail.analysis.exe ? detail.analysis.exe.split("/").pop() : t("up.exe.auto")}
                      chevron
                      disabled={running}
                      onPress={() => void pickExe()}
                    />
                    {detail.analysis.manual && (
                      <ListRow label={t("up.detect.auto")} disabled={running} onPress={() => void clearExe()} />
                    )}
                    {install && !running && <ListRow label={t("up.verify")} chevron busy={verifying} onPress={() => void check()} />}
                    {install && !running && (
                      <ListRow danger label={t("up.remove")} caption={t("up.remove.caption")} onPress={() => start(() => uninstallUpscaler(appid))} />
                    )}
                  </ListCard>
                  {counterStyleFailed && <Note tone="warn">{t("up.live.failed")}</Note>}
                  {(selectedModels?.length ?? 0) > 1 && <Note>{t("up.model.help")}</Note>}
                  {blockedBuilds.map((b) => (
                    <Note key={b.id}>{t(buildBlocker(b, inputs, protonEnv) === "needsProton" ? "up.proton.needsProton" : "up.helix.needsFsr31", { name: buildLabel(b) })}</Note>
                  ))}
                  {coming.map((b) => <Note key={b.id}>{t("up.build.soonLine", { name: buildLabel(b) })}</Note>)}
                  {detail.history.length > 1 && (
                    <>
                      <Label>{t("up.history")}</Label>
                      {[...detail.history].reverse().slice(0, 5).map((entry) => {
                        const build = builds.find((b) => b.id === entry.build);
                        return (
                          <div key={`${entry.at}`} style={{ display: "flex", justifyContent: "space-between", gap: theme.space.xs, fontSize: theme.font.caption }}>
                            <span style={{ textDecoration: entry.result === "loaded" ? "line-through" : "none" }}>{build ? buildLabel(build) : entry.build}</span>
                            <span style={{ color: statusColor(entry.result) }}>{t(`up.history.${entry.result}`)}</span>
                          </div>
                        );
                      })}
                    </>
                  )}
                </>
              )}
            </>
          )}
        />
      )}

      {running && job && <JobProgress job={job} />}
      {running && <Row><ActionButton label={t("up.cancel")} onPress={async () => { await cancelUpscalersJob(); }} /></Row>}
      {message && <InView><Note tone="warn">{message}</Note></InView>}
      {!running && job?.state === "error" && !job.automatic && job.kind === "install" && RETRYABLE.has(job.error ?? "") && (
        <Row><ActionButton label={t("up.retry")} onPress={retry} /></Row>
      )}


    </Focusable>
  );
};


const StatusIcon: FC<{ status: UpscalerStatus | null }> = ({ status }) => {
  if (status === "active") return <LuCircleCheck size={17} color={theme.color.ok} />;
  if (status === "broken") return <LuTriangleAlert size={17} color={theme.color.danger} />;
  if (status === "loaded") return <LuTriangleAlert size={17} color={theme.color.warn} />;
  return <LuCircleDashed size={17} color={theme.color.textMuted} />;
};

const StatusLine: FC<{ icon?: ReactNode; title: string; sub?: string; tone?: "warn" | "danger" }> = ({ icon, title, sub, tone }) => (
  <>
    <div style={{ display: "flex", alignItems: "center", gap: theme.space.sm }}>
      {icon && <span style={{ display: "inline-flex", flexShrink: 0 }}>{icon}</span>}
      <span style={{ fontWeight: 700, fontSize: theme.font.body + 1, color: theme.color.textPrimary }}>{title}</span>
    </div>
    {sub && (
      <span style={{
        fontSize: theme.font.caption + 1, lineHeight: 1.35,
        color: tone === "danger" ? theme.color.danger : tone === "warn" ? theme.color.warn : theme.color.textMuted,
      }}>{sub}</span>
    )}
  </>
);

/** Brings a just-shown result into view: saving reloads the page and leaves it scrolled to the top. */
const InView: FC<{ children: ReactNode }> = ({ children }) => {
  const box = useRef<HTMLDivElement | null>(null);
  useEffect(() => {
    const timer = window.setTimeout(() => box.current?.scrollIntoView?.({ block: "nearest", behavior: "smooth" }), 250);
    return () => window.clearTimeout(timer);
  }, []);
  return <div ref={box} style={{ display: "flex", flexDirection: "column", gap: theme.space.xs }}>{children}</div>;
};

type QualityControl = { mode: "panel" } | { mode: "locked"; input: string } | { mode: "game" };

/** Who sets the render size: Panel through OptiScaler, nobody yet because the game uses its own FSR, or the game. */
function qualityControl(detail: GameDetail | null, solution: { quality: { owner: string }; recommended_input?: string | null } | null | undefined,
  sameBuild: boolean): QualityControl {
  if (solution?.quality.owner === "game") return { mode: "game" };
  const inputs = detail?.analysis.inputs ?? {};
  const asking = ["dlss", "xess"].filter((kind) => (inputs as Record<string, unknown>)[kind]);
  const check = sameBuild ? detail?.install?.quality_check : null;
  if (check?.result === "respected") return { mode: "panel" };
  const onlyOwnFsr = !asking.length && ["fsr31", "fsr2"].some((kind) => (inputs as Record<string, unknown>)[kind]);
  if (onlyOwnFsr) return { mode: "game" };
  if (check?.result === "ignored") {
    const preferred = solution?.recommended_input && asking.includes(solution.recommended_input) ? solution.recommended_input : asking.includes("xess") ? "xess" : "dlss";
    return { mode: "locked", input: INPUT_NAMES[preferred] };
  }
  return { mode: "panel" };
}
