// @vitest-environment happy-dom
import { describe, expect, it, vi } from "vitest";

import type { CssLoaderSnapshot, CssLoaderTheme } from "../cssLoaderTypes";
import type {
  ThemeExtensionClient,
  ThemeExtensionDescriptor,
  ThemeExtensionPayload,
} from "../themeExtensionClient";
import {
  evaluateThemeExtensionBundle,
  ThemeExtensionRuntimeHost,
  type ThemeExtensionExport,
  type ThemeExtensionMountContext,
  type ThemeExtensionMountContextV2,
} from "./extensionHost";
import { ThemeActionsChannel } from "./themeActions";

const DESCRIPTOR: ThemeExtensionDescriptor = {
  catalogId: "example-theme",
  cssLoaderName: "Example Theme",
  version: "1.2.3",
  abiVersion: 1,
  sha256: "a".repeat(64),
};

const SOURCE = `module.exports = Object.freeze({
  abiVersion: 1,
  mount(context) {
    context.document.documentElement.dataset.extensionMounted = context.theme.version;
    return () => { delete context.document.documentElement.dataset.extensionMounted; };
  }
});`;

const SOURCE_V2 = `module.exports = Object.freeze({
  abiVersion: 2,
  mount(context) {
    context.document.documentElement.dataset.extensionMounted = context.theme.version;
    return () => { delete context.document.documentElement.dataset.extensionMounted; };
  }
});`;

function theme(overrides: Partial<CssLoaderTheme> = {}): CssLoaderTheme {
  return {
    id: "Example Theme", name: "Example Theme", displayName: "Example Theme", version: "1.2.3",
    author: "Example Author", enabled: true, patches: [], ...overrides,
  };
}

function snapshot(themes: CssLoaderTheme[] = [theme()]): CssLoaderSnapshot {
  return { status: "ready", themes };
}

function client(
  descriptors: readonly ThemeExtensionDescriptor[] = [DESCRIPTOR],
  source = SOURCE,
): ThemeExtensionClient {
  return {
    list: vi.fn(async () => descriptors),
    load: vi.fn(async (catalogId, version) => {
      const selected = descriptors.find((descriptor) => (
        descriptor.catalogId === catalogId && descriptor.version === version
      )) ?? DESCRIPTOR;
      return { ...selected, catalogId, version, source };
    }),
  };
}

async function settle(): Promise<void> {
  await Promise.resolve();
  await Promise.resolve();
  await Promise.resolve();
}

describe("evaluateThemeExtensionBundle", () => {
  it.each([
    { source: SOURCE, abiVersion: 1 },
    { source: SOURCE_V2, abiVersion: 2 },
  ])(
    "accepts the exact frozen ABI-$abiVersion CommonJS export",
    ({ source, abiVersion }) => {
      const extension = evaluateThemeExtensionBundle(source);
      expect(extension.abiVersion).toBe(abiVersion);
      expect(Object.isFrozen(extension)).toBe(true);
    },
  );

  it.each([
    "module.exports = { abiVersion: 1, mount() { return () => {}; } };",
    "module.exports = Object.freeze({ abiVersion: 3, mount() { return () => {}; } });",
    "module.exports = Object.freeze({ abiVersion: 1, mount() { return () => {}; }, extra: true });",
    "module.exports = Object.freeze({ abiVersion: 1 });",
    "module.exports = Object.freeze({ abiVersion: 1, surface: \"home\", mount() { return () => {}; } });",
  ])("rejects invalid exports", (source) => {
    expect(() => evaluateThemeExtensionBundle(source)).toThrow();
  });
});

describe("evaluateThemeExtensionBundle surfaces", () => {
  it("accepts a keyboard surface declaration", () => {
    const extension = evaluateThemeExtensionBundle(
      "module.exports = Object.freeze({ abiVersion: 1, surface: \"keyboard\", mount() { return () => {}; } });",
    );
    expect(extension.surface).toBe("keyboard");
  });
});

