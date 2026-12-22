import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { GameMediaDirector, SETTLE_MS, ThemeAudio, type GameMedia } from "./gameMedia";

const MEDIA: GameMedia = { trailer: { url: "https://video.akamai.steamstatic.com/a.m3u8", poster: "", title: "" }, theme: null };

describe("GameMediaDirector", () => {
  beforeEach(() => vi.useFakeTimers());
  afterEach(() => vi.useRealTimers());

  it("waits for the selection to settle and drops answers for games already left", async () => {
    const lookup = vi.fn(async () => MEDIA);
    const changed = vi.fn();
    const director = new GameMediaDirector(lookup, changed);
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
    expect(changed).toHaveBeenCalledTimes(2);
  });

  it("does not replace fresh media with a late failed lookup of the same game", async () => {
    let finish!: (media: GameMedia) => void;
    const lookup = vi.fn(async () => MEDIA).mockImplementationOnce(() => new Promise<GameMedia>(resolve => { finish = resolve; }));
    const director = new GameMediaDirector(lookup, () => undefined);
    for (let i = 0; i < 3; i++) {
      director.select(null);
      director.select("1");
      await vi.advanceTimersByTimeAsync(SETTLE_MS);
      if (i === 1) finish({ trailer: null, theme: null, retry: true });
    }
    expect(director.current()?.media.trailer).toEqual(MEDIA.trailer);
    director.dispose();
  });

  it("uses the remaining cache lifetime instead of restarting a miss on selection", async () => {
    const lookup = vi.fn(async (): Promise<GameMedia> => MEDIA).mockResolvedValueOnce({ trailer: null, theme: null, refreshAfterMs: 1000 });
    const director = new GameMediaDirector(lookup, () => undefined);
    director.select("1");
    await vi.advanceTimersByTimeAsync(SETTLE_MS + 1000);
    expect(director.current()?.media.trailer).toEqual(MEDIA.trailer);
    director.dispose();
  });

  it("keeps the game's own art while settling on a previously selected title", async () => {
    const director = new GameMediaDirector(async () => MEDIA, () => undefined);
    director.select("1");
    await vi.advanceTimersByTimeAsync(SETTLE_MS);
    director.select("2");
    director.select("1");
    expect(director.pending()).toBe(true);
    await vi.advanceTimersByTimeAsync(SETTLE_MS);
    expect(director.current()?.appid).toBe("1");
    director.dispose();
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

  it("retries after a transient RPC failure without restarting Steam", async () => {
    const lookup = vi.fn(async () => MEDIA).mockRejectedValueOnce(new Error("offline"));
    const director = new GameMediaDirector(lookup, () => undefined);
    director.select("275850");
    await vi.advanceTimersByTimeAsync(SETTLE_MS);
    expect(director.current()).toBeNull();
    director.select(null);
    director.select("275850");
    await vi.advanceTimersByTimeAsync(SETTLE_MS);
    expect(director.current()?.media.trailer).toEqual(MEDIA.trailer);
  });

  it("rechecks an offline provider after a minute while the other resource plays", async () => {
    const theme = { url: "https://example.org/song", artist: "", title: "" };
    const lookup = vi.fn(async (): Promise<GameMedia> => ({ ...MEDIA, theme })).mockResolvedValueOnce({ ...MEDIA, retry: true });
    const director = new GameMediaDirector(lookup, () => undefined);
    director.select("275850");
    await vi.advanceTimersByTimeAsync(SETTLE_MS);
    expect(director.current()?.media.trailer).toEqual(MEDIA.trailer);
    await vi.advanceTimersByTimeAsync(60_000);
    expect(director.current()?.media.theme).toEqual(theme);
    director.dispose();
  });

  it("lets a missing trailer recover while the soundtrack is cached", async () => {
    const theme = { url: "https://example.org/song", artist: "", title: "" };
    const lookup = vi.fn(async (): Promise<GameMedia> => MEDIA).mockResolvedValueOnce({ trailer: null, theme });
    const director = new GameMediaDirector(lookup, () => undefined);
    director.select("292030");
    await vi.advanceTimersByTimeAsync(SETTLE_MS);
    expect(director.current()?.media.theme).toEqual(theme);
    director.select(null);
    await vi.advanceTimersByTimeAsync(30 * 60_000);
    director.select("292030");
    await vi.advanceTimersByTimeAsync(SETTLE_MS);
    expect(director.current()?.media.trailer).toEqual(MEDIA.trailer);
  });

  it("keeps a playable trailer and retries a failed audio refresh while still selected", async () => {
    const theme = { url: "https://example.org/song", artist: "", title: "" };
    const lookup = vi.fn(async (): Promise<GameMedia> => ({ ...MEDIA, theme }))
      .mockResolvedValueOnce(MEDIA)
      .mockRejectedValueOnce(new Error("offline"));
    const director = new GameMediaDirector(lookup, () => undefined);
    director.select("275850");
    await vi.advanceTimersByTimeAsync(SETTLE_MS + 30 * 60_000);
    expect(director.current()?.media.trailer).toEqual(MEDIA.trailer);
    await vi.advanceTimersByTimeAsync(60_000);
    expect(director.current()?.media.theme).toEqual(theme);
    director.dispose();
    expect(vi.getTimerCount()).toBe(0);
  });

  it("does not spin when the backend answers with a refresh beyond the timer range", async () => {
    const changed = vi.fn();
    const director = new GameMediaDirector(async () => ({ ...MEDIA, refreshAfterMs: 60 * 86_400_000 }), changed);
    director.select("1");
    await vi.advanceTimersByTimeAsync(SETTLE_MS + 1000);
    expect(changed).toHaveBeenCalledTimes(1);
    director.dispose();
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
