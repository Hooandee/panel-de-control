import type { CssLoaderReadySnapshot } from "./cssLoaderAdapter";
import type { CssLoaderSnapshot, CssLoaderTheme } from "./cssLoaderTypes";
import type { PublishedThemeRelease } from "./remotePublication";
import { SECTION_OFF, sectionKeyOf, sectionPatches } from "./sectionOwnership";
import { isKeyboardTheme } from "./state";

// These full launchers ship without a launcher group in the early or legacy catalog.
const FIXED_HOME_THEMES = new Set(["hooandee-duo", "hooandee-vida", "hooandee-blades", "hooandee-eclipse"]);

function homeMode(release: PublishedThemeRelease, theme: CssLoaderTheme) {
  if (isKeyboardTheme(release)) return null;
  const sections = sectionPatches(theme);
  const home = sections.find((patch) => sectionKeyOf(patch.name) === "home");
  if (home) return home.value === SECTION_OFF ? "off" : "shared";
  if (release.exclusiveGroup !== "launcher" && !FIXED_HOME_THEMES.has(release.catalogId)) return null;
  return sections.length ? "fixed" : "exclusive";
}

export interface ThemeActivationResult extends CssLoaderSnapshot {
  displaced?: readonly string[];
  fixedHome?: string;
}

export interface ThemeActivationAdapter {
  inspect(): Promise<CssLoaderSnapshot>;
  setThemeState(name: string, enabled: boolean): Promise<CssLoaderSnapshot>;
  restoreThemeSnapshot(expected: CssLoaderReadySnapshot): Promise<CssLoaderReadySnapshot>;
  reapplyThemeStates?(expected: CssLoaderReadySnapshot): Promise<CssLoaderReadySnapshot>;
  hasPendingMutation(): boolean;
  waitForPendingMutation(): Promise<void>;
}

export interface DurableThemeActivationRecovery {
  transaction: string;
  snapshot: CssLoaderReadySnapshot;
}

export interface ThemeActivationJournal {
  begin(snapshot: CssLoaderReadySnapshot): Promise<string>;
  pending(): Promise<DurableThemeActivationRecovery | null>;
  settle(transaction: string): Promise<void>;
  acknowledge(transaction: string): Promise<void>;
}

class MemoryThemeActivationJournal implements ThemeActivationJournal {
  private recovery: DurableThemeActivationRecovery | null = null;

  async begin(snapshot: CssLoaderReadySnapshot): Promise<string> {
    if (this.recovery) throw new Error("A theme activation recovery is already pending");
    const transaction = crypto.randomUUID();
    this.recovery = { transaction, snapshot: structuredClone(snapshot) };
    return transaction;
  }

  async pending(): Promise<DurableThemeActivationRecovery | null> {
    return this.recovery ? structuredClone(this.recovery) : null;
  }

  async settle(_transaction: string): Promise<void> {}

  async acknowledge(transaction: string): Promise<void> {
    if (!this.recovery || this.recovery.transaction !== transaction) {
      throw new Error("Theme activation recovery transaction does not match");
    }
    this.recovery = null;
  }
}

export type ThemeActivationErrorCode =
  | "busy"
  | "not_ready"
  | "unknown_theme"
  | "not_installed"
  | "activation_failed"
  | "deactivation_failed"
  | "rollback_failed";

export class ThemeActivationError extends Error {
  constructor(
    readonly code: ThemeActivationErrorCode,
    message: string,
    readonly restorationFailed = false,
  ) {
    super(message);
    this.name = "ThemeActivationError";
  }
}

function requireReady(snapshot: CssLoaderSnapshot): asserts snapshot is CssLoaderSnapshot & { status: "ready" } {
  if (snapshot.status !== "ready") {
    throw new ThemeActivationError("not_ready", `CSS Loader is ${snapshot.status}`);
  }
}

function catalogByCssLoaderName(catalog: readonly PublishedThemeRelease[]): Map<string, PublishedThemeRelease> {
  return new Map(catalog.map((theme) => [theme.cssLoaderName, theme]));
}

function statesOf(snapshot: CssLoaderSnapshot): Map<string, boolean> {
  return new Map(snapshot.themes.map((theme) => [theme.name, theme.enabled]));
}