describe("ThemeExtensionRuntimeHost surfaces", () => {
  const HOME = DESCRIPTOR;
  const KEYBOARD: ThemeExtensionDescriptor = {
    catalogId: "keyboard-theme", cssLoaderName: "Keyboard Theme", version: "2.0.0", abiVersion: 1, sha256: "k".repeat(64),
  };
  const SECOND_HOME: ThemeExtensionDescriptor = {
    catalogId: "second-home", cssLoaderName: "Second Home", version: "3.0.0", abiVersion: 1, sha256: "s".repeat(64),
  };
  const homeTheme = theme();
  const keyboardTheme = theme({ id: "Keyboard Theme", name: "Keyboard Theme", displayName: "Keyboard Theme", version: "2.0.0" });
  const secondHomeTheme = theme({ id: "Second Home", name: "Second Home", displayName: "Second Home", version: "3.0.0" });

  function surfaceClient(descriptors: readonly ThemeExtensionDescriptor[]): ThemeExtensionClient {
    return {
      list: vi.fn(async () => descriptors),
      load: vi.fn(async (catalogId) => {
        const descriptor = descriptors.find((item) => item.catalogId === catalogId)!;
        return { ...descriptor, source: catalogId };
      }),
    };
  }

  function recordingEvaluate(mounted: string[], stopped: string[]) {
    return vi.fn((source: string): ThemeExtensionExport => Object.freeze({
      abiVersion: 1 as const,
      ...(source.startsWith("keyboard-theme") ? { surface: "keyboard" as const } : {}),
      mount: () => {
        mounted.push(source);
        return () => { stopped.push(source); };
      },
    }));
  }

  it("mounts a home runtime and a keyboard runtime side by side", async () => {
    const mounted: string[] = [];
    const stopped: string[] = [];
    const host = new ThemeExtensionRuntimeHost({
      client: surfaceClient([HOME, KEYBOARD]), doc: document, evaluate: recordingEvaluate(mounted, stopped),
    });

    host.reconcile(snapshot([homeTheme, keyboardTheme]));
    await settle();
    await settle();

    expect(mounted.sort()).toEqual(["example-theme", "keyboard-theme"]);
    host.dispose();
    expect(stopped.sort()).toEqual(["example-theme", "keyboard-theme"]);
  });

  const SECOND_KEYBOARD: ThemeExtensionDescriptor = {
    catalogId: "keyboard-theme-two", cssLoaderName: "Keyboard Two", version: "1.0.0", abiVersion: 1, sha256: "t".repeat(64),
  };
  const secondKeyboardTheme = theme({ id: "Keyboard Two", name: "Keyboard Two", displayName: "Keyboard Two", version: "1.0.0" });

  it("lets a keyboard theme turned on next to the mounted one replace it and turns the old one off", async () => {
    const mounted: string[] = [];
    const stopped: string[] = [];
    const retireTheme = vi.fn(async () => true);
    const host = new ThemeExtensionRuntimeHost({
      client: surfaceClient([HOME, KEYBOARD, SECOND_KEYBOARD]), doc: document,
      evaluate: recordingEvaluate(mounted, stopped), retireTheme,
    });

    host.reconcile(snapshot([homeTheme, keyboardTheme]));
    await settle(); await settle();
    expect(mounted.sort()).toEqual(["example-theme", "keyboard-theme"]);

    host.reconcile(snapshot([homeTheme, keyboardTheme, secondKeyboardTheme]));
    await settle(); await settle();
    expect(retireTheme).toHaveBeenCalledTimes(1);
    expect(retireTheme).toHaveBeenCalledWith("Keyboard Theme", "Keyboard Two");
    expect(stopped).toEqual(["keyboard-theme"]);
    expect(mounted).toContain("keyboard-theme-two");

    host.reconcile(snapshot([homeTheme, { ...keyboardTheme, enabled: false }, secondKeyboardTheme]));
    await settle(); await settle();
    expect(retireTheme).toHaveBeenCalledTimes(1);
    expect(mounted.filter((source) => source === "keyboard-theme-two")).toHaveLength(1);
    host.dispose();
  });

  it("lets the replaced keyboard theme win again when turned back on with no other runtime theme on", async () => {
    const mounted: string[] = [];
    const retireTheme = vi.fn(async () => true);
    const host = new ThemeExtensionRuntimeHost({
      client: surfaceClient([KEYBOARD, SECOND_KEYBOARD]), doc: document,
      evaluate: recordingEvaluate(mounted, []), retireTheme,
    });
    const off = { ...keyboardTheme, enabled: false };

    host.reconcile(snapshot([keyboardTheme]));
    await settle(); await settle();
    host.reconcile(snapshot([keyboardTheme, secondKeyboardTheme]));
    await settle(); await settle();
    host.reconcile(snapshot([off, secondKeyboardTheme]));
    await settle(); await settle();
    host.reconcile(snapshot([keyboardTheme, secondKeyboardTheme]));
    await settle(); await settle();

    expect(retireTheme.mock.calls).toEqual([["Keyboard Theme", "Keyboard Two"], ["Keyboard Two", "Keyboard Theme"]]);
    expect(mounted).toEqual(["keyboard-theme", "keyboard-theme-two", "keyboard-theme"]);
    host.dispose();
  });

  it("keeps the first listed keyboard theme when two are on at startup", async () => {
    const mounted: string[] = [];
    const retireTheme = vi.fn(async () => true);
    const host = new ThemeExtensionRuntimeHost({
      client: surfaceClient([KEYBOARD, SECOND_KEYBOARD]), doc: document,
      evaluate: recordingEvaluate(mounted, []), retireTheme,
    });

    host.reconcile(snapshot([keyboardTheme, secondKeyboardTheme]));
    await settle(); await settle();

    expect(mounted).toEqual(["keyboard-theme"]);
    expect(retireTheme).toHaveBeenCalledWith("Keyboard Two", "Keyboard Theme");
    host.dispose();
  });

  it("still mounts one keyboard theme where Panel cannot turn the other off, and logs a refused retirement", async () => {
    const mounted: string[] = [];
    const log = vi.fn();
    const withoutWriter = new ThemeExtensionRuntimeHost({
      client: surfaceClient([KEYBOARD, SECOND_KEYBOARD]), doc: document, evaluate: recordingEvaluate(mounted, []),
    });
    withoutWriter.reconcile(snapshot([keyboardTheme, secondKeyboardTheme]));
    await settle(); await settle();
    expect(mounted).toEqual(["keyboard-theme"]);
    withoutWriter.dispose();

    const refused = new ThemeExtensionRuntimeHost({
      client: surfaceClient([KEYBOARD, SECOND_KEYBOARD]), doc: document, evaluate: recordingEvaluate([], []),
      retireTheme: vi.fn(async () => false), log,
    });
    refused.reconcile(snapshot([keyboardTheme, secondKeyboardTheme]));
    await settle(); await settle(); await settle();
    expect(log).toHaveBeenCalledWith("keyboard_theme_retire_failed");
    refused.reconcile(snapshot([keyboardTheme, secondKeyboardTheme]));
    await settle(); await settle();
    expect(log).toHaveBeenCalledTimes(1);
    refused.dispose();
  });

  it("keeps two home runtimes CSS-only", async () => {
    const mounted: string[] = [];
    const host = new ThemeExtensionRuntimeHost({
      client: surfaceClient([HOME, SECOND_HOME]), doc: document, evaluate: recordingEvaluate(mounted, []),
    });

    host.reconcile(snapshot([homeTheme, secondHomeTheme]));
    await settle();
    await settle();

    expect(mounted).toEqual([]);
    host.dispose();
  });

  const section = (name: string, value: "Yes" | "No") => ({
    name, defaultValue: "Yes", value, options: ["Yes", "No"],
    type: "checkbox" as const, rawType: "checkbox",
  });

  it("mounts both home runtimes when their Hooandee sections do not overlap", async () => {
    const mounted: string[] = [];
    const host = new ThemeExtensionRuntimeHost({
      client: surfaceClient([HOME, SECOND_HOME]), doc: document, evaluate: recordingEvaluate(mounted, []),
    });

    host.reconcile(snapshot([
      { ...homeTheme, patches: [section("Estilizar Inicio", "No"), section("Estilizar Descargas", "Yes")] },
      { ...secondHomeTheme, patches: [section("Estilizar Inicio", "Yes"), section("Estilizar Descargas", "No")] },
    ]));
    await settle();
    await settle();

    expect(mounted.sort()).toEqual(["example-theme", "second-home"]);
    host.dispose();
  });

  it("mounts only the Home owner while another section is claimed twice", async () => {
    const mounted: string[] = [];
    const host = new ThemeExtensionRuntimeHost({
      client: surfaceClient([HOME, SECOND_HOME]), doc: document, evaluate: recordingEvaluate(mounted, []),
    });

    host.reconcile(snapshot([
      { ...homeTheme, patches: [section("Estilizar Inicio", "No"), section("Estilizar Descargas", "Yes")] },
      { ...secondHomeTheme, patches: [section("Estilizar Inicio", "Yes"), section("Estilizar Descargas", "Yes")] },
    ]));
    await settle();
    await settle();

    expect(mounted).toEqual(["second-home"]);
    host.dispose();
  });

  it("counts a theme's menus section as its QAM when it has no QAM section of its own", async () => {
    const mounted: string[] = [];
    const host = new ThemeExtensionRuntimeHost({
      client: surfaceClient([HOME, SECOND_HOME]), doc: document, evaluate: recordingEvaluate(mounted, []),
    });

    host.reconcile(snapshot([
      { ...homeTheme, patches: [section("Estilizar Inicio", "No"), section("Estilizar menús y barras", "Yes")] },
      {
        ...secondHomeTheme,
        patches: [
          section("Estilizar Inicio", "Yes"),
          section("Estilizar menú de Steam", "No"),
          section("Estilizar QAM y Decky", "Yes"),
        ],
      },
    ]));
    await settle();
    await settle();

    expect(mounted).toEqual(["second-home"]);
    host.dispose();
  });

  it("keeps two home runtimes CSS-only when both claim Home", async () => {
    const mounted: string[] = [];
    const host = new ThemeExtensionRuntimeHost({
      client: surfaceClient([HOME, SECOND_HOME]), doc: document, evaluate: recordingEvaluate(mounted, []),
    });

    host.reconcile(snapshot([
      { ...homeTheme, patches: [section("Estilizar Inicio", "Yes")] },
      { ...secondHomeTheme, patches: [section("Estilizar Inicio", "Yes")] },
    ]));
    await settle();
    await settle();

    expect(mounted).toEqual([]);
    host.dispose();
  });

  it("remounts a mixed home runtime when its sections change", async () => {
    const mounted: string[] = [];
    const stopped: string[] = [];
    const host = new ThemeExtensionRuntimeHost({
      client: surfaceClient([HOME, SECOND_HOME]), doc: document, evaluate: recordingEvaluate(mounted, stopped),
    });
    const second = { ...secondHomeTheme, patches: [section("Estilizar Inicio", "No")] };

    host.reconcile(snapshot([{ ...homeTheme, patches: [section("Estilizar Inicio", "Yes")] }, second]));
    await settle();
    await settle();
    host.reconcile(snapshot([{ ...homeTheme, patches: [section("Estilizar Inicio", "No")] }, {
      ...second, patches: [section("Estilizar Inicio", "Yes")],
    }]));
    await settle();
    await settle();

    expect(stopped.sort()).toEqual(["example-theme", "second-home"]);
    expect(mounted.filter((id) => id === "second-home")).toHaveLength(2);
    host.dispose();
  });

  it("still mounts a runtime whose first load was overtaken by a second theme", async () => {
    const mounted: string[] = [];
    let releaseHome!: () => void;
    const homeLoaded = new Promise<void>((resolve) => { releaseHome = resolve; });
    const descriptors = [HOME, KEYBOARD];
    const host = new ThemeExtensionRuntimeHost({
      client: {
        list: vi.fn(async () => descriptors),
        load: vi.fn(async (catalogId) => {
          if (catalogId === HOME.catalogId) await homeLoaded;
          const descriptor = descriptors.find((item) => item.catalogId === catalogId)!;
          return { ...descriptor, source: catalogId };
        }),
      },
      doc: document,
      evaluate: recordingEvaluate(mounted, []),
    });

    host.reconcile(snapshot([homeTheme, { ...keyboardTheme, enabled: false }]));
    await settle();
    host.reconcile(snapshot([homeTheme, keyboardTheme]));
    await settle();
    releaseHome();
    for (let round = 0; round < 6; round += 1) await settle();

    expect(mounted.sort()).toEqual(["example-theme", "keyboard-theme"]);
    host.dispose();
  });

  it("adds a keyboard runtime without remounting the home runtime", async () => {
    const mounted: string[] = [];
    const stopped: string[] = [];
    const host = new ThemeExtensionRuntimeHost({
      client: surfaceClient([HOME, KEYBOARD]), doc: document, evaluate: recordingEvaluate(mounted, stopped),
    });

    host.reconcile(snapshot([homeTheme, { ...keyboardTheme, enabled: false }]));
    await settle();
    expect(mounted).toEqual(["example-theme"]);

    host.reconcile(snapshot([homeTheme, keyboardTheme]));
    await settle();
    await settle();

    expect(mounted).toEqual(["example-theme", "keyboard-theme"]);
    expect(stopped).toEqual([]);

    host.reconcile(snapshot([homeTheme, { ...keyboardTheme, enabled: false }]));
    await settle();
    expect(stopped).toEqual(["keyboard-theme"]);
    host.dispose();
  });
});

