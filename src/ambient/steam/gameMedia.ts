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
  themeState?: "pending" | "ready";
  download?: string | null;
}

/** Resting on a game this long starts its trailer and music; skimming past games stays quiet. */
export const SETTLE_MS = 1500;

async function optionalLookup<T>(lookup: Promise<T>, timeout = 1200): Promise<T | null> {
  let timer: ReturnType<typeof setTimeout> | undefined;
  try {
    return await Promise.race([
      lookup,
      new Promise<null>((resolve) => { timer = setTimeout(() => resolve(null), timeout); }),
    ]);
  } catch {
    return null;
  } finally { clearTimeout(timer); }
}

export class GameMediaDirector {
  private selected: string | null = null;
  private resolved: string | null = null;
  private settled: GameSelection | null = null;
  private generation = 0;
  private packs = "";
  private timer: ReturnType<typeof setTimeout> | null = null;
  private downloadTimer: ReturnType<typeof setTimeout> | null = null;
  private readonly cache = new Map<string, Promise<GameMedia>>();

  constructor(
    private readonly lookup: (appid: string, kind: keyof GameMedia) => Promise<GameMedia>,
    private readonly onChange: () => void,
    private readonly neighbors: () => string[] = () => [],
    private readonly onRequest: (appid: string) => void = () => undefined,
    private readonly jingle?: (appid: string) => Promise<Jingle | null>,
    private readonly download?: (appid: string) => Promise<{ url: string | null; pending: boolean }>,
  ) {}

  select(appid: string | null, packs = ""): void {
    if (appid === this.selected) {
      if (packs === this.packs) return;
      this.packs = packs;
      if (this.settled?.jingle && !packs.split(",").includes(this.settled.jingle.pack)) {
        this.settled.jingle = null;
      }
      this.catalogReady();
      return;
    }
    this.packs = packs;
    this.generation++;
    this.resolved = null;
    this.selected = appid;
    this.cancelDownloadCheck();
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

  catalogReady(): void {
    if (!this.selected || this.timer !== null || this.settled?.jingle) return;
    this.generation++;
    void this.resolve(this.selected);
  }

  /** A game is selected and its media is not known yet: the settle wait or the lookup is running. */
  pending(): boolean {
    return this.selected !== null && this.resolved !== this.selected;
  }

  dispose(): void {
    this.cancelDownloadCheck();
    this.generation++;
    if (this.timer !== null) clearTimeout(this.timer);
    this.timer = null;
    this.selected = null;
    this.resolved = null;
    this.settled = null;
  }

  requestTheme(selection: GameSelection, downloads = false): void {
    if (selection.themeState) return;
    selection.themeState = "pending";
    if (downloads && this.download) void this.checkDownload(selection, 0);
    else this.requestPreview(selection);
  }

  refreshDownload(appid: string): void {
    if (this.settled?.appid !== appid) return;
    this.cancelDownloadCheck();
    this.settled = { ...this.settled };
    void this.checkDownload(this.settled, 0);
  }

  private cancelDownloadCheck(): void {
    if (this.downloadTimer !== null) clearTimeout(this.downloadTimer);
    this.downloadTimer = null;
  }

  private async checkDownload(selection: GameSelection, attempt: number): Promise<void> {
    if (!this.download) return;
    const result = await optionalLookup(this.download(selection.appid));
    if (selection !== this.settled) return;
    if (result?.url) {
      selection.download = result.url;
      selection.themeState = "ready";
      this.onChange();
    } else if (!attempt || selection.download) this.requestPreview(selection);
    if (result?.pending && attempt < 60) {
      this.downloadTimer = setTimeout(() => void this.checkDownload(selection, attempt + 1), 2500);
    }
  }

  requestPreview(selection: GameSelection): void {
    this.cancelDownloadCheck();
    selection.download = null;
    selection.themeState = "pending";
    void this.mediaFor(selection.appid, "theme").then(({ theme }) => {
      if (selection !== this.settled) return;
      selection.media.theme = theme;
      selection.themeState = "ready";
      this.onChange();
    });
  }

  private mediaFor(appid: string, kind: keyof GameMedia): Promise<GameMedia> {
    const key = `${kind}:${appid}`;
    const cached = this.cache.get(key);
    if (cached) return cached;
    const pending = optionalLookup(this.lookup(appid, kind), 5000).then((media) => {
      if (media) return media;
      this.cache.delete(key);
      return { trailer: null, theme: null };
    });
    this.cache.set(key, pending);
    return pending;
  }

  private async resolve(appid: string): Promise<void> {
    const generation = this.generation;
    if (!this.cache.has(`trailer:${appid}`)) {
      try { this.onRequest(appid); } catch {}
    }
    const pending = this.mediaFor(appid, "trailer");
    const jingle = this.packs && this.jingle ? await optionalLookup(this.jingle(appid)) : null;
    if (generation !== this.generation) return;
    this.settled ??= { appid, jingle, media: { trailer: null, theme: null } };
    this.settled.jingle = jingle;
    this.onChange();
    const { trailer } = await pending;
    if (generation !== this.generation) return;
    this.resolved = appid;
    this.settled.media.trailer = trailer;
    this.onChange();
    void this.prefetch(generation);
  }

  private async prefetch(generation: number): Promise<void> {
    for (const appid of this.neighbors()) {
      if (generation !== this.generation) return;
      await this.mediaFor(appid, "trailer");
    }
  }
}

const CLIP_LIMIT_SECONDS = 12;
const CLIP_START_MS = 3500;
const THEME_START_MS = 8000;

/** Resolving a URL doesn't guarantee playback: only a fulfilled play() can take over the user's music. */
export class ThemeAudio {
  private audio: HTMLAudioElement | null = null;
  private watchdog: ReturnType<typeof setTimeout> | null = null;
  private volume = 0;
  private started = false;
  private readonly fades = new Map<HTMLAudioElement, ReturnType<typeof setInterval>>();

  constructor(private readonly create: () => HTMLAudioElement | null) {}

  get url(): string | null {
    return this.audio?.getAttribute("src") ?? null;
  }

  play(url: string, volume: number, clip?: { loop: boolean; finish: (failed: boolean) => void }, changed?: (failed: boolean) => void): boolean {
    const target = Math.max(0, Math.min(1, volume));
    if (this.audio && this.url === url && this.audio.loop === (clip?.loop ?? true)) {
      if (this.started && this.volume !== target) this.ramp(this.audio, target);
      this.volume = target;
      return this.started;
    }
    this.stop(false);
    this.volume = target;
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
    audio.onwaiting = () => { if (this.started && !this.watchdog) watch(); };
    audio.onplaying = () => { if (this.started) this.clearWatchdog(); };
    if (clip && !clip.loop) audio.ontimeupdate = () => {
      if (audio.currentTime >= CLIP_LIMIT_SECONDS) finish(false);
    };
    void audio.play().then(() => {
      if (this.audio !== audio) return;
      this.clearWatchdog();
      this.started = true;
      this.ramp(audio, this.volume);
      changed?.(false);
    }, () => finish(true));
    return false;
  }

  private clearWatchdog(): void {
    if (this.watchdog !== null) clearTimeout(this.watchdog);
    this.watchdog = null;
  }

  stop(fade = true): void {
    this.clearWatchdog();
    const audio = this.audio;
    this.audio = null;
    if (audio) {
      audio.onerror = audio.onended = audio.onwaiting = audio.onplaying = audio.ontimeupdate = null;
      if (fade && this.started) this.ramp(audio, 0, () => this.silence(audio));
      else this.silence(audio);
    }
  }

  private silence(audio: HTMLAudioElement): void {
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