function comparableTheme(theme: CssLoaderTheme, expectedEnabled?: boolean) {
  return {
    id: theme.id,
    name: theme.name,
    displayName: theme.displayName,
    version: theme.version,
    author: theme.author,
    enabled: expectedEnabled ?? theme.enabled,
    patches: theme.patches
      .map((patch) => ({
        name: patch.name,
        defaultValue: patch.defaultValue,
        value: patch.value,
        options: patch.options,
        type: patch.type,
        rawType: patch.rawType,
      }))
      .sort((left, right) => left.name.localeCompare(right.name)),
  };
}

function sameSnapshotState(
  initial: CssLoaderReadySnapshot,
  expectedStates: ReadonlyMap<string, boolean>,
  actual: CssLoaderReadySnapshot,
): boolean {
  const comparable = (snapshot: CssLoaderReadySnapshot, useExpectedStates: boolean) => ({
    themes: snapshot.themes
      .map((theme) => comparableTheme(
        theme,
        useExpectedStates ? expectedStates.get(theme.name) : undefined,
      ))
      .sort((left, right) => left.name.localeCompare(right.name)),
  });
  return JSON.stringify(comparable(initial, true)) === JSON.stringify(comparable(actual, false));
}

function journalErrorCode(error: unknown): unknown {
  return typeof error === "object" && error !== null ? (error as { code?: unknown }).code : undefined;
}

// Only failures where the backend wrote nothing: any other fallback could leave an orphaned
// journal that later restores an outdated snapshot.
const NON_DURABLE_BEGIN_FAILURES = new Set<unknown>([
  "invalid_snapshot",
  "boot_identity_unavailable",
  "backend_unavailable",
  "journal_failed",
]);

interface ActivationRecovery {
  journal: ThemeActivationJournal;
  transaction: string;
  initial: CssLoaderReadySnapshot;
  status: "needed" | "pending" | "ready";
  snapshot?: CssLoaderReadySnapshot;
  error?: unknown;
  failures: number;
  reapplies?: number;
}

const MAX_RESTORATION_FAILURES = 3;
const MAX_REAPPLIES = 2;

export class ThemeActivator {
  private running = false;
  private pendingRecovery: ActivationRecovery | null = null;
  private recoveryAbandoned = false;

  constructor(
    private readonly adapter: ThemeActivationAdapter,
    private readonly journal: ThemeActivationJournal = new MemoryThemeActivationJournal(),
  ) {}

  activate(themeId: string, catalog: readonly PublishedThemeRelease[]): Promise<ThemeActivationResult> {
    if (this.pendingRecovery) {
      return Promise.reject(new ThemeActivationError(
        "rollback_failed",
        "A previous theme activation is still being recovered",
        true,
      ));
    }
    if (this.running) {
      return Promise.reject(new ThemeActivationError("busy", "A theme activation is already running"));
    }
    this.running = true;
    return this.runActivation(themeId, catalog).finally(() => {
      this.running = false;
    });
  }

  deactivate(themeId: string, catalog: readonly PublishedThemeRelease[]): Promise<CssLoaderSnapshot> {
    if (this.pendingRecovery) {
      return Promise.reject(new ThemeActivationError(
        "rollback_failed",
        "A previous theme operation is still being recovered",
        true,
      ));
    }
    if (this.running) {
      return Promise.reject(new ThemeActivationError("busy", "A theme operation is already running"));
    }
    this.running = true;
    return this.runDeactivation(themeId, catalog).finally(() => {
      this.running = false;
    });
  }