describe("ThemeExtensionRuntimeHost", () => {
  it("keeps the ABI-v1 mount context exact when QAM access is available", async () => {
    const keys: string[][] = [];
    const host = new ThemeExtensionRuntimeHost({
      client: client(),
      doc: document,
      qam: {
        getDocument: () => document,
        subscribe: () => () => {},
      },
      evaluate: () => Object.freeze({
        abiVersion: 1,
        mount: (context: ThemeExtensionMountContext) => {
          keys.push(Object.keys(context).sort());
          return () => {};
        },
      }),
    });

    host.reconcile(snapshot());
    await settle();

    expect(keys).toEqual([["document", "host", "theme"]]);
    host.dispose();
  });

  it("exposes the live QAM document channel and releases extension subscriptions", async () => {
    const firstQamDocument = document.implementation.createHTMLDocument("QAM 1");
    const secondQamDocument = document.implementation.createHTMLDocument("QAM 2");
    let currentQamDocument: Document | null = firstQamDocument;
    let publishQamDocument!: (doc: Document) => void;
    const unsubscribe = vi.fn();
    const seen: Document[] = [];
    const host = new ThemeExtensionRuntimeHost({
      client: client([{ ...DESCRIPTOR, abiVersion: 2 } as ThemeExtensionDescriptor], SOURCE_V2),
      doc: document,
      qam: {
        getDocument: () => currentQamDocument,
        subscribe: (listener) => {
          publishQamDocument = listener;
          return unsubscribe;
        },
      },
      evaluate: () => Object.freeze({
        abiVersion: 2,
        mount: (context: ThemeExtensionMountContextV2) => {
          expect(Object.isFrozen(context.qam)).toBe(true);
          const current = context.qam.getDocument();
          if (current) seen.push(current);
          const stop = context.qam.subscribe((doc: Document) => seen.push(doc));
          return stop;
        },
      }) as unknown as ThemeExtensionExport,
    });

    host.reconcile(snapshot());
    await settle();
    currentQamDocument = secondQamDocument;
    publishQamDocument(secondQamDocument);
    host.dispose();

    expect(seen).toEqual([firstQamDocument, secondQamDocument]);
    expect(unsubscribe).toHaveBeenCalledOnce();
  });

  it("exposes a frozen, narrowly scoped library action channel to ABI-v2 themes", async () => {
    const library = {
      launch: vi.fn(() => "started" as const),
      openSettings: vi.fn(() => true),
      openController: vi.fn(() => true),
      verticalCapsule: vi.fn(() => "/assets/812140/library_600x900.jpg"),
    };
    const host = new ThemeExtensionRuntimeHost({
      client: client([{ ...DESCRIPTOR, abiVersion: 2 } as ThemeExtensionDescriptor], SOURCE_V2),
      doc: document,
      qam: { getDocument: () => document, subscribe: () => () => {} },
      library,
      evaluate: () => Object.freeze({
        abiVersion: 2,
        mount: (context: ThemeExtensionMountContextV2) => {
          expect(Object.isFrozen(context.library)).toBe(true);
          expect(context.library?.launch(812140)).toBe("started");
          expect(context.library?.openSettings(812140)).toBe(true);
          expect(context.library?.openController(812140)).toBe(true);
          expect(context.library?.verticalCapsule(812140)).toBe("/assets/812140/library_600x900.jpg");
          return () => {};
        },
      }) as unknown as ThemeExtensionExport,
    });

    host.reconcile(snapshot());
    await settle();

    expect(library.launch).toHaveBeenCalledWith(812140);
    expect(library.openSettings).toHaveBeenCalledWith(812140);
    expect(library.openController).toHaveBeenCalledWith(812140);
    expect(library.verticalCapsule).toHaveBeenCalledWith(812140);
    host.dispose();
  });

  it("lets ABI-v1 themes move focus but never capture buttons", async () => {
    const navigation = { focus: vi.fn(() => true), capture: vi.fn(() => () => {}) };
    const element = document.createElement("div");
    let seen: unknown;
    const host = new ThemeExtensionRuntimeHost({
      client: client(),
      doc: document,
      navigation,
      evaluate: () => Object.freeze({
        abiVersion: 1,
        mount: (context: ThemeExtensionMountContext) => {
          seen = context.navigation;
          context.navigation?.focus(element);
          return () => {};
        },
      }) as unknown as ThemeExtensionExport,
    });

    host.reconcile(snapshot());
    await settle();

    expect(Object.isFrozen(seen)).toBe(true);
    expect(Object.keys(seen as object)).toEqual(["focus"]);
    expect(navigation.focus).toHaveBeenCalledWith(element);
    expect(navigation.capture).not.toHaveBeenCalled();
    host.dispose();
  });

  it("scopes the upscaler badge subscription to the theme's mount", async () => {
    const stop = vi.fn();
    const games = { pause: vi.fn(async () => true), resume: vi.fn(async () => {}), howLongToBeat: vi.fn(async () => null), protonDb: vi.fn(async () => null), upscalerBadge: vi.fn(() => ({ label: "FSR 4", short: "FSR 4", state: "installed" })), onUpscalerBadges: vi.fn(() => stop) };
    const listener = vi.fn();
    let seen: ThemeExtensionMountContext["games"];
    const host = new ThemeExtensionRuntimeHost({
      client: client(),
      doc: document,
      games,
      evaluate: () => Object.freeze({
        abiVersion: 1,
        mount: (context: ThemeExtensionMountContext) => {
          seen = context.games;
          context.games?.onUpscalerBadges?.(listener);
          return () => {};
        },
      }) as unknown as ThemeExtensionExport,
    });
    host.reconcile(snapshot());
    await settle();
    expect(seen?.upscalerBadge?.(1)).toEqual({ label: "FSR 4", short: "FSR 4", state: "installed" });
    expect(games.onUpscalerBadges).toHaveBeenCalledWith(listener);
    expect(stop).not.toHaveBeenCalled();
    host.dispose();
    expect(stop).toHaveBeenCalled();
  });

  it("lets a theme freeze the game and thaws it when the theme goes", async () => {
    const games = { forceClose: vi.fn(async () => "terminated" as const), pause: vi.fn(async () => true), resume: vi.fn(async () => {}), howLongToBeat: vi.fn(async () => null), protonDb: vi.fn(async () => null) };
    const mountWith = (use: (context: ThemeExtensionMountContext) => void) => new ThemeExtensionRuntimeHost({
      client: client(),
      doc: document,
      games,
      evaluate: () => Object.freeze({
        abiVersion: 1,
        mount: (context: ThemeExtensionMountContext) => {
          use(context);
          return () => {};
        },
      }) as unknown as ThemeExtensionExport,
    });

    let seen: ThemeExtensionMountContext["games"];
    const idle = mountWith((context) => { seen = context.games; });
    idle.reconcile(snapshot());
    await settle();
    expect(Object.isFrozen(seen)).toBe(true);
    idle.dispose();
    expect(games.resume).not.toHaveBeenCalled();

    const pausing = mountWith((context) => { void context.games?.pause(400); });
    pausing.reconcile(snapshot());
    await settle();
    expect(games.pause).toHaveBeenCalledWith(400);
    pausing.dispose();
    expect(games.resume).toHaveBeenCalledTimes(1);
  });

  it("freezes nothing for a theme that is already gone", async () => {
    const games = { pause: vi.fn(async () => true), resume: vi.fn(async () => {}), hold: vi.fn(async () => ({ frozen: ["730"], memory: null })), howLongToBeat: vi.fn(async () => null), protonDb: vi.fn(async () => null) };
    let seen: ThemeExtensionMountContext["games"];
    const host = new ThemeExtensionRuntimeHost({
      client: client(),
      doc: document,
      games,
      evaluate: () => Object.freeze({
        abiVersion: 1,
        mount: (context: ThemeExtensionMountContext) => { seen = context.games; return () => {}; },
      }) as unknown as ThemeExtensionExport,
    });
    host.reconcile(snapshot());
    await settle();
    expect(await seen!.hold!([730], 8000)).toEqual({ frozen: ["730"], memory: null });
    host.dispose();
    expect(games.hold).toHaveBeenLastCalledWith([], 1);
    expect(await seen!.hold!([730], 8000)).toBeNull();
    expect(await seen!.pause(400)).toBe(false);
    expect(games.hold).toHaveBeenCalledTimes(2);
    expect(games.pause).not.toHaveBeenCalled();
  });

  it("exposes a frozen navigation channel to ABI-v2 themes", async () => {
    const stopCapture = vi.fn();
    const navigation = {
      focus: vi.fn(() => true),
      capture: vi.fn(() => stopCapture),
    };
    const button = document.createElement("button");
    const host = new ThemeExtensionRuntimeHost({
      client: client([{ ...DESCRIPTOR, abiVersion: 2 } as ThemeExtensionDescriptor], SOURCE_V2),
      doc: document,
      qam: { getDocument: () => document, subscribe: () => () => {} },
      navigation,
      evaluate: () => Object.freeze({
        abiVersion: 2,
        mount: (context: ThemeExtensionMountContextV2) => {
          expect(Object.isFrozen(context.navigation)).toBe(true);
          expect(context.navigation?.focus(button)).toBe(true);
          const stop = context.navigation?.capture(() => {});
          stop?.();
          return () => {};
        },
      }) as unknown as ThemeExtensionExport,
    });

    host.reconcile(snapshot());
    await settle();

    expect(navigation.focus).toHaveBeenCalledWith(button);
    expect(navigation.capture).toHaveBeenCalledOnce();
    expect(stopCapture).toHaveBeenCalledOnce();
    host.dispose();
  });

  it.each([
    ["mount throws after taking them", "mount"],
    ["the disposer forgets and throws", "dispose"],
    ["the theme simply never releases them", "forget"],
  ])("releases QAM subscriptions and navigation captures when %s", async (_case, failure) => {
    const stopCapture = vi.fn();
    const stopSubscribe = vi.fn();
    const navigation = { focus: vi.fn(() => true), capture: vi.fn(() => stopCapture) };
    const qam = { getDocument: () => document, subscribe: vi.fn(() => stopSubscribe) };
    const host = new ThemeExtensionRuntimeHost({
      client: client([{ ...DESCRIPTOR, abiVersion: 2 } as ThemeExtensionDescriptor], SOURCE_V2),
      doc: document,
      qam,
      navigation,
      log: () => {},
      evaluate: () => Object.freeze({
        abiVersion: 2,
        mount: (context: ThemeExtensionMountContextV2) => {
          context.qam.subscribe(() => {});
          context.navigation?.capture(() => {});
          if (failure === "mount") throw new Error("mount failed");
          return () => { if (failure === "dispose") throw new Error("dispose failed"); };
        },
      }) as unknown as ThemeExtensionExport,
    });

    host.reconcile(snapshot());
    await settle();
    if (failure !== "mount") {
      expect(stopCapture).not.toHaveBeenCalled();
      host.dispose();
    }

    expect(stopCapture).toHaveBeenCalledOnce();
    expect(stopSubscribe).toHaveBeenCalledOnce();
    host.dispose();
    expect(stopCapture).toHaveBeenCalledOnce();
  });

  it("releases at once a capture a theme takes after it was unmounted", async () => {
    const stopCapture = vi.fn();
    const navigation = { focus: vi.fn(() => true), capture: vi.fn(() => stopCapture) };
    let late: ThemeExtensionMountContextV2["navigation"];
    const host = new ThemeExtensionRuntimeHost({
      client: client([{ ...DESCRIPTOR, abiVersion: 2 } as ThemeExtensionDescriptor], SOURCE_V2),
      doc: document,
      qam: { getDocument: () => document, subscribe: () => () => {} },
      navigation,
      evaluate: () => Object.freeze({
        abiVersion: 2,
        mount: (context: ThemeExtensionMountContextV2) => {
          late = context.navigation;
          return () => {};
        },
      }) as unknown as ThemeExtensionExport,
    });

    host.reconcile(snapshot());
    await settle();
    host.dispose();
    late?.capture(() => {});

    expect(navigation.capture).toHaveBeenCalledOnce();
    expect(stopCapture).toHaveBeenCalledOnce();
  });

  it("does not release twice what the theme already released", async () => {
    const stopCapture = vi.fn();
    const navigation = { focus: vi.fn(() => true), capture: vi.fn(() => stopCapture) };
    const host = new ThemeExtensionRuntimeHost({
      client: client([{ ...DESCRIPTOR, abiVersion: 2 } as ThemeExtensionDescriptor], SOURCE_V2),
      doc: document,
      qam: { getDocument: () => document, subscribe: () => () => {} },
      navigation,
      evaluate: () => Object.freeze({
        abiVersion: 2,
        mount: (context: ThemeExtensionMountContextV2) => {
          const release = context.navigation?.capture(() => {});
          return () => release?.();
        },
      }) as unknown as ThemeExtensionExport,
    });

    host.reconcile(snapshot());
    await settle();
    host.dispose();

    expect(stopCapture).toHaveBeenCalledOnce();
  });

  it("retries a transient descriptor failure when the active inventory is unchanged", async () => {
    const extensions = client();
    extensions.list = vi.fn()
      .mockRejectedValueOnce(new Error("transient RPC failure"))
      .mockResolvedValueOnce([DESCRIPTOR]);
    const logs: string[] = [];
    const host = new ThemeExtensionRuntimeHost({
      client: extensions,
      doc: document,
      log: (code) => logs.push(code),
    });

    host.reconcile(snapshot());
    await settle();
    expect(extensions.list).toHaveBeenCalledOnce();
    expect(document.documentElement.dataset.extensionMounted).toBeUndefined();

    host.reconcile(snapshot());
    host.reconcile(snapshot());
    await settle();

    expect(extensions.list).toHaveBeenCalledTimes(2);
    expect(extensions.load).toHaveBeenCalledOnce();
    expect(document.documentElement.dataset.extensionMounted).toBe("1.2.3");
    expect(logs).toEqual(["extension_list_failed"]);
    host.dispose();
  });

  it("loads lazily only for one exact active descriptor and disposes on deactivation", async () => {
    const extensions = client();
    const host = new ThemeExtensionRuntimeHost({ client: extensions, doc: document });

    host.reconcile(snapshot());
    await settle();
    expect(extensions.load).toHaveBeenCalledOnce();
    expect(document.documentElement.dataset.extensionMounted).toBe("1.2.3");

    host.reconcile(snapshot([theme({ enabled: false })]));
    await settle();
    expect(document.documentElement.dataset.extensionMounted).toBeUndefined();
  });

  it("cleans up a mounted extension when the theme disappears from a ready snapshot", async () => {
    const host = new ThemeExtensionRuntimeHost({ client: client(), doc: document });

    host.reconcile(snapshot());
    await settle();
    expect(document.documentElement.dataset.extensionMounted).toBe("1.2.3");

    host.reconcile(snapshot([]));
    await settle();
    expect(document.documentElement.dataset.extensionMounted).toBeUndefined();
    host.dispose();
  });

  it.each([
    [[]],
    [[{ ...DESCRIPTOR, cssLoaderName: "Second Theme" }]],
    [[{ ...DESCRIPTOR, version: "1.2.4" }]],
    [[DESCRIPTOR, { ...DESCRIPTOR, catalogId: "second-theme" }]],
  ])("mounts nothing for absent, mismatched or ambiguous descriptors", async (descriptors) => {
    const extensions = client(descriptors);
    const host = new ThemeExtensionRuntimeHost({ client: extensions, doc: document });

    host.reconcile(snapshot());
    await settle();
    expect(extensions.load).not.toHaveBeenCalled();
  });

  it.each([false, true])("leaves React usable when Duo probes Decky's notification renderer (mount throws: %s)", async fails => {
    const descriptor = { ...DESCRIPTOR, catalogId: "hooandee-duo", cssLoaderName: "Hooandee Duo", version: "0.9.0" };
    let armed = false;
    function Notification() { return { controller: "notification", method: "test" }; }
    const context = {
      appliedCurrentValueHook: true,
      get _currentValue() { if (armed) createElement = () => ({}); return null; },
    };
    let createElement: () => unknown = () => "notification";
    Object.defineProperties(Notification, {
      _contextType: { value: context },
      contextType: { get() { armed = true; return context; } },
      getDerivedStateFromProps: { get() { armed = false; return undefined; } },
    });
    vi.stubGlobal("SP_REACTDOM", { version: "19.1.1" });
    vi.stubGlobal("DFL", { findModuleExport: (match: (value: unknown) => boolean) => match(Notification) ? Notification : undefined });
    const host = new ThemeExtensionRuntimeHost({
      client: client([descriptor]), doc: document, log: vi.fn(),
      evaluate: () => ({ abiVersion: 1, mount() {
        Reflect.get(Notification, "contextType");
        if (fails) throw Error("mount");
        return () => {};
      } }),
    });
    try {
      host.reconcile(snapshot([theme({ name: descriptor.cssLoaderName, version: descriptor.version })]));
      await settle();
      void context._currentValue;
      expect(createElement()).toBe("notification");
    } finally { host.dispose(); vi.unstubAllGlobals(); }
  });

  it("keeps Duo's Home across live CSS changes but releases it on deactivation", async () => {
    const descriptor = { ...DESCRIPTOR, catalogId: "hooandee-duo", cssLoaderName: "Hooandee Duo", version: "0.9.0" };
    const duo = theme({ name: descriptor.cssLoaderName, version: descriptor.version });
    const host = new ThemeExtensionRuntimeHost({
      client: client([descriptor]), doc: document,
      evaluate: () => ({ abiVersion: 1, mount() {
        const home = document.createElement("div");
        home.dataset.pdcHybHome = "true";
        document.body.append(home);
        return () => home.remove();
      } }),
    });
    try {
      for (const value of ["No", "Yes", "No"]) {
        const previous = document.querySelector("[data-pdc-hyb-home]");
        host.reconcile(snapshot([{ ...duo, patches: [{
          name: "Ocultar número de amigos conectados", value, defaultValue: "No",
          options: ["Yes", "No"], type: "checkbox", rawType: "checkbox",
        }] }]));
        await settle();
        const home = document.querySelector("[data-pdc-hyb-home]");
        expect(home).not.toBeNull();
        if (previous) expect(home).toBe(previous);
      }
      host.reconcile(snapshot([{ ...duo, enabled: false }]));
      expect(document.querySelector("[data-pdc-hyb-home]")).toBeNull();
    } finally { host.dispose(); }
  });

  it("deduplicates concurrent loads and reconciles verified patch changes", async () => {
    let resolve!: (payload: Awaited<ReturnType<ThemeExtensionClient["load"]>>) => void;
    const extensions = client();
    extensions.load = vi.fn(() => new Promise<ThemeExtensionPayload>((done) => { resolve = done; }));
    const mounts: string[] = [];
    const stops: string[] = [];
    const evaluate = vi.fn((): ThemeExtensionExport => Object.freeze({
      abiVersion: 1,
      mount: ({ theme: activeTheme }: ThemeExtensionMountContext) => {
        const value = activeTheme.patches[0]?.value ?? "none";
        mounts.push(value);
        return () => { stops.push(value); };
      },
    }));
    const host = new ThemeExtensionRuntimeHost({ client: extensions, doc: document, evaluate });

    host.reconcile(snapshot());
    host.reconcile(snapshot());
    await settle();
    expect(extensions.load).toHaveBeenCalledOnce();
    resolve({ ...DESCRIPTOR, source: SOURCE });
    await settle();
    expect(mounts).toEqual(["none"]);

    host.reconcile(snapshot([theme({ patches: [{
      name: "Motion", defaultValue: "Yes", value: "No", options: ["No", "Yes"],
      type: "checkbox", rawType: "checkbox",
    }] })]));
    await settle();
    expect(extensions.load).toHaveBeenCalledOnce();
    expect(stops).toEqual(["none"]);
    expect(mounts).toEqual(["none", "No"]);
  });

  it("does not mount a stale async completion after state changes or unload", async () => {
    let resolve!: (payload: Awaited<ReturnType<ThemeExtensionClient["load"]>>) => void;
    const extensions = client();
    extensions.load = vi.fn(() => new Promise<ThemeExtensionPayload>((done) => { resolve = done; }));
    const mount = vi.fn(() => vi.fn());
    const host = new ThemeExtensionRuntimeHost({
      client: extensions,
      doc: document,
      evaluate: () => Object.freeze({ abiVersion: 1, mount }),
    });

    host.reconcile(snapshot());
    await settle();
    host.reconcile({ status: "missing", themes: [] });
    host.dispose();
    resolve({ ...DESCRIPTOR, source: SOURCE });
    await settle();
    expect(mount).not.toHaveBeenCalled();
  });

  it("disposes a mounted extension exactly once on plugin unload", async () => {
    const stop = vi.fn();
    const host = new ThemeExtensionRuntimeHost({
      client: client(),
      doc: document,
      evaluate: () => Object.freeze({ abiVersion: 1, mount: () => stop }),
    });

    host.reconcile(snapshot());
    await settle();
    host.dispose();
    host.dispose();

    expect(stop).toHaveBeenCalledOnce();
  });

  it("rejects descriptor-mismatched payloads without caching them", async () => {
    const extensions = client();
    extensions.load = vi.fn(async () => ({
      ...DESCRIPTOR,
      sha256: "b".repeat(64),
      source: SOURCE,
    }));
    const logs: string[] = [];
    const host = new ThemeExtensionRuntimeHost({
      client: extensions,
      doc: document,
      log: (code) => logs.push(code),
    });

    host.reconcile(snapshot());
    await settle();
    host.reconcile({ status: "missing", themes: [] });
    host.reconcile(snapshot());
    await settle();

    expect(extensions.load).toHaveBeenCalledTimes(2);
    expect(logs).toEqual(["extension_payload_mismatch", "extension_payload_mismatch"]);
    expect(document.documentElement.dataset.extensionMounted).toBeUndefined();
  });

  it("reloads on descriptor hash replacement and isolates evaluation, mount and dispose failures", async () => {
    const descriptors = [DESCRIPTOR];
    const extensions = client(descriptors);
    const logs: string[] = [];
    const disposer = vi.fn(() => { throw new Error("dispose failed"); });
    const evaluate = vi.fn()
      .mockImplementationOnce(() => Object.freeze({ abiVersion: 1, mount: () => disposer }))
      .mockImplementationOnce(() => { throw new Error("evaluation failed"); })
      .mockImplementationOnce(() => Object.freeze({ abiVersion: 1, mount: () => { throw new Error("mount failed"); } }));
    const host = new ThemeExtensionRuntimeHost({
      client: extensions, doc: document, evaluate, log: (code) => logs.push(code),
    });

    host.reconcile(snapshot());
    await settle();
    descriptors[0] = { ...DESCRIPTOR, sha256: "b".repeat(64) };
    host.refreshDescriptors();
    await settle();
    host.reconcile(snapshot());
    await settle();
    descriptors[0] = { ...DESCRIPTOR, sha256: "c".repeat(64) };
    host.refreshDescriptors();
    await settle();
    host.reconcile(snapshot());
    await settle();

    expect(extensions.load).toHaveBeenCalledTimes(3);
    expect(logs).toEqual(expect.arrayContaining(["extension_dispose_failed", "extension_evaluation_failed", "extension_mount_failed"]));
    expect(logs.join(" ")).not.toContain("example-theme");
  });
});

