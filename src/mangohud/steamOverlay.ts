import { findModuleExport, findVar } from "@decky/ui";

import { recordUiEvent } from "../system/uiEvents";
import { analyticsConsent, type Consent } from "../system/productAnalytics";

export type SteamOverlayResolver = "global" | "module" | "unavailable";
export type SteamOverlayActivationOutcome =
  | "not_attempted"
  | "already_visible"
  | "confirmed"
  | "unavailable"
  | "exception"
  | "readback_timeout"
  | "readback_mismatch";

export type SteamOverlayDeactivationOutcome =
  | "not_attempted"
  | "already_hidden"
  | "confirmed"
  | "unavailable"
  | "exception"
  | "readback_timeout"
  | "readback_mismatch";

export interface SteamOverlayDeactivation {
  outcome: SteamOverlayDeactivationOutcome;
  before_level: number | null;
  observed_level: number | null;
}

export interface SteamOverlayActivation {
  outcome: SteamOverlayActivationOutcome;
  before_level: number | null;
  requested_level: number | null;
  observed_level: number | null;
}

export interface SteamOverlayDiagnostics {
  snapshot_status: "available" | "unavailable";
  resolver: SteamOverlayResolver;
  settings_available: boolean;
  read_available: boolean;
  write_available: boolean;
  raw_level: number | null;
  ui_level: number | null;
  master_enabled: boolean | null;
  service_state: number | null;
  show_over_steam: boolean | null;
  last_activation: SteamOverlayActivation;
  last_deactivation: SteamOverlayDeactivation;
}

interface SteamPerfSettings {
  perf_overlay_level?: unknown;
  perf_overlay_service_state?: unknown;
  is_show_perf_overlay_over_steam_enabled?: unknown;
}

interface SteamPerfStore {
  msgSettingsGlobal?: SteamPerfSettings;
  SetPerfOverlayLevel?: (level: number) => unknown;
}

type WritableSteamPerfStore = SteamPerfStore & {
  SetPerfOverlayLevel: (level: number) => unknown;
};

interface ResolvedSteamPerfStore {
  store: SteamPerfStore;
  resolver: Exclude<SteamOverlayResolver, "unavailable">;
}

type StoreResolver = () => ResolvedSteamPerfStore | null;
type Wait = (milliseconds: number) => Promise<void>;

interface SteamWebpackRuntime {
  (moduleId: string): unknown;
  m?: Record<string, unknown>;
}

interface SteamWebpackChunks {
  push(chunk: [unknown[], Record<string, never>, (runtime: SteamWebpackRuntime) => void]): unknown;
}

const HIDDEN_LEVEL = 0;
const FULL_HUD_LEVEL = 1;
const READBACK_DELAY_MS = 100;
// Steam applies a level write asynchronously; until then its store still reports
// the previous level, so a recent own write outranks the readback.
const PENDING_WRITE_MS = 2_000;
const DEFAULT_READBACK_ATTEMPTS = 10;

const NOT_ATTEMPTED: SteamOverlayActivation = {
  outcome: "not_attempted",
  before_level: null,
  requested_level: null,
  observed_level: null,
};

const NOT_DEACTIVATED: SteamOverlayDeactivation = {
  outcome: "not_attempted",
  before_level: null,
  observed_level: null,
};

const levelOrNull = (value: unknown): number | null => (
  typeof value === "number"
  && Number.isInteger(value)
  && value >= 0
  && value <= 4
    ? value
    : null
);

const serviceStateOrNull = (value: unknown): number | null => (
  typeof value === "number" && Number.isInteger(value) && value >= 0 && value <= 2
    ? value
    : null
);

const uiLevel = (raw: number | null): number | null => {
  if (raw === null) return null;
  return ({ 0: 0, 4: 1, 1: 2, 2: 3, 3: 4 } as Record<number, number>)[raw] ?? null;
};

const asStore = (candidate: unknown): SteamPerfStore | null => {
  if ((typeof candidate !== "object" || candidate === null) && typeof candidate !== "function") {
    return null;
  }
  return candidate as SteamPerfStore;
};

const getStoreSingleton = (candidate: unknown): SteamPerfStore | null => {
  const direct = asStore(candidate);
  if (direct?.msgSettingsGlobal || typeof direct?.SetPerfOverlayLevel === "function") {
    return direct;
  }
  if (typeof candidate === "function") {
    const singleton = (candidate as unknown as { Get?: () => unknown }).Get?.();
    return asStore(singleton);
  }
  return null;
};

