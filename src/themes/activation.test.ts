import { describe, expect, it } from "vitest";

import {
  ThemeActivator,
  type DurableThemeActivationRecovery,
  type ThemeActivationAdapter,
  type ThemeActivationJournal,
} from "./activation";
import { CssLoaderAdapter } from "./cssLoaderAdapter";
import type { CssLoaderSnapshot, CssLoaderTheme } from "./cssLoaderTypes";
import type { PublishedThemeRelease } from "./remotePublication";

function release(catalogId: string, cssLoaderName: string): PublishedThemeRelease {
  return {
    catalogId,
    cssLoaderName,
    publishedVersion: "1.0.0",
    displayName: { es: cssLoaderName, en: cssLoaderName, it: cssLoaderName },
    description: { es: "Description", en: "Description", it: "Description" },
    author: "Example Author",
    tags: [],
    notes: {},
    compatibility: "compatible",
    exclusiveGroup: "interface",
  };
}

function theme(name: string, enabled: boolean): CssLoaderTheme {
  return { id: name, name, displayName: name, version: "1.0.0", author: "Author", enabled, patches: [] };
}

function themeWithPatch(name: string, enabled: boolean, value: string): CssLoaderTheme {
  return {
    ...theme(name, enabled),
    patches: [{
      name: "Color",
      defaultValue: "Blue",
      value,
      options: ["Blue", "Red"],
      type: "dropdown",
      rawType: "dropdown",
    }],
  };
}

class Adapter implements ThemeActivationAdapter {
  writes: Array<[string, boolean]> = [];
  restores = 0;
  constructor(
    readonly themes: CssLoaderTheme[],
    private readonly afterWrite?: (name: string, enabled: boolean, themes: CssLoaderTheme[]) => void,
    private readonly restoreBehavior?: (
      expected: CssLoaderSnapshot & { status: "ready" },
      themes: CssLoaderTheme[],
      attempt: number,
    ) => void,
  ) {}
  async inspect(): Promise<CssLoaderSnapshot> {
    return { status: "ready", themes: structuredClone(this.themes) };
  }
  async setThemeState(name: string, enabled: boolean): Promise<CssLoaderSnapshot> {
    this.writes.push([name, enabled]);
    const current = this.themes.find((candidate) => candidate.name === name);
    if (!current) throw new Error("missing theme");
    current.enabled = enabled;
    this.afterWrite?.(name, enabled, this.themes);
    return this.inspect();
  }
  async restoreThemeSnapshot(expected: CssLoaderSnapshot & { status: "ready" }) {
    this.restores += 1;
    if (this.restoreBehavior) {
      this.restoreBehavior(expected, this.themes, this.restores);
    } else {
      this.themes.splice(0, this.themes.length, ...structuredClone(expected.themes));
    }
    return this.inspect() as Promise<CssLoaderSnapshot & { status: "ready" }>;
  }
  reapplies = 0;
  async reapplyThemeStates(expected: CssLoaderSnapshot & { status: "ready" }) {
    this.reapplies += 1;
    for (const wanted of expected.themes) {
      const current = this.themes.find((theme) => theme.name === wanted.name);
      if (!current) continue;
      current.enabled = wanted.enabled;
      for (const patch of wanted.patches) {
        const target = current.patches.find((candidate) => candidate.name === patch.name);
        if (target && target.options.includes(patch.value)) target.value = patch.value;
      }
    }
    return this.inspect() as Promise<CssLoaderSnapshot & { status: "ready" }>;
  }
  hasPendingMutation(): boolean {
    return false;
  }
  async waitForPendingMutation(): Promise<void> {}
}

function journalError(code: string): Error {
  return Object.assign(new Error(code), { code });
}

// Every CSS Loader reload times out and leaves a call pending, as with an unresponsive Steam tab.
function timingOutAdapter(leavePending: () => void): Adapter {
  return new Adapter(
    [themeWithPatch("Example Theme", false, "Red")],
    (_name, enabled, themes) => {
      if (enabled) themes[0].patches[0].value = "Blue";
    },
    () => {
      leavePending();
      throw new Error("CSS Loader reset timed out");
    },
  );
}

// Lets each pending CSS Loader call settle and reconciles again, as the periodic refresh does.
async function reconcileUntilSettled(activator: ThemeActivator, settle: () => void) {
  for (let round = 0; round < 12; round += 1) {
    settle();
    try {
      return await activator.reconcilePendingRecovery();
    } catch (error) {
      expect(error).toMatchObject({ restorationFailed: true });
      await Promise.resolve();
    }
  }
  throw new Error("The recovery never settled");
}