describe("ambient channel", () => {
  function provider() {
    const released: string[] = [];
    const claims: { themeId: string; options: unknown }[] = [];
    const listeners = new Set<() => void>();
    return {
      released,
      claims,
      listeners,
      value: {
        claim: vi.fn((themeId: string, options: unknown) => {
          claims.push({ themeId, options });
          return () => released.push(themeId);
        }),
        getState: () => ({ owner: "panel" as const, media: null, motion: "play" as const }),
        subscribe: vi.fn((listener: () => void) => {
          listeners.add(listener);
          return () => listeners.delete(listener);
        }),
      },
    };
  }

  function capturing(onMount: (context: ThemeExtensionMountContext) => void): (source: string) => ThemeExtensionExport {
    return () => Object.freeze({
      abiVersion: 1 as const,
      mount(context: ThemeExtensionMountContext) {
        onMount(context);
        return () => undefined;
      },
    });
  }

  it("is absent when Panel offers no provider", async () => {
    let seen: ThemeExtensionMountContext | undefined;
    const host = new ThemeExtensionRuntimeHost({ client: client(), doc: document, evaluate: capturing((c) => { seen = c; }) });
    host.reconcile(snapshot());
    await settle();
    await settle();
    expect(seen).toBeDefined();
    expect(seen && "ambient" in seen).toBe(false);
    host.dispose();
  });

  it("is frozen, keyed by the theme, and sanitizes claims", async () => {
    const p = provider();
    let seen: ThemeExtensionMountContext | undefined;
    const host = new ThemeExtensionRuntimeHost({ client: client(), doc: document, ambient: p.value, evaluate: capturing((c) => { seen = c; }) });
    host.reconcile(snapshot());
    await settle();
    await settle();
    expect(Object.isFrozen(seen?.ambient)).toBe(true);
    seen?.ambient?.claim({ name: "  Example  ", surfaces: ["home", "bogus" as never], mode: "host" });
    expect(p.claims).toEqual([{ themeId: "example-theme", options: { name: "Example", surfaces: ["home"], mode: "host" } }]);
    host.dispose();
  });

  it("passes Panel's frame through, and null from a provider without one", async () => {
    const frame = document.createElement("video");
    const p = provider();
    let seen: ThemeExtensionMountContext | undefined;
    const host = new ThemeExtensionRuntimeHost({ client: client(), doc: document, ambient: { ...p.value, frame: () => frame }, evaluate: capturing((c) => { seen = c; }) });
    host.reconcile(snapshot());
    await settle();
    await settle();
    expect(seen?.ambient?.frame()).toBe(frame);
    host.dispose();
    let older: ThemeExtensionMountContext | undefined;
    const olderHost = new ThemeExtensionRuntimeHost({ client: client(), doc: document, ambient: p.value, evaluate: capturing((c) => { older = c; }) });
    olderHost.reconcile(snapshot());
    await settle();
    await settle();
    expect(older?.ambient?.frame()).toBeNull();
    olderHost.dispose();
  });

  it("releases claims and subscriptions the runtime forgot when it unmounts", async () => {
    const p = provider();
    const host = new ThemeExtensionRuntimeHost({
      client: client(),
      doc: document,
      ambient: p.value,
      evaluate: capturing((c) => {
        c.ambient?.claim({ name: "Example", surfaces: ["home"], mode: "yield" });
        c.ambient?.subscribe(() => undefined);
      }),
    });
    host.reconcile(snapshot());
    await settle();
    await settle();
    expect(p.listeners.size).toBe(1);
    host.reconcile({ status: "ready", themes: [] });
    expect(p.released).toEqual(["example-theme"]);
    expect(p.listeners.size).toBe(0);
    host.dispose();
  });

  it("lets a theme report its selected game, and drops it when the theme unmounts", async () => {
    const p = provider();
    const selections: [string, string | null][] = [];
    const released: string[] = [];
    let seen: ThemeExtensionMountContext | undefined;
    const host = new ThemeExtensionRuntimeHost({
      client: client(),
      doc: document,
      ambient: { ...p.value, select: (themeId: string, appid: string | null) => { selections.push([themeId, appid]); return () => released.push(`${themeId}:${appid}`); } },
      evaluate: capturing((c) => { seen = c; }),
    });
    host.reconcile(snapshot());
    await settle();
    await settle();
    seen?.ambient?.select?.(1669420);
    seen?.ambient?.select?.(null);
    expect(selections).toEqual([["example-theme", "1669420"], ["example-theme", null]]);
    seen?.ambient?.releaseSelection?.();
    seen?.ambient?.releaseSelection?.();
    expect(released).toEqual(["example-theme:null"]);
    seen?.ambient?.select?.(1669420);
    host.reconcile({ status: "ready", themes: [] });
    expect(released).toEqual(["example-theme:null", "example-theme:1669420"]);
    host.dispose();
    let older: ThemeExtensionMountContext | undefined;
    const olderHost = new ThemeExtensionRuntimeHost({ client: client(), doc: document, ambient: p.value, evaluate: capturing((c) => { older = c; }) });
    olderHost.reconcile(snapshot());
    await settle();
    await settle();
    expect(older?.ambient && "select" in older.ambient).toBe(false);
    olderHost.dispose();
  });
});

