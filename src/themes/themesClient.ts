import { beginThemeObservation, type ThemeInstallCheckpoint } from "./themeInteractionJournal";
import { analyticsConsent, trackProductEvent, type Consent } from "../system/productAnalytics";
import { ThemeActivationError, ThemeActivator } from "./activation";
import {
  CssLoaderAdapter,
  CssLoaderOperationError,
  type CssLoaderReadySnapshot,
  type CssLoaderSlowMutation,
} from "./cssLoaderAdapter";
import type { CssLoaderSnapshot } from "./cssLoaderTypes";
import { createClassMapReload, type ClassMapReload } from "./classTranslation/reload";
import { createDeckyCssLoaderHost } from "./deckyCssLoaderHost";
import { createPanelThemeInstaller } from "./panelThemeInstallHost";
import { createPanelThemeActivationJournal } from "./panelThemeActivationJournal";
import { createThemeCleanupHost } from "./themeCleanupHost";
import { ThemeInstallError, type ThemeInstallResult } from "./panelThemeInstaller";
import type { PublishedThemeRelease, ThemePublicationState } from "./remotePublication";
import {
  createRemotePublicationClient,
  type ThemePublicationClient,
} from "./remotePublicationClient";
import {
  handoffsGivenBy,
  planSectionHandoff,
  planSectionReclaim,
  planSectionRestore,
  SECTION_OFF,
  SECTION_ON,
  sectionHandoffKey,
  sectionKeyOf,
  type SectionHandoffs,
  type SectionPatchRef,
} from "./sectionOwnership";
import { deriveThemeCards, managedThemeReleases, type ThemeCardModel } from "./state";
import { themeChannels, type ChannelName, type ThemeChannels, type ThemeChannelsClient } from "./themeChannels";
import type { ThemeInstallRequest } from "./types";

export interface ThemesAdapter {
  inspect(): Promise<CssLoaderSnapshot>;
  requireReady(): Promise<CssLoaderReadySnapshot>;
  deleteTheme(themeName: string): Promise<CssLoaderReadySnapshot>;
  reloadTheme(
    expectedThemeName: string,
    expectedVersion: string,
    before: CssLoaderReadySnapshot,
  ): Promise<CssLoaderReadySnapshot>;
  restoreThemeSnapshot(
    expected: CssLoaderReadySnapshot,
    restoredThemeNames?: readonly string[],
  ): Promise<CssLoaderReadySnapshot>;
  reconcileRecoveredThemes(
    recoveries: readonly { themeName: string; previousVersion: string | null }[],
    before: CssLoaderReadySnapshot,
  ): Promise<CssLoaderReadySnapshot>;
  setPatchValue(themeName: string, patchName: string, value: string): Promise<CssLoaderSnapshot>;
  setThemeState?(themeName: string, enabled: boolean): Promise<CssLoaderSnapshot>;
  disableAllExcept?(before: CssLoaderReadySnapshot, keep: ReadonlySet<string>): Promise<CssLoaderReadySnapshot>;
  enableAgain?(
    before: CssLoaderReadySnapshot,
    keep: ReadonlySet<string>,
    names: readonly string[],
  ): Promise<CssLoaderReadySnapshot>;
}

export interface ThemeCleanupHost {
  setAside(disabled: readonly string[]): Promise<void>;
  // Moves folders back and returns the themes to enable again; they stay recorded until acknowledged.
  restore(): Promise<readonly string[]>;
  acknowledgeRestore(): Promise<void>;
}

export interface ThemesInstaller {
  prepare(source: ThemeInstallRequest): Promise<ThemeInstallResult>;
  commit(transaction: string): Promise<void>;
  discardReceipt(catalogId: string): Promise<void>;
  rollback(transaction: string): Promise<void>;
  pendingRecoveries(): Promise<readonly {
    transaction: string;
    themeName: string;
    previousVersion: string | null;
  }[]>;
  acknowledgeRollback(transaction: string): Promise<void>;
}

export interface ThemesActivator {
  activate(themeId: string, catalog: readonly PublishedThemeRelease[]): Promise<CssLoaderSnapshot>;
  deactivate(themeId: string, catalog: readonly PublishedThemeRelease[]): Promise<CssLoaderSnapshot>;
  reconcilePendingRecovery?(): Promise<CssLoaderReadySnapshot | null>;
  takeAbandonedRecovery?(): boolean;
}

export interface SectionHandoffStore {
  read(): SectionHandoffs;
  write(handoffs: SectionHandoffs): void;
}

export interface SectionHandoffNotice {
  owner: string;
  others: string[];
}

export interface ThemeFailureReport {
  operation: ThemesOperation["kind"];
  code: string;
  message: string;
}

export interface ThemesDependencies {
  adapter: ThemesAdapter;
  installer: ThemesInstaller;
  activator: ThemesActivator;
  publication?: ThemePublicationClient;
  channels?: ThemeChannelsClient;
  reportFailure?: (failure: ThemeFailureReport) => void;
  sectionHandoffs?: SectionHandoffStore;
  cleanup?: ThemeCleanupHost;
  classMapReload?: ClassMapReload;
  refreshIntervalMs?: number;
  publicationRefreshIntervalMs?: number;
  publicationFailureRetryIntervalMs?: number;
  pickEarlyArchive?: () => Promise<string | null>;
}

export interface ThemeInstallConfirmation {
  version: string;
}

export type ThemesOperation =
  | { kind: "recovering" }
  | { kind: "installing"; themeId: string; intent: "install" | "update" | "import" }
  | { kind: "uninstalling"; themeId: string }
  | { kind: "activating"; themeId: string }
  | { kind: "deactivating"; themeId: string }
  | { kind: "saving"; themeId: string; patchNames: readonly string[] }
  | { kind: "cleaning" }
  | { kind: "restoring" };

