export interface GameTrailer {
  url: string;
  poster: string;
  title: string;
}

export interface GameTheme {
  url: string;
  title: string;
  artist: string;
}

export interface GameMedia {
  retry?: boolean;
  refreshAfterMs?: number;
  trailer: GameTrailer | null;
  theme: GameTheme | null;
}

/** Resting on a game this long starts its trailer and music; skimming past games stays quiet. */
export const SETTLE_MS = 1500;

/**
 * Follows the game selected on Home and, once the selection settles, looks up its official media.
 * Only the settled game's media is ever reported, so a late answer for a game already left is dropped.
 */
export class GameMediaDirector {
  private selected: string | null = null;
  private resolved: string | null = null;
  private settled: { appid: string; media: GameMedia } | null = null;
  private timer: ReturnType<typeof setTimeout> | null = null;
  private generation = 0;
  private readonly cache = new Map<string, { media: GameMedia; expires: number }>();

  private readonly prefetching = new Set<string>();

  constructor(
    private readonly lookup: (appid: string) => Promise<GameMedia>,
    private readonly onChange: () => void,
    private readonly neighbors: () => string[] = () => [],
    private readonly onRequest: (appid: string) => void = () => undefined,
  ) {}

  select(appid: string | null): void {
    if (appid === this.selected) return;
    this.selected = appid;
    this.generation++;
    if (this.timer !== null) clearTimeout(this.timer);
    this.timer = null;
    if (this.settled) {
      this.settled = null;
      this.onChange();
    }
    if (!appid) return;
    this.schedule(appid, SETTLE_MS);
  }

  private schedule(appid: string, delay: number): void {
    this.timer = setTimeout(() => {
      this.timer = null;
      void this.resolve(appid, this.generation);
    }, delay);
  }

  current(): { appid: string; media: GameMedia } | null {
    return this.settled;
  }

  /** A game is selected and its media is not known yet: the settle wait or the lookup is running. */
  pending(): boolean {
    return this.selected !== null && this.resolved !== this.selected;
  }

  dispose(): void {
    this.generation++;
    if (this.timer !== null) clearTimeout(this.timer);
    this.timer = null;
    this.selected = null;
    this.resolved = null;
    this.settled = null;
  }

  private async load(appid: string, generation = this.generation): Promise<GameMedia> {
    const cached = this.cache.get(appid);
    if (cached && cached.expires > Date.now()) return cached.media;
    const media = await this.lookup(appid);
    if (generation !== this.generation) return media;
    const fallback = media.trailer && media.theme ? 7 * 24 * 60 : 30;
    const ttl = media.retry ? 60_000 : media.refreshAfterMs ?? fallback * 60_000;
    this.cache.set(appid, { media, expires: Date.now() + ttl });
    return media;
  }

  private async resolve(appid: string, generation: number): Promise<void> {
    if ((this.cache.get(appid)?.expires ?? 0) <= Date.now()) {
      try { this.onRequest(appid); } catch {}
    }
    const result = await this.load(appid, generation).catch(() => null);
    if (generation !== this.generation) return;
    const cached = this.cache.get(appid);
    const media = result ?? cached?.media;
    if (!result) this.schedule(appid, 60_000);
    else if (cached) this.schedule(appid, Math.max(1, cached.expires - Date.now()));
    this.resolved = appid;
    this.settled = media && (media.trailer || media.theme) ? { appid, media } : null;
    this.onChange();
    void this.prefetch(appid);
  }

  /** Once a game has settled, its neighbours' links are looked up one at a time; no media is loaded. */
  private async prefetch(from: string): Promise<void> {
    for (const appid of this.neighbors()) {
      if (this.selected !== from) return;
      if (this.cache.has(appid) || this.prefetching.has(appid)) continue;
      this.prefetching.add(appid);
      try {
        await this.load(appid);
      } catch {
        /* a failed lookup is retried when the game is selected */
      } finally {
        this.prefetching.delete(appid);
      }
    }
  }
}

/** The soundtrack preview, faded in over whatever Ambiente was playing and faded out when left. */
export class ThemeAudio {
  private audio: HTMLAudioElement | null = null;
  private readonly fades = new Map<HTMLAudioElement, ReturnType<typeof setInterval>>();

  constructor(private readonly create: () => HTMLAudioElement | null, private readonly failed = (_url: string) => {}) {}

  get url(): string | null {
    return this.audio?.getAttribute("src") ?? null;
  }

  play(url: string, volume: number): void {
    if (this.url === url) return;
    if (this.audio) this.silence(this.audio);
    this.audio = null;
    const audio = this.create();
    if (!audio) { queueMicrotask(() => this.failed(url)); return; }
    audio.src = url;
    audio.loop = true;
    audio.volume = 0;
    this.audio = audio;
    const fail = () => {
      if (this.audio !== audio) return;
      this.audio = null;
      this.silence(audio);
      this.failed(url);
    };
    audio.onerror = fail;
    try { void audio.play().catch(fail); } catch { fail(); return; }
    this.ramp(audio, Math.max(0, Math.min(1, volume)));
  }

  stop(): void {
    const audio = this.audio;
    this.audio = null;
    if (audio) this.ramp(audio, 0, () => this.silence(audio));
  }

  private silence(audio: HTMLAudioElement): void {
    audio.onerror = null;
    const fade = this.fades.get(audio);
    if (fade !== undefined) clearInterval(fade);
    this.fades.delete(audio);
    audio.pause();
    audio.removeAttribute("src");
    audio.load();
  }

  private ramp(audio: HTMLAudioElement, target: number, then?: () => void): void {
    const running = this.fades.get(audio);
    if (running !== undefined) clearInterval(running);
    const fade = setInterval(() => {
      const gap = target - audio.volume;
      audio.volume = Math.abs(gap) <= FADE_STEP ? target : audio.volume + Math.sign(gap) * FADE_STEP;
      if (audio.volume !== target) return;
      clearInterval(fade);
      this.fades.delete(audio);
      then?.();
    }, FADE_TICK_MS);
    this.fades.set(audio, fade);
  }
}

const FADE_STEP = 0.08;
const FADE_TICK_MS = 60;
