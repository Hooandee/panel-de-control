import type { PadAction, PadInput } from "../../platform/inputShortcut";
import type { FocusPort } from "../../platform/gameFocus";
import type { GameSessionPort } from "../../platform/gameSessions";
import type { RunningGame } from "../../tdp/runningGame";
import type { HudSettings, HudState } from "../core/types";
import type { HudStream } from "./stream";
import { hudFailed } from "./hudLog";

export interface HudRpcPort extends Partial<PadInput> {
  getState(): Promise<HudState>;
  save(settings: HudSettings): Promise<HudSettings>;
}

export interface HudRuntimeDeps {
  gameSessions: GameSessionPort;
  focus?: FocusPort;
  stream: HudStream;
  rpc: HudRpcPort;
}

const LOAD_RETRY_MS = [3000, 10000, 30000];

export interface HudView {
  state: HudState | null;
  game: RunningGame | null;
  /** Big Picture's own menus are in front of the running game. */
  steamInFront: boolean;
  overlayMounted: boolean;
  hiddenByShortcut?: boolean;
  /** The last attempt to load the settings failed and none is held. */
  loadFailed: boolean;
}

/** Settings, running game and stream for the overlay and the HUD section. Saves are optimistic, one RPC at a time. */
export class HudRuntime {
  readonly stream: HudStream;
  private view: HudView;
  private listeners = new Set<() => void>();
  private stopGames: (() => void) | null = null;
  private stopFocus: (() => void) | null = null;
  private saving: Promise<void> | null = null;
  private savedShortcut?: string;
  private pending: HudSettings | null = null;
  private loading: Promise<void> = Promise.resolve();
  private stopped = false;
  private loadRetries = 0;
  private loadRetryTimer: ReturnType<typeof setTimeout> | null = null;

  constructor(private readonly deps: HudRuntimeDeps) {
    this.stream = deps.stream;
    this.view = { state: null, game: deps.gameSessions.current(), steamInFront: false, overlayMounted: false, loadFailed: false };
  }

  start(): void {
    this.stream.start();
    void this.stream.reset();
    this.stopGames = this.deps.gameSessions.subscribe((game) => {
      this.update({ game, hiddenByShortcut: false });
      if (game) void this.refreshCapabilities();
    });
    this.stopFocus = this.deps.focus?.subscribe((steamInFront) => this.update({ steamInFront })) ?? null;
    this.loading = this.reload();
  }

  /** Resolves once the first settings load has finished, successfully or not. */
  whenLoaded(): Promise<void> {
    return this.loading;
  }

  async stop(): Promise<void> {
    this.stopped = true;
    if (this.loadRetryTimer !== null) clearTimeout(this.loadRetryTimer);
    this.loadRetryTimer = null;
    this.stopGames?.();
    this.stopGames = null;
    this.stopFocus?.();
    this.stopFocus = null;
    this.listeners.clear();
    await this.stream.watch(false, []);
    this.stream.stop();
  }

  async reload(): Promise<void> {
    try {
      this.adopt(await this.deps.rpc.getState());
      this.loadRetries = 0;
    } catch (error) {
      hudFailed("state_failed", error);
      if (!this.view.state) {
        this.update({ loadFailed: true });
        this.retryLoad();
      }
    }
  }

  /** What the backend can show changes with the game (frame stats, TDP): only capabilities are taken, so a save in flight is never overwritten. */
  async refreshCapabilities(): Promise<void> {
    try {
      const { capabilities, fpsSource } = await this.deps.rpc.getState();
      const current = this.view.state;
      if (current && !this.stopped) this.update({ state: { ...current, capabilities, fpsSource } });
    } catch (error) {
      hudFailed("capabilities_failed", error);
    }
  }

  private retryLoad(): void {
    if (this.stopped || this.loadRetryTimer !== null) return;
    const delay = LOAD_RETRY_MS[Math.min(this.loadRetries, LOAD_RETRY_MS.length - 1)];
    this.loadRetries++;
    this.loadRetryTimer = setTimeout(() => {
      this.loadRetryTimer = null;
      void this.reload();
    }, delay);
  }

  adopt(state: HudState): void {
    this.savedShortcut = state.settings.shortcut;
    this.update({ state, loadFailed: false });
  }

  snapshot = (): HudView => this.view;

  subscribe = (listener: () => void): (() => void) => {
    this.listeners.add(listener);
    return () => this.listeners.delete(listener);
  };

  onPadPreview(handler: (chord: string) => void) {
    return this.deps.rpc.onPadPreview?.(handler);
  }

  async recordPad(action: PadAction): Promise<string | null> {
    return this.deps.rpc.recordPad?.(action) ?? null;
  }

  async setShortcut(shortcut: string | undefined): Promise<boolean> {
    const settings = this.view.state?.settings;
    if (!settings) return false;
    await this.save({ ...settings, shortcut });
    if (this.savedShortcut === shortcut) return true;
    const current = this.view.state;
    if (current && current.settings.shortcut === shortcut) {
      this.update({ state: { ...current, settings: { ...current.settings, shortcut: this.savedShortcut } } });
    }
    return false;
  }

  shortcutAppid(): number | null {
    const { state, game, steamInFront } = this.view;
    const settings = state?.settings;
    return !this.stopped && !steamInFront && settings?.enabled && settings.mode === "v2" && settings.shortcut && game
      ? game.liveAppid : null;
  }

  toggleShortcut(appid: number): void {
    if (appid === this.shortcutAppid()) this.update({ hiddenByShortcut: !this.view.hiddenByShortcut });
  }

  markOverlayMounted(): void {
    if (!this.view.overlayMounted) this.update({ overlayMounted: true });
  }

  save(settings: HudSettings): Promise<void> {
    const current = this.view.state;
    if (current) this.update({ state: { ...current, settings } });
    this.pending = settings;
    if (!this.saving) this.saving = this.flush().finally(() => (this.saving = null));
    return this.saving;
  }

  whenSaved(): Promise<void> {
    return this.saving ?? Promise.resolve();
  }

  private async flush(): Promise<void> {
    while (this.pending) {
      const next = this.pending;
      this.pending = null;
      try {
        const saved = await this.deps.rpc.save(next);
        this.savedShortcut = saved.shortcut;
        const current = this.view.state;
        if (!this.pending && current) this.update({ state: { ...current, settings: saved } });
      } catch (error) {
        hudFailed("save_failed", error);
        await this.reload();
      }
    }
  }

  private update(patch: Partial<HudView>): void {
    const next = { ...this.view, ...patch };
    const settings = next.state?.settings;
    if (next.hiddenByShortcut && (!settings?.enabled || settings.mode !== "v2" || settings.shortcut !== this.view.state?.settings.shortcut)) {
      next.hiddenByShortcut = false;
    }
    this.view = next;
    for (const listener of this.listeners) listener();
  }
}
