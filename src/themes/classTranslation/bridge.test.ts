import { describe, expect, it } from "vitest";
import {
  STEAM_CLASS_BRIDGE_KEY,
  createSteamClassBridge,
  detectBundler,
  escapeIdent,
  getSteamClassBridge,
  installSteamClassBridge,
  rewriteSelector,
  type ClassMapData,
} from "./bridge";
import classMapJson from "../../../data/steam-classes/map.json";

const classMap = classMapJson as ClassMapData;

const MAP: ClassMapData = {
  map: { AAA: "bbbbbbbbbbb-", CCC: "7digit-", DDD: "-5dash" },
  aliases: { legible_Key_2KhPX: "ggggggggggg-" },
};

function scope(extra: Record<string, unknown> = {}, moduleScript = false) {
  return {
    document: { querySelector: (selector: string) => (moduleScript && selector === "script[type=module]" ? {} : null) },
    ...extra,
  } as unknown as typeof globalThis;
}

describe("bundler detection", () => {
  it("is webpack when Steam exposes its chunk array", () => {
    expect(detectBundler(scope({ webpackChunksteamui: [] }, true))).toBe("webpack");
  });
  it("is vite without the chunk array and with a module script or CLSTAMP", () => {
    expect(detectBundler(scope({}, true))).toBe("vite");
    expect(detectBundler(scope({ CLSTAMP: "11299077" }))).toBe("vite");
  });
  it("is unknown otherwise", () => {
    expect(detectBundler(scope())).toBe("unknown");
  });
});

describe("class translation", () => {
  it("maps hashes on vite and leaves them on webpack", () => {
    expect(createSteamClassBridge(scope({}, true), MAP).translate("AAA")).toBe("bbbbbbbbbbb-");
    expect(createSteamClassBridge(scope({}, true), MAP).translate("zzz")).toBe("zzz");
    expect(createSteamClassBridge(scope({ webpackChunksteamui: [] }), MAP).translate("AAA")).toBe("AAA");
  });

  it("rewrites selectors per bundler", () => {
    const css = ".AAA > .CCC:not(.DDD), .AAAx";
    expect(createSteamClassBridge(scope({}, true), MAP).selector(css))
      .toBe(".bbbbbbbbbbb- > .\\37 digit-:not(.-\\35 dash), .AAAx");
    expect(createSteamClassBridge(scope({ webpackChunksteamui: [] }), MAP).selector(css)).toBe(css);
    expect(createSteamClassBridge(scope(), MAP).selector(".AAA.x"))
      .toBe(":is(.AAA,.bbbbbbbbbbb-).x");
  });

  it("maps a class attribute substring only when it belongs to exactly one long key", () => {
    const data: ClassMapData = { map: { uniquepartAAA: "bbbbbbbbbbb-", sharedfragX: "ccccccccccc-", sharedfragY: "ddddddddddd-", short: "eeeeeeeeeee-" } };
    const vite = createSteamClassBridge(scope({}, true), data);
    expect(vite.selector("[class*=\"uniquepart\"]")).toBe("[class*=\"bbbbbbbbbbb-\"]");
    expect(vite.selector("[class*=\"sharedfrag\"]")).toBe("[class*=\"sharedfrag\"]");
    expect(vite.selector("[class*=\"unique\"]")).toBe("[class*=\"unique\"]");
    expect(vite.selector("[class^=\"uniquepart\"]")).toBe("[class^=\"uniquepart\"]");
  });

  it("treats legible aliases like map keys", () => {
    expect(createSteamClassBridge(scope({}, true), MAP).translate("legible_Key_2KhPX")).toBe("ggggggggggg-");
    expect(createSteamClassBridge(scope(), MAP).selector(".legible_Key_2KhPX:hover"))
      .toBe(":is(.legible_Key_2KhPX,.ggggggggggg-):hover");
  });

  it("rewrites whole stylesheets, only in selectors", () => {
    const css = [
      "/* .AAA */ .AAA, .CCC > b { color: red; background: url(a.AAA.png); content: \".AAA\"; }",
      "@media (min-width: 1px) { .AAA:not(.DDD) { margin: 1.5px } }",
      "[class*=\"AAA\"] { top: 0 } [class*=\"AAAx\"] { top: 0 }",
    ].join("\n");
    expect(createSteamClassBridge(scope({}, true), MAP).selector(css)).toBe([
      "/* .AAA */ .bbbbbbbbbbb-, .\\37 digit- > b { color: red; background: url(a.AAA.png); content: \".AAA\"; }",
      "@media (min-width: 1px) { .bbbbbbbbbbb-:not(.-\\35 dash) { margin: 1.5px } }",
      "[class*=\"bbbbbbbbbbb-\"] { top: 0 } [class*=\"AAAx\"] { top: 0 }",
    ].join("\n"));
    expect(createSteamClassBridge(scope(), MAP).selector("[class*=\"AAA\"] { a: b }")).toBe("[class*=\"AAA\"] { a: b }");
  });

  it("leaves strings, attribute selectors, escapes and comments alone", () => {
    const css = "[class*=\"AAA\"] /* .AAA */ .a\\.AAA, [x='.AAA']";
    expect(rewriteSelector(css, (hash) => (hash === "AAA" ? "X" : undefined))).toBe(css);
  });

  it("converts class map modules on vite only", () => {
    const maps = [{ Title: "AAA", Other: "zzz" }];
    expect(createSteamClassBridge(scope({}, true), MAP).translateClassMaps(maps)).toEqual([
      { Title: "bbbbbbbbbbb-", Other: "zzz" },
    ]);
    expect(createSteamClassBridge(scope({ webpackChunksteamui: [] }), MAP).translateClassMaps(maps)).toBe(maps);
  });

  it("settles on vite once detected even if the module script disappears", () => {
    let moduleScript = true;
    const live = {
      document: { querySelector: () => (moduleScript ? {} : null) },
    } as unknown as typeof globalThis;
    const bridge = createSteamClassBridge(live, MAP);
    expect(bridge.bundler).toBe("vite");
    moduleScript = false;
    expect(bridge.bundler).toBe("vite");
  });

  it("escapes identifiers like CSS.escape", () => {
    expect(escapeIdent("9a")).toBe("\\39 a");
    expect(escapeIdent("-9a")).toBe("-\\39 a");
    expect(escapeIdent("-")).toBe("\\-");
    expect(escapeIdent("a b")).toBe("a\\ b");
  });
});