const THEME_RESULTS = {
  activating: ["theme_activated", "theme_activation_failed"],
  deactivating: ["theme_deactivated", "theme_deactivation_failed"],
  uninstalling: ["theme_uninstalled", "theme_uninstall_failed"],
  saving: ["theme_option_changed", "theme_option_failed"],
  install: ["theme_installed", "theme_install_failed"],
  update: ["theme_updated", "theme_update_failed"],
  import: ["theme_imported", "theme_import_failed"],
} as const;

function trackThemeResult(operation: ThemesOperation, ok: boolean, consent: Consent): void {
  if (!("themeId" in operation)) return;
  const action = operation.kind === "installing" ? operation.intent : operation.kind;
  trackProductEvent(THEME_RESULTS[action][ok ? 0 : 1], operation.themeId, consent);
}

export interface ThemesClientSnapshot {
  loading: boolean;
  refreshing: boolean;
  snapshot: CssLoaderSnapshot;
  operation: ThemesOperation | null;
  runtimeInstallHold: string | null;
  recoveryBlocked: boolean;
  recoveryKeptCurrent: boolean;
  error: string | null;
  errorCode: string | null;
  /** The theme whose operation failed; unset when the error is not about one theme. */
  errorThemeId?: string | null;
  sectionHandoff: SectionHandoffNotice | null;
  publication: ThemePublicationState;
  channels: ThemeChannels | null;
}

const BLOCKING_RECOVERY_CODES = new Set([
  "invalid_journal",
  "rollback_failed",
  "rollback_verification_failed",
]);
const ANSWERED_CSS_LOADER_CODES = new Set(["mutation_failed", "verification_failed"]);
const MAX_INSTALL_RECONCILE_FAILURES = 3;
const CHANNELS_AFTER_CHANGE_MS = 2_000;
const CHANNELS_RETRY_MS = 60_000;
const OPERATION_ERROR_MS = 60_000;

let productionDependencies: ThemesDependencies | undefined;
let failureReporter: ((failure: ThemeFailureReport) => unknown) | undefined;
let sectionHandoffStore: SectionHandoffStore | undefined;
let slowMutationReporter: ((event: CssLoaderSlowMutation, consent: Consent) => void) | undefined;
let earlyArchivePicker: (() => Promise<string | null>) | undefined;

export function configureEarlyArchivePicker(picker: () => Promise<string | null>): () => void {
  earlyArchivePicker = picker;
  return () => {
    if (earlyArchivePicker === picker) earlyArchivePicker = undefined;
  };
}

export function configureThemeFailureReporter(
  reporter: (failure: ThemeFailureReport) => unknown,
): () => void {
  failureReporter = reporter;
  return () => {
    if (failureReporter === reporter) failureReporter = undefined;
  };
}

// Coarse, so repeated slow calls fold into one diagnostic entry instead of one per duration.
export function slowMutationBucket(elapsedMs: number): string {
  const seconds = elapsedMs / 1000;
  return seconds >= 90 ? "90s" : seconds >= 60 ? "60s" : seconds >= 30 ? "30s" : seconds >= 15 ? "15s" : "5s";
}

export function configureCssLoaderSlowMutationReporter(
  reporter: (event: CssLoaderSlowMutation, consent: Consent) => void,
): () => void {
  slowMutationReporter = reporter;
  return () => {
    if (slowMutationReporter === reporter) slowMutationReporter = undefined;
  };
}

export function configureSectionHandoffStore(store: SectionHandoffStore): () => void {
  sectionHandoffStore = store;
  return () => {
    if (sectionHandoffStore === store) sectionHandoffStore = undefined;
  };
}

export function createProductionThemesDependencies(): ThemesDependencies {
  if (productionDependencies) return productionDependencies;
  const adapter = new CssLoaderAdapter(createDeckyCssLoaderHost(), {
    onSlowMutation: (event, consent) => slowMutationReporter?.(event, consent),
  });
  productionDependencies = {
    adapter,
    installer: createPanelThemeInstaller(),
    activator: new ThemeActivator(adapter, createPanelThemeActivationJournal()),
    publication: createRemotePublicationClient(),
    channels: themeChannels,
    pickEarlyArchive: () => earlyArchivePicker?.() ?? Promise.resolve(null),
    reportFailure: (failure) => {
      void Promise.resolve(failureReporter?.(failure)).catch(() => undefined);
    },
    sectionHandoffs: {
      read: () => sectionHandoffStore?.read() ?? {},
      write: (handoffs) => sectionHandoffStore?.write(handoffs),
    },
    cleanup: createThemeCleanupHost(),
    classMapReload: createClassMapReload(),
  };
  return productionDependencies;
}

function errorMessage(error: unknown): string {
  return error instanceof Error ? error.message : "Theme operation failed";
}

function errorCode(error: unknown): string {
  const code = error instanceof Error ? (error as { code?: unknown }).code : undefined;
  return typeof code === "string" && code.length > 0 ? code : "unknown";
}

// Failure messages reach the logs in reports; other themes and profiles can carry personal names.
async function withoutThemeNames<T>(operation: Promise<T>): Promise<T> {
  try {
    return await operation;
  } catch (error) {
    throw new CssLoaderOperationError(
      error instanceof CssLoaderOperationError ? error.code : "transport",
      "CSS Loader could not finish the theme cleanup",
    );
  }
}

function cssLoaderAnsweredWithMismatch(error: unknown): boolean {
  return error instanceof CssLoaderOperationError && ANSWERED_CSS_LOADER_CODES.has(error.code);
}

function blocksThemeRecovery(error: unknown): boolean {
  return (
    error instanceof ThemeInstallError && BLOCKING_RECOVERY_CODES.has(error.code)
  ) || (
    error instanceof ThemeActivationError && error.restorationFailed
  );
}

class VerifiedThemeInstallFailure {
  constructor(readonly error: unknown, readonly snapshot: CssLoaderReadySnapshot) {}
}