describe("ambient theme pictures", () => {
  function capturing(onMount: (context: ThemeExtensionMountContext) => void): (source: string) => ThemeExtensionExport {
    return () => Object.freeze({
      abiVersion: 1 as const,
      mount(context: ThemeExtensionMountContext) {
        onMount(context);
        return () => undefined;
      },
    });
  }
  const base = {
    claim: () => () => undefined,
    getState: () => ({ owner: "theme" as const, media: null, motion: "pause" as const }),
    subscribe: () => () => undefined,
  };

  async function mounted(provider: Record<string, unknown>) {
    let seen: ThemeExtensionMountContext | undefined;
    const host = new ThemeExtensionRuntimeHost({ client: client(), doc: document, ambient: { ...base, ...provider }, evaluate: capturing((c) => { seen = c; }) });
    host.reconcile(snapshot());
    await settle();
    await settle();
    return { host, ambient: seen!.ambient! };
  }

  it("resolves a pick with its ref and url, trimming the title", async () => {
    const pickImage = vi.fn(async () => ({ ref: "local:abc", url: "http://127.0.0.1:1/m/t/local%3Aabc", extra: true }));
    const { host, ambient } = await mounted({ pickImage });
    await expect(ambient.pickImage!({ title: `  ${"Fondo ".repeat(30)}` })).resolves.toEqual({ ref: "local:abc", url: "http://127.0.0.1:1/m/t/local%3Aabc" });
    const [owner, options, signal] = pickImage.mock.calls[0] as unknown as [string, { title: string }, AbortSignal];
    expect(owner).toBe("example-theme");
    expect(options.title.length).toBe(80);
    expect(options.title.startsWith("Fondo")).toBe(true);
    expect(signal.aborted).toBe(false);
    await ambient.pickImage!({ title: 42 as never, maxSide: Number.NaN });
    expect((pickImage.mock.calls[1] as unknown[])[1]).toEqual({});
    await ambient.pickImage!({ maxSide: 2560 });
    expect((pickImage.mock.calls[2] as unknown[])[1]).toEqual({ maxSide: 2560 });
    host.dispose();
  });

  it("settles null when the user backs out or the provider fails", async () => {
    const pickImage = vi.fn().mockResolvedValueOnce(null).mockRejectedValueOnce(new Error("modal"));
    const { host, ambient } = await mounted({ pickImage });
    await expect(ambient.pickImage!()).resolves.toBeNull();
    await expect(ambient.pickImage!()).resolves.toBeNull();
    host.dispose();
  });

  it("closes an open picker when the theme unmounts", async () => {
    let signal: AbortSignal | undefined;
    const pickImage = vi.fn((_owner: string, _options: unknown, s: AbortSignal) => new Promise((resolve) => {
      signal = s;
      s.addEventListener("abort", () => resolve(null));
    }));
    const { host, ambient } = await mounted({ pickImage });
    const pending = ambient.pickImage!();
    host.reconcile({ status: "ready", themes: [] });
    expect(signal?.aborted).toBe(true);
    await expect(pending).resolves.toBeNull();
    host.dispose();
  });

  it("answers imageUrl synchronously for the theme's own pictures, refusing malformed refs and swallowing provider errors", async () => {
    const imageUrl = vi.fn((_owner: string, ref: string) => {
      if (ref === "local:boom") throw new Error("boom");
      return ref === "local:abc" ? "u" : null;
    });
    const { host, ambient } = await mounted({ imageUrl });
    expect(ambient.imageUrl!("local:abc")).toBe("u");
    expect(ambient.imageUrl!("local:abc", 1920)).toBe("u");
    expect(ambient.imageUrl!("local:abc", -3)).toBe("u");
    expect(imageUrl.mock.calls.slice(0, 3)).toEqual([
      ["example-theme", "local:abc", undefined], ["example-theme", "local:abc", 1920], ["example-theme", "local:abc", undefined],
    ]);
    expect(ambient.imageUrl!("local:missing")).toBeNull();
    expect(ambient.imageUrl!("local:boom")).toBeNull();
    expect(ambient.imageUrl!("x".repeat(513))).toBeNull();
    expect(ambient.imageUrl!(7 as never)).toBeNull();
    expect(imageUrl).toHaveBeenCalledTimes(5);
    host.dispose();
  });

  it("drops forgotten image subscriptions on unmount and is absent on older providers", async () => {
    const listeners = new Set<() => void>();
    const subscribeImages = (listener: () => void) => { listeners.add(listener); return () => { listeners.delete(listener); }; };
    const { host, ambient } = await mounted({ subscribeImages });
    ambient.subscribeImages!(() => undefined);
    expect(listeners.size).toBe(1);
    host.reconcile({ status: "ready", themes: [] });
    expect(listeners.size).toBe(0);
    host.dispose();
    const older = await mounted({});
    expect(["pickImage", "imageUrl", "subscribeImages", "keepImages"].some((name) => name in older.ambient)).toBe(false);
    older.host.dispose();
  });

  it("keeps pictures under the theme's catalog id and ignores invalid input", async () => {
    const keepImages = vi.fn();
    const { host, ambient } = await mounted({ keepImages });
    const refs = ["local:a", "local:b"];
    ambient.keepImages!(refs);
    expect(keepImages).toHaveBeenCalledWith("example-theme", ["local:a", "local:b"]);
    expect(keepImages.mock.calls[0][1]).not.toBe(refs);
    for (const bad of ["local:a", null, [1], [""], ["x".repeat(513)], Array(513).fill("local:a")]) ambient.keepImages!(bad as never);
    expect(keepImages).toHaveBeenCalledOnce();
    keepImages.mockImplementationOnce(() => { throw new Error("boom"); });
    expect(() => ambient.keepImages!([])).not.toThrow();
    host.dispose();
  });
});

