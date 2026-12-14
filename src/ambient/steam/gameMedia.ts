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
  trailer: GameTrailer | null;
  theme: GameTheme | null;
}

export interface Jingle {
  url: string;
  game: string;
  creator: string;
  pack: string;
  tier: string;
}

export interface GameSelection {
  appid: string;
  media: GameMedia;
  jingle: Jingle | null;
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
  private settled: GameSelection | null = null;
  private generation = 0;
  private packs = "";
  private timer: ReturnType<typeof setTimeout> | null = null;
  private readonly cache = new Map<string, GameMedia>();

  private readonly prefetching = new Set<string>();

  constructor(
    private readonly lookup: (appid: string) => Promise<GameMedia>,
    private readonly onChange: () => void,
    private readonly neighbors: () => string[] = () => [],
    private readonly onRequest: (appid: string) => void = () => undefined,
    private readonly jingle?: (appid: string) => Promise<Jingle | null>,
  ) {}

  select(appid: string | null, packs = ""): void {
    if (appid === this.selected && packs === this.packs) return;
    this.packs = packs;
    this.generation++;
    this.resolved = null;
    this.selected = appid;
    if (this.timer !== null) clearTimeout(this.timer);
    this.timer = null;
    if (this.settled) {
      this.settled = null;
      this.onChange();
    }
    if (!appid) return;
    this.timer = setTimeout(() => {
      this.timer = null;
      void this.resolve(appid);
    }, SETTLE_MS);
  }

  current(): GameSelection | null {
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

  private async resolve(appid: string): Promise<void> {
    const generation = this.generation;
    const cached = this.cache.get(appid);
    if (!cached) {
      try { this.onRequest(appid); } catch {}
    }
    const pending = cached ?? this.lookup(appid).catch(() => ({ trailer: null, theme: null }));
    // The local catalogue can answer before either store. Never cache its answer across selections.
    const jingle = this.packs && this.jingle ? await this.jingle(appid).catch(() => null) : null;
    if (generation !== this.generation) return;
    if (jingle && !cached) {
      this.settled = { appid, jingle, media: { trailer: null, theme: null } };
      this.onChange();
    }
    const media = await pending;
    if (generation !== this.generation) return;
    this.cache.set(appid, media);
    this.resolved = appid;
    if (media.trailer || media.theme || jingle) this.settled = { appid, media, jingle };
    this.onChange();
    void this.prefetch(generation);
  }

  private async prefetch(generation: number): Promise<void> {
    for (const appid of this.neighbors()) {
      if (generation !== this.generation) return;
      if (this.packs && this.jingle && typeof Audio === "function") {
        const clip = await this.jingle(appid).catch(() => null);
        if (generation !== this.generation) return;
        if (clip) {
          const audio = new Audio();
          audio.preload = "auto";
          audio.src = clip.url;
        }
      }
      if (this.cache.has(appid) || this.prefetching.has(appid)) continue;
      this.prefetching.add(appid);
      try {
        this.cache.set(appid, await this.lookup(appid));
      } catch {
        /* a failed lookup is retried when the game is selected */
      } finally {
        this.prefetching.delete(appid);
      }
    }
  }
}

const CLIP_LIMIT_MS = 12000;
const CLIP_START_MS = 3500;
const THEME_START_MS = 8000;

/** Resolving a URL doesn't guarantee playback: only a fulfilled play() can take over the user's music. */
export class ThemeAudio {
  private audio: HTMLAudioElement | null = null;
  private watchdog: ReturnType<typeof setTimeout> | null = null;
  private started = false;
  private readonly fades = new Map<HTMLAudioElement, ReturnType<typeof setInterval>>();

  constructor(private readonly create: () => HTMLAudioElement | null) {}

  get url(): string | null {
    return this.audio?.getAttribute("src") ?? null;
  }

  play(url: string, volume: number, clip?: { loop: boolean; finish: (failed: boolean) => void }, changed?: (failed: boolean) => void): boolean {
    if (this.audio && this.url === url && this.audio.loop === (clip?.loop ?? true)) return this.started;
    this.clearWatchdog();
    if (this.audio) this.silence(this.audio);
    this.started = false;
    const audio = this.create();
    this.audio = audio;
    if (!audio) return false;
    audio.src = url;
    audio.loop = clip?.loop ?? true;
    audio.volume = 0;
    const finish = (failed: boolean) => {
      if (this.audio !== audio) return;
      this.stop();
      (clip?.finish ?? changed)?.(failed);
    };
    audio.onerror = () => finish(true);
    audio.onended = () => finish(!clip);
    const watch = () => {
      this.clearWatchdog();
      this.watchdog = setTimeout(() => finish(true), clip ? CLIP_START_MS : THEME_START_MS);
    };
    watch();
    audio.onwaiting = () => {
      if (this.started && (audio.loop || !clip)) watch();
    };
    audio.onplaying = () => {
      if (this.started && audio.loop) this.clearWatchdog();
    };
    void audio.play().then(() => {
      if (this.audio !== audio) return;
      this.clearWatchdog();
      this.started = true;
      this.ramp(audio, Math.max(0, Math.min(1, volume)));
      if (clip && !clip.loop) this.watchdog = setTimeout(() => finish(false), CLIP_LIMIT_MS);
      changed?.(false);
    }, () => finish(true));
    return false;
  }

  private clearWatchdog(): void {
    if (this.watchdog !== null) clearTimeout(this.watchdog);
    this.watchdog = null;
  }

  stop(): void {
    this.clearWatchdog();
    const audio = this.audio;
    this.audio = null;
    if (audio) {
      audio.onerror = audio.onended = audio.onwaiting = audio.onplaying = null;
      if (this.started) this.ramp(audio, 0, () => this.silence(audio));
      else this.silence(audio);
    }
  }

  private silence(audio: HTMLAudioElement): void {
    audio.onerror = audio.onended = audio.onwaiting = audio.onplaying = null;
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
