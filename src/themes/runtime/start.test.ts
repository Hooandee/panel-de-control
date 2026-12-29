// @vitest-environment happy-dom
import { describe, expect, it, vi } from "vitest";

import type { CssLoaderSnapshot } from "../cssLoaderTypes";
import { createSteamRuntimeBridge, startThemesRuntime } from "./start";
import { createThemeNavigationAccess } from "./navigationAccess";

const READY: CssLoaderSnapshot = { status: "ready", themes: [] };

it.each(["reconnected", "offline", "disabled"] as const)(
  "keeps Duo through a transient loader failure and respects the next state: %s", async outcome => {
    vi.useFakeTimers();
    const duo = { id: "Hooandee Duo", name: "Hooandee Duo", displayName: "Duo",
      version: "0.8.1", author: "Hooandee", enabled: true, patches: [] };
    const active: CssLoaderSnapshot = { status: "ready", themes: [duo] };
    const error: CssLoaderSnapshot = { status: "error", themes: [], error: { code: "transport", message: "Disconnected" } };
    let snapshot = active;
    let publish!: () => void;
    const reconcile = vi.fn();
    const refresh = vi.fn(async () => {
      if (outcome === "reconnected") snapshot = active;
      publish();
    });
    const stop = startThemesRuntime({
      client: { getSnapshot: () => ({ snapshot }), refresh, subscribe: fn => { publish = fn; return () => {}; } },
      getSteamDocument: () => document,
      createManager: () => ({ reconcile, hasRuntimes: () => true, dispose: vi.fn() }),
    });
    try {
      snapshot = error;
      publish();
      publish();
      expect(reconcile).toHaveBeenLastCalledWith(active);
      if (outcome === "disabled") {
        snapshot = READY;
        publish();
        expect(reconcile).toHaveBeenLastCalledWith(READY);
      }
      await vi.advanceTimersByTimeAsync(3000);
      expect(refresh).toHaveBeenCalledTimes(outcome === "disabled" ? 0 : 1);
      expect(reconcile).toHaveBeenLastCalledWith(snapshot);
      if (outcome === "reconnected") expect(reconcile).not.toHaveBeenCalledWith(error);
    } finally { stop(); vi.useRealTimers(); }
  },
);

it("reconnects Duo if Steam's window returns after activation without another CSS update", async () => {
  vi.useFakeTimers();
  const active: CssLoaderSnapshot = { status: "ready", themes: [{
    id: "Hooandee Duo", name: "Hooandee Duo", displayName: "Duo",
    version: "0.9.0", author: "Hooandee", enabled: true, patches: [],
  }] };
  let current: Document | null = null;
  const reconcile = vi.fn();
  const stop = startThemesRuntime({
    client: { getSnapshot: () => ({ snapshot: active }), refresh: async () => {}, subscribe: () => () => {} },
    getSteamDocument: () => current,
    createManager: () => ({ reconcile, dispose: vi.fn() }),
  });
  try {
    await vi.advanceTimersByTimeAsync(5000);
    current = document;
    await vi.advanceTimersByTimeAsync(2000);
    expect(reconcile).toHaveBeenCalledExactlyOnceWith(active);
  } finally { stop(); vi.useRealTimers(); }
});