export class ThemesClient {
  private current: ThemesClientSnapshot = {
    loading: true,
    refreshing: false,
    snapshot: { status: "missing", themes: [] },
    operation: null,
    runtimeInstallHold: null,
    recoveryBlocked: false,
    recoveryKeptCurrent: false,
    error: null,
    errorCode: null,
    sectionHandoff: null,
    publication: { status: "unchecked" },
    channels: null,
  };
  private readonly subscriptions = new Map<symbol, {
    listener: () => void;
    refreshIntervalMs: number;
  }>();
  private requestSequence = 0;
  private operationLocked = false;
  private activeRefreshes = 0;
  private refreshTimer: ReturnType<typeof setInterval> | undefined;
  private refreshTimerIntervalMs: number | undefined;
  private recoveryChecked = false;
  private classMapReloadChecked = false;
  private recoveryPromise: Promise<CssLoaderReadySnapshot | null> | null = null;
  private refreshPromise: Promise<void> | null = null;
  private publicationRequestSequence = 0;
  private publicationPromise: Promise<void> | null = null;
  private publicationResolvedAtMs: number | undefined;
  /** The last catalog that could be read: which themes exclude each other is still known while it is asked for again. */
  private knownPublication: ThemePublicationState | null = null;
  private channelsAskedAtMs = 0;
  private channelsRequestSequence = 0;
  private channelsAnswered = 0;
  private installReconcileFailures = 0;
  private pendingSectionHandoff: SectionHandoffNotice | null = null;
  private operationErrorUntil = 0;
  private lastReportedFailure: string | null = null;
  private quietWrite: Promise<void> | null = null;

  constructor(readonly dependencies: ThemesDependencies) {}

  getSnapshot = (): ThemesClientSnapshot => this.current;

  subscribe = (
    listener: () => void,
    refreshIntervalMs = this.dependencies.refreshIntervalMs ?? 10_000,
  ): (() => void) => {
    const firstConsumer = this.subscriptions.size === 0;
    const lease = Symbol("themes-client-subscriber");
    this.subscriptions.set(lease, {
      listener,
      refreshIntervalMs: Math.max(1, refreshIntervalMs),
    });
    this.reconcileRefreshTimer();
    if (firstConsumer) {
      if (this.activeRefreshes === 0) void this.refresh();
    }
    return () => {
      this.subscriptions.delete(lease);
      this.reconcileRefreshTimer();
      if (
        this.subscriptions.size === 0
        && this.dependencies.publication
        && this.current.publication.status !== "checking"
      ) {
        this.current = { ...this.current, publication: { status: "unchecked" } };
      }
    };
  };

  refresh = (): Promise<void> => {
    if (this.refreshPromise) return this.refreshPromise;
    if (this.operationLocked) return Promise.resolve();
    const running = this.performRefresh();
    this.refreshPromise = running;
    const release = () => {
      if (this.refreshPromise === running) this.refreshPromise = null;
    };
    void running.then(release, release);
    return running;
  };

  private performRefresh = async (): Promise<void> => {
    const ownsRecoveryLock = !this.recoveryChecked;
    this.update({ refreshing: true });
    if (ownsRecoveryLock) {
      this.operationLocked = true;
      this.update({ operation: { kind: "recovering" }, error: null });
    }
    this.activeRefreshes += 1;
    this.startPublicationCheck(false);
    this.retryChannels();
    const request = ++this.requestSequence;
    let recoveryError: unknown;
    let recoveryLockReleased = false;
    try {
      let recovered: CssLoaderReadySnapshot | null = null;
      try {
        recovered = await this.reconcilePendingRecovery();
      } catch (error) {
        recoveryError = error;
      } finally {
        if (ownsRecoveryLock) {
          this.operationLocked = false;
          recoveryLockReleased = true;
          if (request === this.requestSequence) this.update({ operation: null });
        }
      }
      const snapshot = recovered ?? await this.dependencies.adapter.inspect();
      if (request === this.requestSequence) {
        this.update({
          snapshot,
          ...(recoveryError === undefined ? { runtimeInstallHold: null } : {}),
          recoveryBlocked: recoveryError === undefined
            ? false
            : this.current.recoveryBlocked || blocksThemeRecovery(recoveryError),
          ...this.failurePatch("recovering", recoveryError),
        });
      }
    } catch (inspectionError) {
      if (request === this.requestSequence) {
        this.operationErrorUntil = 0;
        this.update({
          snapshot: {
            status: "error",
            themes: [],
            error: { code: "transport", message: errorMessage(inspectionError) },
          },
          recoveryBlocked: recoveryError === undefined
            ? this.current.recoveryBlocked
            : this.current.recoveryBlocked || blocksThemeRecovery(recoveryError),
          ...(recoveryError === undefined
            ? { error: errorMessage(inspectionError), errorCode: errorCode(inspectionError), errorThemeId: null }
            : this.failurePatch("recovering", recoveryError)),
        });
      }
    } finally {
      this.activeRefreshes -= 1;
      if (ownsRecoveryLock && !recoveryLockReleased) this.operationLocked = false;
      if (request === this.requestSequence) {
        this.update({
          loading: false,
          refreshing: false,
          ...(ownsRecoveryLock && !recoveryLockReleased ? { operation: null } : {}),
        });
      } else if (this.activeRefreshes === 0) {
        this.update({ refreshing: false });
      }
    }
    await this.turnOffHeld();
  };

  activate = (themeId: string): Promise<boolean> => {
    const themes = this.managedThemes();
    const target = themes.find((theme) => theme.catalogId === themeId);
    if (this.current.snapshot.status !== "ready" || target?.compatibility !== "compatible" || this.card(themeId)?.channel?.hold) {
      return Promise.resolve(false);
    }
    return this.mutate(
      { kind: "activating", themeId },
      async () => this.handOffSections(
        await this.reclaimSections(
          await this.dependencies.activator.activate(themeId, themes),
          target.cssLoaderName,
        ),
        target.cssLoaderName,
      ),
    );
  };