const hasSetter = (store: SteamPerfStore | null): store is WritableSteamPerfStore => (
  typeof store?.SetPerfOverlayLevel === "function"
);

const isUsableStore = (store: SteamPerfStore | null): store is SteamPerfStore => {
  const level = levelOrNull(store?.msgSettingsGlobal?.perf_overlay_level);
  return level !== null && (level !== 0 || hasSetter(store));
};

const isSteamPerfStoreClass = (candidate: unknown): boolean => (
  typeof candidate === "function"
  && typeof (candidate as { Get?: unknown }).Get === "function"
  && typeof (candidate as { prototype?: { SetPerfOverlayLevel?: unknown } })
    .prototype?.SetPerfOverlayLevel === "function"
);

const steamPerfStoreClassFromModule = (module: unknown): unknown => {
  const candidates: unknown[] = [module];
  if ((typeof module === "object" && module !== null) || typeof module === "function") {
    try {
      const exports = module as { default?: unknown } & Record<string, unknown>;
      candidates.push(exports.default, ...Object.values(exports));
    } catch {
      return null;
    }
  }
  return candidates.find(isSteamPerfStoreClass) ?? null;
};

let cachedRuntimeStore: {
  chunks: SteamWebpackChunks;
  store: SteamPerfStore;
} | null = null;

const resolveCurrentRuntimeSteamPerfStore = (): SteamPerfStore | null => {
  const chunks = (window as unknown as { webpackChunksteamui?: SteamWebpackChunks })
    .webpackChunksteamui;
  if (!chunks || typeof chunks.push !== "function") {
    cachedRuntimeStore = null;
    return null;
  }
  if (cachedRuntimeStore?.chunks === chunks && isUsableStore(cachedRuntimeStore.store)) {
    return cachedRuntimeStore.store;
  }
  cachedRuntimeStore = null;

  let runtime: SteamWebpackRuntime | null = null;
  try {
    chunks.push([
      [`pdc-steam-overlay-${Date.now()}`],
      {},
      (currentRuntime: SteamWebpackRuntime) => { runtime = currentRuntime; },
    ]);
  } catch {
    return null;
  }
  const currentRuntime = runtime as SteamWebpackRuntime | null;
  if (!currentRuntime?.m) return null;

  // Steam can load this store after Decky's module snapshot was created.
  for (const [moduleId, factory] of Object.entries(currentRuntime.m)) {
    let source = "";
    try {
      source = Function.prototype.toString.call(factory);
    } catch {
      continue;
    }
    if (
      !source.includes("SetShowPerfOverlayOverSteamEnabled")
      || !source.includes("CreateSettingsUpdateRequest")
    ) continue;

    try {
      const storeClass = steamPerfStoreClassFromModule(currentRuntime(moduleId));
      const store = getStoreSingleton(storeClass);
      if (store) {
        if (isUsableStore(store)) cachedRuntimeStore = { chunks, store };
        return store;
      }
    } catch {
      continue;
    }
  }
  return null;
};

// Steam's Vite client does not export the class, and publishes the global only once its own performance menu opens.
const resolveScopedSteamPerfStore = (): SteamPerfStore | null => {
  try {
    return getStoreSingleton(findVar?.(isSteamPerfStoreClass));
  } catch {
    return null;
  }
};

const resolveSteamPerfStore: StoreResolver = () => {
  try {
    const globalStore = getStoreSingleton(
      (window as Window & { SystemPerfStore?: unknown }).SystemPerfStore,
    );
    if (isUsableStore(globalStore)) {
      return { store: globalStore, resolver: "global" };
    }

    const currentRuntimeStore = resolveCurrentRuntimeSteamPerfStore();
    if (isUsableStore(currentRuntimeStore)) {
      return { store: currentRuntimeStore, resolver: "module" };
    }

    const scopedStore = resolveScopedSteamPerfStore();
    if (hasSetter(scopedStore)) return { store: scopedStore, resolver: "module" };

    const storeClass = findModuleExport(isSteamPerfStoreClass);
    const moduleStore = getStoreSingleton(storeClass);
    if (isUsableStore(moduleStore)) {
      return { store: moduleStore, resolver: "module" };
    }

    if (hasSetter(globalStore)) return { store: globalStore, resolver: "global" };
    if (hasSetter(currentRuntimeStore)) {
      return { store: currentRuntimeStore, resolver: "module" };
    }
    if (hasSetter(moduleStore)) return { store: moduleStore, resolver: "module" };
    return globalStore ? { store: globalStore, resolver: "global" } : null;
  } catch {
    return null;
  }
};