describe("createSteamRuntimeBridge", () => {
  it("mounts modules in Steam's Big Picture document instead of Decky's shared realm", () => {
    const sharedDocument = { title: "SharedJSContext" } as unknown as Document;
    const steamDocument = { title: "SP" } as unknown as Document;
    let current: Document | null = steamDocument;
    const reconcile = vi.fn();
    const dispose = vi.fn();
    const createManager = vi.fn(() => ({ reconcile, dispose }));
    const bridge = createSteamRuntimeBridge(() => current, createManager);

    bridge.reconcile(READY);

    expect(createManager).toHaveBeenCalledWith(steamDocument);
    expect(createManager).not.toHaveBeenCalledWith(sharedDocument);
    expect(reconcile).toHaveBeenCalledWith(READY);
  });

  it("disposes stale DOM ownership when Steam replaces or removes its window", () => {
    const firstDocument = { title: "SP 1" } as unknown as Document;
    const secondDocument = { title: "SP 2" } as unknown as Document;
    let current: Document | null = firstDocument;
    const managers = [
      { reconcile: vi.fn(), dispose: vi.fn() },
      { reconcile: vi.fn(), dispose: vi.fn() },
    ];
    const createManager = vi.fn(() => managers[createManager.mock.calls.length - 1]);
    const bridge = createSteamRuntimeBridge(() => current, createManager);

    bridge.reconcile(READY);
    current = secondDocument;
    bridge.reconcile(READY);
    expect(managers[0].dispose).toHaveBeenCalledOnce();
    expect(managers[1].reconcile).toHaveBeenCalledWith(READY);

    current = null;
    bridge.reconcile(READY);
    expect(managers[1].dispose).toHaveBeenCalledOnce();

    bridge.dispose();
    expect(managers[1].dispose).toHaveBeenCalledOnce();
  });

  it("refreshes extension receipts only when installed name/version inventory changes", async () => {
    const refreshDescriptors = vi.fn(async () => {});
    const bridge = createSteamRuntimeBridge(
      () => document,
      () => ({ reconcile: vi.fn(), refreshDescriptors, dispose: vi.fn() }),
    );
    const first = {
      status: "ready" as const,
      themes: [{
        id: "Example Theme", name: "Example Theme", displayName: "Example Theme",
        version: "1.2.3", author: "Example Author", enabled: true, patches: [],
      }],
    };

    bridge.reconcile(first);
    bridge.reconcile({ ...first, themes: [{ ...first.themes[0], enabled: false }] });
    expect(refreshDescriptors).not.toHaveBeenCalled();

    bridge.reconcile({ ...first, themes: [{ ...first.themes[0], version: "1.2.4" }] });
    expect(refreshDescriptors).toHaveBeenCalledOnce();
  });

  it("fails closed when resolving Steam's document throws", () => {
    const createManager = vi.fn();
    const bridge = createSteamRuntimeBridge(() => { throw new Error("SP unavailable"); }, createManager);

    expect(() => bridge.reconcile(READY)).not.toThrow();
    expect(createManager).not.toHaveBeenCalled();
  });
});

describe("startThemesRuntime class bridge", () => {
  it("holds every runtime back until the class map is installed, then releases the bridge on stop", async () => {
    let resolve!: (data: { map: Record<string, string> }) => void;
    const loadClassMap = vi.fn(() => new Promise<{ map: Record<string, string> }>((done) => { resolve = done; }));
    const mounted: unknown[] = [];
    const client = {
      getSnapshot: () => ({ snapshot: READY }),
      subscribe: vi.fn(() => () => {}),
      refresh: vi.fn(async () => {}),
    };
    const stop = startThemesRuntime({
      client,
      getSteamDocument: () => document,
      loadClassMap,
      createManager: () => {
        mounted.push((globalThis as Record<string, unknown>).__pdcSteamClassBridge);
        return { reconcile: vi.fn(), dispose: vi.fn() };
      },
    });

    expect(mounted).toEqual([]);
    resolve({ map: { AAA: "bbb-" } });
    await vi.waitFor(() => expect(mounted).toHaveLength(1));
    expect(mounted[0]).toBeDefined();
    stop();
    expect((globalThis as Record<string, unknown>).__pdcSteamClassBridge).toBeUndefined();
  });

  it("stops waiting for a class map that never arrives and ignores it when it shows up late", async () => {
    vi.useFakeTimers();
    try {
      let resolve!: (data: { map: Record<string, string> }) => void;
      const loadClassMap = vi.fn(() => new Promise<{ map: Record<string, string> }>((done) => { resolve = done; }));
      const createManager = vi.fn(() => ({ reconcile: vi.fn(), dispose: vi.fn() }));
      const stop = startThemesRuntime({
        client: { getSnapshot: () => ({ snapshot: READY }), subscribe: vi.fn(() => () => {}), refresh: vi.fn(async () => {}) },
        getSteamDocument: () => document,
        loadClassMap,
        createManager,
      });

      await vi.advanceTimersByTimeAsync(4999);
      expect(createManager).not.toHaveBeenCalled();
      await vi.advanceTimersByTimeAsync(1);
      expect(createManager).toHaveBeenCalledTimes(1);
      const bridge = (globalThis as Record<string, unknown>).__pdcSteamClassBridge;

      resolve({ map: { AAA: "bbb-" } });
      await vi.advanceTimersByTimeAsync(0);
      expect((globalThis as Record<string, unknown>).__pdcSteamClassBridge).toBe(bridge);
      expect(createManager).toHaveBeenCalledTimes(1);
      stop();
    } finally {
      vi.useRealTimers();
    }
  });

  it("installs an identity bridge on webpack Steam without loading the map", async () => {
    const scope = globalThis as Record<string, unknown>;
    scope.webpackChunksteamui = [];
    try {
      const loadClassMap = vi.fn(async () => ({ map: {} }));
      const stop = startThemesRuntime({
        client: { getSnapshot: () => ({ snapshot: READY }), subscribe: vi.fn(() => () => {}), refresh: vi.fn(async () => {}) },
        getSteamDocument: () => document,
        loadClassMap,
        createManager: () => ({ reconcile: vi.fn(), dispose: vi.fn() }),
      });
      expect(loadClassMap).not.toHaveBeenCalled();
      expect((scope.__pdcSteamClassBridge as { bundler: string }).bundler).toBe("webpack");
      stop();
    } finally {
      delete scope.webpackChunksteamui;
    }
  });
});

