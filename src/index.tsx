import { createGroupsClient } from "./groups/groupsClient";
import type { SteamGlobals } from "./groups/steamFacts";
import { cleanerForceSession } from "./cleaner/forceSession";
import { artworkImages, artworkGameTitle } from "./themes/artworkImages";
import { listInstalledGames, listLibraryGames } from "./launch/steamApi";
import { artworkAccess, configureArtworkHost, startArtworkHydration, registerArtworkEditor, getGeneralArtwork, getCustomArtwork, saveArtwork, vidaArtwork } from "./themes/artworkClient";
import { openGameArtworkEditor } from "./components/GameArtworkEditor";
import { getDuoArtwork, getThemeArtwork, setDuoArtwork, setThemeArtwork } from "./api";
import { ErrorBoundary, findSP, staticClasses } from "@decky/ui";
import { definePlugin, openFilePicker, toaster } from "@decky/api";
import { FC, useLayoutEffect, useRef } from "react";
import { LuSlidersVertical } from "react-icons/lu";

import {
  acknowledgeThemeActivation,
  acknowledgeThemeInstallRollback,
  beginThemeActivation,
  cancelConnectLink,
  checkConnectLink,
  checkThemeChannels,
  reviewThemeAccess,
  checkThemeEarly,
  getConnectAccess,
  prepareChannelThemeInstall,
  setThemeChannel,
  startConnectLink,
  unlinkConnect,
  earlyThemeArchiveFolder,
  checkThemeReleases,
  acknowledgeThemeClassMapReload,
  commitThemeInstall,
  discardThemeExtensionReceipt,
  getThemeInstallRecoveries,
  getThemeActivationRecovery,
  listThemeExtensions,
  getThemeHealth,
  getThemeDeviceProfileKey,
  setAsideThemeLeftovers,
  restoreThemeCleanup,
  acknowledgeThemeCleanupUndo,
  loadThemeExtension,
  getThemeStorage,
  getThemeGroups,
  setThemeGroups,
  getTabMasterTabs,
  setThemeStorage,
  forceCloseGame,
  pauseThemeGame,
  resumeThemeGame,
  holdThemeGames,
  getSteamClassMap,
  getThemeClassMapReload,
  getThemeHltb,
  getThemeProtonDb,
  prepareEarlyThemeInstall,
  prepareRemoteThemeInstall,
  productAnalyticsEnabled,
  recordProductEvents,
  recordSteamClassBridge,
  recordThemeFailure,
  recordUiEvent,
  freezeLostCopies,
  rollbackThemeInstall,
  settleThemeActivation,
} from "./api";
import { I18nProvider, translate } from "./i18n";
import { openThemeHealthModal } from "./components/ThemeHealth";
import { watchQamCover } from "./themes/qamCoverWatch";
import { ControlCenter } from "./components/ControlCenter";
import { keepTitleBarSolid } from "./components/solidTitleBar";
import { ReportingBoundary } from "./components/ReportingBoundary";
import { recordUiDiagnostic, startFrontendErrorReporting } from "./system/uiDiagnostics";
import { setStaleBackendSink } from "./system/staleBackend";
import { reloadDeckyAfterClosingMenus } from "./system/reloadDecky";
import { recordUiEvent as queueUiEvent, setUiEventSink } from "./system/uiEvents";
import { startProductAnalytics, trackProductEvent } from "./system/productAnalytics";
import { watchThemeLayout } from "./themes/themeSurfaceReport";
import { startSteamPerformanceOwnership } from "./steam/performanceOwnership";
import { startSteamTdpSync } from "./steam/tdpSync";
import { startFpsLimit } from "./power/fpsLimit";
import { startGameWatcher } from "./tdp/gameWatcher";
import { startAccessoryArtWatcher } from "./accessories/gameArt";
import { startAccessorySteamEvents } from "./accessories/steamEvents";
import { closeAccessoryEditor } from "./accessories/editorRoute";
import { startCollectionsHeal } from "./steam/healCollections";
import { resumeGeInstall } from "./upscalers/jobRunner";
import { resumePendingInstalls, setWindowsProbe, stopPendingInstalls } from "./upscalers/pendingInstall";
import { windowsState } from "./upscalers/windowsVersion";
import { startAutoRepair } from "./upscalers/autoRepair";
import { refreshLosslessLaunch } from "./upscalers/losslessSwitch";
import { startEcoAmbient } from "./system/ecoAmbient";
import { startValueToast, refreshValueToast } from "./system/valueToast";
import { hydratePrefs, onPrefsHealed, prefsHydrated, readString, writeString } from "./system/pdcStorage";
import { reloadLayout } from "./customize/store";
import { hydrateModules } from "./customize/modules";
import { installGameContextMenu } from "./launch/gameContextMenu";
import { startPluginListLocalizer } from "./pluginListLocalizer";
import { startKioskSteamBridgeWhenSupported } from "./kiosk/steamBridge";
import {
  shutdownUiActivity,
  startQamDocumentActivity,
  startSteamOverlayActivity,
} from "./system/uiActivity";
import { StandardDeckyContent } from "./components/StandardDeckyContent";
import { configureDeckyCssLoaderHost } from "./themes/deckyCssLoaderHost";
import { configurePanelThemeInstallHost, onThemePackagesChanged } from "./themes/panelThemeInstallHost";
import { configurePanelThemeActivationJournalHost } from "./themes/panelThemeActivationJournal";
import { subscribeThemeRefreshMoments } from "./themes/runtime/refreshMoments";
import { detectBundler, getSteamClassBridge, isClassMapData } from "./themes/classTranslation/bridge";
import { configureClassMapReloadHost } from "./themes/classTranslation/reload";
import { startThemesRuntime } from "./themes/runtime/start";
import { themesClientOptionsWriter } from "./themes/runtime/themeOptions";
import { ambientThemeChannel, startAmbient } from "./ambient";
import { coverBadgeFor, startUpscalerOverlays, subscribeCoverBadges } from "./upscalers/overlays";
import { adoptStaleActivePlugin } from "./deckyInternal";
import { createGameSessionPort } from "./platform/gameSessions";
import { startHud } from "./hud";
import { createPowerPort } from "./platform/power";
import { parseSectionHandoffs } from "./themes/sectionOwnership";
import {
  configureEarlyArchivePicker,
  configureSectionHandoffStore,
  configureThemeFailureReporter,
  configureCssLoaderSlowMutationReporter,
  slowMutationBucket,
  createProductionThemesDependencies,
} from "./themes/themesClient";
import { configureThemeEarlyCheckHost, configureThemePublicationCheckHost } from "./themes/remotePublicationClient";
import { configureThemeChannelsHost } from "./themes/themeChannels";
import { configureThemeInteractionJournal } from "./themes/themeInteractionJournal";
import { configureThemeHealthHost } from "./themes/themeCleanupHost";
import { getThemesClient } from "./themes/useThemes";
import { configureThemeExtensionRpcHost } from "./themes/themeExtensionClient";
import { createThemeStorage } from "./themes/runtime/themeStorage";
import { createThemeGamesAccess } from "./themes/runtime/gamesAccess";
import { createThemeUsage } from "./themes/runtime/themeUsage";
import { themeActionsChannel } from "./themes/runtime/themeActions";
import { startPluginQamRuntime } from "./qam/pluginRuntime";
import { getQamDocument, onQamDocument } from "./qamDocument";

