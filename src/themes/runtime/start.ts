import { detectBundler, installSteamClassBridge, type ClassMapData } from "../classTranslation/bridge";
import type { ThemeGroupsAccess } from "../../groups/groupsClient";
import type { ThemeArtworkAccess, ThemeArtworkStore } from "../artwork";
import type { CssLoaderSnapshot } from "../cssLoaderTypes";
import { createThemeExtensionClient } from "../themeExtensionClient";
import {
  ThemeExtensionRuntimeHost,
  type AmbientChannelProvider,
  type ThemeExtensionDeviceAccess,
  type ThemeExtensionExport,
  type ThemeExtensionQamAccess,
} from "./extensionHost";
import {
  createThemeLibraryAccess,
  type ThemeExtensionLibraryAccess,
} from "./libraryAccess";
import {
  createThemeNavigationAccess,
  type ThemeExtensionNavigationAccess,
} from "./navigationAccess";
import type { ThemeStorageProvider } from "./themeStorage";
import type { ThemeExtensionGamesAccess } from "./gamesAccess";
import type { ThemeUsageProvider } from "./themeUsage";
import type { ThemeActionsProvider } from "./themeActions";
import type { ThemeOptionsWriter } from "./themeOptions";

interface RuntimeManagerLike {
  reconcile(snapshot: CssLoaderSnapshot, runtimeInstallHold?: string): void;
  refreshDescriptors?(): Promise<void>;
  hasRuntimes?(): boolean;
  dispose(): void;
}

export interface SteamRuntimeBridge {
  reconcile(snapshot: CssLoaderSnapshot, runtimeInstallHold?: string): boolean;
  refreshDescriptors(): void;
  hasRuntimes(): boolean;
  dispose(): void;
}

// CSS Loader never announces option changes; one moment's burst of signals becomes a single read.
const REFRESH_MOMENT_SETTLE_MS = 250;
const CLASS_MAP_TIMEOUT_MS = 5000;

function nodeTouchesCssLoaderStyle(node: Node): boolean {
  if (node.nodeType === node.ELEMENT_NODE) {
    const element = node as Element;
    return element.matches?.("style.css-loader-style")
      || Boolean(element.querySelector?.("style.css-loader-style"));
  }
  return Boolean(node.parentElement?.closest("style.css-loader-style"));
}

function watchCssLoaderStyles(doc: Document, onChange: () => void): () => void {
  const Observer = doc.defaultView?.MutationObserver;
  if (!Observer || !doc.head) return () => {};
  let stopped = false;
  const observer = new Observer((records) => {
    if (
      stopped
      || !records.some((record) => (
        nodeTouchesCssLoaderStyle(record.target)
        || [...record.addedNodes].some(nodeTouchesCssLoaderStyle)
        || [...record.removedNodes].some(nodeTouchesCssLoaderStyle)
      ))
    ) return;
    onChange();
  });
  try {
    observer.observe(doc.head, {
      attributes: true,
      attributeFilter: ["class", "disabled"],
      characterData: true,
      childList: true,
      subtree: true,
    });
  } catch {
    observer.disconnect();
    return () => {};
  }
  return () => {
    stopped = true;
    observer.disconnect();
  };
}

function extensionInventoryFingerprint(snapshot: CssLoaderSnapshot): string {
  if (snapshot.status !== "ready") return snapshot.status;
  return JSON.stringify(snapshot.themes
    .map((theme) => [theme.name, theme.version] as const)
    .sort(([left], [right]) => left.localeCompare(right, "en")));
}

