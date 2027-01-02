import { describe, expect, it, vi } from "vitest";

import type { CssLoaderReadySnapshot } from "./cssLoaderAdapter";
import type { PublishedThemeRelease, ThemePublicationState } from "./remotePublication";
import { deriveThemeCards, managedThemeReleases } from "./state";
import { parseThemeChannels, type ThemeChannels } from "./themeChannels";
import { ThemesClient, type ThemesDependencies } from "./themesClient";

const TEXT = { es: "Tema", en: "Theme", it: "Tema" };
const RELEASE: PublishedThemeRelease = {
  catalogId: "a-theme", cssLoaderName: "A Theme", publishedVersion: "1.0.0", displayName: TEXT,
  description: TEXT, author: "A", tags: [], notes: {}, compatibility: "compatible",
};
const PUBLICATION: ThemePublicationState = { status: "published", checkedAt: 1, themes: [RELEASE] };
const OFFER = {
  catalogId: "a-theme", channel: "early", versions: { stable: "1.0.0", early: "1.1.0" },
  action: "update", version: "1.1.0", source: "connect", notes: TEXT,
};
const channels = (patch: object = {}) => parseThemeChannels({ status: "published", linked: true, themes: [{ ...OFFER, ...patch }] })!;
const ready = (version?: string): CssLoaderReadySnapshot => ({
  status: "ready",
  themes: version ? [{ id: "A Theme", name: "A Theme", displayName: "A Theme", version, author: "A", enabled: true, patches: [] }] : [],
});
const card = (version: string | undefined, state: ThemeChannels | null) => deriveThemeCards(PUBLICATION, ready(version), state)[0];