// Steam's public beta stopped exposing the module @decky/ui reads these classes from.
const PluginTitle: FC = () => {
  const title = useRef<HTMLDivElement>(null);
  useLayoutEffect(() => {
    // A theme switched later repaints the menu: the bar follows it.
    return keepTitleBarSolid(title.current, staticClasses?.Title);
  }, []);
  return <div ref={title} data-pdc-title="" className={staticClasses?.Title}>{translate("app.title")}</div>;
};

const ControlCenterContent: FC = () => (
  <ErrorBoundary>
    <ReportingBoundary where="control-center">
      <ControlCenter />
    </ReportingBoundary>
  </ErrorBoundary>
);

const StandardPluginContent: FC<{
  lifecycle: AbortSignal;
}> = ({ lifecycle }) => (
  <I18nProvider>
    <StandardDeckyContent lifecycle={lifecycle}>
      <ControlCenterContent />
    </StandardDeckyContent>
  </I18nProvider>
);

// The heal runs as the plugin starts, before the backend has opened its journal.
function recordUntilJournalOpen(area: string, action: string, detail: string, attempt = 0): void {
  const retry = () => {
    if (attempt < 20) setTimeout(() => recordUntilJournalOpen(area, action, detail, attempt + 1), 3_000);
  };
  recordUiEvent(area, action, detail, true).then((recorded) => (recorded ? undefined : retry()), retry);
}