  deactivate = (themeId: string): Promise<boolean> => {
    const themes = this.managedThemes();
    if (this.current.snapshot.status !== "ready") return Promise.resolve(false);
    if (!themes.some((theme) => theme.catalogId === themeId)) return this.rejectUnknownTheme("deactivating", themeId);
    const leaving = themes.find((theme) => theme.catalogId === themeId)!.cssLoaderName;
    return this.mutate(
      { kind: "deactivating", themeId },
      async () => this.restoreSections(
        await this.dependencies.activator.deactivate(themeId, themes),
        leaving,
      ),
    );
  };

  install = (
    themeId: string,
    confirmation?: ThemeInstallConfirmation,
  ): Promise<boolean> => {
    const card = deriveThemeCards(this.current.publication, this.current.snapshot, this.current.channels)
      .find((candidate) => candidate.id === themeId);
    const version = card?.channel?.kept && confirmation?.version === card.channel.kept ? card.channel.kept
      : card?.installable ? card.targetVersion : undefined;
    if (this.current.snapshot.status !== "ready" || !card || !version) return Promise.resolve(false);
    if (confirmation && confirmation.version !== version) return Promise.resolve(false);
    const source: ThemeInstallRequest = card.channel ? {
      kind: "channel",
      catalogId: card.release.catalogId,
      expectedVersion: version,
    } : {
      kind: "official-remote",
      channelId: "panel-pages-v1",
      catalogId: card.release.catalogId,
      expectedVersion: version,
    };
    return this.runInstall(themeId, card, source, version);
  };

  /** Installs an early access zip the user picks; the backend accepts only a published early build. */
  installEarly = async (themeId: string): Promise<boolean> => {
    const card = deriveThemeCards(this.current.publication, this.current.snapshot, this.current.channels)
      .find((candidate) => candidate.id === themeId);
    if (this.current.snapshot.status !== "ready" || !card?.early?.installable || !this.dependencies.pickEarlyArchive) {
      return false;
    }
    const consent = analyticsConsent();
    const archivePath = await this.dependencies.pickEarlyArchive();
    if (!archivePath) return false;
    return this.runInstall(themeId, card, { kind: "early-archive", catalogId: card.release.catalogId, archivePath }, null, consent);
  };

  /** The catalog may have answered while the signed list did not, and some themes are only in that one. */
  private retryChannels(): void {
    if (this.current.channels || this.publicationPromise || !this.dependencies.channels) return;
    if (Date.now() - this.channelsAskedAtMs < CHANNELS_RETRY_MS) return;
    void this.refreshChannels().then(this.reviewAccess).catch(() => undefined);
  }

  /** Null keeps the last answer: a check that fails must not take the channel away from the screen. */
  refreshChannels = async (force = false): Promise<void> => {
    this.channelsAskedAtMs = Date.now();
    const request = ++this.channelsRequestSequence;
    const channels = await this.dependencies.channels?.check(force);
    if (!channels || request < this.channelsAnswered) return;
    this.channelsAnswered = request;
    this.update({ channels });
    await this.turnOffHeld();
  };

  private card(themeId: string): ThemeCardModel | undefined {
    return deriveThemeCards(this.current.publication, this.current.snapshot, this.current.channels)
      .find((candidate) => candidate.id === themeId);
  }

  /** An early build whose owner no longer has it stays installed, but not on. Busy now: the next refresh does it. */
  private async turnOffHeld(): Promise<void> {
    if (this.operationLocked) return;
    const held = deriveThemeCards(this.current.publication, this.current.snapshot, this.current.channels)
      .find((card) => card.active && card.channel?.hold);
    if (held) await this.deactivate(held.id);
  }

  private reviewAccess = async (): Promise<void> => {
    if (await this.dependencies.channels?.review()) await this.refreshChannels();
  };

  chooseChannel = async (themeId: string, channel: ChannelName): Promise<void> => {
    await this.dependencies.channels?.choose(themeId, channel);
    await this.refreshChannels();
  };

  unlinkConnect = async (): Promise<void> => {
    await this.dependencies.channels?.unlink();
    await this.refreshChannels();
  };

  private runInstall(
    themeId: string,
    card: ThemeCardModel,
    source: ThemeInstallRequest,
    expectedVersion: string | null,
    consent = analyticsConsent(),
  ): Promise<boolean> {
    const intent = source.kind === "early-archive" ? "import" : card.installed ? "update" : "install";
    return this.mutate(
      { kind: "installing", themeId, intent },
      async (checkpoint) => {
        const before = await this.dependencies.adapter.requireReady();
        this.update({ runtimeInstallHold: card.release.cssLoaderName });
        this.recoveryChecked = false;
        let installed: ThemeInstallResult;
        try {
          checkpoint?.("preparing");
          installed = await this.dependencies.installer.prepare(source);
        } catch (prepareError) {
          const recovered = await this.reconcilePendingRecovery();
          if (recovered) throw new VerifiedThemeInstallFailure(prepareError, recovered);
          throw prepareError;
        }
        try {
          if (
            installed.themeId !== card.release.catalogId
            || installed.themeName !== card.release.cssLoaderName
            || (expectedVersion !== null && installed.version !== expectedVersion)
          ) {
            throw new ThemeInstallError(
              "identity_mismatch",
              "Installed theme package does not match the catalog",
            );
          }
          if (source.kind !== "early-archive") trackProductEvent("theme_download_completed", themeId, consent);
          checkpoint?.("reloading_css");
          const verified = await this.dependencies.adapter.reloadTheme(
            card.release.cssLoaderName,
            installed.version,
            before,
          );
          checkpoint?.("committing");
          await this.dependencies.installer.commit(installed.transaction);
          this.recoveryChecked = true;
          return verified;
        } catch (installError) {
          this.recoveryChecked = false;
          try {
            checkpoint?.("rolling_back");
            await this.dependencies.installer.rollback(installed.transaction);
          } catch (rollbackError) {
            throw new ThemeInstallError(
              "rollback_failed",
              `Theme installation rollback failed: ${errorMessage(rollbackError)}`,
            );
          }
          let restored: CssLoaderReadySnapshot;
          try {
            restored = await this.dependencies.adapter.restoreThemeSnapshot(before, [card.release.cssLoaderName]);
          } catch (restoreError) {
            throw new ThemeInstallError(
              "rollback_verification_failed",
              `Theme rollback could not be verified: ${errorMessage(restoreError)}`,
            );
          }
          await this.dependencies.installer.acknowledgeRollback(installed.transaction);
          this.recoveryChecked = true;
          checkpoint?.("rollback_verified");
          throw new VerifiedThemeInstallFailure(installError, restored);
        }
      },
      consent,
    );
  }

