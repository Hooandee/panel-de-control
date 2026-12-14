// @vitest-environment happy-dom
import { afterEach, describe, expect, it, vi } from "vitest";

import type { CssLoaderSnapshot } from "../themes/cssLoaderTypes";
import { createWindowsThemeHost, findBigPictureDocument, findQuickAccessDocument, type WindowsThemeHost } from "./host";

const SOURCE = `
module.exports = Object.freeze({
  abiVersion: 2,
  mount: (context) => {
    context.document.body.dataset.mounted = context.theme.patches[0].value;
    return () => { delete context.document.body.dataset.mounted; };
  },
});`;

const SHA = "a".repeat(64);

function scopeWith(trees: { m_ID: string; doc: Document }[]): typeof globalThis {
  return {
    FocusNavController: {
      m_ActiveContext: {
        m_rgGamepadNavigationTrees: trees.map(({ m_ID, doc }) => ({ m_ID, Root: { Element: { ownerDocument: doc } } })),
      },
    },
  } as unknown as typeof globalThis;
}

function snapshot(enabled: boolean, accent = "Venus"): CssLoaderSnapshot {
  return {
    status: "ready",
    themes: [{
      id: "Hooandee Eclipse",
      name: "Hooandee Eclipse",
      displayName: "Eclipse",
      version: "0.2.5",
      author: "Hooandee",
      enabled,
      patches: [{ name: "Acento", defaultValue: "Venus", value: accent, options: ["Venus", "Marte"], type: "dropdown", rawType: "dropdown" }],
    }],
  };
}

const extension = { catalogId: "hooandee-eclipse", cssLoaderName: "Hooandee Eclipse", version: "0.2.5", abiVersion: 2 as const, sha256: SHA, source: SOURCE };

let host: WindowsThemeHost | undefined;

afterEach(() => {
  host?.dispose();
  host = undefined;
  delete document.body.dataset.mounted;
  vi.useRealTimers();
});

async function settle() {
  for (let index = 0; index < 5; index += 1) await Promise.resolve();
}