// Decky's findSP follows the active navigation context, which Steam Input replaces with its own.
function themeDocument(): Document | null {
  try {
    const focused = findSP();
    if (focused && !focused.closed) return focused.document;
  } catch { /* The navigation tree can disappear before the Big Picture window. */ }
  const { SteamUIStore } = globalThis as {
    SteamUIStore?: { WindowStore?: { GamepadUIMainWindowInstance?: { BrowserWindow?: Window } } };
  };
  const main = SteamUIStore?.WindowStore?.GamepadUIMainWindowInstance?.BrowserWindow;
  return main && !main.closed ? main.document : null;
}

export default definePlugin(() => {
  cleanerForceSession.acknowledged = false;
  void freezeLostCopies().catch(() => undefined);
  const deckyHost = window;
  const releaseCssLoaderHost = configureDeckyCssLoaderHost(deckyHost);
  const releaseThemeInstallHost = configurePanelThemeInstallHost({
    prepareRemote: prepareRemoteThemeInstall,
    prepareEarly: prepareEarlyThemeInstall,
    prepareChannel: prepareChannelThemeInstall,
    commit: commitThemeInstall,
    discard: discardThemeExtensionReceipt,
    rollback: rollbackThemeInstall,
    recoveries: getThemeInstallRecoveries,
    acknowledge: acknowledgeThemeInstallRollback,
  });
  const releaseClassMapReloadHost = configureClassMapReloadHost({
    pending: () => getThemeClassMapReload(detectBundler(globalThis)),
    acknowledge: acknowledgeThemeClassMapReload,
  });
  const releaseThemeActivationJournalHost = configurePanelThemeActivationJournalHost({
    begin: beginThemeActivation,
    pending: getThemeActivationRecovery,
    settle: settleThemeActivation,
    acknowledge: acknowledgeThemeActivation,
  });
  const releaseThemePublicationHost = configureThemePublicationCheckHost(checkThemeReleases);
  const releaseThemeEarlyHost = configureThemeEarlyCheckHost(checkThemeEarly);
  const releaseThemeChannelsHost = configureThemeChannelsHost({
    check: checkThemeChannels,
    review: reviewThemeAccess,
    choose: setThemeChannel,
    access: getConnectAccess,
    startLink: startConnectLink,
    checkLink: checkConnectLink,
    cancelLink: cancelConnectLink,
    unlink: unlinkConnect,
  });
  const releaseEarlyArchivePicker = configureEarlyArchivePicker(async () => {
    try {
      const picked = await openFilePicker(0 /* FileSelectionType.FILE */, await earlyThemeArchiveFolder(), true, true, undefined, ["zip"]);
      return picked.realpath || picked.path || null;
    } catch {
      return null;
    }
  });
  const releaseThemeHealthHost = configureThemeHealthHost({
    health: getThemeHealth,
    setAside: setAsideThemeLeftovers,
    restore: restoreThemeCleanup,
    acknowledgeRestore: acknowledgeThemeCleanupUndo,
  });
  const releaseThemeExtensionHost = configureThemeExtensionRpcHost({
    list: listThemeExtensions,
    load: loadThemeExtension,
  });
  const releaseThemeFailureReporter = configureThemeFailureReporter(
    ({ operation, code, message }) => recordThemeFailure(operation, code, message),
  );
  const releaseSlowMutationReporter = configureCssLoaderSlowMutationReporter(
    ({ method, elapsedMs, settled }, consent) => recordUiDiagnostic(
      "themes",
      `css_loader_${method}_${settled}_${slowMutationBucket(elapsedMs)}`,
      "", consent,
    ),
  );
  const releaseSectionHandoffStore = configureSectionHandoffStore({
    read: () => parseSectionHandoffs(readString("pdc:themeSectionHandoffs")),
    write: (handoffs) => writeString("pdc:themeSectionHandoffs", JSON.stringify(handoffs)),
  });
  const stopThemeInteractionJournal = configureThemeInteractionJournal(() => {
    try {
      const main = themeDocument();
      if (main) return [{ doc: main, surface: "main" }];
    } catch {}
    return [];
  }, recordUiEvent, onQamDocument);
  const themesClient = getThemesClient(createProductionThemesDependencies());
  let qamRuntime: ReturnType<typeof startPluginQamRuntime> | null = null;
  let dismounted = false;
  let hydrationRetry: number | undefined;
  const hydrationRetryDelays = [500, 1500, 5000];
  const cancelHydrationRetry = () => {
    if (hydrationRetry === undefined) return;
    window.clearTimeout(hydrationRetry);
    hydrationRetry = undefined;
  };
  // A cached layout composes the QAM from load: waiting for the backend leaves Steam's first
  // render with only native tabs until something re-renders it. Hydration then refreshes it.
  const startHydratedQam = () => {
    if (dismounted || qamRuntime) return;
    if (!prefsHydrated() && readString("pdc:qamLayout") === null) return;
    cancelHydrationRetry();
    qamRuntime = startPluginQamRuntime(deckyHost);
  };
  const hydrateQam = () => {
    void hydratePrefs().then(() => {
      if (dismounted) return;
      startHydratedQam();
      if (prefsHydrated()) return;
      const delay = hydrationRetryDelays.shift();
      if (delay === undefined) return;
      hydrationRetry = window.setTimeout(() => {
        hydrationRetry = undefined;
        hydrateQam();
      }, delay);
    });
  };
  const stopPrefsHealed = onPrefsHealed(() => {
    refreshValueToast();
    reloadLayout();
    queueMicrotask(() => {
      if (dismounted) return;
      if (qamRuntime) qamRuntime.refresh();
      else startHydratedQam();
    });
  });
  startHydratedQam();
  hydrateQam();
  hydrateModules();

  const stopFrontendErrorReporting = startFrontendErrorReporting(window);
  setUiEventSink((area, action, detail, ok) => recordUiEvent(area, action, detail, ok));
  const stopAnalytics = startProductAnalytics(productAnalyticsEnabled, recordProductEvents);
  setStaleBackendSink((detail) => {
    recordUiDiagnostic("themes", "backend_outdated", detail);
    toaster.toast({
      title: translate("backend.outdated.title"),
      body: translate("backend.outdated.body"),
      onClick: reloadDeckyAfterClosingMenus,
    });
  });
  const stopGameWatcher = startGameWatcher();
  const stopAccessoryArtWatcher = startAccessoryArtWatcher();
  const stopAccessorySteamEvents = startAccessorySteamEvents();
  const stopCollectionsHeal = startCollectionsHeal(
    () => (globalThis as { collectionStore?: object }).collectionStore,
    (healed) => recordUntilJournalOpen("steam", "collections_heal", JSON.stringify({ healed })),
  );
  void resumeGeInstall();
  setWindowsProbe(windowsState);
  resumePendingInstalls();
  const stopSteamPerformanceOwnership = startSteamPerformanceOwnership();
  const stopSteamTdpSync = startSteamTdpSync();
  const stopFpsLimit = startFpsLimit();
  const stopSteamOverlayActivity = startSteamOverlayActivity();
  const stopQamDocumentActivity = startQamDocumentActivity();
  const stopEcoAmbient = startEcoAmbient();
  const stopValueToast = startValueToast();
  const stopContextMenu = installGameContextMenu();
  const stopListLocalizer = startPluginListLocalizer();
  const stopKioskSteamBridge = startKioskSteamBridgeWhenSupported();
  const stopQamCoverWatch = watchQamCover(() => toaster.toast({
    title: translate("themes.health.covered.title"),
    body: translate("themes.health.covered.body"),
    onClick: () => openThemeHealthModal(),
  }));
  const standardLifecycle = new AbortController();
  startAutoRepair(standardLifecycle.signal);
  void refreshLosslessLaunch(standardLifecycle.signal);
  const releaseArtworkHost = configureArtworkHost({ read: getDuoArtwork, write: setDuoArtwork });
  const releaseVidaArtworkHost = vidaArtwork.configureHost({
    read: () => getThemeArtwork("vida"),
    write: (appId, value) => setThemeArtwork("vida", appId, value),
  });
  const releaseArtworkEditor = registerArtworkEditor(openGameArtworkEditor);
  const stopArtworkHydration = startArtworkHydration();
  const themeGroups = createGroupsClient({ read: getThemeGroups, write: setThemeGroups, tabMaster: getTabMasterTabs }, globalThis as SteamGlobals, { doc: document });
  const layout = watchThemeLayout(themeDocument, (code, data) => {
    queueUiEvent("themes", code, data, code !== "theme_viewport_gap" && code !== "theme_native_page_covered");
    trackProductEvent("health_signal", code);
  });
  const stopThemesRuntime = startThemesRuntime({
    log: code => {
      if (code === "extension_mount_failed" || code === "extension_load_failed" || code === "extension_evaluation_failed") {
        queueUiEvent("themes", code, {}, false);
        trackProductEvent("health_signal", code.replace("extension_", "theme_"));
      }
      if (!code.startsWith("duo_")) return console.warn(`[themes:${code}]`);
      if (code === "duo_window_missing" || code === "duo_window_restored" || code === "duo_loader_unavailable") {
        trackProductEvent("health_signal", code);
      }
      const ok = code.endsWith("_clear") || code === "duo_loader_ready" || code === "duo_loader_retry"
        || code === "duo_window_restored";
      void recordUiEvent("themes", code, "", ok).catch(() => {});
    },
    loadClassMap: async () => {
      const data = await getSteamClassMap();
      return isClassMapData(data) ? data : null;
    },
    device: { getProfileKey: getThemeDeviceProfileKey },
    artwork: {
      duo: {
        ...artworkAccess,
        editor: {
          getGeneral: getGeneralArtwork,
          getCustom: getCustomArtwork,
          save: saveArtwork,
          images: artworkImages,
          title: artworkGameTitle,
          games: () => listInstalledGames().map(game => ({ appId: game.liveAppid, name: game.name })),
        },
      },
      // Vida draws its own editor: its `edit` stays a no-op returning false (no Panel editor is registered for it).
      vida: {
        ...vidaArtwork.access,
        editor: {
          getGeneral: vidaArtwork.getGeneral,
          getCustom: vidaArtwork.getCustom,
          save: vidaArtwork.save,
          images: artworkImages,
          title: artworkGameTitle,
          games: listLibraryGames,
        },
      },
    },
    options: themesClientOptionsWriter(themesClient),
    retireTheme: (cssLoaderName, keep) => themesClient.retireRuntimeTheme(cssLoaderName, keep),
    client: themesClient,
    getSteamDocument: themeDocument,
    getQamDocument,
    subscribeQamDocument: onQamDocument,
    ambient: ambientThemeChannel,
    storage: createThemeStorage({ get: getThemeStorage, set: setThemeStorage }),
    usage: createThemeUsage(),
    games: createThemeGamesAccess({ forceClose: forceCloseGame, pause: pauseThemeGame, resume: resumeThemeGame, hold: holdThemeGames, howLongToBeat: getThemeHltb, protonDb: getThemeProtonDb, upscalerBadge: coverBadgeFor, subscribeUpscalerBadges: subscribeCoverBadges }),
    subscribePackageChanges: onThemePackagesChanged,
    subscribeRefreshMoments: listener => subscribeThemeRefreshMoments(() => {
      layout.schedule();
      listener();
    }),
    groups: themeGroups,
    actions: themeActionsChannel,
  });
  const reportClassBridge = () => {
    const bridge = getSteamClassBridge();
    const report = bridge?.diagnostics();
    if (!bridge || !report) return;
    const coverage = bridge.coverage(findSP()?.document);
    void recordSteamClassBridge({ ...report, ...(coverage ? { classesSeen: coverage.seen, classesKnown: coverage.known, coversSteam: coverage.covers } : {}) }).catch(() => undefined);
  };
  reportClassBridge();
  const classBridgeReportTimer = setTimeout(() => {
    layout.schedule();
    reportClassBridge();
  }, 15_000);
  const stopUpscalerOverlays = startUpscalerOverlays();
  const stopAmbient = startAmbient({
    gameSessions: createGameSessionPort(),
    power: createPowerPort(),
    notify: (title, body) => toaster.toast({ title, body }),
    translate,
    recordEvent: (action, detail) => queueUiEvent("ambient", action, detail),
    backgroundHealth: code => {
      queueUiEvent("ambient", code, {}, code === "ambient_host_recovered");
      trackProductEvent("health_signal", code);
    },
  });
  const stopHud = startHud({ gameSessions: createGameSessionPort() });

  const content = (
    <StandardPluginContent
      lifecycle={standardLifecycle.signal}
    />
  );
  const stopAdoptingActivePlugin = adoptStaleActivePlugin("Panel de Control", content);

  return {
    name: "Panel de Control",
    titleView: <PluginTitle />,
    content,
    icon: <LuSlidersVertical />,
    onDismount() {
      dismounted = true;
      stopPendingInstalls();
      stopAdoptingActivePlugin();
      cancelHydrationRetry();
      standardLifecycle.abort();
      qamRuntime?.dispose();
      stopPrefsHealed();
      stopQamDocumentActivity();
      stopSteamOverlayActivity();
      shutdownUiActivity();
      stopSteamPerformanceOwnership();
      stopSteamTdpSync();
      stopFpsLimit();
      stopGameWatcher();
      stopAccessoryArtWatcher();
      stopAccessorySteamEvents();
      closeAccessoryEditor();
      stopFrontendErrorReporting();
      setStaleBackendSink(null);
      setUiEventSink(null);
      stopAnalytics();
      stopEcoAmbient();
      stopValueToast();
      stopContextMenu();
      stopListLocalizer();
      stopKioskSteamBridge();
      stopThemesRuntime();
      layout.stop();
      themeGroups.stop();
      stopCollectionsHeal();
      stopAmbient();
      stopUpscalerOverlays();
      void stopHud();
      stopArtworkHydration();
      releaseArtworkEditor();
      releaseArtworkHost();
      releaseVidaArtworkHost();
      stopQamCoverWatch();
      stopThemeInteractionJournal();
      releaseThemeInstallHost();
      releaseClassMapReloadHost();
      clearTimeout(classBridgeReportTimer);
      releaseThemeActivationJournalHost();
      releaseThemePublicationHost();
      releaseThemeEarlyHost();
      releaseThemeChannelsHost();
      releaseEarlyArchivePicker();
      releaseThemeHealthHost();
      releaseThemeExtensionHost();
      releaseThemeFailureReporter();
      releaseSlowMutationReporter();
      releaseSectionHandoffStore();
      releaseCssLoaderHost();
    },
  };
});