  uninstall = (themeId: string): Promise<boolean> => {
    const card = deriveThemeCards(this.current.publication, this.current.snapshot, this.current.channels)
      .find((candidate) => candidate.id === themeId);
    if (this.current.snapshot.status !== "ready" || !card?.installed) {
      return Promise.resolve(false);
    }
    return this.mutate(
      { kind: "uninstalling", themeId },
      async () => {
        const after = await this.dependencies.adapter.deleteTheme(card.release.cssLoaderName);
        try {
          await this.dependencies.installer.discardReceipt(card.release.catalogId);
        } catch {}
        return this.restoreSections(after, card.release.cssLoaderName);
      },
    );
  };

  refreshPublication = (force = true): Promise<void> => {
    if (this.publicationPromise) return this.publicationPromise;
    if (!this.dependencies.publication) return Promise.resolve();
    return this.startPublicationCheck(force);
  };

  private startPublicationCheck(force: boolean): Promise<void> {
    if (!this.dependencies.publication) return Promise.resolve();
    const now = Date.now();
    const freshnessWindow = Math.max(
      1,
      this.dependencies.publicationRefreshIntervalMs ?? 15 * 60 * 1_000,
    );
    const failureRetryWindow = Math.max(
      1,
      this.dependencies.publicationFailureRetryIntervalMs ?? 30_000,
    );
    const retryableFailure = (
      this.current.publication.status === "temporarily-unavailable"
      || this.current.publication.status === "recoverable-failure"
      || this.current.publication.status === "cached"
    ) && this.current.publication.retryable;
    if (
      !force
      && this.current.publication.status !== "unchecked"
      && this.publicationResolvedAtMs !== undefined
      && now - this.publicationResolvedAtMs < (
        retryableFailure ? failureRetryWindow : freshnessWindow
      )
    ) return Promise.resolve();
    if (this.publicationPromise) return this.publicationPromise;
    const request = ++this.publicationRequestSequence;
    this.update({ publication: { status: "checking" } });
    const running = Promise.all([
      this.dependencies.publication.check(force),
      this.refreshChannels(force).catch(() => undefined),
    ]).then(([publication]) => {
      if (request === this.publicationRequestSequence) {
        this.publicationResolvedAtMs = Date.now();
        this.update({ publication });
      }
      void this.reviewAccess().catch(() => undefined);
    }).catch(() => {
      if (request === this.publicationRequestSequence) {
        this.publicationResolvedAtMs = Date.now();
        this.update({
          publication: {
            status: "recoverable-failure",
            code: "invalid_descriptor",
            retryable: true,
          },
        });
      }
    });
    this.publicationPromise = running;
    const release = () => {
      if (this.publicationPromise === running) this.publicationPromise = null;
    };
    void running.then(release, release);
    return running;
  }

  setPatch = (themeId: string, patchName: string, value: string): Promise<boolean> => (
    this.setPatches(themeId, { [patchName]: value })
  );

  /** Several patches of one theme in a single Panel operation; CSS Loader still applies them one by one. */
  setPatches = (themeId: string, values: Readonly<Record<string, string>>): Promise<boolean> => {
    const entry = this.managedThemes().find((theme) => theme.catalogId === themeId);
    if (!entry) return this.rejectUnknownTheme("saving", themeId);
    const patchNames = Object.keys(values);
    if (patchNames.length === 0) return Promise.resolve(true);
    return this.mutate(
      { kind: "saving", themeId, patchNames },
      () => this.writePatches(entry.cssLoaderName, values),
    );
  };

  /**
   * A theme runtime writing its own options. It waits its turn like any write, but it is not the user's
   * operation: the Temas screen stays usable, nothing is shown while it runs and a failure is only the
   * runtime's answer (false), never an error banner or a failure report. «Estilizar …» patches are refused,
   * since turning a section on hands it off from other themes, which only the user may decide.
   */
  setRuntimePatches = async (themeId: string, values: Readonly<Record<string, string>>): Promise<boolean> => {
    const entry = this.managedThemes().find((theme) => theme.catalogId === themeId);
    const patchNames = Object.keys(values);
    if (!entry || patchNames.some((name) => sectionKeyOf(name) !== null)) return false;
    if (patchNames.length === 0) return true;
    await this.quietWritesSettled();
    if (this.operationLocked || this.current.recoveryBlocked) return false;
    this.operationLocked = true;
    const request = ++this.requestSequence;
    const running = (async () => {
      await this.reconcilePendingRecovery();
      return this.writePatches(entry.cssLoaderName, values);
    })();
    const settled = running.then(() => undefined, () => undefined);
    this.quietWrite = settled;
    try {
      const after = await running;
      if (request === this.requestSequence) this.update({ snapshot: after });
      return true;
    } catch {
      try {
        const reconciled = await this.dependencies.adapter.inspect();
        if (request === this.requestSequence) this.update({ snapshot: reconciled });
      } catch {
        // The next refresh reports CSS Loader being unreachable; this write only answers false.
      }
      return false;
    } finally {
      this.operationLocked = false;
      if (this.quietWrite === settled) this.quietWrite = null;
    }
  };