const wait: Wait = (milliseconds) => new Promise((resolve) => {
  setTimeout(resolve, milliseconds);
});

export class SteamOverlayController {
  private lastActivation: SteamOverlayActivation = NOT_ATTEMPTED;
  private lastDeactivation: SteamOverlayDeactivation = NOT_DEACTIVATED;
  private deactivationInFlight: Promise<SteamOverlayDiagnostics> | null = null;
  private lastWrite: { level: number; at: number } | null = null;
  private levelBeforeHide: number | null = null;
  private activationInFlight: Promise<SteamOverlayDiagnostics> | null = null;
  private activationGeneration = 0;

  constructor(
    private readonly resolveStore: StoreResolver = resolveSteamPerfStore,
    private readonly waitForReadback: Wait = wait,
    private readonly readbackAttempts = DEFAULT_READBACK_ATTEMPTS,
    private readonly now: () => number = () => Date.now(),
  ) {}

  diagnostics(): SteamOverlayDiagnostics {
    let resolved: ResolvedSteamPerfStore | null = null;
    try {
      resolved = this.resolveStore();
    } catch {
      resolved = null;
    }
    const settings = resolved?.store.msgSettingsGlobal;
    const rawLevel = levelOrNull(settings?.perf_overlay_level);
    const serviceState = serviceStateOrNull(settings?.perf_overlay_service_state);
    return {
      snapshot_status: rawLevel === null ? "unavailable" : "available",
      resolver: resolved?.resolver ?? "unavailable",
      settings_available: Boolean(settings),
      read_available: rawLevel !== null,
      write_available: typeof resolved?.store.SetPerfOverlayLevel === "function",
      raw_level: rawLevel,
      ui_level: uiLevel(rawLevel),
      master_enabled: rawLevel === null ? null : rawLevel !== 0,
      service_state: serviceState,
      show_over_steam: typeof settings?.is_show_perf_overlay_over_steam_enabled === "boolean"
        ? settings.is_show_perf_overlay_over_steam_enabled
        : null,
      last_activation: { ...this.lastActivation },
      last_deactivation: { ...this.lastDeactivation },
    };
  }

  ensureFullHudVisible(): Promise<SteamOverlayDiagnostics> {
    if (this.activationInFlight) return this.activationInFlight;
    this.activationGeneration += 1;
    this.deactivationInFlight = null;
    const activation = this.activateFullHud(this.activationGeneration);
    this.activationInFlight = activation;
    const clear = () => {
      if (this.activationInFlight === activation) this.activationInFlight = null;
    };
    void activation.then(clear, clear);
    return activation;
  }

  /** Seeds the level a later `ensureFullHudVisible` restores, for a hide done before this session. */
  rememberHiddenLevel(level: number | null): void {
    if (this.levelBeforeHide !== null) return;
    if (levelOrNull(level) === null || level === HIDDEN_LEVEL) return;
    this.levelBeforeHide = level;
  }

  cancelActivation(): void {
    this.activationGeneration += 1;
    this.activationInFlight = null;
  }

  // Panel's presets.conf is removed when its HUD is switched off, so any visible Steam
  // level falls back to MangoHud's built-in preset (the full stock HUD). Hiding the
  // level is what makes "Show HUD" off actually hide the overlay; the hidden level is
  // restored when the HUD is switched back on.
  ensureHudHidden(): Promise<SteamOverlayDiagnostics> {
    if (this.deactivationInFlight) return this.deactivationInFlight;
    this.cancelActivation();
    const deactivation = this.hideHud(this.activationGeneration);
    this.deactivationInFlight = deactivation;
    const clear = () => {
      if (this.deactivationInFlight === deactivation) this.deactivationInFlight = null;
    };
    void deactivation.then(clear, clear);
    return deactivation;
  }

  private finishDeactivation(
    outcome: SteamOverlayDeactivationOutcome,
    beforeLevel: number | null,
    observedLevel: number | null,
  ): SteamOverlayDiagnostics {
    this.lastDeactivation = {
      outcome,
      before_level: beforeLevel,
      observed_level: observedLevel,
    };
    recordUiEvent(
      "hud",
      "steam_overlay_hide",
      { ...this.lastDeactivation },
      outcome === "confirmed" || outcome === "already_hidden",
    );
    return this.diagnostics();
  }

