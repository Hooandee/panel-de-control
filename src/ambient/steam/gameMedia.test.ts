import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { GameMediaDirector, SETTLE_MS, ThemeAudio, type GameMedia } from "./gameMedia";

const MEDIA: GameMedia = { trailer: { url: "https://video.akamai.steamstatic.com/a.m3u8", poster: "", title: "" }, theme: null };

describe("GameMediaDirector", () => {
  beforeEach(() => vi.useFakeTimers());
  afterEach(() => vi.useRealTimers());

  it("picks up a replacement and removal without moving the focus", async () => {
    const download = vi.fn()
      .mockResolvedValueOnce({ url: "old", pending: true })
      .mockResolvedValueOnce({ url: "new", pending: false })
      .mockResolvedValueOnce({ url: null, pending: false });
    const director = new GameMediaDirector(async () => MEDIA, () => undefined, undefined, undefined, undefined, download);
    director.select("1");
    await vi.advanceTimersByTimeAsync(SETTLE_MS);
    director.refreshDownload("1");
    await vi.advanceTimersByTimeAsync(0);
    expect(director.current()?.download).toBe("old");
    await vi.advanceTimersByTimeAsync(2500);
    expect(director.current()?.download).toBe("new");
    director.refreshDownload("1");
    await vi.advanceTimersByTimeAsync(0);
    expect(director.current()?.download).toBeNull();
  });

  it("does not hold the trailer or the preview behind stalled optional sources", async () => {
    const stalled = () => new Promise<never>(() => undefined);
    const director = new GameMediaDirector(async () => MEDIA, () => undefined, undefined, undefined, stalled, stalled);
    director.select("1", "demo/pack");
    await vi.advanceTimersByTimeAsync(SETTLE_MS + 1500);
    expect(director.current()?.media.trailer).toEqual(MEDIA.trailer);
    director.requestTheme(director.current()!, true);
    await vi.advanceTimersByTimeAsync(1500);
    expect(director.current()?.themeState).toBe("ready");
  });

  it("waits for the selection to settle and drops answers for games already left", async () => {
    const lookup = vi.fn(async () => MEDIA);
    const seen: (string | undefined)[] = [];
    const director = new GameMediaDirector(lookup, () => { seen.push(director.current()?.appid); });
    director.select("1");
    await vi.advanceTimersByTimeAsync(SETTLE_MS / 2);
    director.select("2");
    expect(director.pending()).toBe(true);
    await vi.advanceTimersByTimeAsync(SETTLE_MS + 10);
    expect(director.pending()).toBe(false);
    expect(lookup).toHaveBeenCalledTimes(1);
    expect(director.current()?.appid).toBe("2");
    director.select(null);
    expect(director.current()).toBeNull();
    expect(director.pending()).toBe(false);
    expect(seen).not.toContain("1");
    expect(seen).toContain("2");
    expect(seen[seen.length - 1]).toBeUndefined();
  });

  it("expires a stalled soundtrack and ignores its late answer", async () => {
    let finish!: (media: GameMedia) => void;
    const director = new GameMediaDirector(async (_, kind) => kind === "trailer" ? MEDIA :
      new Promise<GameMedia>((resolve) => { finish = resolve; }), () => undefined);
    director.select("1");
    await vi.advanceTimersByTimeAsync(SETTLE_MS);
    const selection = director.current()!;
    director.requestTheme(selection);
    await vi.advanceTimersByTimeAsync(5100);
    expect(selection.themeState).toBe("ready");
    finish({ trailer: null, theme: { url: "late", title: "", artist: "" } });
    await vi.advanceTimersByTimeAsync(0);
    expect(selection.media).toEqual(MEDIA);
  });

  it("remembers what each game had", async () => {
    const lookup = vi.fn(async () => MEDIA);
    const director = new GameMediaDirector(lookup, () => undefined);
    for (const id of ["1", "2", "1"]) {
      director.select(id);
      await vi.advanceTimersByTimeAsync(SETTLE_MS + 10);
    }
    expect(lookup).toHaveBeenCalledTimes(2);
  });

  it("picks up a late catalogue without another settle delay or dropping the trailer", async () => {
    const clip = { game: "Demo", creator: "", pack: "a/b", tier: "exact", url: "https://example.test/a.ogg" };
    const jingle = vi.fn(async (): Promise<typeof clip | null> => clip).mockResolvedValueOnce(null);
    const lookup = vi.fn(async () => MEDIA);
    const director = new GameMediaDirector(lookup, () => undefined, undefined, undefined, jingle);
    director.select("1", "a/b");
    await vi.advanceTimersByTimeAsync(SETTLE_MS);
    director.catalogReady();
    await vi.advanceTimersByTimeAsync(0);
    expect(director.current()?.jingle).toEqual(clip);
    director.select("1", "");
    expect(director.current()?.media.trailer).toEqual(MEDIA.trailer);
    expect(director.current()?.jingle).toBeNull();
    expect(lookup).toHaveBeenCalledOnce();
  });

  it("ignores an earlier visit to the same game and resolves clips afresh after a pack change", async () => {
    const clip = { game: "Demo", creator: "", pack: "a/b", tier: "exact", url: "https://example.test/a.ogg" };
    let finish!: (value: typeof clip) => void;
    const lookup = vi.fn(async () => MEDIA);
    const jingle = vi.fn(async (): Promise<typeof clip | null> => null)
      .mockImplementationOnce(() => new Promise((resolve) => { finish = resolve; }));
    const director = new GameMediaDirector(lookup, () => undefined, undefined, undefined, jingle);
    director.select("1", "a/b");
    await vi.advanceTimersByTimeAsync(SETTLE_MS);
    director.select("2", "a/b");
    director.select("1", "a/b");
    await vi.advanceTimersByTimeAsync(SETTLE_MS);
    finish(clip);
    await vi.advanceTimersByTimeAsync(0);
    expect(director.current()?.jingle).toBeNull();
    jingle.mockResolvedValueOnce(clip);
    director.select("1", "a/b,c/d");
    await vi.advanceTimersByTimeAsync(SETTLE_MS);
    expect(director.current()?.jingle).toEqual(clip);
    expect(lookup).toHaveBeenCalledOnce();
  });

  it("looks up the neighbours only after the selected game settles, so moving next to it needs no lookup", async () => {
    const lookup = vi.fn(async (_appid: string) => MEDIA);
    const director = new GameMediaDirector(lookup, () => undefined, () => ["2", "3"]);
    director.select("1");
    expect(lookup).not.toHaveBeenCalled();
    await vi.advanceTimersByTimeAsync(SETTLE_MS + 10);
    expect(lookup.mock.calls.map(([appid]) => appid)).toEqual(["1", "2", "3"]);
    director.select("2");
    await vi.advanceTimersByTimeAsync(SETTLE_MS + 10);
    expect(lookup).toHaveBeenCalledTimes(3);
    expect(director.current()?.appid).toBe("2");
  });

  it("stops looking up neighbours once the selection moves on", async () => {
    let finish: (media: GameMedia) => void = () => undefined;
    const lookup = vi.fn((appid: string) => appid === "2" ? new Promise<GameMedia>((resolve) => { finish = resolve; }) : Promise.resolve(MEDIA));
    const director = new GameMediaDirector(lookup, () => undefined, () => ["2", "3"]);
    director.select("1");
    await vi.advanceTimersByTimeAsync(SETTLE_MS + 10);
    director.select(null);
    finish(MEDIA);
    await vi.advanceTimersByTimeAsync(0);
    expect(lookup.mock.calls.map(([appid]) => appid)).toEqual(["1", "2"]);
  });
});