  /** Turns off a theme a runtime replaced (a second keyboard theme), through the same quiet lock as runtime patches.
   * `keep` is the theme that replaced it: if a recovery turned that one off meanwhile, nothing is turned off and the
   * next reconcile decides again. */
  retireRuntimeTheme = async (cssLoaderName: string, keep: string): Promise<boolean> => {
    const setThemeState = this.dependencies.adapter.setThemeState?.bind(this.dependencies.adapter);
    const snapshot = this.current.snapshot;
    if (!setThemeState || snapshot.status !== "ready") return false;
    if (!snapshot.themes.some((theme) => theme.name === cssLoaderName && theme.enabled)) return true;
    await this.quietWritesSettled();
    if (this.operationLocked || this.current.recoveryBlocked) return false;
    this.operationLocked = true;
    const request = ++this.requestSequence;
    const running = (async () => {
      await this.reconcilePendingRecovery();
      const current = await this.dependencies.adapter.inspect();
      const enabled = (name: string) => current.status === "ready" && current.themes.some((theme) => theme.name === name && theme.enabled);
      if (!enabled(keep)) return { after: current, retired: true };
      if (!enabled(cssLoaderName)) return { after: current, retired: true };
      return { after: await setThemeState(cssLoaderName, false), retired: true };
    })();
    const settled = running.then(() => undefined, () => undefined);
    this.quietWrite = settled;
    try {
      const { after, retired } = await running;
      if (request === this.requestSequence) this.update({ snapshot: after });
      return retired;
    } catch {
      try {
        const reconciled = await this.dependencies.adapter.inspect();
        if (request === this.requestSequence) this.update({ snapshot: reconciled });
      } catch {
        // The next refresh reports CSS Loader being unreachable; this write only answers false.
      }
      return false;
    } finally {
      this.operationLocked = false;
      if (this.quietWrite === settled) this.quietWrite = null;
    }
  };

  private async writePatches(themeName: string, values: Readonly<Record<string, string>>): Promise<CssLoaderSnapshot> {
    let after: CssLoaderSnapshot | undefined;
    for (const [patchName, value] of Object.entries(values)) {
      after = await this.dependencies.adapter.setPatchValue(themeName, patchName, value);
      if (sectionKeyOf(patchName) === null) continue;
      this.forgetHandoffs([{ themeName, patchName }]);
      after = await this.handOffSections(after, themeName, patchName);
    }
    return after!;
  }

  // A runtime's write holds the lock only briefly and invisibly; the user's own operation waits for it
  // instead of being refused for a reason the screen never showed.
  private async quietWritesSettled(): Promise<void> {
    while (this.quietWrite) await this.quietWrite;
  }

  // Without CSS Loader running nothing can be turned off or reloaded, but its folders can still be
  // set aside and the styles it left behind removed from the Steam windows the caller can reach.
  // `keepActive` names the one Hooandee theme to leave on when several are; the others go off
  // through the same path as their own Deactivate button, before CSS Loader reloads.
  cleanUp = (
    keep: readonly string[],
    removeLeftoverStyles?: () => void,
    keepActive?: string,
  ): Promise<boolean> => this.mutate({ kind: "cleaning" }, async () => {
    const { adapter, cleanup } = this.dependencies;
    if (!adapter.disableAllExcept || !cleanup) {
      throw new CssLoaderOperationError("transport", "Theme cleanup is unavailable");
    }
    const current = await adapter.inspect();
    if (current.status === "missing" || current.status === "disabled") {
      await cleanup.setAside([]);
      removeLeftoverStyles?.();
      return current;
    }
    const kept = new Set([...keep, ...this.hooandeeThemeNames()]);
    if (keepActive !== undefined) await this.deactivateOursExcept(current, keepActive);
    const before = await adapter.requireReady();
    await cleanup.setAside(before.themes.filter((theme) => theme.enabled && !kept.has(theme.name)).map((theme) => theme.name));
    const after = await withoutThemeNames(adapter.disableAllExcept(before, kept));
    if (!after.themes.some((theme) => theme.enabled)) removeLeftoverStyles?.();
    return after;
  });

  undoCleanup = (keep: readonly string[]): Promise<boolean> => this.mutate({ kind: "restoring" }, async () => {
    const { adapter, cleanup } = this.dependencies;
    if (!adapter.enableAgain || !cleanup) {
      throw new CssLoaderOperationError("transport", "Theme cleanup is unavailable");
    }
    const current = await adapter.inspect();
    if (current.status === "missing" || current.status === "disabled") {
      await cleanup.restore();
      return current;
    }
    const kept = new Set([...keep, ...this.hooandeeThemeNames()]);
    const before = await adapter.requireReady();
    const after = await withoutThemeNames(adapter.enableAgain(before, kept, await cleanup.restore()));
    await cleanup.acknowledgeRestore();
    return after;
  });

  private async deactivateOursExcept(snapshot: CssLoaderSnapshot, keepActive: string): Promise<void> {
    if (!snapshot.themes.some((theme) => theme.name === keepActive && theme.enabled)) {
      throw new CssLoaderOperationError("verification_failed", "The theme chosen to stay active is no longer active");
    }
    const catalog = this.managedThemes();
    for (const theme of snapshot.themes) {
      if (!theme.enabled || theme.name === keepActive) continue;
      const release = catalog.find((entry) => entry.cssLoaderName === theme.name);
      if (release) {
        await this.restoreSections(await this.dependencies.activator.deactivate(release.catalogId, catalog), theme.name);
      }
    }
  }

  private hooandeeThemeNames(): ReadonlySet<string> {
    return new Set(this.managedThemes().map((theme) => theme.cssLoaderName));
  }

  private readHandoffs(): SectionHandoffs {
    return this.dependencies.sectionHandoffs?.read() ?? {};
  }

  private writeHandoffs(handoffs: SectionHandoffs): void {
    this.dependencies.sectionHandoffs?.write(handoffs);
  }

