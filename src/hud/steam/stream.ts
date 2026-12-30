import type { HudSnapshot, MetricId } from "../core/types";
import { hudFailed } from "./hudLog";

/** Steam's minutes played for a game, before this session, or null when it keeps none. */
export type PlaytimeReader = (appid: number) => number | null;

export interface StreamPort {
  listen(handler: (snapshot: HudSnapshot) => void): () => void;
  watch(visible: boolean, metrics: string[], appid: number | null): Promise<boolean>;
}

/** Pushed backend snapshots, handed straight to the pieces that draw them; React never re-renders per snapshot. */
export class HudStream {
  private listeners = new Set<(snapshot: HudSnapshot) => void>();
  private last: HudSnapshot | null = null;
  private receivedAt: number | null = null;
  private unlisten: (() => void) | null = null;
  private watched: string | null = null;
  private playtime: { appid: number; minutes: number | null } | null = null;

  constructor(private readonly port: StreamPort, private readonly readPlaytime?: PlaytimeReader) {}

  start(): void {
    if (this.unlisten) return;
    this.unlisten = this.port.listen((snapshot) => {
      if (this.watched === null) return;
      if (this.playtime) snapshot = this.withPlaytime(snapshot, this.playtime.minutes);
      this.last = snapshot;
      this.receivedAt = Date.now();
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

  /** When the last snapshot arrived, by this window's clock. */
  lastReceivedAt(): number | null {
    return this.receivedAt;
  }

  subscribe(listener: (snapshot: HudSnapshot) => void): () => void {
    this.listeners.add(listener);
    return () => this.listeners.delete(listener);
  }

  /**
   * Steam counts a session into its total when it ends, so the total read as the game starts, plus the session the
   * sampler measures, is the time played so far.
   */
  private withPlaytime(snapshot: HudSnapshot, minutes: number | null): HudSnapshot {
    const session = snapshot.values.session;
    const playtime = minutes === null || session === null || session === undefined ? null : minutes * 60 + session;
    return { ...snapshot, values: { ...snapshot.values, playtime } };
  }

  /** `appid` is Steam's live id of the game, which gamescope also uses for non-Steam shortcuts. */
  async watch(visible: boolean, metrics: MetricId[], appid: number | null = null): Promise<void> {
    const wanted = this.readPlaytime && visible && appid !== null && metrics.includes("playtime");
    if (!wanted) this.playtime = null;
    else if (this.playtime?.appid !== appid) this.playtime = { appid, minutes: this.readPlaytime?.(appid) ?? null };
    // The total is built on the session the backend measures, so it is asked for even when no piece shows it.
    const sorted = visible ? [...new Set(wanted ? [...metrics, "session" as MetricId] : metrics)].sort() : [];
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
      hudFailed("watch_failed", error);
    }
  }

  /** Switches sampling off at the backend regardless of what was last sent, e.g. after a frontend reload. */
  async reset(): Promise<void> {
    this.watched = null;
    this.last = null;
    try {
      await this.port.watch(false, [], null);
    } catch (error) {
      hudFailed("watch_failed", error);
    }
  }
}