describe("theme channels", () => {
  it("offers the early build in place of the catalog's", () => {
    expect(card("1.0.0", channels())).toMatchObject({
      updateAvailable: true, targetVersion: "1.1.0", early: { version: "1.1.0" }, channel: { channel: "early", linked: true },
    });
  });

  it("keeps using the catalog and the early list for what the signed list does not name", () => {
    expect(card("0.9.0", null)).toMatchObject({ targetVersion: "1.0.0", updateAvailable: true });
    expect(card("0.9.0", null).channel).toBeUndefined();
    expect(card("0.9.0", { linked: false, themes: {} })).toMatchObject({ targetVersion: "1.0.0", updateAvailable: true });
  });

  it("serves stable to whoever chose early while there is no early build", () => {
    const waiting = card("0.9.0", channels({ versions: { stable: "1.0.0" }, version: "1.0.0", source: "pages" }));
    expect(waiting).toMatchObject({ updateAvailable: true, targetVersion: "1.0.0", release: { publishedVersion: "1.0.0" } });
    expect(waiting.early).toBeUndefined();
  });

  it("lists a theme that only the signed list names", () => {
    const theme = {
      cssLoaderName: "New Theme", displayName: TEXT, description: TEXT, author: "A", tags: [], compatibility: "compatible",
    };
    const offer = { ...OFFER, catalogId: "new-theme", versions: { early: "0.1.0" }, action: "install", version: "0.1.0", theme };
    const state = parseThemeChannels({ status: "published", linked: false, themes: [OFFER, offer] });

    expect(deriveThemeCards(PUBLICATION, ready(), state).map(({ id }) => id)).toEqual(["a-theme", "new-theme"]);
    expect(deriveThemeCards(PUBLICATION, ready(), state)[1]).toMatchObject({
      earlyOnly: true, installable: true, targetVersion: "0.1.0", release: { cssLoaderName: "New Theme", publishedVersion: "0.1.0" },
      channel: { channel: "early", source: "connect", linked: false },
    });
    expect(managedThemeReleases(PUBLICATION, state).map(({ catalogId }) => catalogId)).toEqual(["a-theme", "new-theme"]);

    const clashing = parseThemeChannels({ status: "published", linked: false, themes: [{ ...offer, theme: { ...theme, cssLoaderName: "A Theme" } }] });
    expect(deriveThemeCards(PUBLICATION, ready(), clashing).map(({ id }) => id)).toEqual(["a-theme"]);
  });

  it("drops an offer that no longer matches what is installed", () => {
    expect(card("1.1.0", channels()).updateAvailable).toBe(false);
    expect(card(undefined, channels()).targetVersion).toBeUndefined();
    expect(card("1.0.0", channels({ action: "install" })).targetVersion).toBeUndefined();
  });

  it("does not present going back to stable as an update", () => {
    const back = card("1.1.0", channels({ channel: "stable", action: "return", version: "1.0.0", source: "pages" }));
    expect(back).toMatchObject({ updateAvailable: false, targetVersion: "1.0.0", installable: true });
  });

  it("loses the early badge once the build is stable", () => {
    expect(card("1.1.0", channels({ versions: { stable: "1.1.0", early: "1.1.0" }, action: "none", version: null })).early).toBeUndefined();
  });

  it("leaves out anything it cannot trust", () => {
    for (const patch of [{ action: "delete" }, { channel: "beta" }, { versions: {} }, { version: "../1" }]) {
      expect(channels(patch).themes).toEqual({});
    }
    expect(parseThemeChannels({ status: "unavailable", code: "offline" })).toBeNull();
  });

  it("installs from the chosen channel, refreshes the offer and survives a failed check", async () => {
    let installed = "1.0.0";
    let state: ThemeChannels | null = channels({ channel: "stable", action: "none", version: null });
    const check = vi.fn(async () => state);
    const prepare = vi.fn(async () => ({ themeId: "a-theme", themeName: "A Theme", version: "1.1.0", transaction: "t" }));
    const dependencies = {
      adapter: {
        inspect: async () => ready(installed), requireReady: async () => ready(installed),
        reloadTheme: async () => { installed = "1.1.0"; state = channels({ action: "none", version: null }); return ready(installed); },
      },
      installer: { prepare, commit: async () => undefined, pendingRecoveries: async () => [] },
      activator: {},
      publication: { check: async () => PUBLICATION },
      channels: { check, review: async () => false, choose: vi.fn(async () => { state = channels(); }), unlink: vi.fn(async () => { state = null; }) },
    } as unknown as ThemesDependencies;
    const client = new ThemesClient(dependencies);
    await client.refresh();
    await client.refreshPublication();
    await client.chooseChannel("a-theme", "early");
    await expect(client.install("a-theme", { version: "1.1.0" })).resolves.toBe(true);
    expect(prepare).toHaveBeenCalledWith({ kind: "channel", catalogId: "a-theme", expectedVersion: "1.1.0" });
    expect(client.getSnapshot().channels?.themes["a-theme"].action).toBe("none");
    await client.unlinkConnect();
    expect(client.getSnapshot().channels).not.toBeNull();
  });

  it("still offers what the signed list names while the catalog cannot be read", () => {
    const theme = { cssLoaderName: "A Theme", displayName: TEXT, description: TEXT, author: "A", tags: [], compatibility: "compatible" };
    const failed: ThemePublicationState = { status: "temporarily-unavailable", code: "offline", retryable: true };
    expect(deriveThemeCards(failed, ready("1.0.0"), channels({ theme }))).toMatchObject([
      { id: "a-theme", earlyOnly: false, updateAvailable: true, targetVersion: "1.1.0" },
    ]);
    const hold = { version: "1.1.0", reason: "no_access" };
    expect(deriveThemeCards(failed, ready("1.1.0"), channels({ ...onlyEarly, theme, hold }))).toMatchObject([
      { id: "a-theme", earlyOnly: true, active: true, channel: { hold } },
    ]);
  });

  it("still knows what a signed theme excludes while the catalog is asked for again", async () => {
    const other = { ...RELEASE, catalogId: "other", cssLoaderName: "Other", exclusiveGroup: "home" };
    const theme = { cssLoaderName: "A Theme", displayName: TEXT, description: TEXT, author: "A", tags: [], compatibility: "compatible", exclusiveGroup: "home" };
    const activate = vi.fn(async () => ready("1.1.0"));
    const publication = vi.fn<() => Promise<ThemePublicationState>>(async () => ({ ...PUBLICATION, themes: [other] }) as ThemePublicationState);
    const client = new ThemesClient({
      adapter: { inspect: async () => ready("1.1.0"), requireReady: async () => ready("1.1.0") }, installer: { pendingRecoveries: async () => [] },
      activator: { activate }, publication: { check: publication }, channels: { check: async () => channels({ ...onlyEarly, theme }), review: async () => false },
    } as unknown as ThemesDependencies);
    await client.refresh();
    await vi.waitFor(() => expect(client.getSnapshot().publication.status).toBe("published"));
    publication.mockResolvedValue({ status: "temporarily-unavailable", code: "offline", retryable: true });
    await client.refreshPublication();
    expect(client.getSnapshot().publication.status).toBe("temporarily-unavailable");
    await client.activate("a-theme");
    expect(activate).toHaveBeenCalledWith("a-theme", expect.arrayContaining([expect.objectContaining({ catalogId: "other", exclusiveGroup: "home" })]));
  });

  it("does not let a late answer bring back an older one", async () => {
    const answers: ((value: ThemeChannels | null) => void)[] = [];
    const client = new ThemesClient({
      adapter: { inspect: async () => ready() },
      channels: { check: () => new Promise((resolve) => answers.push(resolve)), review: async () => false },
    } as unknown as ThemesDependencies);
    const first = client.refreshChannels();
    const second = client.refreshChannels();
    answers[1](channels({ versions: { early: "1.2.0" }, version: "1.2.0" }));
    await second;
    answers[0](channels());
    await first;
    expect(client.getSnapshot().channels?.themes["a-theme"].version).toBe("1.2.0");
  });

  it("asks again for the signed list on its own when only the catalog answered", async () => {
    vi.useFakeTimers();
    try {
      const check = vi.fn<() => Promise<ThemeChannels | null>>(async () => null);
      const published = vi.fn(async () => PUBLICATION);
      const review = vi.fn(async () => false);
      const client = new ThemesClient({
        adapter: { inspect: async () => ready() }, installer: { pendingRecoveries: async () => [] }, activator: {},
        publication: { check: published }, channels: { check, review },
      } as unknown as ThemesDependencies);
      await client.refresh();
      await client.refresh();
      expect(check).toHaveBeenCalledTimes(1);
      review.mockClear();
      check.mockResolvedValue(channels());
      vi.advanceTimersByTime(61_000);
      await client.refresh();
      await vi.waitFor(() => expect(client.getSnapshot().channels).not.toBeNull());
      await vi.waitFor(() => expect(review).toHaveBeenCalledTimes(1));
      expect(published).toHaveBeenCalledTimes(1);
    } finally {
      vi.useRealTimers();
    }
  });

  const onlyEarly = { versions: { early: "1.1.0" }, action: "none", version: null };
  const device = (offer: object, review = vi.fn(async () => false)) => {
    let enabled = true, state = channels({ ...onlyEarly, ...offer });
    const now = (): CssLoaderReadySnapshot => ({ ...ready("1.1.0"), themes: ready("1.1.0").themes.map((theme) => ({ ...theme, enabled })) });
    const deactivate = vi.fn(async () => { enabled = false; return now(); });
    const activate = vi.fn(async () => { enabled = true; return now(); });
    const client = new ThemesClient({
      adapter: { inspect: async () => now(), requireReady: async () => now() },
      installer: { pendingRecoveries: async () => [] },
      activator: { activate, deactivate },
      publication: { check: async () => PUBLICATION },
      channels: { check: async () => state, review, choose: vi.fn(), unlink: vi.fn(async () => { state = channels({ ...onlyEarly, hold: { version: "1.1.0", reason: "unlinked" } }); }) },
    } as unknown as ThemesDependencies);
    return { client, activate, deactivate, answer: (next: object) => { state = channels({ ...onlyEarly, ...next }); } };
  };

  it("turns off an early build that may not stay, and does not let it be turned on", async () => {
    const { client, activate, deactivate } = device({ hold: { version: "1.1.0", reason: "no_access" } });
    await client.refresh();
    await client.refresh();
    expect(deactivate).toHaveBeenCalledOnce();
    expect(await client.activate("a-theme")).toBe(false);
    expect(activate).not.toHaveBeenCalled();
  });

  it.each([null, { version: "1.0.0", reason: "no_access" }, { version: "1.1.0", reason: "something new" }])("leaves on whatever the answer is not about (%j)", async (hold) => {
    const { client, deactivate } = device({ hold });
    await client.refresh();
    expect(deactivate).not.toHaveBeenCalled();
    expect(await client.activate("a-theme")).toBe(true);
  });

  it("looks by itself and turns it off when the answer changes", async () => {
    const review = vi.fn(async () => { machine.answer({ hold: { version: "1.1.0", reason: "no_access" } }); return true; });
    const machine = device({}, review);
    await machine.client.refresh();
    await vi.waitFor(() => expect(machine.deactivate).toHaveBeenCalledOnce());
  });

  it("turns it off as soon as the device is unlinked", async () => {
    const { client, deactivate } = device({});
    await client.refresh();
    expect(deactivate).not.toHaveBeenCalled();
    await client.unlinkConnect();
    expect(deactivate).toHaveBeenCalledOnce();
  });
});