export function createSteamRuntimeBridge(
  getSteamDocument: () => Document | null,
  createManager: (doc: Document) => RuntimeManagerLike = (doc) => new ThemeExtensionRuntimeHost({
    client: createThemeExtensionClient(),
    doc,
  }),
  onCssLoaderStylesChanged?: () => void,
): SteamRuntimeBridge {
  let currentDocument: Document | null = null;
  let manager: RuntimeManagerLike | null = null;
  let stopStyleWatch: (() => void) | null = null;
  let inventoryFingerprint: string | null = null;

  const release = () => {
    stopStyleWatch?.();
    stopStyleWatch = null;
    manager?.dispose();
    manager = null;
    currentDocument = null;
    inventoryFingerprint = null;
  };

  return {
    reconcile(snapshot, runtimeInstallHold) {
      let nextDocument: Document | null = null;
      try {
        nextDocument = getSteamDocument();
      } catch {
        release();
        return false;
      }
      if (nextDocument !== currentDocument) {
        release();
        currentDocument = nextDocument;
        if (nextDocument) {
          try {
            manager = createManager(nextDocument);
            if (onCssLoaderStylesChanged) {
              stopStyleWatch = watchCssLoaderStyles(nextDocument, onCssLoaderStylesChanged);
            }
          } catch {
            currentDocument = null;
            manager = null;
          }
        }
      }
      const nextInventoryFingerprint = extensionInventoryFingerprint(snapshot);
      const inventoryChanged = inventoryFingerprint !== null
        && inventoryFingerprint !== nextInventoryFingerprint;
      inventoryFingerprint = nextInventoryFingerprint;
      if (runtimeInstallHold === undefined) manager?.reconcile(snapshot);
      else manager?.reconcile(snapshot, runtimeInstallHold);
      if (inventoryChanged) void manager?.refreshDescriptors?.();
      return manager !== null;
    },
    refreshDescriptors() {
      void manager?.refreshDescriptors?.();
    },
    hasRuntimes: () => manager?.hasRuntimes?.() ?? false,
    dispose: release,
  };
}

interface ThemesRuntimeClient {
  getSnapshot(): { snapshot: CssLoaderSnapshot; runtimeInstallHold?: string | null };
  subscribe(listener: () => void, refreshIntervalMs?: number): () => void;
  refresh(): Promise<void>;
}

interface ThemesRuntimeOptions {
  artwork?: Readonly<Partial<Record<ThemeArtworkStore, ThemeArtworkAccess>>>;
  /** Writes for `context.options`; omitted where Panel cannot write CSS Loader options (Windows). */
  options?: ThemeOptionsWriter;
  client: ThemesRuntimeClient;
  getSteamDocument(): Document | null;
  getQamDocument?(): Document | null;
  subscribeQamDocument?(listener: (doc: Document) => void): () => void;
  // A reinstall can replace a theme's extension without changing its name or version, which is
  // all the CSS Loader inventory carries.
  subscribePackageChanges?(listener: () => void): () => void;
  /** Moments a theme option has likely just changed (QAM closed, keyboard opened); each rereads CSS Loader once. */
  subscribeRefreshMoments?(listener: () => void): () => void;
  library?: Readonly<ThemeExtensionLibraryAccess>;
  navigation?: Readonly<ThemeExtensionNavigationAccess>;
  ambient?: AmbientChannelProvider;
  storage?: ThemeStorageProvider;
  games?: Readonly<ThemeExtensionGamesAccess>;
  usage?: ThemeUsageProvider;
  device?: Readonly<ThemeExtensionDeviceAccess>;
  groups?: Readonly<ThemeGroupsAccess>;
  actions?: ThemeActionsProvider;
  /** Turns a theme off in CSS Loader; omitted where Panel cannot (Windows). */
  retireTheme?(cssLoaderName: string, keep: string): Promise<boolean>;
  /**
   * Installs the Steam class bridge before any theme runtime is evaluated (runtimes compute selectors when they
   * load). Windows installs its own bridge and omits this.
   */
  loadClassMap?(): Promise<ClassMapData | null>;
  evaluate?(source: string): ThemeExtensionExport;
  log?(code: string): void;
  createManager?(
    doc: Document,
    qam?: Readonly<ThemeExtensionQamAccess>,
    library?: Readonly<ThemeExtensionLibraryAccess>,
    navigation?: Readonly<ThemeExtensionNavigationAccess>,
  ): RuntimeManagerLike;
}