describe("Windows theme host", () => {
  it("finds Big Picture and the QAM through Steam's navigation trees", () => {
    const qam = document.implementation.createHTMLDocument("qam");
    const scope = scopeWith([{ m_ID: "QuickAccess-NA", doc: qam }, { m_ID: "GamepadUI_Full_Root", doc: document }]);

    expect(findBigPictureDocument(scope)).toBe(document);
    expect(findQuickAccessDocument(scope)).toBe(qam);
    expect(findBigPictureDocument(scopeWith([]))).toBeNull();
  });

  it("finds Big Picture while a game's overlay holds the active context", () => {
    const overlay = document.implementation.createHTMLDocument("overlay");
    const scope = {
      FocusNavController: {
        m_ActiveContext: { m_rgGamepadNavigationTrees: [{ m_ID: "GamepadUI_Overlay_2514320289_Root", Root: { Element: { ownerDocument: overlay } } }] },
        m_rgAllContexts: [{ m_rgGamepadNavigationTrees: [{ m_ID: "GamepadUI_Full_Root", Root: { Element: { ownerDocument: document } } }] }],
      },
    } as unknown as typeof globalThis;

    expect(findBigPictureDocument(scope)).toBe(document);
  });

  it("exposes only the latest companion Pictures directory and clears it when unavailable", () => {
    host = createWindowsThemeHost(scopeWith([]));
    expect(host.status().picturesDirectory).toBeNull();
    const base = { snapshot: snapshot(false), extensions: [] };
    const picturesDirectory = "C:\\Users\\Player\\OneDrive\\Imágenes";
    host.update({ ...base, revision: 1, picturesDirectory });
    expect(host.status().picturesDirectory).toBe(picturesDirectory);
    host.update({ ...base, revision: 1, picturesDirectory: "C:\\stale" });
    expect(host.status().picturesDirectory).toBe(picturesDirectory);
    host.update({ ...base, revision: 2, picturesDirectory: null });
    expect(host.status().picturesDirectory).toBeNull();
    host.update({ ...base, revision: 3, picturesDirectory });
    host.update({ ...base, revision: 4 });
    expect(host.status().picturesDirectory).toBeNull();
  });

  it("requests the Steam menu only over Big Picture with Cromo mounted", async () => {
    const scope = scopeWith([{ m_ID: "GamepadUI_Full_Root", doc: document }]);
    const press = vi.fn();
    const focus = vi.spyOn(document, "hasFocus").mockReturnValue(true);
    Object.assign(scope, { SteamUIStore: { WindowStore: { GamepadUIMainWindowInstance: {
      BrowserWindow: window, OnHomeButtonPressed: press,
    } } } });
    host = createWindowsThemeHost(scope);
    const cromo = { ...extension, catalogId: "hooandee-cromo", cssLoaderName: "Hooandee Cromo" };
    const enabled = snapshot(true);
    Object.assign(enabled.themes[0], { id: cromo.cssLoaderName, name: cromo.cssLoaderName, displayName: "Cromo" });
    host.update({ revision: 1, snapshot: enabled, extensions: [cromo] });
    await settle();
    expect(host.gameBarShown(false)).toBe("none");
    expect(host.gameBarShown(true)).toBe("steam_menu");
    expect(press).not.toHaveBeenCalled();
    host.steamMenu();
    expect(press).toHaveBeenCalledOnce();
    host.update({ revision: 2, snapshot: snapshot(true), extensions: [extension] });
    await settle();
    expect(host.gameBarShown(true)).toBe("none");
    host.steamMenu();
    expect(press).toHaveBeenCalledOnce();
    focus.mockRestore();
  });

  it("mounts the enabled theme's runtime and reports it", async () => {
    host = createWindowsThemeHost(scopeWith([{ m_ID: "GamepadUI_Full_Root", doc: document }]));

    host.update({ revision: 1, snapshot: snapshot(true, "Marte"), extensions: [extension] });
    await settle();

    expect(document.body.dataset.mounted).toBe("Marte");
    expect(host.status()).toMatchObject({ revision: 1, steamDocument: true, mounted: ["hooandee-eclipse@0.2.5"], errors: [] });
  });

  it("updates the mounted theme when the companion recovers the profile", async () => {
    const doc = document.implementation.createHTMLDocument("gamepad");
    host = createWindowsThemeHost(scopeWith([{ m_ID: "GamepadUI_Full_Root", doc }]));
    const source = `
module.exports = Object.freeze({
  abiVersion: 2,
  mount(context) {
    const { document, device } = context;
    const showDevice = (key) => {
      document.body.dataset.profile = key === undefined ? "absent" : String(key);
      document.body.dataset.reads = String(Number(document.body.dataset.reads ?? 0) + 1);
    };
    document.body.dataset.mounts = String(Number(document.body.dataset.mounts ?? 0) + 1);
    device?.getProfileKey().then(showDevice);
    device?.subscribe?.(showDevice);
    return () => {};
  },
});`;
    const base = { snapshot: snapshot(true), extensions: [{ ...extension, source }] };

    host.update({ ...base, revision: 1 });
    await settle();
    await settle();
    expect(doc.body.dataset.profile).toBe("null");

    host.update({ ...base, revision: 2, profileKey: "onexplayer_apex" });
    expect(doc.body.dataset.profile).toBe("onexplayer_apex");

    host.update({ ...base, revision: 3, profileKey: "onexplayer_apex" });
    host.update({ ...base, revision: 2, profileKey: "onexplayer_f1pro" });
    expect(doc.body.dataset.profile).toBe("onexplayer_apex");
    expect(doc.body.dataset.reads).toBe("2");
    expect(doc.body.dataset.mounts).toBe("1");

    host.update({ ...base, revision: 4 });
    expect(doc.body.dataset.profile).toBe("null");

    host.update({ ...base, revision: 5, snapshot: snapshot(false), profileKey: "onexplayer_apex" });
    expect(doc.body.dataset.profile).toBe("null");
    expect(doc.body.dataset.reads).toBe("3");
  });

  it("unmounts when the theme is turned off and ignores stale revisions", async () => {
    host = createWindowsThemeHost(scopeWith([{ m_ID: "GamepadUI_Full_Root", doc: document }]));
    host.update({ revision: 2, snapshot: snapshot(true), extensions: [extension] });
    await settle();

    host.update({ revision: 1, snapshot: snapshot(false), extensions: [extension] });
    await settle();
    expect(document.body.dataset.mounted).toBe("Venus");

    host.update({ revision: 3, snapshot: snapshot(false), extensions: [extension] });
    await settle();
    expect(document.body.dataset.mounted).toBeUndefined();
    expect(host.status().mounted).toEqual([]);
  });

  it("waits for Big Picture to appear before mounting", async () => {
    vi.useFakeTimers();
    const trees: { m_ID: string; doc: Document }[] = [];
    const scope = {
      FocusNavController: {
        m_ActiveContext: {
          get m_rgGamepadNavigationTrees() {
            return trees.map(({ m_ID, doc }) => ({ m_ID, Root: { Element: { ownerDocument: doc } } }));
          },
        },
      },
    } as unknown as typeof globalThis;
    host = createWindowsThemeHost(scope);
    host.update({ revision: 1, snapshot: snapshot(true), extensions: [extension] });
    await settle();
    expect(document.body.dataset.mounted).toBeUndefined();

    trees.push({ m_ID: "GamepadUI_Full_Root", doc: document });
    await vi.advanceTimersByTimeAsync(2_100);
    await settle();

    expect(document.body.dataset.mounted).toBe("Venus");
  });

  it("gives the runtime storage the companion persists", async () => {
    const storingSource = `
module.exports = Object.freeze({
  abiVersion: 2,
  mount: (context) => {
    context.document.body.dataset.games = String("games" in context);
    context.document.body.dataset.forceClose = String(Boolean(context.games && "forceClose" in context.games));
    context.document.body.dataset.pause = String(typeof context.games?.pause === "function");
    void context.storage.set("layout", "grid").then((ok) => { context.document.body.dataset.saved = String(ok); });
    return () => {};
  },
});`;
    host = createWindowsThemeHost(scopeWith([{ m_ID: "GamepadUI_Full_Root", doc: document }]));
    host.update({ revision: 1, snapshot: snapshot(true), extensions: [{ ...extension, source: storingSource }] });
    await settle();

    expect(host.status().storage).toEqual({ seeded: false, pending: 1 });
    const writes = host.storageTake();
    expect(writes).toEqual([{ seq: 1, catalogId: "hooandee-eclipse", key: "layout", value: "grid" }]);
    expect(host.storageSettle({ seed: { "hooandee-eclipse": { layout: "grid" } }, results: [{ seq: 1, ok: true }] }))
      .toEqual({ seeded: true, pending: 0 });
    await settle();
    expect(document.body.dataset.saved).toBe("true");
    // Windows freezes the game (gamePause.ts) but has no force close: the theme sees only the pause.
    expect(document.body.dataset.games).toBe("true");
    expect(document.body.dataset.pause).toBe("true");
    expect(document.body.dataset.forceClose).toBe("false");
    delete document.body.dataset.saved;
    delete document.body.dataset.games;
    delete document.body.dataset.pause;
    delete document.body.dataset.forceClose;
  });

  it("rejects a payload whose identity is malformed", () => {
    host = createWindowsThemeHost(scopeWith([]));

    expect(() => host!.update({ revision: 1, snapshot: snapshot(true), extensions: [{ ...extension, sha256: "nope" }] })).toThrow();
  });
});