  private forgetHandoffs(refs: readonly SectionPatchRef[]): void {
    const handoffs = { ...this.readHandoffs() };
    const keys = refs.map(sectionHandoffKey).filter((key) => key in handoffs);
    keys.forEach((key) => delete handoffs[key]);
    if (keys.length > 0) this.writeHandoffs(handoffs);
  }

  private async applySectionValues(
    snapshot: CssLoaderSnapshot,
    refs: readonly SectionPatchRef[],
    value: typeof SECTION_ON | typeof SECTION_OFF,
  ): Promise<{ snapshot: CssLoaderSnapshot; applied: SectionPatchRef[] }> {
    let current = snapshot;
    const applied: SectionPatchRef[] = [];
    for (const ref of refs) {
      try {
        current = await this.dependencies.adapter.setPatchValue(ref.themeName, ref.patchName, value);
        applied.push(ref);
      } catch (error) {
        this.report("saving", error, "section_handoff_failed");
      }
    }
    return { snapshot: current, applied };
  }

  private async handOffSections(
    snapshot: CssLoaderSnapshot,
    ownerName: string,
    onlyPatchName?: string,
  ): Promise<CssLoaderSnapshot> {
    if (snapshot.status !== "ready") return snapshot;
    const plan = planSectionHandoff(snapshot.themes, ownerName, this.hooandeeThemeNames(), onlyPatchName);
    if (plan.length === 0) return snapshot;
    const { snapshot: after, applied } = await this.applySectionValues(snapshot, plan, SECTION_OFF);
    if (applied.length > 0) {
      const handoffs = { ...this.readHandoffs() };
      for (const ref of applied) handoffs[sectionHandoffKey(ref)] = ownerName;
      this.writeHandoffs(handoffs);
      const displayName = (name: string) => after.themes.find((theme) => theme.name === name)?.displayName ?? name;
      this.pendingSectionHandoff = {
        owner: displayName(ownerName),
        others: [...new Set(applied.map((ref) => displayName(ref.themeName)))],
      };
    }
    return after;
  }

  private async reclaimSections(snapshot: CssLoaderSnapshot, themeName: string): Promise<CssLoaderSnapshot> {
    const handoffs = this.readHandoffs();
    const given = handoffsGivenBy(handoffs, themeName);
    if (given.length === 0 || snapshot.status !== "ready") return snapshot;
    const plan = planSectionReclaim(snapshot.themes, handoffs, themeName);
    const { snapshot: after } = await this.applySectionValues(snapshot, plan, SECTION_ON);
    this.forgetHandoffs(given);
    return after;
  }

  private async restoreSections(snapshot: CssLoaderSnapshot, leavingOwner: string): Promise<CssLoaderSnapshot> {
    const handoffs = this.readHandoffs();
    const owned = Object.keys(handoffs).filter((key) => handoffs[key] === leavingOwner);
    if (owned.length === 0 || snapshot.status !== "ready") return snapshot;
    const plan = planSectionRestore(snapshot.themes, handoffs, leavingOwner);
    const { snapshot: after } = await this.applySectionValues(snapshot, plan, SECTION_ON);
    const remaining = { ...handoffs };
    owned.forEach((key) => delete remaining[key]);
    this.writeHandoffs(remaining);
    return after;
  }

  private managedThemes(): readonly PublishedThemeRelease[] {
    return managedThemeReleases(this.knownPublication ?? this.current.publication, this.current.channels);
  }

  private publishSnapshot(request: number, snapshot: CssLoaderSnapshot, installed = false): void {
    if (request !== this.requestSequence) return;
    const sectionHandoff = this.pendingSectionHandoff;
    this.pendingSectionHandoff = null;
    this.update({
      snapshot, error: null, errorCode: null, sectionHandoff,
      ...(installed ? { runtimeInstallHold: null } : {}),
    });
  }

  private reconcileRefreshTimer(): void {
    const interval = this.subscriptions.size === 0
      ? undefined
      : Math.min(...[...this.subscriptions.values()].map((entry) => entry.refreshIntervalMs));
    if (interval === this.refreshTimerIntervalMs) return;
    if (this.refreshTimer !== undefined) clearInterval(this.refreshTimer);
    this.refreshTimer = undefined;
    this.refreshTimerIntervalMs = interval;
    if (interval !== undefined) {
      this.refreshTimer = setInterval(() => void this.refresh(), interval);
    }
  }

  private async reconcilePendingRecovery(): Promise<CssLoaderReadySnapshot | null> {
    if (this.recoveryPromise) return this.recoveryPromise;
    this.recoveryPromise = this.runPendingRecovery();
    try {
      return await this.recoveryPromise;
    } finally {
      this.recoveryPromise = null;
    }
  }

  private async runPendingRecovery(): Promise<CssLoaderReadySnapshot | null> {
    let activationRecovery = await this.dependencies.activator.reconcilePendingRecovery?.() ?? null;
    if (this.dependencies.activator.takeAbandonedRecovery?.()) this.update({ recoveryKeptCurrent: true });
    activationRecovery = await this.reloadForClassMap(activationRecovery) ?? activationRecovery;
    if (this.recoveryChecked) return activationRecovery;
    const recoveries = await this.dependencies.installer.pendingRecoveries();
    if (recoveries.length === 0) {
      this.recoveryChecked = true;
      return activationRecovery;
    }
    const before = activationRecovery ?? await this.dependencies.adapter.requireReady();
    let reconciled: CssLoaderReadySnapshot;
    try {
      reconciled = await this.dependencies.adapter.reconcileRecoveredThemes(recoveries, before);
    } catch (error) {
      if (!cssLoaderAnsweredWithMismatch(error)) throw error;
      this.installReconcileFailures += 1;
      if (this.installReconcileFailures < MAX_INSTALL_RECONCILE_FAILURES) throw error;
      this.report("recovering", error, "released_after_mismatch");
      reconciled = await this.dependencies.adapter.requireReady();
      this.update({ recoveryKeptCurrent: true });
    }
    for (const recovery of recoveries) {
      await this.dependencies.installer.acknowledgeRollback(recovery.transaction);
    }
    this.installReconcileFailures = 0;
    this.recoveryChecked = true;
    return reconciled;
  }

