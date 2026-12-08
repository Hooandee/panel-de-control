import type { HudSnapshot, MetricId } from "../core/types";

export interface StreamPort {
  listen(handler: (snapshot: HudSnapshot) => void): () => void;
  watch(visible: boolean, metrics: string[], appid: number | null): Promise<boolean>;
}

/** Pushed backend snapshots, handed straight to the pieces that draw them; React never re-renders per snapshot. */
export class HudStream {
  private listeners = new Set<(snapshot: HudSnapshot) => void>();
  private last: HudSnapshot | null = null;
  private unlisten: (() => void) | null = null;
  private watched: string | null = null;

  constructor(private readonly port: StreamPort) {}

  start(): void {
    if (this.unlisten) return;
    this.unlisten = this.port.listen((snapshot) => {
      if (this.watched === null) return;
      this.last = snapshot;
      for (const listener of this.listeners) listener(snapshot);
    });
  }

  stop(): void {
    this.unlisten?.();
    this.unlisten = null;
    this.last = null;
  }

  latest(): HudSnapshot | null {
    return this.last;
  }

  subscribe(listener: (snapshot: HudSnapshot) => void): () => void {
    this.listeners.add(listener);
    return () => this.listeners.delete(listener);
  }

  /** `appid` is Steam's live id of the game, which gamescope also uses for non-Steam shortcuts. */
  async watch(visible: boolean, metrics: MetricId[], appid: number | null = null): Promise<void> {
    const sorted = visible ? [...new Set(metrics)].sort() : [];
    const live = visible ? appid : null;
    const key = visible ? `${live ?? ""}|${sorted.join(",")}` : null;
    if (key === this.watched) return;
    const previous = this.watched;
    this.watched = key;
    if (!visible) this.last = null;
    try {
      await this.port.watch(visible, sorted, live);
    } catch (error) {
      if (this.watched === key) this.watched = previous;
      console.warn("[hud:watch_failed]", error);
    }
  }

  /** Switches sampling off at the backend regardless of what was last sent, e.g. after a frontend reload. */
  async reset(): Promise<void> {
    this.watched = null;
    this.last = null;
    try {
      await this.port.watch(false, [], null);
    } catch (error) {
      console.warn("[hud:watch_failed]", error);
    }
  }
}