describe("DUO artwork bridge", () => {
  it.each([1, 2] as const)("exposes the optional bridge only to DUO ABI %s and disposes subscriptions", async (abiVersion) => {
    const unsubscribe = vi.fn();
    const artwork = { get: vi.fn(() => null), edit: vi.fn(() => true), subscribe: vi.fn(() => unsubscribe) };
    const descriptor = { ...DESCRIPTOR, catalogId: "hooandee-duo", abiVersion };
    const host = new ThemeExtensionRuntimeHost({
      client: client([descriptor]), doc: document, artwork: { duo: artwork },
      qam: { getDocument: () => null, subscribe: () => () => {} },
      evaluate: () => ({ abiVersion, mount: (context: ThemeExtensionMountContext) => {
        expect(context.artwork).toBeDefined();
        context.artwork!.subscribe(() => {});
        return () => {};
      } }) as ThemeExtensionExport,
    });
    host.reconcile(snapshot());
    await settle(); await settle();
    expect(artwork.subscribe).toHaveBeenCalledOnce();
    host.dispose();
    expect(unsubscribe).toHaveBeenCalledOnce();
  });
  it("holds the bridge while DUO is mounted and lets it go when DUO stops", async () => {
    const detach = vi.fn();
    const artwork = { get: vi.fn(() => null), edit: vi.fn(() => true), subscribe: vi.fn(() => () => {}), attach: vi.fn(() => detach) };
    const host = new ThemeExtensionRuntimeHost({
      client: client([{ ...DESCRIPTOR, catalogId: "hooandee-duo", abiVersion: 2 }]), doc: document, artwork: { duo: artwork },
      qam: { getDocument: () => null, subscribe: () => () => {} },
      evaluate: () => ({ abiVersion: 2, mount: () => () => {} }) as ThemeExtensionExport,
    });
    host.reconcile(snapshot());
    await settle(); await settle();
    expect(artwork.attach).toHaveBeenCalledOnce();
    expect(detach).not.toHaveBeenCalled();
    host.dispose();
    expect(detach).toHaveBeenCalledOnce();
  });
});