const CATALOG = [release("example-theme", "Example Theme"), release("second-theme", "Second Theme")];

describe("ThemeActivator", () => {
  it("keeps Gallery's non-Home sections beside Duo but not a launcher without section switches", async () => {
    const gallery = release("hooandee-gallery", "Hooandee Gallery");
    const duo = release("hooandee-duo", "Hooandee Duo");
    delete gallery.exclusiveGroup;
    delete duo.exclusiveGroup;
    const cromo = { ...release("hooandee-cromo", "Hooandee Cromo"), exclusiveGroup: "launcher" };
    const section = (name: string, value: string) => ({
      ...themeWithPatch("", true, value).patches[0], name, options: ["Yes", "No"], defaultValue: "Yes",
    });
    const adapter = new Adapter([
      { ...theme(gallery.cssLoaderName, true), patches: [section("Estilizar Inicio", "No"), section("Estilizar Ajustes", "Yes")] },
      { ...theme(duo.cssLoaderName, false), patches: [section("Estilizar el QAM", "Yes")] },
      theme(cromo.cssLoaderName, false),
    ]);
    const activator = new ThemeActivator(adapter);
    const catalog = [gallery, duo, cromo];
    await activator.activate(duo.catalogId, catalog);
    expect(adapter.themes.map(t => t.enabled)).toEqual([true, true, false]);
    await activator.activate(cromo.catalogId, catalog);
    expect(adapter.themes.map(t => t.enabled)).toEqual([false, false, true]);
  });

  it("switches between Cromo and early Duo without dropping the keyboard or unrelated CSS", async () => {
    const cromo = { ...release("hooandee-cromo", "Hooandee Cromo"), exclusiveGroup: "launcher" };
    const duo = release("hooandee-duo", "Hooandee Duo");
    delete duo.exclusiveGroup;
    const keyboard = { ...release("hooandee-neon", "Hooandee Neon"), exclusiveGroup: "keyboard" };
    const addon = { ...release("addon", "Addon"), exclusiveGroup: "sounds" };
    const catalog = [cromo, duo, keyboard, addon];
    const adapter = new Adapter([
      theme(cromo.cssLoaderName, true), theme(duo.cssLoaderName, false),
      theme(keyboard.cssLoaderName, true), theme(addon.cssLoaderName, true), theme("Third Party", true),
    ]);
    const activator = new ThemeActivator(adapter);
    for (const target of [duo, cromo]) {
      const snapshot = await activator.activate(target.catalogId, catalog);
      expect(snapshot.themes.filter(t => t.enabled).map(t => t.name))
        .toEqual([target.cssLoaderName, keyboard.cssLoaderName, addon.cssLoaderName, "Third Party"]);
    }
  });

  it("uses the current dynamic catalog and preserves third-party state", async () => {
    const adapter = new Adapter([
      theme("Example Theme", true), theme("Second Theme", false), theme("Third Party", true),
    ]);
    const activator = new ThemeActivator(adapter);

    const snapshot = await activator.activate("second-theme", CATALOG);

    expect(adapter.writes).toEqual([["Example Theme", false], ["Second Theme", true]]);
    expect(snapshot.themes.find((item) => item.name === "Third Party")?.enabled).toBe(true);
  });

  it("still activates when the durable recovery point cannot be written", async () => {
    const journal: ThemeActivationJournal = {
      begin: async () => { throw journalError("invalid_snapshot"); },
      pending: async () => null,
      settle: async () => { throw new Error("unexpected settle"); },
      acknowledge: async () => { throw new Error("unexpected acknowledge"); },
    };
    const adapter = new Adapter([theme("Example Theme", false), theme("Third Party", true)]);
    const activator = new ThemeActivator(adapter, journal);

    const snapshot = await activator.activate("example-theme", CATALOG);

    expect(snapshot.themes.find((item) => item.name === "Example Theme")?.enabled).toBe(true);
    await expect(activator.deactivate("example-theme", CATALOG)).resolves.toMatchObject({ status: "ready" });
  });

  it("still rolls back in-session when only the durable recovery point failed", async () => {
    const journal: ThemeActivationJournal = {
      begin: async () => { throw journalError("invalid_snapshot"); },
      pending: async () => null,
      settle: async () => undefined,
      acknowledge: async () => undefined,
    };
    const adapter = new Adapter(
      [theme("Example Theme", false), theme("Third Party", true)],
      (_name, _enabled, themes) => { themes[1].enabled = false; },
    );

    await expect(new ThemeActivator(adapter, journal).activate("example-theme", CATALOG))
      .rejects.toMatchObject({ code: "activation_failed", restorationFailed: false });
    expect(adapter.themes.map((item) => item.enabled)).toEqual([false, true]);
  });

  it("never falls back to memory while a durable recovery may still exist", async () => {
    const journal: ThemeActivationJournal = {
      begin: async () => { throw journalError("recovery_pending"); },
      pending: async () => null,
      settle: async () => undefined,
      acknowledge: async () => undefined,
    };
    const adapter = new Adapter([theme("Example Theme", false)]);

    await expect(new ThemeActivator(adapter, journal).activate("example-theme", CATALOG))
      .rejects.toMatchObject({ code: "busy", restorationFailed: false });
    expect(adapter.writes).toEqual([]);
  });

  it("does not block theme changes when the recovery journal cannot be read", async () => {
    const journal: ThemeActivationJournal = {
      begin: async () => "token",
      pending: async () => { throw new Error("malformed_response"); },
      settle: async () => undefined,
      acknowledge: async () => undefined,
    };
    const activator = new ThemeActivator(new Adapter([theme("Example Theme", false)]), journal);

    await expect(activator.reconcilePendingRecovery()).resolves.toBeNull();
    await expect(activator.activate("example-theme", CATALOG)).resolves.toMatchObject({ status: "ready" });
  });

  it("rejects identities that disappeared from the latest publication", async () => {
    const activator = new ThemeActivator(new Adapter([theme("Example Theme", true)]));

    await expect(activator.deactivate("example-theme", [])).rejects.toMatchObject({ code: "unknown_theme" });
  });

  it("deactivates only the selected published theme", async () => {
    const adapter = new Adapter([theme("Example Theme", true), theme("Third Party", true)]);
    const snapshot = await new ThemeActivator(adapter).deactivate("example-theme", CATALOG);

    expect(adapter.writes).toEqual([["Example Theme", false]]);
    expect(snapshot.themes.find((item) => item.name === "Third Party")?.enabled).toBe(true);
  });

  it("restores an unrelated theme changed as a side effect before reporting failure", async () => {
    const adapter = new Adapter(
      [theme("Example Theme", true), theme("Second Theme", false), theme("Third Party", true)],
      (name, enabled, themes) => {
        if (name === "Second Theme" && enabled) {
          const unrelated = themes.find((candidate) => candidate.name === "Third Party");
          if (unrelated) unrelated.enabled = false;
        }
      },
    );
    const activator = new ThemeActivator(adapter);

    await expect(activator.activate("second-theme", CATALOG)).rejects.toMatchObject({
      code: "activation_failed",
      restorationFailed: false,
    });

    expect(adapter.writes).toEqual([
      ["Example Theme", false],
      ["Second Theme", true],
    ]);
    expect(adapter.restores).toBe(1);
    await expect(adapter.inspect()).resolves.toMatchObject({
      themes: expect.arrayContaining([
        expect.objectContaining({ name: "Third Party", enabled: true }),
      ]),
    });
  });

  it("restores a target patch changed as an activation side effect", async () => {
    const adapter = new Adapter(
      [themeWithPatch("Example Theme", false, "Red")],
      (_name, enabled, themes) => {
        if (enabled) themes[0].patches[0].value = "Blue";
      },
    );

    await expect(new ThemeActivator(adapter).activate("example-theme", CATALOG)).rejects.toMatchObject({
      code: "activation_failed",
      restorationFailed: false,
    });

    await expect(adapter.inspect()).resolves.toMatchObject({
      themes: [expect.objectContaining({
        name: "Example Theme",
        enabled: false,
        patches: [expect.objectContaining({ value: "Red" })],
      })],
    });
  });

  it("restores a third-party patch changed as an activation side effect", async () => {
    const adapter = new Adapter(
      [theme("Example Theme", false), themeWithPatch("Third Party", true, "Red")],
      (_name, enabled, themes) => {
        if (enabled) themes[1].patches[0].value = "Blue";
      },
    );

    await expect(new ThemeActivator(adapter).activate("example-theme", CATALOG)).rejects.toMatchObject({
      code: "activation_failed",
      restorationFailed: false,
    });

    await expect(adapter.inspect()).resolves.toMatchObject({
      themes: expect.arrayContaining([
        expect.objectContaining({
          name: "Third Party",
          enabled: true,
          patches: [expect.objectContaining({ value: "Red" })],
        }),
      ]),
    });
  });

  it("keeps recovery pending when a restore leaves patch schema changed", async () => {
    const adapter = new Adapter(
      [themeWithPatch("Example Theme", false, "Red")],
      (_name, enabled, themes) => {
        if (enabled) themes[0].patches[0].value = "Blue";
      },
      (expected, themes) => {
        themes.splice(0, themes.length, ...structuredClone(expected.themes));
        themes[0].patches[0].options = ["Blue", "Red", "Green"];
      },
    );
    const activator = new ThemeActivator(adapter);

    await expect(activator.activate("example-theme", CATALOG)).rejects.toMatchObject({
      code: "rollback_failed",
      restorationFailed: true,
    });
    await expect(activator.reconcilePendingRecovery()).rejects.toMatchObject({
      code: "rollback_failed",
      restorationFailed: true,
    });
    expect(adapter.restores).toBe(2);
  });

  it("keeps the current CSS Loader state once the previous one can never be restored", async () => {
    const adapter = new Adapter(
      [themeWithPatch("Example Theme", false, "Red")],
      (_name, enabled, themes) => {
        if (enabled) themes[0].patches[0].value = "Blue";
      },
      (expected, themes) => {
        themes.splice(0, themes.length, ...structuredClone(expected.themes));
        themes[0].patches[0].options = ["Blue", "Red", "Green"];
      },
    );
    const activator = new ThemeActivator(adapter);

    await expect(activator.activate("example-theme", CATALOG)).rejects.toMatchObject({
      restorationFailed: true,
    });
    await expect(activator.reconcilePendingRecovery()).rejects.toMatchObject({
      restorationFailed: true,
    });
    expect(activator.takeAbandonedRecovery()).toBe(false);

    const kept = await activator.reconcilePendingRecovery();

    expect(kept?.themes[0].patches[0].options).toEqual(["Blue", "Red", "Green"]);
    expect(activator.takeAbandonedRecovery()).toBe(true);
    expect(activator.takeAbandonedRecovery()).toBe(false);
    await expect(activator.reconcilePendingRecovery()).resolves.toBeNull();
    await expect(activator.deactivate("example-theme", CATALOG)).resolves.toMatchObject({ status: "ready" });
  });

  it("never abandons a recovery while CSS Loader is still applying a change", async () => {
    const adapter = new Adapter(
      [themeWithPatch("Example Theme", false, "Red")],
      (_name, enabled, themes) => {
        if (enabled) themes[0].patches[0].value = "Blue";
      },
      (expected, themes) => {
        themes.splice(0, themes.length, ...structuredClone(expected.themes));
        themes[0].patches[0].options = ["Blue", "Red", "Green"];
      },
    );
    const activator = new ThemeActivator(adapter);
    await expect(activator.activate("example-theme", CATALOG)).rejects.toMatchObject({
      restorationFailed: true,
    });
    adapter.hasPendingMutation = () => true;

    for (let attempt = 0; attempt < 4; attempt += 1) {
      await expect(activator.reconcilePendingRecovery()).rejects.toMatchObject({
        restorationFailed: true,
      });
    }
    expect(activator.takeAbandonedRecovery()).toBe(false);
  });

  it("stops queuing CSS Loader reloads after repeated failures and keeps the current state once they settle", async () => {
    let pending = false;
    const adapter = timingOutAdapter(() => { pending = true; });
    adapter.hasPendingMutation = () => pending;
    adapter.reapplyThemeStates = async () => { throw new Error("CSS Loader rejected set_theme_state"); };
    const activator = new ThemeActivator(adapter);
    await expect(activator.activate("example-theme", CATALOG)).rejects.toMatchObject({ restorationFailed: true });

    pending = true;
    await expect(activator.reconcilePendingRecovery()).rejects.toMatchObject({ restorationFailed: true });
    const kept = await reconcileUntilSettled(activator, () => { pending = false; });

    expect(kept).toMatchObject({ status: "ready" });
    expect(activator.takeAbandonedRecovery()).toBe(true);
    expect(adapter.restores).toBeLessThanOrEqual(3);
  });

  it("puts the previous states back once the timed-out reloads settle instead of keeping the activation", async () => {
    let pending = false;
    const adapter = timingOutAdapter(() => { pending = true; });
    adapter.hasPendingMutation = () => pending;
    const activator = new ThemeActivator(adapter);
    await expect(activator.activate("example-theme", CATALOG)).rejects.toMatchObject({ restorationFailed: true });

    const restored = await reconcileUntilSettled(activator, () => { pending = false; });

    expect(restored?.themes[0]).toMatchObject({ enabled: false, patches: [{ value: "Red" }] });
    expect(activator.takeAbandonedRecovery()).toBe(false);
    expect(adapter.reapplies).toBe(1);
  });

  it("never keeps the current state while the reapply of the previous states is still running", async () => {
    let pending = false;
    let reapplies = 0;
    const adapter = timingOutAdapter(() => { pending = true; });
    adapter.hasPendingMutation = () => pending;
    adapter.reapplyThemeStates = async () => {
      reapplies += 1;
      pending = true;
      throw new Error("CSS Loader set_theme_state timed out");
    };
    const activator = new ThemeActivator(adapter);
    await expect(activator.activate("example-theme", CATALOG)).rejects.toMatchObject({ restorationFailed: true });

    const kept = await reconcileUntilSettled(activator, () => {
      expect(activator.takeAbandonedRecovery()).toBe(false);
      pending = false;
    });

    expect(kept).toMatchObject({ status: "ready" });
    expect(activator.takeAbandonedRecovery()).toBe(true);
    expect(reapplies).toBe(2);
  });

  it("retries the reapply once its timed-out call settles and finishes the restore", async () => {
    let pending = false;
    let reapplies = 0;
    const adapter = timingOutAdapter(() => { pending = true; });
    adapter.hasPendingMutation = () => pending;
    const reapply = adapter.reapplyThemeStates.bind(adapter);
    adapter.reapplyThemeStates = async (expected) => {
      reapplies += 1;
      if (reapplies === 1) {
        pending = true;
        throw new Error("CSS Loader set_theme_state timed out");
      }
      return reapply(expected);
    };
    const activator = new ThemeActivator(adapter);
    await expect(activator.activate("example-theme", CATALOG)).rejects.toMatchObject({ restorationFailed: true });

    const restored = await reconcileUntilSettled(activator, () => { pending = false; });

    expect(restored?.themes[0]).toMatchObject({ enabled: false, patches: [{ value: "Red" }] });
    expect(activator.takeAbandonedRecovery()).toBe(false);
    expect(reapplies).toBe(2);
  });

  it("does not spend the final reapplies while CSS Loader is away", async () => {
    let pending = false;
    let away = false;
    const adapter = timingOutAdapter(() => { pending = true; });
    adapter.hasPendingMutation = () => pending;
    const inspect = adapter.inspect.bind(adapter);
    adapter.inspect = async () => (away ? { status: "missing", themes: [] } : inspect());
    const activator = new ThemeActivator(adapter);
    await expect(activator.activate("example-theme", CATALOG)).rejects.toMatchObject({ restorationFailed: true });
    away = true;
    for (let attempt = 0; attempt < 6; attempt += 1) {
      pending = false;
      await expect(activator.reconcilePendingRecovery()).rejects.toMatchObject({ restorationFailed: true });
      await Promise.resolve();
    }
    expect(adapter.reapplies).toBe(0);

    away = false;
    const restored = await reconcileUntilSettled(activator, () => { pending = false; });
    expect(restored?.themes[0]).toMatchObject({ enabled: false, patches: [{ value: "Red" }] });
    expect(activator.takeAbandonedRecovery()).toBe(false);
  });

  it("recovers a timed-out mutation after restart with a newer compatible CSS Loader", async () => {
    let durable: DurableThemeActivationRecovery | null = null;
    let recoverable = false;
    let releaseOldMutation!: () => void;
    const oldMutation = new Promise<void>((resolve) => { releaseOldMutation = resolve; });
    const order: string[] = [];
    const journal: ThemeActivationJournal = {
      begin: async (snapshot) => {
        order.push("journal");
        durable = { transaction: "durable-token", snapshot: structuredClone(snapshot) };
        return "durable-token";
      },
      pending: async () => {
        if (durable && !recoverable) {
          throw Object.assign(new Error("A previous CSS Loader mutation may still be running"), {
            code: "mutation_unsettled",
          });
        }
        return durable ? structuredClone(durable) : null;
      },
      settle: async (transaction) => {
        if (transaction !== durable?.transaction) throw new Error("mismatch");
        recoverable = true;
      },
      acknowledge: async (transaction) => {
        if (transaction !== durable?.transaction) throw new Error("mismatch");
        durable = null;
      },
    };
    const themes = [themeWithPatch("Example Theme", false, "Red")];
    const firstAdapter: ThemeActivationAdapter = {
      inspect: async () => ({
        status: "ready",
        themes: structuredClone(themes),
      }),
      setThemeState: async () => {
        order.push("mutation");
        throw new Error("timed out");
      },
      restoreThemeSnapshot: async () => { throw new Error("old frontend unloaded"); },
      hasPendingMutation: () => true,
      waitForPendingMutation: () => oldMutation,
    };

    await expect(new ThemeActivator(firstAdapter, journal).activate("example-theme", CATALOG))
      .rejects.toMatchObject({ code: "rollback_failed", restorationFailed: true });
    expect(durable).toMatchObject({
      transaction: "durable-token",
      snapshot: { themes: [expect.objectContaining({ enabled: false })] },
    });
    expect(order).toEqual(["journal", "mutation"]);

    const restartedAdapter: ThemeActivationAdapter = {
      inspect: async () => ({
        status: "ready",
        themes: structuredClone(themes),
      }),
      setThemeState: async () => restartedAdapter.inspect(),
      restoreThemeSnapshot: async (expected) => {
        themes.splice(0, themes.length, ...structuredClone(expected.themes));
        return restartedAdapter.inspect() as Promise<CssLoaderSnapshot & { status: "ready" }>;
      },
      hasPendingMutation: () => false,
      waitForPendingMutation: async () => undefined,
    };
    const restartedActivator = new ThemeActivator(restartedAdapter, journal);

    await expect(restartedActivator.reconcilePendingRecovery()).rejects.toMatchObject({
      code: "rollback_failed",
      restorationFailed: true,
    });
    expect(durable).not.toBeNull();

    themes[0].enabled = true;
    releaseOldMutation();
    await expect.poll(() => recoverable).toBe(true);

    await expect(restartedActivator.reconcilePendingRecovery())
      .resolves.toMatchObject({
        themes: [expect.objectContaining({ enabled: false })],
      });
    expect(durable).toBeNull();
  });

  it("keeps recovery blocked until a timed-out activation settles and the full snapshot is restored", async () => {
    const rawThemes = [{
      id: "Example Theme",
      name: "Example Theme",
      display_name: "Example Theme",
      version: "1.0.0",
      author: "Author",
      enabled: false,
      patches: [{
        name: "Color",
        default: "Blue",
        value: "Red",
        options: ["Blue", "Red"],
        type: "dropdown",
        components: [],
      }],
    }];
    let releaseLateMutation: (() => void) | undefined;
    let deferStateMutation = true;
    const adapter = new CssLoaderAdapter({
      inventory: () => [{ name: "CSS Loader", disabled: false }],
      call: async (method, ...args) => {
        if (method === "get_themes") return structuredClone(rawThemes);
        if (method === "reset") return { fails: [] };
        if (method === "set_patch_of_theme") {
          rawThemes[0].patches[0].value = args[2] as string;
          return { success: true, message: "" };
        }
        if (method === "set_theme_state") {
          const apply = () => {
            rawThemes[0].enabled = args[1] as boolean;
          };
          if (deferStateMutation) {
            deferStateMutation = false;
            return new Promise((resolve) => {
              releaseLateMutation = () => {
                apply();
                resolve({ success: true, message: "" });
              };
            });
          }
          apply();
          return { success: true, message: "" };
        }
        throw new Error(`Unexpected CSS Loader method: ${method}`);
      },
    }, { timeoutMs: 10, reloadTimeoutMs: 50 });
    const activator = new ThemeActivator(adapter);

    await expect(activator.activate("example-theme", CATALOG)).rejects.toMatchObject({
      code: "rollback_failed",
      restorationFailed: true,
    });
    await expect(activator.reconcilePendingRecovery()).rejects.toMatchObject({
      code: "rollback_failed",
      restorationFailed: true,
    });

    releaseLateMutation?.();
    await expect.poll(async () => {
      try {
        const recovered = await activator.reconcilePendingRecovery();
        return recovered?.themes[0]?.enabled;
      } catch {
        return "pending";
      }
    }).toBe(false);
    expect(rawThemes[0]).toMatchObject({
      enabled: false,
      patches: [expect.objectContaining({ value: "Red" })],
    });
  });
});