  private async hideHud(generation: number): Promise<SteamOverlayDiagnostics> {
    const before = this.diagnostics().raw_level ?? await this.readHydratedLevel();
    if (generation !== this.activationGeneration) return this.diagnostics();
    if (before === null) return this.finishDeactivation("unavailable", null, null);
    const pending = this.pendingWrite();
    if (before === HIDDEN_LEVEL && (pending === null || pending === HIDDEN_LEVEL)) {
      return this.finishDeactivation("already_hidden", before, before);
    }
    const store = this.resolveStore()?.store;
    const setter = store?.SetPerfOverlayLevel;
    if (!store || typeof setter !== "function") {
      return this.finishDeactivation("unavailable", before, before);
    }
    try {
      this.writeLevel(store, setter, HIDDEN_LEVEL);
    } catch {
      return this.finishDeactivation("exception", before, this.diagnostics().raw_level);
    }
    const restorable = before !== HIDDEN_LEVEL ? before : pending;
    if (restorable !== null && restorable !== HIDDEN_LEVEL) this.levelBeforeHide = restorable;
    const observed = await this.awaitLevel(HIDDEN_LEVEL);
    if (generation !== this.activationGeneration) return this.diagnostics();
    const outcome = observed === HIDDEN_LEVEL
      ? "confirmed"
      : observed === before
        ? "readback_timeout"
        : "readback_mismatch";
    return this.finishDeactivation(outcome, before, observed);
  }

  private async readHydratedLevel(): Promise<number | null> {
    let level = this.diagnostics().raw_level;
    for (let attempt = 0; level === null && attempt < this.readbackAttempts; attempt += 1) {
      await this.waitForReadback(READBACK_DELAY_MS);
      level = this.diagnostics().raw_level;
    }
    return level;
  }

  private async awaitLevel(target: number): Promise<number | null> {
    let observed = this.diagnostics().raw_level;
    for (let attempt = 0; attempt < this.readbackAttempts && observed !== target; attempt += 1) {
      await this.waitForReadback(READBACK_DELAY_MS);
      observed = this.diagnostics().raw_level;
    }
    return observed;
  }

  private writeLevel(
    store: SteamPerfStore,
    setter: (level: number) => unknown,
    level: number,
  ): void {
    setter.call(store, level);
    this.lastWrite = { level, at: this.now() };
  }

  private pendingWrite(): number | null {
    const write = this.lastWrite;
    return write && this.now() - write.at < PENDING_WRITE_MS ? write.level : null;
  }

  private finishActivation(
    consent: Consent,
    outcome: SteamOverlayActivationOutcome,
    beforeLevel: number | null,
    requestedLevel: number | null,
    observedLevel: number | null,
  ): SteamOverlayDiagnostics {
    this.lastActivation = {
      outcome,
      before_level: beforeLevel,
      requested_level: requestedLevel,
      observed_level: observedLevel,
    };
    recordUiEvent("hud", "steam_overlay_level", { ...this.lastActivation }, outcome === "confirmed" || outcome === "already_visible", consent);
    return this.diagnostics();
  }

  private async activateFullHud(generation: number): Promise<SteamOverlayDiagnostics> {
    const consent = analyticsConsent();
    const before = this.diagnostics().raw_level ?? await this.readHydratedLevel();
    if (generation !== this.activationGeneration) return this.diagnostics();
    if (before === null) {
      return this.finishActivation(consent, "unavailable", null, null, null);
    }
    if (before !== HIDDEN_LEVEL && this.pendingWrite() !== HIDDEN_LEVEL) {
      this.levelBeforeHide = null;
      return this.finishActivation(consent, "already_visible", before, null, before);
    }

    const target = this.levelBeforeHide ?? FULL_HUD_LEVEL;
    const resolved = this.resolveStore();
    const store = resolved?.store;
    const setter = store?.SetPerfOverlayLevel;
    if (!store || typeof setter !== "function") {
      return this.finishActivation(consent, "unavailable", before, target, before);
    }

    try {
      this.writeLevel(store, setter, target);
    } catch {
      return this.finishActivation(
        consent,
        "exception",
        before,
        target,
        this.diagnostics().raw_level,
      );
    }
    const observed = await this.awaitLevel(target);
    if (observed === target) this.levelBeforeHide = null;
    const outcome = observed === target
      ? "confirmed"
      : observed === before
        ? "readback_timeout"
        : "readback_mismatch";
    return this.finishActivation(consent, outcome, before, target, observed);
  }
}

export const steamOverlay = new SteamOverlayController();