describe("cover stores by theme", () => {
  function access(edit = false) {
    return { get: vi.fn(() => null), edit: vi.fn(() => edit), subscribe: vi.fn(() => () => {}), attach: vi.fn(() => () => {}) };
  }
  async function contextFor(catalogId: string, stores: { duo?: ReturnType<typeof access>; vida?: ReturnType<typeof access> }) {
    let seen: ThemeExtensionMountContext | undefined;
    const host = new ThemeExtensionRuntimeHost({
      client: client([{ ...DESCRIPTOR, catalogId }]), doc: document, artwork: stores,
      evaluate: () => Object.freeze({ abiVersion: 1 as const, mount: (context: ThemeExtensionMountContext) => { seen = context; return () => {}; } }),
    });
    host.reconcile(snapshot());
    await settle(); await settle();
    return { seen, host };
  }

  it("gives Vida its own store and never Duo's", async () => {
    const duo = access(true), vida = access();
    const { seen, host } = await contextFor("hooandee-vida", { duo, vida });
    seen!.artwork!.get(12);
    seen!.artwork!.subscribe(() => {});
    expect(vida.get).toHaveBeenCalledWith(12);
    expect(vida.subscribe).toHaveBeenCalledOnce();
    expect(vida.attach).toHaveBeenCalledOnce();
    expect(seen!.artwork!.edit(12)).toBe(false);
    expect(duo.get).not.toHaveBeenCalled();
    expect(duo.attach).not.toHaveBeenCalled();
    host.dispose();
  });

  it("keeps giving Duo its store", async () => {
    const duo = access(true), vida = access();
    const { seen, host } = await contextFor("hooandee-duo", { duo, vida });
    expect(seen!.artwork!.edit(12)).toBe(true);
    expect(duo.attach).toHaveBeenCalledOnce();
    expect(vida.attach).not.toHaveBeenCalled();
    host.dispose();
  });

  it.each(["example-theme", "constructor", "hooandee-gallery"])("offers no covers to %s", async (catalogId) => {
    const duo = access(true), vida = access();
    const { seen, host } = await contextFor(catalogId, { duo, vida });
    expect(seen && "artwork" in seen).toBe(false);
    host.dispose();
  });

  it("offers no covers to Vida when Panel has no Vida store", async () => {
    const { seen, host } = await contextFor("hooandee-vida", { duo: access(true) });
    expect(seen && "artwork" in seen).toBe(false);
    host.dispose();
  });
});