describe("startThemesRuntime", () => {
  it("provides the current QAM, library, and navigation channels to extension managers", () => {
    const qamDocument = document.implementation.createHTMLDocument("QAM");
    const unsubscribeQam = vi.fn();
    const unsubscribeClient = vi.fn();
    const seen: Document[] = [];
    const client = {
      getSnapshot: () => ({ snapshot: READY }),
      subscribe: vi.fn(() => unsubscribeClient),
      refresh: vi.fn(async () => {}),
    };
    const navigation = {
      focus: vi.fn(() => true),
      capture: vi.fn(() => () => {}),
    };

    const stop = startThemesRuntime({
      client,
      getSteamDocument: () => document,
      getQamDocument: () => qamDocument,
      subscribeQamDocument: (listener) => {
        listener(qamDocument);
        return unsubscribeQam;
      },
      navigation,
      createManager: (_steamDocument, qam, library, currentNavigation) => {
        expect(library).toBeDefined();
        expect(currentNavigation).toBe(navigation);
        const current = qam?.getDocument();
        if (current) seen.push(current);
        const unsubscribe = qam?.subscribe((doc) => seen.push(doc));
        return {
          reconcile: vi.fn(),
          dispose: () => unsubscribe?.(),
        };
      },
    });

    expect(seen).toEqual([qamDocument, qamDocument]);
    stop();
    expect(unsubscribeQam).toHaveBeenCalledOnce();
  });

  it("refreshes from CSS Loader stylesheet changes only while mounted", async () => {
    document.head.innerHTML = '<style class="css-loader-style">/* active theme */</style>';
    const refresh = vi.fn(async () => {});
    const unsubscribe = vi.fn();
    const client = {
      getSnapshot: () => ({ snapshot: READY }),
      subscribe: vi.fn(() => unsubscribe),
      refresh,
    };
    const stop = startThemesRuntime({
      client,
      getSteamDocument: () => document,
      createManager: () => ({ reconcile: vi.fn(), dispose: vi.fn() }),
    });

    document.querySelector("style.css-loader-style")?.remove();
    await new Promise((resolve) => setTimeout(resolve, 0));
    expect(refresh).toHaveBeenCalledOnce();

    stop();
    document.head.insertAdjacentHTML(
      "beforeend",
      '<style class="css-loader-style">/* restored theme */</style>',
    );
    await new Promise((resolve) => setTimeout(resolve, 0));
    expect(refresh).toHaveBeenCalledOnce();
  });

  it("reconciles from the shared client and releases its polling lease", () => {
    const steamDocument = { title: "SP" } as unknown as Document;
    const reconcile = vi.fn();
    const dispose = vi.fn();
    const unsubscribe = vi.fn();
    let publish!: () => void;
    let current: CssLoaderSnapshot = READY;
    const client = {
      getSnapshot: () => ({ snapshot: current }),
      subscribe: vi.fn((listener: () => void, intervalMs?: number) => {
        publish = listener;
        expect(intervalMs).toBe(30_000);
        return unsubscribe;
      }),
      refresh: vi.fn(async () => {}),
    };

    const stop = startThemesRuntime({
      client,
      getSteamDocument: () => steamDocument,
      createManager: () => ({ reconcile, dispose }),
    });

    expect(reconcile).toHaveBeenCalledWith(READY);
    current = { status: "missing", themes: [] };
    publish();
    expect(reconcile).toHaveBeenLastCalledWith(current);

    stop();
    expect(unsubscribe).toHaveBeenCalledOnce();
    expect(dispose).toHaveBeenCalledOnce();
  });

  it("rereads CSS Loader once per refresh moment, and only while a theme runtime is mounted", () => {
    vi.useFakeTimers();
    try {
      const refresh = vi.fn(async () => {});
      const stopMoments = vi.fn();
      let moment!: () => void;
      let mounted = false;
      const stop = startThemesRuntime({
        client: { getSnapshot: () => ({ snapshot: READY }), subscribe: vi.fn(() => vi.fn()), refresh },
        getSteamDocument: () => ({ title: "SP" }) as unknown as Document,
        subscribeRefreshMoments: (listener) => {
          moment = listener;
          return stopMoments;
        },
        createManager: () => ({ reconcile: vi.fn(), hasRuntimes: () => mounted, dispose: vi.fn() }),
      });

      moment();
      vi.advanceTimersByTime(1_000);
      expect(refresh).not.toHaveBeenCalled();

      mounted = true;
      moment();
      moment();
      moment();
      expect(refresh).not.toHaveBeenCalled();
      vi.advanceTimersByTime(250);
      expect(refresh).toHaveBeenCalledOnce();

      moment();
      vi.advanceTimersByTime(250);
      expect(refresh).toHaveBeenCalledTimes(2);

      moment();
      stop();
      vi.advanceTimersByTime(1_000);
      expect(refresh).toHaveBeenCalledTimes(2);
      expect(stopMoments).toHaveBeenCalledOnce();
    } finally {
      vi.useRealTimers();
    }
  });

  it("rereads extension receipts after a theme package changes on disk, even at the same version", () => {
    const steamDocument = { title: "SP" } as unknown as Document;
    const refreshDescriptors = vi.fn(async () => {});
    const stopWatching = vi.fn();
    let packagesChanged!: () => void;
    const client = {
      getSnapshot: () => ({ snapshot: READY }),
      subscribe: vi.fn(() => vi.fn()),
      refresh: vi.fn(async () => {}),
    };

    const stop = startThemesRuntime({
      client,
      getSteamDocument: () => steamDocument,
      subscribePackageChanges: (listener) => {
        packagesChanged = listener;
        return stopWatching;
      },
      createManager: () => ({ reconcile: vi.fn(), refreshDescriptors, dispose: vi.fn() }),
    });

    expect(refreshDescriptors).not.toHaveBeenCalled();
    packagesChanged();
    expect(refreshDescriptors).toHaveBeenCalledOnce();

    stop();
    expect(stopWatching).toHaveBeenCalledOnce();
  });
});