describe("installed bridge", () => {
  it("publishes the global, reports diagnostics and releases only its own object", () => {
    const target = scope({ CLSTAMP: 11299077 });
    const release = installSteamClassBridge(target, classMap);
    const bridge = getSteamClassBridge(target)!;
    expect(bridge.version).toBe(1);
    expect(bridge.bundler).toBe("vite");
    expect(bridge.clstamp).toBe("11299077");
    expect(bridge.diagnostics()).toMatchObject({
      bundler: "vite",
      entries: Object.keys(classMap.map).length,
      aliases: Object.keys(classMap.aliases ?? {}).length,
      stableClstamp: classMap.stable?.clstamp,
      betaClstamp: classMap.beta?.clstamp,
    });
    const [stable, beta] = Object.entries(classMap.map)[0];
    expect(bridge.translate(stable)).toBe(beta);

    const replacement = installSteamClassBridge(target, classMap);
    release();
    expect(getSteamClassBridge(target)).toBeDefined();
    replacement();
    expect((target as unknown as Record<string, unknown>)[STEAM_CLASS_BRIDGE_KEY]).toBeUndefined();
  });
});

describe("class map coverage", () => {
  const documentWith = (...tokens: string[]): Document => ({
    querySelectorAll: () => tokens.map((token) => ({ classList: [token] })),
  }) as unknown as Document;
  const betaToken = (index: number) => `beta${String(index).padStart(3, "0")}xxxx-`;
  const bridgeKnowing = (count: number) => createSteamClassBridge(
    scope({ CLSTAMP: 1 }),
    { map: Object.fromEntries(Array.from({ length: count }, (_, index) => [`stable${String(index).padStart(14, "0")}`, betaToken(index)])) },
  );

  it("counts stable keys, legible aliases and beta names the map knows", () => {
    const bridge = createSteamClassBridge(scope({ CLSTAMP: 1 }), {
      map: { AbCdEfGhIjKlMnOpQrSt1: "known000xxx-" },
      aliases: { appdetails_Header_1x2y3: "known001xxx-" },
    });
    const result = bridge.coverage(documentWith(
      "AbCdEfGhIjKlMnOpQrSt1", "appdetails_Header_1x2y3", "known000xxx-", "unknw000xxx-", "short", "plain-class",
    ));
    expect(result).toEqual({ seen: 4, known: 3, covers: true });
  });

  it("flags a map that misses most of a large sample and ignores a small one", () => {
    const missing = Array.from({ length: 40 }, (_, index) => `miss${String(index).padStart(3, "0")}xxxx-`);
    expect(bridgeKnowing(0).coverage(documentWith(...missing))).toEqual({ seen: 40, known: 0, covers: false });
    expect(bridgeKnowing(0).coverage(documentWith(...missing.slice(0, 29)))).toMatchObject({ covers: true });
    const half = Array.from({ length: 30 }, (_, index) => betaToken(index));
    expect(bridgeKnowing(15).coverage(documentWith(...half))).toEqual({ seen: 30, known: 15, covers: true });
    expect(bridgeKnowing(14).coverage(documentWith(...half))).toEqual({ seen: 30, known: 14, covers: false });
  });

  it("caps the sample and is null without a document", () => {
    const many = Array.from({ length: 600 }, (_, index) => `many${String(index).padStart(4, "0")}xxx-`);
    expect(bridgeKnowing(0).coverage(documentWith(...many))?.seen).toBe(400);
    expect(bridgeKnowing(0).coverage(null)).toBeNull();
  });
});