describe("theme device profile", () => {
  it.each([1, 2] as const)("reads only the key on demand in ABI %s", async (abiVersion) => {
    const getProfileKey = vi.fn<() => Promise<string | null>>()
      .mockResolvedValueOnce("onexplayer_apex")
      .mockRejectedValueOnce(new Error("device unavailable"))
      .mockResolvedValueOnce(null);
    const descriptor = { ...DESCRIPTOR, abiVersion };
    let seen: ThemeExtensionMountContext["device"];
    const host = new ThemeExtensionRuntimeHost({
      client: client([descriptor]),
      doc: document,
      device: { getProfileKey },
      qam: { getDocument: () => null, subscribe: () => () => {} },
      evaluate: () => ({
        abiVersion,
        mount(context: ThemeExtensionMountContext) {
          seen = context.device;
          return () => {};
        },
      }),
    });
    host.reconcile(snapshot());
    await settle();
    await settle();

    expect(getProfileKey).not.toHaveBeenCalled();
    expect(Object.keys(seen!)).toEqual(["getProfileKey"]);
    await expect(seen!.getProfileKey()).resolves.toBe("onexplayer_apex");
    await expect(seen!.getProfileKey()).resolves.toBeNull();
    await expect(seen!.getProfileKey()).resolves.toBeNull();
    host.dispose();
  });
});

describe("theme storage", () => {
  function capturing(onMount: (context: ThemeExtensionMountContext) => void): (source: string) => ThemeExtensionExport {
    return () => Object.freeze({
      abiVersion: 1 as const,
      mount(context: ThemeExtensionMountContext) {
        onMount(context);
        return () => undefined;
      },
    });
  }

  it("is absent when Panel offers no backend", async () => {
    let seen: ThemeExtensionMountContext | undefined;
    const host = new ThemeExtensionRuntimeHost({ client: client(), doc: document, evaluate: capturing((c) => { seen = c; }) });
    host.reconcile(snapshot());
    await settle();
    await settle();
    expect(seen).toBeDefined();
    expect(seen && "storage" in seen).toBe(false);
    expect(seen && "device" in seen).toBe(false);
    host.dispose();
  });

  it("is scoped to the mounted theme's catalog id", async () => {
    const forTheme = vi.fn(() => Object.freeze({ get: async () => null, set: async () => true }));
    let seen: ThemeExtensionMountContext | undefined;
    const host = new ThemeExtensionRuntimeHost({
      client: client(), doc: document, storage: { forTheme }, evaluate: capturing((c) => { seen = c; }),
    });
    host.reconcile(snapshot());
    await settle();
    await settle();
    expect(forTheme).toHaveBeenCalledWith("example-theme");
    expect(await seen?.storage?.get("layout")).toBeNull();
    expect(seen && "games" in seen).toBe(false);
    host.dispose();
  });

  it("offers game controls only when Panel provides them", async () => {
    const games = Object.freeze({ forceClose: vi.fn(async () => "terminated" as const), pause: vi.fn(async () => true), resume: vi.fn(async () => {}), howLongToBeat: vi.fn(async () => null), protonDb: vi.fn(async () => null) });
    let seen: ThemeExtensionMountContext | undefined;
    const host = new ThemeExtensionRuntimeHost({ client: client(), doc: document, games, evaluate: capturing((c) => { seen = c; }) });
    host.reconcile(snapshot());
    await settle();
    await settle();
    expect(await seen?.games?.forceClose!(730)).toBe("terminated");
    expect(await seen?.games?.howLongToBeat!(730, "Counter-Strike 2")).toBeNull();
    expect(games.howLongToBeat).toHaveBeenCalledWith(730, "Counter-Strike 2");
    host.dispose();
  });

  it("drops cover badge subscriptions when an ABI-1 mount is overtaken by another reconcile", async () => {
    const stop = vi.fn();
    const themeStop = vi.fn(() => { throw new Error("dispose failed"); });
    const games = { pause: vi.fn(), resume: vi.fn(), howLongToBeat: vi.fn(), protonDb: vi.fn(), onUpscalerBadges: vi.fn(() => stop) };
    const host = new ThemeExtensionRuntimeHost({
      client: client(), doc: document, games, log: vi.fn(),
      evaluate: () => Object.freeze({
        abiVersion: 1,
        mount: (context: ThemeExtensionMountContext) => {
          context.games?.onUpscalerBadges?.(() => {});
          host.reconcile(snapshot([]));
          return themeStop;
        },
      }),
    });

    host.reconcile(snapshot());
    await settle();
    await settle();

    expect(themeStop).toHaveBeenCalledOnce();
    expect(stop).toHaveBeenCalledOnce();
    host.dispose();
    expect(stop).toHaveBeenCalledOnce();
  });
});

describe("shared groups", () => {
  it("are offered to every theme and drop its subscriptions when it unmounts", async () => {
    const unsubscribe = vi.fn();
    const groups = {
      list: vi.fn(() => []), subscribe: vi.fn(() => unsubscribe), save: vi.fn(), remove: vi.fn(), preview: vi.fn(() => []),
      catalog: vi.fn(), importSources: vi.fn(), import: vi.fn(), migrate: vi.fn(), status: vi.fn(),
    };
    let seen: ThemeExtensionMountContext | undefined;
    const host = new ThemeExtensionRuntimeHost({
      client: client(), doc: document, groups: groups as never,
      evaluate: () => Object.freeze({ abiVersion: 1 as const, mount(context: ThemeExtensionMountContext) { seen = context; context.groups?.subscribe(() => {}); return () => undefined; } }),
    });
    host.reconcile(snapshot());
    await settle();
    await settle();
    expect(Object.isFrozen(seen?.groups)).toBe(true);
    seen?.groups?.preview({ mode: "all", rules: [] });
    expect(groups.preview).toHaveBeenCalled();
    host.reconcile({ status: "ready", themes: [] });
    expect(unsubscribe).toHaveBeenCalledOnce();
    host.dispose();
  });
});

describe("theme actions", () => {
  async function mountWith(actions: ThemeActionsChannel | undefined, abiVersion: 1 | 2, listener: (id: string) => void) {
    let seen: ThemeExtensionMountContext | undefined;
    const host = new ThemeExtensionRuntimeHost({
      client: client([{ ...DESCRIPTOR, abiVersion }]),
      doc: document,
      qam: { getDocument: () => document, subscribe: () => () => {} },
      actions,
      evaluate: () => Object.freeze({
        abiVersion,
        mount(context: ThemeExtensionMountContext) {
          seen = context;
          context.actions?.subscribe(listener);
          return () => undefined;
        },
      }) as ThemeExtensionExport,
    });
    host.reconcile(snapshot());
    await settle();
    await settle();
    return { host, seen: () => seen };
  }

  it("is absent when Panel offers no channel", async () => {
    const { host, seen } = await mountWith(undefined, 1, () => {});
    expect(seen()).toBeDefined();
    expect(seen()).not.toHaveProperty("actions");
    host.dispose();
  });

  it.each([1, 2] as const)("delivers only this theme's actions to an ABI-%s runtime and drops its listener on unmount", async (abiVersion) => {
    const channel = new ThemeActionsChannel();
    const received: string[] = [];
    const { host, seen } = await mountWith(channel, abiVersion, (id) => received.push(id));

    expect(Object.isFrozen(seen()?.actions)).toBe(true);
    expect(channel.listening("example-theme")).toBe(true);
    expect(channel.dispatch("another-theme", "reset-home")).toBe(0);
    expect(channel.dispatch("example-theme", "reset-home")).toBe(1);
    expect(received).toEqual(["reset-home"]);

    host.reconcile({ status: "ready", themes: [] });
    expect(channel.listening("example-theme")).toBe(false);
    expect(channel.dispatch("example-theme", "reset-home")).toBe(0);
    expect(received).toEqual(["reset-home"]);
    host.dispose();
  });

  it("lets a theme unsubscribe itself, and releasing twice is harmless", async () => {
    const channel = new ThemeActionsChannel();
    const listener = vi.fn();
    const { host, seen } = await mountWith(channel, 1, () => {});
    const off = seen()!.actions!.subscribe(listener);
    off();
    off();
    channel.dispatch("example-theme", "reset-home");
    expect(listener).not.toHaveBeenCalled();
    host.dispose();
    expect(channel.listening("example-theme")).toBe(false);
  });
});