describe("createThemeNavigationAccess", () => {
  it("maps Steam's focused gamepad buttons to quick-menu actions and releases them", () => {
    const handlers = new Map<number, (event?: Event) => unknown>();
    const released: number[] = [];
    const controller = {
      GetActiveNavTree: () => ({
        RegisterGlobalButtonHandler: (
          button: number,
          handler: (event?: Event) => unknown,
        ) => {
          handlers.set(button, handler);
          return () => {
            handlers.delete(button);
            released.push(button);
          };
        },
      }),
    };
    const navigation = createThemeNavigationAccess({
      getController: () => controller,
      buttons: { up: 9, down: 10, confirm: 1, cancel: 2 },
    });
    const actions: string[] = [];
    const stop = navigation.capture((action: string) => actions.push(action));

    handlers.get(10)?.();
    handlers.get(9)?.();
    handlers.get(1)?.();
    handlers.get(2)?.();
    expect(actions).toEqual(["down", "up", "confirm", "cancel"]);

    stop();
    expect(released.sort((left, right) => left - right)).toEqual([1, 2, 9, 10]);
    expect(handlers.size).toBe(0);
  });

  it("focuses the selected action without scrolling the carousel", () => {
    const button = document.createElement("button");
    document.body.append(button);
    const navigation = createThemeNavigationAccess({ getController: () => undefined });

    expect(navigation.focus(button)).toBe(true);
    expect(document.activeElement).toBe(button);
    button.remove();
  });
});