  private async runActivation(
    themeId: string,
    catalog: readonly PublishedThemeRelease[],
  ): Promise<ThemeActivationResult> {
    const target = catalog.find((theme) => theme.catalogId === themeId);
    if (!target) throw new ThemeActivationError("unknown_theme", `Unknown published theme: ${themeId}`);

    const initial = await this.adapter.inspect();
    requireReady(initial);
    const installed = initial.themes.find((theme) => theme.name === target.cssLoaderName);
    if (!installed) {
      throw new ThemeActivationError("not_installed", `${target.cssLoaderName} is not installed`);
    }

    const catalogEntries = catalogByCssLoaderName(catalog);
    const initialStates = statesOf(initial);
    const targetHome = homeMode(target, installed);
    const conflicts = initial.themes.filter((theme) => {
      const entry = catalogEntries.get(theme.name);
      if (!theme.enabled || theme.name === target.cssLoaderName || !entry) return false;
      if (entry.exclusiveGroup !== undefined && entry.exclusiveGroup === target.exclusiveGroup) return true;
      const currentHome = homeMode(entry, theme);
      if (!currentHome || !targetHome) return false;
      if (currentHome === "exclusive" || targetHome === "exclusive") return true;
      if (currentHome === "off" || targetHome === "off") return false;
      return currentHome === "fixed" || targetHome === "fixed";
    });
    const expectedStates = new Map(initialStates);
    conflicts.forEach((conflict) => expectedStates.set(conflict.name, false));
    expectedStates.set(target.cssLoaderName, true);
    const recovery = await this.beginOperation(initial);

    try {
      for (const conflict of conflicts) {
        await this.adapter.setThemeState(conflict.name, false);
      }
      if (!initialStates.get(target.cssLoaderName)) {
        await this.adapter.setThemeState(target.cssLoaderName, true);
      }

      const finalSnapshot = await this.adapter.inspect();
      requireReady(finalSnapshot);
      if (!sameSnapshotState(initial, expectedStates, finalSnapshot)) {
        throw new Error("CSS Loader did not confirm the complete requested theme state");
      }
      await this.completeSuccessfulOperation(recovery);
      const fixedHome = finalSnapshot.themes.find(theme => {
        const entry = catalogEntries.get(theme.name);
        if (!theme.enabled || !entry) return false;
        const mode = homeMode(entry, theme);
        return mode === "fixed" || mode === "exclusive";
      });
      return { ...finalSnapshot, displaced: conflicts.map(theme => theme.name), fixedHome: fixedHome?.name };
    } catch (activationError) {
      await this.restoreAfterFailure(recovery, "Activation");
      const detail = activationError instanceof Error ? activationError.message : "unknown failure";
      throw new ThemeActivationError("activation_failed", `Theme activation failed: ${detail}`);
    }
  }

  private async runDeactivation(
    themeId: string,
    catalog: readonly PublishedThemeRelease[],
  ): Promise<CssLoaderSnapshot> {
    const target = catalog.find((theme) => theme.catalogId === themeId);
    if (!target) throw new ThemeActivationError("unknown_theme", `Unknown published theme: ${themeId}`);

    const initial = await this.adapter.inspect();
    requireReady(initial);
    const installed = initial.themes.find((theme) => theme.name === target.cssLoaderName);
    if (!installed) throw new ThemeActivationError("not_installed", `${target.cssLoaderName} is not installed`);
    if (!installed.enabled) return initial;

    const initialStates = statesOf(initial);
    const expectedStates = new Map(initialStates);
    expectedStates.set(target.cssLoaderName, false);
    const recovery = await this.beginOperation(initial);
    try {
      await this.adapter.setThemeState(target.cssLoaderName, false);
      const finalSnapshot = await this.adapter.inspect();
      requireReady(finalSnapshot);
      if (!sameSnapshotState(initial, expectedStates, finalSnapshot)) {
        throw new Error("CSS Loader did not confirm the complete requested theme state");
      }
      await this.completeSuccessfulOperation(recovery);
      return finalSnapshot;
    } catch (deactivationError) {
      await this.restoreAfterFailure(recovery, "Deactivation");
      const detail = deactivationError instanceof Error ? deactivationError.message : "unknown failure";
      throw new ThemeActivationError("deactivation_failed", `Theme deactivation failed: ${detail}`);
    }
  }

