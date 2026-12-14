import { describe, expect, it } from "vitest";
import { DEFAULT_PREFS, type Moment, choose, nextRefreshAt } from "./director";

const MIN = 60_000;
const base: Moment = {
  now: Date.UTC(2026, 11, 14, 15, 0), hour: 15, minute: 0, idleMinutes: 0,
  game: null, lastSession: null, screenshotAt: null, achievementAt: null, editionShownAt: null, manual: null,
};

describe("e-ink director", () => {
  it("follows the game, and a fresh screenshot or achievement wins over it for a while", () => {
    const playing = { ...base, game: { appid: "1", startedAt: base.now - 5 * MIN } };
    expect(choose(DEFAULT_PREFS, playing).screen).toBe("game");
    expect(choose(DEFAULT_PREFS, { ...playing, screenshotAt: base.now - MIN }).screen).toBe("notebook");
    expect(choose(DEFAULT_PREFS, { ...playing, screenshotAt: base.now - 20 * MIN }).screen).toBe("game");
    expect(choose(DEFAULT_PREFS, { ...playing, achievementAt: base.now - MIN }).screen).toBe("achievements");
  });

  it("puts the paper up for the morning and evening editions, then goes back to the rotation", () => {
    expect(choose(DEFAULT_PREFS, { ...base, hour: 8 }).reason).toBe("edition");
    expect(choose(DEFAULT_PREFS, { ...base, hour: 8, editionShownAt: base.now - 2 * 3600_000 }).reason).toBe("rotation");
    expect(choose({ ...DEFAULT_PREFS, rotation: ["bonsai"] }, { ...base, hour: 8 }).screen).toBe("bonsai");
  });

  it("shows the session summary right after a game closes", () => {
    const pick = choose(DEFAULT_PREFS, { ...base, lastSession: { appid: "1", endedAt: base.now - 5 * MIN } });
    expect(pick).toMatchObject({ screen: "game", reason: "session" });
  });

  it("a pinned screen stays, but still steps aside for the game when asked to", () => {
    const pinned = { ...DEFAULT_PREFS, mode: "clock" as const };
    expect(choose(pinned, base)).toMatchObject({ screen: "clock", reason: "pinned" });
    expect(choose(pinned, { ...base, game: { appid: "1", startedAt: base.now } }).screen).toBe("game");
    expect(choose({ ...pinned, followGame: false }, { ...base, game: { appid: "1", startedAt: base.now } }).screen).toBe("clock");
  });

  it("slows a minute clock down to a quarter of an hour once nobody is around", () => {
    const pinned = { ...DEFAULT_PREFS, mode: "clock" as const };
    expect(choose(pinned, base).refreshS).toBe(60);
    expect(choose(pinned, { ...base, idleMinutes: 30 }).refreshS).toBe(900);
  });

  it("rotates through the chosen screens and lands refreshes on the minute", () => {
    const seen = new Set(Array.from({ length: 10 }, (_, i) => choose(DEFAULT_PREFS, { ...base, now: base.now + i * 45 * MIN }).screen));
    expect(seen).toEqual(new Set(["newspaper", "bonsai", "weather", "calendar", "forgotten"]));
    expect(nextRefreshAt(Date.UTC(2026, 0, 1, 10, 0, 42), 60) % MIN).toBe(0);
  });

  it("respects turning the game page off, even in automatic", () => {
    const playing = { ...base, game: { appid: "1", startedAt: base.now } };
    expect(choose({ ...DEFAULT_PREFS, followGame: false }, playing).reason).not.toBe("playing");
  });

  it("keeps what the user just put on the panel for a while before choosing again", () => {
    const manual = { screen: "calendar" as const, until: base.now + 10 * MIN };
    expect(choose(DEFAULT_PREFS, { ...base, hour: 8, manual })).toMatchObject({ screen: "calendar", reason: "manual" });
    expect(choose(DEFAULT_PREFS, { ...base, hour: 8, manual: { ...manual, until: base.now - 1 } }).reason).toBe("edition");
  });
});