  // A new Steam class map rewrites installed Panel themes on disk; CSS Loader serves them only after a reset.
  private async reloadForClassMap(
    before: CssLoaderReadySnapshot | null,
  ): Promise<CssLoaderReadySnapshot | null> {
    const reload = this.dependencies.classMapReload;
    if (!reload || this.classMapReloadChecked) return null;
    this.classMapReloadChecked = true;
    try {
      const themes = await reload.pending();
      if (themes.length === 0) return null;
      let reloaded: CssLoaderReadySnapshot | null = null;
      try {
        reloaded = await this.dependencies.adapter.restoreThemeSnapshot(
          before ?? await this.dependencies.adapter.requireReady(),
          themes,
        );
      } catch (error) {
        this.report("recovering", error, "class_map_reload_failed");
      }
      try {
        await reload.acknowledge();
      } catch (error) {
        this.report("recovering", error, "class_map_reload_failed");
      }
      return reloaded;
    } catch (error) {
      this.report("recovering", error, "class_map_reload_failed");
      return null;
    }
  }

  private async mutate(
    operation: ThemesOperation,
    run: (checkpoint?: (phase: ThemeInstallCheckpoint) => void) => Promise<CssLoaderSnapshot>,
    consent = analyticsConsent(),
  ): Promise<boolean> {
    if (this.quietWrite) await this.quietWritesSettled();
    if (this.operationLocked || this.current.recoveryBlocked) return false;
    this.operationLocked = true;
    const request = ++this.requestSequence;
    this.pendingSectionHandoff = null;
    this.operationErrorUntil = 0;
    this.update({
      loading: false,
      operation,
      error: null,
      errorCode: null,
      recoveryKeptCurrent: false,
      sectionHandoff: null,
    });
    if (operation.kind === "installing") trackProductEvent(`theme_${operation.intent}_started`, operation.themeId, consent);
    const observe = operation.kind === "installing" || operation.kind === "activating" || operation.kind === "deactivating"
      || (operation.kind === "saving" && operation.themeId === "hooandee-duo")
      ? beginThemeObservation(operation.kind, operation.themeId) : undefined;
    try {
      const recovered = await this.reconcilePendingRecovery();
      if (recovered && this.current.runtimeInstallHold !== null) {
        this.update({ snapshot: recovered, runtimeInstallHold: null });
      }
      this.publishSnapshot(request, await run(observe?.checkpoint), operation.kind === "installing");
      if (operation.kind === "installing" || operation.kind === "uninstalling") {
        // Worth a moment so the finished card is right, but a bad network must not keep it busy.
        await Promise.race([this.refreshChannels().catch(() => undefined), new Promise((resolve) => setTimeout(resolve, CHANNELS_AFTER_CHANGE_MS))]);
      }
      observe?.(true);
      trackThemeResult(operation, true, consent);
      return true;
    } catch (failure) {
      const verified = failure instanceof VerifiedThemeInstallFailure ? failure : undefined;
      const operationError = verified ? verified.error : failure;
      let reconciled: CssLoaderSnapshot;
      try {
        reconciled = verified?.snapshot ?? await this.dependencies.adapter.inspect();
      } catch (inspectionError) {
        reconciled = {
          status: "error",
          themes: [],
          error: { code: "transport", message: errorMessage(inspectionError) },
        };
      }
      if (request === this.requestSequence) {
        this.update({
          snapshot: reconciled,
          ...(operation.kind === "installing" && this.recoveryChecked && reconciled.status === "ready"
            ? { runtimeInstallHold: null } : {}),
          recoveryBlocked: this.current.recoveryBlocked || blocksThemeRecovery(operationError),
          ...this.failurePatch(operation.kind, operationError,
            !blocksThemeRecovery(operationError) && "themeId" in operation ? operation.themeId : null),
        });
        this.operationErrorUntil = blocksThemeRecovery(operationError) ? 0 : Date.now() + OPERATION_ERROR_MS;
      }
      observe?.(false);
      trackThemeResult(operation, false, consent);
      return false;
    } finally {
      this.operationLocked = false;
      if (request === this.requestSequence) this.update({ operation: null });
    }
  }

  private failurePatch(
    operation: ThemesOperation["kind"],
    error: unknown,
    errorThemeId: string | null = null,
  ): Partial<Pick<ThemesClientSnapshot, "error" | "errorCode" | "errorThemeId">> {
    if (error === undefined) {
      this.lastReportedFailure = null;
      // The periodic refresh succeeds right after a failed operation and must not take its reason off the screen.
      if (Date.now() < this.operationErrorUntil) return {};
      return { error: null, errorCode: null };
    }
    this.operationErrorUntil = 0;
    this.report(operation, error);
    return { error: errorMessage(error), errorCode: errorCode(error), errorThemeId };
  }

  private rejectUnknownTheme(operation: ThemesOperation["kind"], themeId: string): Promise<boolean> {
    this.report(operation, new Error(`Theme ${themeId} is not in the catalog`), "unknown_theme");
    return Promise.resolve(false);
  }

  private report(operation: ThemesOperation["kind"], error: unknown, code = errorCode(error)): void {
    const failure: ThemeFailureReport = {
      operation,
      code,
      message: errorMessage(error),
    };
    const key = JSON.stringify(failure);
    if (key === this.lastReportedFailure) return;
    this.lastReportedFailure = key;
    try {
      this.dependencies.reportFailure?.(failure);
    } catch {}
  }

  private update(patch: Partial<ThemesClientSnapshot>): void {
    this.current = { ...this.current, ...patch };
    if (patch.publication?.status === "published" || patch.publication?.status === "cached") this.knownPublication = patch.publication;
    this.subscriptions.forEach(({ listener }) => listener());
  }
}