describe("ThemeAudio", () => {
  beforeEach(() => vi.useFakeTimers());
  afterEach(() => vi.useRealTimers());

  it.each([true, false])("falls back once on stalled playback even after a late error (loop=%s)", async (loop) => {
    const audio = { play: async () => {}, pause: vi.fn(), load: vi.fn(), removeAttribute: vi.fn() } as unknown as HTMLAudioElement;
    const theme = new ThemeAudio(() => audio);
    const finish = vi.fn();
    theme.play("https://example.test/clip.ogg", 0.4, { loop, finish });
    await vi.advanceTimersByTimeAsync(loop ? 13000 : 1000);
    expect(finish).not.toHaveBeenCalled();
    const lateError = audio.onerror;
    audio.onwaiting?.(new Event("waiting"));
    await vi.advanceTimersByTimeAsync(5000);
    expect(finish).toHaveBeenCalledExactlyOnceWith(true);
    lateError?.call(audio, new Event("error"));
    expect(finish).toHaveBeenCalledExactlyOnceWith(true);
    expect(audio.pause).toHaveBeenCalled();
  });

  it("fades in, and switching tracks silences the previous one at once", async () => {
    const made: { src: string; volume: number; paused: boolean; loop: boolean; play: () => Promise<void>; pause: () => void; load: () => void; removeAttribute: (n: string) => void; getAttribute: (n: string) => string | null }[] = [];
    const theme = new ThemeAudio(() => {
      const audio = { src: "", volume: 1, paused: true, loop: false, play: async () => { audio.paused = false; }, pause: () => { audio.paused = true; }, load: () => undefined, removeAttribute: () => { audio.src = ""; }, getAttribute: () => audio.src || null };
      made.push(audio);
      return audio as unknown as HTMLAudioElement;
    });
    theme.play("https://a.test/1.m4a", 0.5);
    await vi.advanceTimersByTimeAsync(1000);
    expect(made[0].volume).toBe(0.5);
    theme.play("https://a.test/2.m4a", 0.5);
    expect(made[0].paused).toBe(true);
    theme.stop();
    await vi.advanceTimersByTimeAsync(1000);
    expect(made[1].paused).toBe(true);
    expect(theme.url).toBeNull();
  });
});