  async reconcilePendingRecovery(): Promise<CssLoaderReadySnapshot | null> {
    let recovery = this.pendingRecovery;
    if (!recovery) {
      let durable: DurableThemeActivationRecovery | null;
      try {
        durable = await this.journal.pending();
      } catch (error) {
        if (journalErrorCode(error) === "mutation_unsettled") {
          throw new ThemeActivationError(
            "rollback_failed",
            "A previous CSS Loader mutation may still be running",
            true,
          );
        }
        console.warn("Theme activation recovery could not be inspected; continuing without it", error);
        return null;
      }
      if (!durable) return null;
      recovery = {
        journal: this.journal,
        transaction: durable.transaction,
        initial: durable.snapshot,
        status: "needed",
        failures: 0,
      };
      this.pendingRecovery = recovery;
    }
    if (recovery.status === "pending") {
      throw new ThemeActivationError(
        "rollback_failed",
        "The previous theme state is still being restored",
        true,
      );
    }
    if (recovery.status === "ready" && recovery.snapshot) {
      const current = await this.adapter.inspect();
      requireReady(current);
      if (this.isFullyRestored(recovery.initial, current)) {
        return this.acknowledgeRecovery(recovery, current);
      }
      recovery.status = "needed";
      recovery.snapshot = undefined;
    }
    // After repeated failures, never queue another CSS Loader reload: one that outlasts the timeout
    // would otherwise be relaunched forever. Once nothing is pending, put the previous states back
    // without reloading (the timed-out reloads never got that far), else keep the current state.
    if (recovery.failures >= MAX_RESTORATION_FAILURES) {
      const stillRestoring = () => new ThemeActivationError(
        "rollback_failed",
        "The previous theme state is still being restored",
        true,
      );
      if (this.adapter.hasPendingMutation()) throw stillRestoring();
      // CSS Loader away (Steam restarting): wait for it rather than spend a reapply on nothing.
      if ((await this.adapter.inspect()).status !== "ready") throw stillRestoring();
      let current: CssLoaderReadySnapshot | null = null;
      if ((recovery.reapplies ?? 0) < MAX_REAPPLIES && this.adapter.reapplyThemeStates) {
        recovery.reapplies = (recovery.reapplies ?? 0) + 1;
        try {
          current = await this.adapter.reapplyThemeStates(recovery.initial);
        } catch (error) {
          console.warn("Theme recovery could not reapply the previous theme states", error);
          if (this.adapter.hasPendingMutation() || recovery.reapplies < MAX_REAPPLIES) throw stillRestoring();
        }
      }
      if (!current) {
        const inspected = await this.adapter.inspect();
        if (inspected.status === "ready") current = inspected as CssLoaderReadySnapshot;
      }
      if (current && this.isFullyRestored(recovery.initial, current)) {
        try {
          await recovery.journal.settle(recovery.transaction);
          return await this.acknowledgeRecovery(recovery, current);
        } catch (error) {
          const detail = error instanceof Error ? `: ${error.message}` : "";
          throw new ThemeActivationError("rollback_failed", `The restored theme state could not be recorded${detail}`, true);
        }
      }
      try {
        await recovery.journal.settle(recovery.transaction);
      } catch (error) {
        console.warn("Theme recovery could not settle before keeping the current state", error);
      }
      const kept = await this.abandonRecovery(recovery);
      if (kept) return kept;
      throw stillRestoring();
    }
    try {
      const restored = await this.attemptRecovery(recovery);
      return await this.acknowledgeRecovery(recovery, restored);
    } catch (error) {
      recovery.failures += 1;
      if (this.adapter.hasPendingMutation()) {
        if (recovery.failures < MAX_RESTORATION_FAILURES) this.beginDeferredRecovery(recovery);
      } else if (recovery.failures >= MAX_RESTORATION_FAILURES) {
        const kept = await this.abandonRecovery(recovery);
        if (kept) return kept;
      }
      const detail = error instanceof Error ? `: ${error.message}` : "";
      throw new ThemeActivationError(
        "rollback_failed",
        `The previous theme state could not be restored${detail}`,
        true,
      );
    }
  }

  takeAbandonedRecovery(): boolean {
    const abandoned = this.recoveryAbandoned;
    this.recoveryAbandoned = false;
    return abandoned;
  }

  // A snapshot that CSS Loader can no longer reproduce (a theme removed or its patches changed)
  // would otherwise block every theme change forever, so the current state becomes the baseline.
  private async abandonRecovery(recovery: ActivationRecovery): Promise<CssLoaderReadySnapshot | null> {
    try {
      const current = await this.adapter.inspect();
      requireReady(current);
      await recovery.journal.acknowledge(recovery.transaction);
      if (this.pendingRecovery === recovery) this.pendingRecovery = null;
      this.recoveryAbandoned = true;
      return current;
    } catch {
      return null;
    }
  }