export function startThemesRuntime({
  artwork,
  options,
  client,
  getSteamDocument,
  getQamDocument,
  subscribeQamDocument,
  subscribePackageChanges,
  subscribeRefreshMoments,
  library = createThemeLibraryAccess(),
  navigation = createThemeNavigationAccess(),
  evaluate,
  log,
  createManager,
  ambient,
  storage,
  games,
  usage,
  device,
  groups,
  actions,
  retireTheme,
  loadClassMap,
}: ThemesRuntimeOptions): () => void {
  let releaseClassBridge: () => void = () => {};
  let classBridgeReady = !loadClassMap;
  const qam = getQamDocument && subscribeQamDocument
    ? Object.freeze({
      getDocument: getQamDocument,
      subscribe: subscribeQamDocument,
    })
    : undefined;
  const bridge = createSteamRuntimeBridge(
    getSteamDocument,
    (doc) => createManager?.(doc, qam, library, navigation) ?? new ThemeExtensionRuntimeHost({
      client: createThemeExtensionClient(),
      doc,
      qam,
      library,
      artwork,
      options,
      navigation,
      ambient,
      storage,
      games,
      usage,
      device,
      groups,
      actions,
      retireTheme,
      evaluate,
      log,
    }),
    () => { void client.refresh(); },
  );
  let duoEnabled = false;
  let windowRetry: ReturnType<typeof setTimeout> | undefined;
  let windowAttempts = 0;
  let retry: ReturnType<typeof setTimeout> | undefined;
  let deadline: ReturnType<typeof setTimeout> | undefined;
  const clearRetry = () => {
    clearTimeout(retry);
    clearTimeout(deadline);
    retry = deadline = undefined;
  };
  const reconcile = () => {
    if (!classBridgeReady) return;
    const { snapshot, runtimeInstallHold } = client.getSnapshot();
    // Closing Quick Access triggers a fresh read. A failed read is not a request to unload Duo.
    if (duoEnabled && !runtimeInstallHold && bridge.hasRuntimes() && snapshot.status === "error"
      && (snapshot.error?.code === "transport" || snapshot.error?.code === "timeout")) {
      if (deadline === undefined) {
        log?.("duo_loader_retry");
        retry = setTimeout(() => { void client.refresh().catch(() => {}); }, REFRESH_MOMENT_SETTLE_MS);
        deadline = setTimeout(() => {
          duoEnabled = false;
          reconcile();
        }, 2000);
      }
      return;
    }
    if (deadline !== undefined) {
      clearRetry();
      log?.(snapshot.status === "ready" ? "duo_loader_ready" : "duo_loader_unavailable");
    }
    duoEnabled = snapshot.status === "ready" && snapshot.themes.some(t => t.enabled && t.name === "Hooandee Duo");
    const connected = bridge.reconcile(snapshot, runtimeInstallHold ?? undefined);
    if (connected || !duoEnabled || runtimeInstallHold) {
      if (connected && duoEnabled && windowAttempts) log?.("duo_window_restored");
      clearTimeout(windowRetry);
      windowRetry = undefined;
      windowAttempts = 0;
    } else if (windowRetry === undefined) {
      if (!windowAttempts) log?.("duo_window_missing");
      const delay = REFRESH_MOMENT_SETTLE_MS * 2 ** Math.min(windowAttempts, 3);
      windowAttempts++;
      windowRetry = setTimeout(() => {
        windowRetry = undefined;
        reconcile();
      }, delay);
    }
  };
  const unsubscribe = client.subscribe(reconcile, 30_000);
  const stopPackageWatch = subscribePackageChanges?.(() => bridge.refreshDescriptors());
  let stopped = false;
  let momentTimer: ReturnType<typeof setTimeout> | undefined;
  let classMapTimer: ReturnType<typeof setTimeout> | undefined;
  const stopMoments = subscribeRefreshMoments?.(() => {
    if (stopped || momentTimer !== undefined || !bridge.hasRuntimes()) return;
    momentTimer = setTimeout(() => {
      momentTimer = undefined;
      if (!stopped) void client.refresh();
    }, REFRESH_MOMENT_SETTLE_MS);
  });
  if (loadClassMap) {
    let settled = false;
    const settle = (data: ClassMapData | null) => {
      if (stopped || settled) return;
      settled = true;
      if (classMapTimer !== undefined) clearTimeout(classMapTimer);
      releaseClassBridge = installSteamClassBridge(globalThis, data);
      classBridgeReady = true;
      reconcile();
    };
    if (detectBundler(globalThis) === "webpack") settle(null);
    else {
      classMapTimer = setTimeout(() => settle(null), CLASS_MAP_TIMEOUT_MS);
      void loadClassMap().then(settle, () => settle(null));
    }
  }
  reconcile();

  return () => {
    if (stopped) return;
    stopped = true;
    clearRetry();
    clearTimeout(windowRetry);
    unsubscribe();
    stopPackageWatch?.();
    stopMoments?.();
    if (momentTimer !== undefined) clearTimeout(momentTimer);
    if (classMapTimer !== undefined) clearTimeout(classMapTimer);
    bridge.dispose();
    releaseClassBridge();
  };
}