  private async restoreAfterFailure(
    recovery: ActivationRecovery,
    operationName: "Activation" | "Deactivation",
  ): Promise<void> {
    if (this.adapter.hasPendingMutation()) {
      this.beginDeferredRecovery(recovery);
      throw new ThemeActivationError(
        "rollback_failed",
        `${operationName} timed out; recovery is waiting for CSS Loader to settle`,
        true,
      );
    }
    try {
      await this.attemptRecovery(recovery);
      await this.acknowledgeRecovery(recovery, recovery.snapshot!);
    } catch (error) {
      recovery.failures += 1;
      if (this.adapter.hasPendingMutation() && recovery.failures < MAX_RESTORATION_FAILURES) {
        this.beginDeferredRecovery(recovery);
      }
      recovery.error = error;
      throw new ThemeActivationError(
        "rollback_failed",
        `${operationName} failed and the previous theme state could not be restored`,
        true,
      );
    }
  }

  private beginDeferredRecovery(recovery: ActivationRecovery): void {
    recovery.status = "pending";
    void this.performRecovery(recovery)
      .then(
        (snapshot) => {
          recovery.status = "ready";
          recovery.snapshot = snapshot;
          recovery.error = undefined;
        },
        (error: unknown) => {
          // A background reload that timed out again counts towards giving up, so a stuck Steam tab
          // does not cost twice as many reloads as the cap allows.
          if (this.adapter.hasPendingMutation()) recovery.failures += 1;
          recovery.status = "needed";
          recovery.error = error;
        },
      );
  }

  private async attemptRecovery(recovery: ActivationRecovery): Promise<CssLoaderReadySnapshot> {
    recovery.status = "pending";
    try {
      const snapshot = await this.performRecovery(recovery);
      recovery.status = "ready";
      recovery.snapshot = snapshot;
      recovery.error = undefined;
      return snapshot;
    } catch (error) {
      recovery.status = "needed";
      recovery.error = error;
      throw error;
    }
  }

  private async performRecovery(recovery: ActivationRecovery): Promise<CssLoaderReadySnapshot> {
    await this.adapter.waitForPendingMutation();
    await recovery.journal.settle(recovery.transaction);
    const restored = await this.adapter.restoreThemeSnapshot(recovery.initial);
    if (!this.isFullyRestored(recovery.initial, restored)) {
      throw new Error("The restored CSS Loader state does not match the activation snapshot");
    }
    return restored;
  }

  private isFullyRestored(
    initial: CssLoaderReadySnapshot,
    candidate: CssLoaderReadySnapshot,
  ): boolean {
    return sameSnapshotState(initial, statesOf(initial), candidate);
  }

  private async beginOperation(initial: CssLoaderReadySnapshot): Promise<ActivationRecovery> {
    let journal = this.journal;
    let transaction: string;
    try {
      transaction = await journal.begin(initial);
    } catch (error) {
      if (!NON_DURABLE_BEGIN_FAILURES.has(journalErrorCode(error))) {
        const detail = error instanceof Error ? `: ${error.message}` : "";
        throw new ThemeActivationError(
          "busy",
          `Theme activation recovery point is not ready${detail}`,
        );
      }
      console.warn("Theme activation continues without a durable recovery point", error);
      journal = new MemoryThemeActivationJournal();
      transaction = await journal.begin(initial);
    }
    const recovery: ActivationRecovery = {
      journal,
      transaction,
      initial: structuredClone(initial),
      status: "needed",
      failures: 0,
    };
    this.pendingRecovery = recovery;
    return recovery;
  }

  private async completeSuccessfulOperation(recovery: ActivationRecovery): Promise<void> {
    await recovery.journal.settle(recovery.transaction);
    await recovery.journal.acknowledge(recovery.transaction);
    if (this.pendingRecovery === recovery) this.pendingRecovery = null;
  }

  private async acknowledgeRecovery(
    recovery: ActivationRecovery,
    snapshot: CssLoaderReadySnapshot,
  ): Promise<CssLoaderReadySnapshot> {
    if (!this.isFullyRestored(recovery.initial, snapshot)) {
      recovery.status = "needed";
      throw new Error("Theme activation recovery verification failed");
    }
    await recovery.journal.acknowledge(recovery.transaction);
    if (this.pendingRecovery === recovery) this.pendingRecovery = null;
    return snapshot;
  }
}
