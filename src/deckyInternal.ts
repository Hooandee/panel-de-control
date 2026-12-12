import { afterPatch, type Patch } from "@decky/ui/dist/utils/patcher";
import { cloneElement, createElement, type ReactElement, type ReactNode } from "react";

import {
  QAM_DECKY_TOKEN,
  resolveQamTokens,
  type QamEntryToken,
  type QamLayout,
} from "./qam/layout";
import { composeQamEntries, type QamInventoryEntry } from "./qam/composer";
import { applyQamEntryTransaction } from "./qam/transaction";

export const PDC_QAM_TAB_ID = 0x504443;

const PDC_QAM_TAB_OWNER = "panel-de-control";
const DECKY_PLUGIN_TAB_ID = 999;
const QAM_CLEANUP_FAILED = Symbol.for("panel-de-control.qam-cleanup-failed");
const QAM_RENDER_ADAPTER = Symbol.for("panel-de-control.qam-render-adapter");
const QAM_RENDER_ADAPTER_PROTOCOL = 2;
const failedCleanupHooks = new WeakSet<object>();

interface QuickAccessTabView {
  title: ReactNode;
  content: ReactNode;
  icon: ReactNode;
}

interface DeckyQuickAccessTab extends QuickAccessTabView {
  id: number;
  __pdcOwner?: string;
}

interface RenderedQuickAccessTab {
  decky?: boolean;
  key: unknown;
  title?: unknown;
  tab?: unknown;
  panel?: unknown;
  initialVisibility?: boolean;
  qAMVisibilitySetter?: (visible: boolean) => void;
}

type DeckyTabsRenderer = (
  this: DeckyTabsHook,
  existingTabs: RenderedQuickAccessTab[],
  visible: boolean,
) => unknown;

interface WeakArrayReference {
  deref(): RenderedQuickAccessTab[] | undefined;
}

interface RenderedArrayState {
  registry: TabRegistryEntry[];
  visible: boolean;
  nativeTabs: RenderedQuickAccessTab[];
  renderedNativeKeys: Set<string>;
}

interface ActiveQamComposition {
  owner: object;
  config: QuickAccessTabCompositionConfig;
  expectedKeys: string[] | null;
  host: unknown;
}

interface QamRenderAdapterState {
  protocol: number;
  hook: DeckyTabsHook;
  original: DeckyTabsRenderer;
  wrapper: DeckyTabsRenderer;
  initialRegistry: TabRegistryEntry[];
  arrayStates: WeakMap<object, RenderedArrayState>;
  observedArrays: WeakArrayReference[];
  releaseRequested: boolean;
  rendering: boolean;
  failure: string | null;
  deferFailure: boolean;
  failureListeners: Set<() => void>;
  ownedIds: Set<string>;
  composition: ActiveQamComposition | null;
  visibilityRepair?: ReturnType<typeof setTimeout> | number | null;
}

interface DeckyTabsHook {
  tabs: DeckyQuickAccessTab[];
  add(tab: DeckyQuickAccessTab): void;
  removeById(id: number): void;
  render: DeckyTabsRenderer;
  [QAM_CLEANUP_FAILED]?: boolean;
  [QAM_RENDER_ADAPTER]?: QamRenderAdapterState;
}

interface TabRegistryEntry {
  tab: DeckyQuickAccessTab;
  id: number;
  title: ReactNode;
  content: ReactNode;
  icon: ReactNode;
  owner: string | undefined;
}

export interface QuickAccessTabRegistration {
  registered: boolean;
  restartRequired: boolean;
  reason: QuickAccessTabReason;
  dispose(): void;
}

export interface QuickAccessTabCompositionConfig {
  layout: QamLayout;
  tokensById: ReadonlyMap<number, QamEntryToken>;
  onInventory?: (entries: QamInventoryEntry[]) => void;
  onRuntimeFailure?: () => void;
}

export interface QuickAccessTabCompositionRegistration {
  configured: boolean;
  update(config: QuickAccessTabCompositionConfig): boolean;
  expectedKeys(): string[] | null;
  dispose(): void;
}

export type QuickAccessTabReason =
  | "registered"
  | "disabled"
  | "hook_unavailable"
  | "cleanup_failed"
  | "unsafe_renderer"
  | "add_failed"
  | "registry_mismatch"
  | "unexpected_error";

let lastQamTabReason: QuickAccessTabReason | "not_attempted" = "not_attempted";

function unavailableQamTab(
  reason: QuickAccessTabReason,
  restartRequired = false,
): QuickAccessTabRegistration {
  lastQamTabReason = reason;
  return { registered: false, restartRequired, reason, dispose() {} };
}

interface SteamMenuHost {
  SteamUIStore?: {
    WindowStore?: {
      GamepadUIMainWindowInstance?: { m_MenuStore?: { m_eQuickAccessTab?: unknown } };
    };
  };
}

function requestedNativeQamToken(host: unknown): QamEntryToken | null {
  try {
    const tab = (host as SteamMenuHost | null)?.SteamUIStore?.WindowStore
      ?.GamepadUIMainWindowInstance?.m_MenuStore?.m_eQuickAccessTab;
    return typeof tab === "number" && Number.isInteger(tab) && tab !== DECKY_PLUGIN_TAB_ID
      ? `native:${tab}`
      : null;
  } catch {
    return null;
  }
}

function tabsHookOf(host: unknown): DeckyTabsHook | null {
  const hook = (host as { __TABS_HOOK_INSTANCE?: unknown } | null)
    ?.__TABS_HOOK_INSTANCE as Partial<DeckyTabsHook> | undefined;
  if (
    !hook
    || !Array.isArray(hook.tabs)
    || typeof hook.add !== "function"
    || typeof hook.removeById !== "function"
    || typeof hook.render !== "function"
    || !hook.tabs.some((tab) => tab?.id === DECKY_PLUGIN_TAB_ID)
  ) {
    return null;
  }
  return hook as DeckyTabsHook;
}

// Decky 3 keeps the registry in `hook.tabs`; Decky 4 moved it to `hook.qamState._tabs`.
function registryTabsOf(hook: unknown): DeckyQuickAccessTab[] | null {
  const candidate = hook as { tabs?: unknown; qamState?: { _tabs?: unknown } } | null | undefined;
  if (Array.isArray(candidate?.tabs)) return candidate.tabs as DeckyQuickAccessTab[];
  const decky4Tabs = candidate?.qamState?._tabs;
  return Array.isArray(decky4Tabs) ? decky4Tabs as DeckyQuickAccessTab[] : null;
}

function tabRegistryOf(host: unknown): DeckyQuickAccessTab[] | null {
  return registryTabsOf((host as { __TABS_HOOK_INSTANCE?: unknown } | null)?.__TABS_HOOK_INSTANCE);
}

function matchingQamTabs(hook: DeckyTabsHook, id = PDC_QAM_TAB_ID): DeckyQuickAccessTab[] {
  return hook.tabs.filter((tab) => tab.id === id);
}

function ownsQamTab(tab: DeckyQuickAccessTab): boolean {
  return tab.__pdcOwner === PDC_QAM_TAB_OWNER;
}

function ownedQamTabs(hook: DeckyTabsHook): DeckyQuickAccessTab[] {
  return hook.tabs.filter(ownsQamTab);
}

function snapshotTabRegistry(tabs: DeckyQuickAccessTab[]): TabRegistryEntry[] {
  return tabs.map((tab) => ({
    tab,
    id: tab.id,
    title: tab.title,
    content: tab.content,
    icon: tab.icon,
    owner: tab.__pdcOwner,
  }));
}

function matchesTabRegistry(
  actual: DeckyQuickAccessTab[],
  expected: TabRegistryEntry[],
): boolean {
  try {
    return actual.length === expected.length
      && actual.every((tab, index) => (
        tab === expected[index].tab
        && tab.id === expected[index].id
        && tab.title === expected[index].title
        && tab.content === expected[index].content
        && tab.icon === expected[index].icon
        && tab.__pdcOwner === expected[index].owner
      ));
  } catch {
    return false;
  }
}

function matchesHookRegistry(
  hook: DeckyTabsHook,
  expected: TabRegistryEntry[],
): boolean {
  try {
    return matchesTabRegistry(hook.tabs, expected);
  } catch {
    return false;
  }
}

function sameRegistryEntry(
  actual: TabRegistryEntry,
  expected: TabRegistryEntry,
): boolean {
  return actual.tab === expected.tab
    && actual.id === expected.id
    && actual.title === expected.title
    && actual.content === expected.content
    && actual.icon === expected.icon
    && actual.owner === expected.owner;
}

function uniqueRegistryIds(registry: TabRegistryEntry[]): boolean {
  return new Set(registry.map((entry) => String(entry.id))).size === registry.length;
}

function renderedDeckyTabs(tabs: RenderedQuickAccessTab[]): RenderedQuickAccessTab[] {
  return tabs.filter((tab) => tab.decky === true);
}

function renderedKeysMatchRegistry(
  tabs: RenderedQuickAccessTab[],
  registry: TabRegistryEntry[],
): boolean {
  const rendered = renderedDeckyTabs(tabs);
  return rendered.length === registry.length
    && rendered.every((tab, index) => String(tab.key) === String(registry[index].id));
}

function synchronous(result: unknown): boolean {
  return !result || typeof (result as { then?: unknown }).then !== "function";
}

function generateRenderedRegistry(
  renderer: DeckyTabsRenderer,
  hook: DeckyTabsHook,
  registry: TabRegistryEntry[],
  visible: boolean,
): RenderedQuickAccessTab[] | null {
  const registrySnapshot = snapshotTabRegistry(hook.tabs);
  const probeTabs = registry.map((entry) => Object.freeze({ ...entry.tab }));
  const probeHook = Object.create(hook) as DeckyTabsHook;
  Object.defineProperty(probeHook, "tabs", { value: Object.freeze(probeTabs) });
  Object.defineProperty(probeHook, "render", {
    value() { throw new Error("renderer re-entry"); },
  });
  const syntheticTabs: RenderedQuickAccessTab[] = [];
  try {
    if (!synchronous(renderer.call(probeHook, syntheticTabs, visible))) return null;
  } catch {
    return null;
  }
  if (!matchesHookRegistry(hook, registrySnapshot)) return null;
  if (
    syntheticTabs.length !== registry.length
    || syntheticTabs.some((tab, index) => (
      tab.decky !== true
      || String(tab.key) !== String(registry[index].id)
      || tab.panel == null
    ))
  ) {
    return null;
  }
  return syntheticTabs;
}

function preservesStableRenderedTabs(
  renderer: DeckyTabsRenderer,
  hook: DeckyTabsHook,
): boolean {
  const registrySnapshot = snapshotTabRegistry(hook.tabs);
  const probeHook = Object.create(hook) as DeckyTabsHook;
  Object.defineProperty(probeHook, "tabs", {
    value: Object.freeze(hook.tabs.map((tab) => Object.freeze({ ...tab }))),
  });
  Object.defineProperty(probeHook, "render", {
    value() { throw new Error("renderer re-entry"); },
  });
  const nativeTab = Object.freeze({ key: "pdc-native-probe" });
  const stableTabs: RenderedQuickAccessTab[] = [
    nativeTab,
    ...hook.tabs.map((tab) => ({
      decky: true,
      key: tab.id,
      panel: {},
    })),
  ];
  const stableReferences = [...stableTabs];
  try {
    if (!synchronous(renderer.call(probeHook, stableTabs, false))) return false;
  } catch {
    return false;
  }
  return matchesHookRegistry(hook, registrySnapshot)
    && stableTabs.length === stableReferences.length
    && stableTabs.every((tab, index) => tab === stableReferences[index]);
}

function renderAdapterState(hook: DeckyTabsHook): QamRenderAdapterState | null {
  const state = hook[QAM_RENDER_ADAPTER];
  return state?.protocol === QAM_RENDER_ADAPTER_PROTOCOL
    && state.hook === hook
    && hook.render === state.wrapper
    ? state
    : null;
}

function observeRenderedArray(
  state: QamRenderAdapterState,
  tabs: RenderedQuickAccessTab[],
): boolean {
  const WeakReference = (globalThis as unknown as {
    WeakRef?: new (value: RenderedQuickAccessTab[]) => WeakArrayReference;
  }).WeakRef;
  if (!WeakReference) return false;
  state.observedArrays = state.observedArrays.filter((reference) => reference.deref());
  if (!state.observedArrays.some((reference) => reference.deref() === tabs)) {
    state.observedArrays.push(new WeakReference(tabs));
  }
  return true;
}

function restoreRenderAdapter(state: QamRenderAdapterState): boolean {
  const { hook } = state;
  if (hook.render !== state.wrapper) return false;
  try {
    delete (hook as Partial<DeckyTabsHook>).render;
    delete hook[QAM_RENDER_ADAPTER];
    return hook.render === state.original
      && !Object.prototype.hasOwnProperty.call(hook, QAM_RENDER_ADAPTER);
  } catch {
    return false;
  }
}

function observedArraysReleased(state: QamRenderAdapterState): boolean {
  state.observedArrays = state.observedArrays.filter((reference) => reference.deref());
  return state.observedArrays.every((reference) => {
    const tabs = reference.deref();
    return !tabs || !renderedDeckyTabs(tabs).some(
      (tab) => state.ownedIds.has(String(tab.key)),
    );
  });
}

function registryMatchesRenderedKeys(
  registry: TabRegistryEntry[],
  rendered: RenderedQuickAccessTab[],
): boolean {
  return registry.length === rendered.length
    && registry.every((entry, index) => String(entry.id) === String(rendered[index].key));
}

function registryMatchesRenderedKeySet(
  registry: TabRegistryEntry[],
  rendered: RenderedQuickAccessTab[],
): boolean {
  if (registry.length !== rendered.length) return false;
  const renderedKeys = new Set(rendered.map((entry) => String(entry.key)));
  return registry.every((entry) => renderedKeys.has(String(entry.id)));
}

function previousRegistryForArray(
  state: QamRenderAdapterState,
  existingTabs: RenderedQuickAccessTab[],
  current: TabRegistryEntry[],
): TabRegistryEntry[] | null {
  const stored = state.arrayStates.get(existingTabs as object);
  if (stored) return stored.registry;
  const rendered = renderedDeckyTabs(existingTabs);
  if (rendered.length === 0) return [];
  const matchesInitial = registryMatchesRenderedKeys(state.initialRegistry, rendered);
  const matchesCurrent = registryMatchesRenderedKeys(current, rendered);
  if (matchesInitial && matchesCurrent) {
    const unchanged = current.length === state.initialRegistry.length
      && current.every((entry, index) => sameRegistryEntry(entry, state.initialRegistry[index]));
    return unchanged ? current : null;
  }
  if (matchesInitial) return state.initialRegistry;
  if (matchesCurrent) return current;
  return null;
}

function mergeObservedNativeTabs(
  previous: Pick<RenderedArrayState, "nativeTabs" | "renderedNativeKeys"> | undefined,
  current: RenderedQuickAccessTab[],
): RenderedQuickAccessTab[] {
  if (!previous) return current;
  const currentByKey = new Map(
    current.map((entry) => [String(entry.key), entry]),
  );
  const retained = previous.nativeTabs.flatMap((entry) => {
    const key = String(entry.key);
    const replacement = currentByKey.get(key);
    if (replacement) return [replacement];
    return previous.renderedNativeKeys.has(key) ? [] : [entry];
  });
  const knownKeys = new Set(retained.map((entry) => String(entry.key)));
  const merged = [...retained];
  current.forEach((entry, index) => {
    const key = String(entry.key);
    if (knownKeys.has(key)) return;
    const nextKnown = current.slice(index + 1).find(
      (candidate) => knownKeys.has(String(candidate.key)),
    );
    if (nextKnown) {
      merged.splice(
        merged.findIndex((candidate) => String(candidate.key) === String(nextKnown.key)),
        0,
        entry,
      );
    } else {
      merged.push(entry);
    }
    knownKeys.add(key);
  });
  return merged;
}

function failRenderAdapter(state: QamRenderAdapterState, reason: string): undefined {
  if (state.failure) return undefined;
  state.failure = reason;
  if (state.deferFailure) return undefined;
  markCleanupFailure(state.hook);
  for (const listener of state.failureListeners) {
    try {
      listener();
    } catch {}
  }
  return undefined;
}

/** Composes `canonicalTabs` into `existingTabs`; returns a failure reason or null. */
function applyComposition(
  activeComposition: ActiveQamComposition,
  existingTabs: RenderedQuickAccessTab[],
  canonicalTabs: RenderedQuickAccessTab[],
  nativeTabs: RenderedQuickAccessTab[],
  ownedIds: number[],
  deckyTabs: RenderedQuickAccessTab[],
  visible: boolean,
  verify: () => boolean,
): string | null {
  const { config: composition } = activeComposition;
  const ownedEntries = new Map<QamEntryToken, RenderedQuickAccessTab>();
  for (const id of ownedIds) {
    const token = composition.tokensById.get(id);
    const rendered = deckyTabs.find((candidate) => String(candidate.key) === String(id));
    if (!token || !rendered || ownedEntries.has(token)) return "composition_mapping_invalid";
    ownedEntries.set(token, rendered);
  }
  const defaults = [
    ...nativeTabs.map((entry) => `native:${String(entry.key)}`),
    ...ownedEntries.keys(),
    QAM_DECKY_TOKEN,
  ];
  const desiredTokens = resolveQamTokens(
    defaults,
    composition.layout,
    QAM_DECKY_TOKEN,
    visible ? requestedNativeQamToken(activeComposition.host) : null,
  );
  const composed = composeQamEntries(canonicalTabs, desiredTokens, ownedEntries);
  if (!composed.ok) return `composition_${composed.reason}`;
  const transaction = applyQamEntryTransaction(existingTabs, composed.entries, verify);
  if (!transaction.applied) return `composition_${transaction.reason}`;
  if (visible || activeComposition.expectedKeys === null) {
    activeComposition.expectedKeys = composed.entries.map((entry) => String(entry.key));
    try {
      composition.onInventory?.(composed.inventory);
    } catch {}
  }
  return null;
}

// Decky's tab provider drops a visibility change that arrives before React re-renders it, so a
// hidden-then-visible pair in one frame leaves its plugin view blank until the QAM reopens.
function scheduleVisibilityRepair(state: QamRenderAdapterState): void {
  if (state.visibilityRepair != null) return;
  const raf = (globalThis as { requestAnimationFrame?: (cb: () => void) => number }).requestAnimationFrame;
  const repair = () => {
    state.visibilityRepair = null;
    if (state.failure || state.rendering) return;
    for (const reference of state.observedArrays) {
      const tabs = reference.deref();
      const visible = tabs && state.arrayStates.get(tabs as object)?.visible;
      if (!tabs || visible === undefined) continue;
      for (const tab of tabs) {
        if (tab.decky !== true) continue;
        try {
          tab.qAMVisibilitySetter?.(visible);
        } catch {}
      }
    }
  };
  state.visibilityRepair = typeof raf === "function" ? raf(repair) : setTimeout(repair, 16);
}

function reconcileAdaptedRender(
  state: QamRenderAdapterState,
  existingTabs: RenderedQuickAccessTab[],
  visible: boolean,
): unknown {
  if (state.failure) return undefined;
  const registry = snapshotTabRegistry(state.hook.tabs);
  if (!uniqueRegistryIds(registry)) {
    return failRenderAdapter(state, "registry_invalid");
  }
  const ownedRegistry = registry.filter((entry) => entry.owner === PDC_QAM_TAB_OWNER);
  ownedRegistry.forEach((entry) => state.ownedIds.add(String(entry.id)));
  if (registry.some((entry) => state.ownedIds.has(String(entry.id)) && entry.owner !== PDC_QAM_TAB_OWNER)) {
    return failRenderAdapter(state, "owner_mismatch");
  }
  if (!observeRenderedArray(state, existingTabs)) {
    return failRenderAdapter(state, "weakref_unavailable");
  }

  const before = [...existingTabs];
  const storedArrayState = state.arrayStates.get(existingTabs as object);
  const nativeTabs = mergeObservedNativeTabs(
    storedArrayState,
    before.filter((tab) => tab.decky !== true),
  );
  const deckyTabs = renderedDeckyTabs(before);
  const previousRegistry = previousRegistryForArray(state, existingTabs, registry);
  if (
    !previousRegistry
    || new Set(deckyTabs.map((tab) => String(tab.key))).size !== deckyTabs.length
    || !registryMatchesRenderedKeySet(previousRegistry, deckyTabs)
    || deckyTabs.some((tab) => tab.panel == null)
  ) {
    return failRenderAdapter(state, "rendered_registry_mismatch");
  }

  const requiresGeneration = registry.some((entry) => {
    const previousIndex = previousRegistry.findIndex(
      (candidate) => String(candidate.id) === String(entry.id),
    );
    return previousIndex < 0 || !sameRegistryEntry(entry, previousRegistry[previousIndex]);
  });
  const generated = requiresGeneration
    ? generateRenderedRegistry(state.original, state.hook, registry, visible)
    : null;
  if (requiresGeneration && !generated) {
    return failRenderAdapter(state, "generation_failed");
  }
  const desiredDeckyTabs = registry.map((entry, index) => {
    const previousIndex = previousRegistry.findIndex(
      (candidate) => String(candidate.id) === String(entry.id),
    );
    if (
      previousIndex >= 0
      && sameRegistryEntry(entry, previousRegistry[previousIndex])
    ) {
      return deckyTabs.find((tab) => String(tab.key) === String(entry.id))!;
    }
    return generated![index];
  });
  const canonicalTabs = [...nativeTabs, ...desiredDeckyTabs];
  existingTabs.splice(0, existingTabs.length, ...canonicalTabs);
  let result: unknown;
  try {
    result = state.original.call(state.hook, existingTabs, visible);
  } catch {
    existingTabs.splice(0, existingTabs.length, ...before);
    return failRenderAdapter(state, "stable_render_threw");
  }
  if (
    !synchronous(result)
    || !matchesHookRegistry(state.hook, registry)
    || !renderedKeysMatchRegistry(existingTabs, registry)
    || existingTabs.length !== canonicalTabs.length
    || !existingTabs.every((tab, index) => tab === canonicalTabs[index])
  ) {
    existingTabs.splice(0, existingTabs.length, ...before);
    return failRenderAdapter(state, "stable_render_mismatch");
  }

  const activeComposition = state.composition;
  if (activeComposition) {
    const failure = applyComposition(
      activeComposition,
      existingTabs,
      canonicalTabs,
      nativeTabs,
      ownedRegistry.map((entry) => entry.id),
      desiredDeckyTabs,
      visible,
      () => matchesHookRegistry(state.hook, registry),
    );
    if (failure) {
      existingTabs.splice(0, existingTabs.length, ...before);
      return failRenderAdapter(state, failure);
    }
  }

  state.arrayStates.set(existingTabs as object, {
    registry,
    visible,
    nativeTabs,
    renderedNativeKeys: new Set(
      existingTabs
        .filter((entry) => entry.decky !== true)
        .map((entry) => String(entry.key)),
    ),
  });
  scheduleVisibilityRepair(state);
  if (
    state.releaseRequested
    && !state.composition
    && ownedRegistry.length === 0
    && observedArraysReleased(state)
  ) {
    if (!restoreRenderAdapter(state)) {
      failRenderAdapter(state, "restore_failed");
    }
  }
  return result;
}

function installRenderAdapter(hook: DeckyTabsHook): QamRenderAdapterState | null {
  const existing = renderAdapterState(hook);
  if (existing) {
    existing.releaseRequested = false;
    return existing;
  }
  if (Object.prototype.hasOwnProperty.call(hook, QAM_RENDER_ADAPTER)) return null;
  if (Object.prototype.hasOwnProperty.call(hook, "render")) return null;
  const original = hook.render;
  if (typeof (globalThis as { WeakRef?: unknown }).WeakRef !== "function") return null;
  if (!preservesStableRenderedTabs(original, hook)) return null;
  const state = {} as QamRenderAdapterState;
  const wrapper: DeckyTabsRenderer = function (existingTabs, visible) {
    if (state.rendering || this !== state.hook) {
      return failRenderAdapter(state, "renderer_reentry");
    }
    state.rendering = true;
    try {
      return reconcileAdaptedRender(state, existingTabs, visible);
    } finally {
      state.rendering = false;
    }
  };
  Object.assign(state, {
    protocol: QAM_RENDER_ADAPTER_PROTOCOL,
    hook,
    original,
    wrapper,
    initialRegistry: snapshotTabRegistry(hook.tabs),
    arrayStates: new WeakMap<object, RenderedArrayState>(),
    observedArrays: [],
    releaseRequested: false,
    rendering: false,
    failure: null,
    deferFailure: false,
    failureListeners: new Set<() => void>(),
    ownedIds: new Set(
      snapshotTabRegistry(hook.tabs)
        .filter((entry) => entry.owner === PDC_QAM_TAB_OWNER)
        .map((entry) => String(entry.id)),
    ),
    composition: null,
    visibilityRepair: null,
  });
  try {
    Object.defineProperty(hook, QAM_RENDER_ADAPTER, {
      configurable: true,
      value: state,
    });
    Object.defineProperty(hook, "render", {
      configurable: true,
      writable: true,
      value: wrapper,
    });
    return renderAdapterState(hook);
  } catch {
    try {
      delete hook[QAM_RENDER_ADAPTER];
      delete (hook as Partial<DeckyTabsHook>).render;
    } catch {}
    return null;
  }
}

function releaseRenderAdapter(hook: DeckyTabsHook): boolean {
  const state = renderAdapterState(hook);
  if (!state) {
    return !Object.prototype.hasOwnProperty.call(hook, QAM_RENDER_ADAPTER);
  }
  if (state.composition) return !state.failure;
  state.releaseRequested = true;
  for (const reference of state.observedArrays) {
    const tabs = reference.deref();
    if (
      tabs
      && renderedDeckyTabs(tabs).some((tab) => state.ownedIds.has(String(tab.key)))
    ) {
      const visible = state.arrayStates.get(tabs as object)?.visible ?? false;
      reconcileAdaptedRender(state, tabs, visible);
      if (state.failure) return false;
    }
  }
  if (!observedArraysReleased(state)) return false;
  if (hook.render === state.original) return true;
  return restoreRenderAdapter(state);
}

function reconcileObservedArrays(
  state: QamRenderAdapterState,
  recoverFailure = false,
): boolean {
  if (state.failure || state.rendering) return false;
  state.observedArrays = state.observedArrays.filter((reference) => reference.deref());
  const snapshots = state.observedArrays.flatMap((reference) => {
    const tabs = reference.deref();
    if (!tabs) return [];
    return [{
      tabs,
      entries: [...tabs],
      arrayState: state.arrayStates.get(tabs as object),
    }];
  });
  state.rendering = true;
  state.deferFailure = recoverFailure;
  try {
    for (const { tabs } of snapshots) {
      const visible = state.arrayStates.get(tabs as object)?.visible ?? false;
      reconcileAdaptedRender(state, tabs, visible);
      if (state.failure) {
        snapshots.forEach(({ tabs: observed, entries, arrayState }) => {
          observed.splice(0, observed.length, ...entries);
          if (arrayState) state.arrayStates.set(observed as object, arrayState);
          else state.arrayStates.delete(observed as object);
        });
        if (recoverFailure) state.failure = null;
        return false;
      }
    }
    return true;
  } finally {
    state.deferFailure = false;
    state.rendering = false;
  }
}

function unavailableQamComposition(): QuickAccessTabCompositionRegistration {
  return {
    configured: false,
    update() { return false; },
    expectedKeys() { return null; },
    dispose() {},
  };
}

interface CompositionTarget {
  composition: ActiveQamComposition | null;
  failure: string | null;
  failureListeners: Set<() => void>;
}

interface CompositionAdapter {
  reconcile(recoverFailure?: boolean): boolean;
  release(): boolean;
  markFailure(): void;
}

export function configureQuickAccessTabComposition(
  config: QuickAccessTabCompositionConfig,
  host: unknown = window,
): QuickAccessTabCompositionRegistration {
  const decky4 = decky4HookOf(host);
  if (decky4) return configureDecky4Composition(config, decky4, host);
  const hook = tabsHookOf(host);
  if (!hook) return unavailableQamComposition();
  const state = installRenderAdapter(hook);
  if (!state || state.failure || state.composition) {
    return unavailableQamComposition();
  }
  state.releaseRequested = false;
  return composeOn(state, config, host, {
    reconcile: (recoverFailure) => reconcileObservedArrays(state, recoverFailure),
    release: () => ownedQamTabs(hook).length > 0 || releaseRenderAdapter(hook),
    markFailure: () => markCleanupFailure(hook),
  });
}

function composeOn(
  state: CompositionTarget,
  config: QuickAccessTabCompositionConfig,
  host: unknown,
  adapter: CompositionAdapter,
): QuickAccessTabCompositionRegistration {
  const owner = {};
  state.composition = { owner, config, expectedKeys: null, host };
  if (config.onRuntimeFailure) state.failureListeners.add(config.onRuntimeFailure);
  if (!adapter.reconcile()) {
    state.composition = null;
    if (config.onRuntimeFailure) state.failureListeners.delete(config.onRuntimeFailure);
    return unavailableQamComposition();
  }

  let disposed = false;
  return {
    configured: true,
    update(nextConfig) {
      if (disposed || state.failure || state.composition?.owner !== owner) return false;
      const previousConfig = state.composition.config;
      const previousExpectedKeys = state.composition.expectedKeys;
      if (previousConfig.onRuntimeFailure) {
        state.failureListeners.delete(previousConfig.onRuntimeFailure);
      }
      state.composition.config = nextConfig;
      state.composition.expectedKeys = null;
      if (nextConfig.onRuntimeFailure) {
        state.failureListeners.add(nextConfig.onRuntimeFailure);
      }
      if (adapter.reconcile(true)) return true;
      state.composition.config = previousConfig;
      state.composition.expectedKeys = previousExpectedKeys;
      if (nextConfig.onRuntimeFailure) {
        state.failureListeners.delete(nextConfig.onRuntimeFailure);
      }
      if (previousConfig.onRuntimeFailure) {
        state.failureListeners.add(previousConfig.onRuntimeFailure);
      }
      return false;
    },
    expectedKeys() {
      if (disposed || state.composition?.owner !== owner) return null;
      const keys = state.composition.expectedKeys;
      return keys ? [...keys] : null;
    },
    dispose() {
      if (disposed) return;
      disposed = true;
      if (state.composition?.owner !== owner) return;
      const activeConfig = state.composition.config;
      state.composition = null;
      if (activeConfig.onRuntimeFailure) {
        state.failureListeners.delete(activeConfig.onRuntimeFailure);
      }
      if (!adapter.reconcile() || !adapter.release()) {
        adapter.markFailure();
        activeConfig.onRuntimeFailure?.();
      }
    },
  };
}

function canReconcileTabs(
  hook: DeckyTabsHook,
  desiredTabs: DeckyQuickAccessTab[],
): boolean {
  const adapter = renderAdapterState(hook);
  if (adapter) {
    const desired = snapshotTabRegistry(desiredTabs);
    return !adapter.failure && uniqueRegistryIds(desired);
  }
  if (reconcilesTabsExactly(hook, desiredTabs)) return true;
  const current = snapshotTabRegistry(hook.tabs);
  const desired = snapshotTabRegistry(desiredTabs);
  const currentBase = current.filter((entry) => entry.owner !== PDC_QAM_TAB_OWNER);
  const desiredBase = desired.filter((entry) => entry.owner !== PDC_QAM_TAB_OWNER);
  if (
    !uniqueRegistryIds(current)
    || !uniqueRegistryIds(desired)
    || currentBase.length !== desiredBase.length
    || !currentBase.every((entry, index) => sameRegistryEntry(entry, desiredBase[index]))
  ) {
    return false;
  }
  const installed = installRenderAdapter(hook);
  if (!installed) return false;
  if (generateRenderedRegistry(installed.original, hook, desired, false)) {
    return true;
  }
  releaseRenderAdapter(hook);
  return false;
}

export function quickAccessTabDiagnostics(
  host: unknown = window,
  qamDocument: Document | null = null,
) {
  let hook: { tabs?: unknown } | null = null;
  try {
    const candidate = (host as { __TABS_HOOK_INSTANCE?: unknown } | null)
      ?.__TABS_HOOK_INSTANCE;
    if (candidate && typeof candidate === "object") hook = candidate;
  } catch {}

  const tabs = registryTabsOf(hook);
  const registryIds = tabs?.map((tab) => (
    tab && typeof tab === "object" ? (tab as { id?: unknown }).id : undefined
  )) ?? null;
  const ownedIds = tabs?.filter((tab) => tab && typeof tab === "object"
    && (tab as { __pdcOwner?: unknown }).__pdcOwner === PDC_QAM_TAB_OWNER)
    .map((tab) => String((tab as { id?: unknown }).id)) ?? null;
  const ownedKeys = ownedIds ? new Set(ownedIds.map((id) => `quickaccess_tab_${id}`)) : null;
  let adapter: Pick<QamRenderAdapterState, "failure" | "observedArrays"> | null = null;
  try {
    adapter = hook
      ? renderAdapterState(hook as DeckyTabsHook) ?? decky4AdapterOf(hook)
      : null;
  } catch {}

  let renderedIds: string[] | null = null;
  let roots: Element[] | null = null;
  let deckyGeometry: Record<"x" | "y" | "width" | "height" | "viewport_width" | "viewport_height", number | null> | null = null;
  const rounded = (value: unknown): number | null => typeof value === "number" && Number.isFinite(value)
    ? Math.round(value * 1000) / 1000 : null;
  try {
    if (qamDocument) {
      const renderedTabs = Array.from(qamDocument.querySelectorAll<HTMLElement>("[id^='quickaccess_tab_']"));
      renderedIds = renderedTabs.map((node) => node.id);
      roots = Array.from(qamDocument.querySelectorAll(".pdc-root"));
      const deckyTabs = renderedTabs.filter((node) => node.id === `quickaccess_tab_${DECKY_PLUGIN_TAB_ID}`);
      if (qamDocument.hidden === false && deckyTabs.length === 1) {
        const box = deckyTabs[0].getBoundingClientRect?.();
        if (box) deckyGeometry = {
          x: rounded(box.x), y: rounded(box.y), width: rounded(box.width), height: rounded(box.height),
          viewport_width: rounded(qamDocument.defaultView?.innerWidth),
          viewport_height: rounded(qamDocument.defaultView?.innerHeight),
        };
      }
    }
  } catch {}

  return {
    hook_available: hook !== null,
    registry_count: registryIds?.length ?? null,
    registry_unique_count: registryIds ? new Set(registryIds).size : null,
    registry_decky_count: registryIds?.filter((id) => id === DECKY_PLUGIN_TAB_ID).length ?? null,
    registry_pdc_count: registryIds?.filter((id) => id === PDC_QAM_TAB_ID).length ?? null,
    registry_owned_count: ownedIds?.length ?? null,
    qam_document_available: qamDocument !== null,
    qam_document_hidden: qamDocument?.hidden ?? null,
    rendered_count: renderedIds?.length ?? null,
    rendered_unique_count: renderedIds ? new Set(renderedIds).size : null,
    rendered_decky_count:
      renderedIds?.filter((id) => id === `quickaccess_tab_${DECKY_PLUGIN_TAB_ID}`).length ?? null,
    rendered_pdc_count:
      renderedIds?.filter((id) => id === `quickaccess_tab_${PDC_QAM_TAB_ID}`).length ?? null,
    rendered_owned_count: renderedIds && ownedKeys ? renderedIds.filter((id) => ownedKeys.has(id)).length : null,
    rendered_decky_geometry: deckyGeometry,
    panel_root_count: roots?.length ?? null,
    visible_panel_root_count: roots?.filter((node) => {
      const rect = node.getBoundingClientRect();
      return rect.width > 0 && rect.height > 0;
    }).length ?? null,
    render_adapter_active: adapter !== null,
    render_adapter_failure: adapter?.failure ?? null,
    render_adapter_observed_arrays: adapter?.observedArrays.filter(
      (reference) => reference.deref(),
    ).length ?? 0,
    registration_reason: lastQamTabReason,
  };
}

function reconcilesTabsExactly(
  hook: DeckyTabsHook,
  desiredTabs: DeckyQuickAccessTab[],
): boolean {
  const nativeTab = Object.freeze({ key: "pdc-native-probe" });
  const renderedTabs: RenderedQuickAccessTab[] = [
    nativeTab,
    ...hook.tabs.map((tab) => ({ decky: true, key: tab.id })),
  ];
  const probeTabs = desiredTabs.map((tab) => Object.freeze({ ...tab }));
  if (new Set(probeTabs.map((tab) => tab.id)).size !== probeTabs.length) return false;

  const probeHook = Object.create(hook) as DeckyTabsHook;
  Object.defineProperty(probeHook, "tabs", { value: Object.freeze(probeTabs) });
  Object.defineProperty(probeHook, "render", {
    value() { throw new Error("renderer re-entry"); },
  });
  hook.render.call(probeHook, renderedTabs, false);

  return renderedTabs.length === probeTabs.length + 1
    && renderedTabs[0] === nativeTab
    && renderedTabs.slice(1).every((tab, index) => (
      tab.decky === true && tab.key === probeTabs[index].id
    ));
}

function removeOwnedQamTab(hook: DeckyTabsHook, id: number): boolean {
  const matching = matchingQamTabs(hook, id);
  if (matching.some((tab) => !ownsQamTab(tab))) return false;
  if (matching.length > 0) {
    const registrySnapshot = snapshotTabRegistry(hook.tabs);
    const remaining = hook.tabs.filter((tab) => tab.id !== id);
    const remainingSnapshot = snapshotTabRegistry(remaining);
    if (!canReconcileTabs(hook, remaining)) return false;
    if (!matchesHookRegistry(hook, registrySnapshot)) return false;
    hook.removeById(id);
    if (!matchesHookRegistry(hook, remainingSnapshot)) return false;
  }
  return ownedQamTabs(hook).length > 0 || releaseRenderAdapter(hook);
}

function removeAllOwnedQamTabs(hook: DeckyTabsHook): boolean {
  const ids = ownedQamTabs(hook).map((tab) => tab.id);
  for (const id of ids) {
    if (!removeOwnedQamTab(hook, id)) return false;
  }
  return releaseRenderAdapter(hook);
}

function cleanupFailedRegistration(
  hook: DeckyTabsHook,
  previousTabs: TabRegistryEntry[],
  id: number,
): boolean {
  try {
    const cleaned = removeOwnedQamTab(hook, id);
    return !cleaned || !matchesHookRegistry(hook, previousTabs);
  } catch {
    return true;
  }
}

function markCleanupFailure(hook: object): void {
  failedCleanupHooks.add(hook);
  try {
    Object.defineProperty(hook, QAM_CLEANUP_FAILED, {
      configurable: true,
      value: true,
    });
  } catch {}
  lastQamTabReason = "cleanup_failed";
}

function hasCleanupFailure(host: unknown): boolean {
  const hook = (host as { __TABS_HOOK_INSTANCE?: unknown } | null)
    ?.__TABS_HOOK_INSTANCE;
  return !!hook
    && typeof hook === "object"
    && (
      failedCleanupHooks.has(hook)
      || (hook as { [QAM_CLEANUP_FAILED]?: boolean })[QAM_CLEANUP_FAILED] === true
    );
}

function unavailableAfterMutation(
  reason: QuickAccessTabReason,
  hook: DeckyTabsHook,
  restartRequired: boolean,
): QuickAccessTabRegistration {
  if (restartRequired) markCleanupFailure(hook);
  return unavailableQamTab(reason, restartRequired);
}

export function cleanupOwnedQuickAccessTabs(host: unknown = window): boolean {
  lastQamTabReason = "disabled";
  let hook: DeckyTabsHook | null = null;
  try {
    if (hasCleanupFailure(host)) {
      lastQamTabReason = "cleanup_failed";
      return true;
    }
    const registry = tabRegistryOf(host);
    if (registry && !registry.some((tab) => tab.id === DECKY_PLUGIN_TAB_ID)) {
      const candidate = (host as { __TABS_HOOK_INSTANCE?: unknown } | null)
        ?.__TABS_HOOK_INSTANCE;
      if (candidate && typeof candidate === "object") markCleanupFailure(candidate);
      else lastQamTabReason = "cleanup_failed";
      return true;
    }
    const decky4 = decky4HookOf(host);
    if (decky4) return cleanupDecky4OwnedTabs(decky4);
    hook = tabsHookOf(host);
    if (!hook) return false;
    if (!ownedQamTabs(hook).length) {
      const restartRequired = !releaseRenderAdapter(hook);
      if (restartRequired) markCleanupFailure(hook);
      return restartRequired;
    }
    const restartRequired = !removeAllOwnedQamTabs(hook);
    if (restartRequired) markCleanupFailure(hook);
    return restartRequired;
  } catch {
    if (hook) markCleanupFailure(hook);
    else lastQamTabReason = "cleanup_failed";
    return true;
  }
}

export function occupiedQuickAccessTabIds(host: unknown = window): ReadonlySet<number> {
  const registry = tabRegistryOf(host);
  if (!registry) return new Set<number>();
  return new Set(
    registry
      .filter((tab) => !ownsQamTab(tab))
      .map((tab) => tab.id),
  );
}

export function registerOwnedQuickAccessTab(
  id: number,
  view: QuickAccessTabView,
  host: unknown = window,
  onRuntimeFailure?: () => void,
): QuickAccessTabRegistration {
  let registryMutationAttempted = false;
  let hook: DeckyTabsHook | null = null;
  try {
    const decky4 = decky4HookOf(host);
    if (decky4) return registerDecky4QuickAccessTab(decky4, id, view, host, onRuntimeFailure);
    hook = tabsHookOf(host);
    if (!hook) return unavailableQamTab("hook_unavailable");
    registryMutationAttempted = matchingQamTabs(hook, id).some(ownsQamTab);
    if (!removeOwnedQamTab(hook, id)) {
      return unavailableAfterMutation(
        "cleanup_failed",
        hook,
        registryMutationAttempted,
      );
    }
    const previousTabs = [...hook.tabs];
    const previousSnapshot = snapshotTabRegistry(previousTabs);

    const tab: DeckyQuickAccessTab = {
      ...view,
      id,
      __pdcOwner: PDC_QAM_TAB_OWNER,
    };
    const expectedTabs = [...previousTabs, tab];
    const expectedSnapshot = [
      ...previousSnapshot,
      ...snapshotTabRegistry([tab]),
    ];
    let rendererSafe = false;
    try {
      rendererSafe = canReconcileTabs(hook, expectedTabs);
    } catch {
      return unavailableAfterMutation(
        "unsafe_renderer",
        hook,
        !matchesHookRegistry(hook, previousSnapshot),
      );
    }
    const probeMutatedRegistry = !matchesHookRegistry(hook, previousSnapshot);
    if (!rendererSafe || probeMutatedRegistry) {
      return unavailableAfterMutation("unsafe_renderer", hook, probeMutatedRegistry);
    }
    registryMutationAttempted = true;
    const activeAdapter = renderAdapterState(hook);
    try {
      hook.add(tab);
    } catch {
      return unavailableAfterMutation(
        "add_failed",
        hook,
        cleanupFailedRegistration(hook, previousSnapshot, id),
      );
    }
    if (activeAdapter?.failure) {
      return unavailableAfterMutation(
        "add_failed",
        hook,
        cleanupFailedRegistration(hook, previousSnapshot, id),
      );
    }
    if (!matchesHookRegistry(hook, expectedSnapshot)) {
      return unavailableAfterMutation(
        "registry_mismatch",
        hook,
        cleanupFailedRegistration(hook, previousSnapshot, id),
      );
    }
    lastQamTabReason = "registered";

    const registeredHook = hook;
    const registeredAdapter = renderAdapterState(hook);
    if (onRuntimeFailure) registeredAdapter?.failureListeners.add(onRuntimeFailure);
    let disposed = false;
    return {
      registered: true,
      restartRequired: false,
      reason: "registered",
      dispose() {
        if (disposed) return;
        disposed = true;
        try {
          if (!registeredHook.tabs.includes(tab)) {
            if (
              !matchingQamTabs(registeredHook, id).some(ownsQamTab)
              && !releaseRenderAdapter(registeredHook)
            ) {
              markCleanupFailure(registeredHook);
              onRuntimeFailure?.();
            }
            return;
          }
          if (
            tab.id !== id
            || !ownsQamTab(tab)
            || !removeOwnedQamTab(registeredHook, id)
          ) {
            markCleanupFailure(registeredHook);
          }
        } catch {
          markCleanupFailure(registeredHook);
        } finally {
          if (onRuntimeFailure) {
            registeredAdapter?.failureListeners.delete(onRuntimeFailure);
          }
        }
      },
    };
  } catch {
    if (hook && registryMutationAttempted) markCleanupFailure(hook);
    return unavailableQamTab("unexpected_error", registryMutationAttempted);
  }
}

// Decky 4 keeps its tabs in `qamState` and pushes them from a component it binds once in
// `init()`, so `hook.render` cannot be wrapped. Instead, its QAM patch is chained: the
// component Decky inserts is swapped for one that canonicalizes Steam's persistent tab array
// before Decky's render (so Decky's count check neither duplicates nor remounts tabs) and
// composes it afterwards, before Steam's tab list reads it.
const QAM_DECKY4_ADAPTER = Symbol.for("panel-de-control.qam-decky4-adapter");
const QAM_DECKY4_ADAPTER_PROTOCOL = 1;

interface Decky4QamState {
  _tabs: DeckyQuickAccessTab[];
}

interface Decky4TabsHook {
  qamState: Decky4QamState;
  add(tab: DeckyQuickAccessTab): void;
  removeById(id: number): void;
  qamBrowserViewPatch?: { object?: unknown };
  qamEmbeddedPatch?: { object?: unknown };
  [QAM_DECKY4_ADAPTER]?: Decky4AdapterState;
}

interface Decky4ArrayState {
  nativeTabs: RenderedQuickAccessTab[];
  renderedNativeKeys: Set<string>;
  deckyTabs: RenderedQuickAccessTab[];
  visible: boolean;
}

interface Decky4AdapterState extends CompositionTarget {
  protocol: number;
  hook: Decky4TabsHook;
  host: unknown;
  patches: Patch[];
  wrappedTypes: WeakMap<object, (...args: unknown[]) => unknown>;
  wrappers: WeakSet<object>;
  arrayStates: WeakMap<object, Decky4ArrayState>;
  observedArrays: WeakArrayReference[];
  provenance: WeakMap<object, DeckyQuickAccessTab>;
  registrations: number;
  released: boolean;
}

interface ElementLike {
  type?: unknown;
  props?: Record<string, unknown>;
}

type DeckyQamWrapper = (props: { children: ReactNode }) => ReactNode;

function decky4HookOf(host: unknown): Decky4TabsHook | null {
  const hook = (host as { __TABS_HOOK_INSTANCE?: unknown } | null)
    ?.__TABS_HOOK_INSTANCE as Partial<Decky4TabsHook> & { tabs?: unknown } | undefined;
  const tabs = hook?.qamState?._tabs;
  if (
    !hook
    || Array.isArray(hook.tabs)
    || !Array.isArray(tabs)
    || typeof hook.add !== "function"
    || typeof hook.removeById !== "function"
    || !tabs.some((tab) => tab?.id === DECKY_PLUGIN_TAB_ID)
  ) {
    return null;
  }
  return hook as Decky4TabsHook;
}

function decky4AdapterOf(hook: unknown): Decky4AdapterState | null {
  const state = (hook as Partial<Decky4TabsHook> | null)?.[QAM_DECKY4_ADAPTER];
  return state?.protocol === QAM_DECKY4_ADAPTER_PROTOCOL && state.hook === hook && !state.released
    ? state
    : null;
}

// Same walk as Decky's findInReactTree, so both find the same element.
function findInElementTree(
  node: unknown,
  filter: (candidate: ElementLike) => boolean,
  depth = 0,
): ElementLike | null {
  if (!node || typeof node !== "object" || depth > 64) return null;
  if (filter(node as ElementLike)) return node as ElementLike;
  const children = Array.isArray(node)
    ? node
    : ["props", "children", "child", "sibling"].map((key) => (node as Record<string, unknown>)[key]);
  for (const child of children) {
    const found = findInElementTree(child, filter, depth + 1);
    if (found) return found;
  }
  return null;
}

function failDecky4(state: Decky4AdapterState, reason: string): void {
  if (state.failure) return;
  state.failure = reason;
  markCleanupFailure(state.hook);
  for (const listener of state.failureListeners) {
    try {
      listener();
    } catch {}
  }
}

/** True when `entry` is Decky's rendering of this exact registry tab. */
function renders(state: Decky4AdapterState, entry: RenderedQuickAccessTab, tab: DeckyQuickAccessTab): boolean {
  const owner = state.provenance.get(entry);
  if (owner) return owner === tab;
  if (
    entry.decky !== true
    || String(entry.key) !== String(tab.id)
    || entry.title !== tab.title
    || entry.tab !== tab.icon
  ) {
    return false;
  }
  state.provenance.set(entry, tab);
  return true;
}

function decky4Registry(state: Decky4AdapterState): DeckyQuickAccessTab[] {
  const registry = state.hook.qamState._tabs;
  if (!Array.isArray(registry) || !uniqueRegistryIds(snapshotTabRegistry(registry))) {
    throw new Error("Decky QAM registry invalid");
  }
  return registry;
}

function observeDecky4Array(state: Decky4AdapterState, tabs: RenderedQuickAccessTab[]): void {
  state.observedArrays = state.observedArrays.filter((reference) => reference.deref());
  if (!state.observedArrays.some((reference) => reference.deref() === tabs)) {
    const WeakReference = (globalThis as unknown as {
      WeakRef: new (value: RenderedQuickAccessTab[]) => WeakArrayReference;
    }).WeakRef;
    state.observedArrays.push(new WeakReference(tabs));
  }
}

// Before Decky renders: natives (hidden ones included) plus the still-valid Decky entries, so
// Decky's count check only pushes when a registry tab has no entry yet.
function prepareDecky4Tabs(state: Decky4AdapterState, tabs: RenderedQuickAccessTab[]): void {
  const registry = decky4Registry(state);
  observeDecky4Array(state, tabs);
  const stored = state.arrayStates.get(tabs);
  const nativeTabs = mergeObservedNativeTabs(stored, tabs.filter((tab) => tab.decky !== true));
  const candidates = [...(stored?.deckyTabs ?? []), ...tabs.filter((tab) => tab.decky === true)];
  const kept = registry.flatMap((tab) => {
    const entry = candidates.find((candidate) => renders(state, candidate, tab));
    return entry ? [entry] : [];
  });
  tabs.splice(0, tabs.length, ...nativeTabs, ...kept);
}

function settleDecky4Tabs(
  state: Decky4AdapterState,
  tabs: RenderedQuickAccessTab[],
  nativeTabs: RenderedQuickAccessTab[],
  deckyTabs: RenderedQuickAccessTab[],
  registry: DeckyQuickAccessTab[],
  visible: boolean,
): string | null {
  const canonical = [...nativeTabs, ...deckyTabs];
  tabs.splice(0, tabs.length, ...canonical);
  let failure: string | null = null;
  if (state.composition && deckyTabs.length === registry.length) {
    const snapshot = snapshotTabRegistry(registry);
    failure = applyComposition(
      state.composition,
      tabs,
      canonical,
      nativeTabs,
      registry.filter(ownsQamTab).map((tab) => tab.id),
      deckyTabs,
      visible,
      () => matchesTabRegistry(state.hook.qamState._tabs, snapshot),
    );
    if (failure) tabs.splice(0, tabs.length, ...canonical);
  }
  state.arrayStates.set(tabs, {
    nativeTabs,
    renderedNativeKeys: new Set(
      tabs.filter((tab) => tab.decky !== true).map((tab) => String(tab.key)),
    ),
    deckyTabs,
    visible,
  });
  return failure;
}

// After Decky renders: one entry per registry tab, keeping the entry that was already mounted.
function finishDecky4Tabs(
  state: Decky4AdapterState,
  tabs: RenderedQuickAccessTab[],
  visible: boolean,
): void {
  const registry = decky4Registry(state);
  const nativeTabs = tabs.filter((tab) => tab.decky !== true);
  const rendered = tabs.filter((tab) => tab.decky === true);
  let pushed = false;
  const deckyTabs = registry.flatMap((tab) => {
    const own = rendered.filter((entry) => String(entry.key) === String(tab.id));
    const mounted = own.find((entry) => state.provenance.get(entry) === tab);
    if (mounted) return [mounted];
    const fresh = [...own].reverse().find((entry) => renders(state, entry, tab));
    if (fresh) pushed = true;
    return fresh ? [fresh] : [];
  });
  // Decky only refreshes visibility when it does not push; do it for the entries it skipped.
  if (pushed) {
    for (const entry of deckyTabs) {
      if (entry.qAMVisibilitySetter) entry.qAMVisibilitySetter(visible);
      else entry.initialVisibility = visible;
    }
  }
  const failure = settleDecky4Tabs(state, tabs, nativeTabs, deckyTabs, registry, visible);
  if (failure) failDecky4(state, failure);
}

interface Decky4QamTabsProps {
  state: Decky4AdapterState;
  render: DeckyQamWrapper;
  visible: boolean;
  children?: ReactNode;
}

function Decky4QamTabs({ state, render, visible, children }: Decky4QamTabsProps): ReactNode {
  let tabs: RenderedQuickAccessTab[] | null = null;
  if (!state.released && !state.failure) {
    const holder = findInElementTree(children, (node) => Array.isArray(node?.props?.tabs));
    tabs = (holder?.props?.tabs as RenderedQuickAccessTab[] | undefined) ?? null;
    if (tabs) {
      const before = [...tabs];
      try {
        prepareDecky4Tabs(state, tabs);
      } catch {
        tabs.splice(0, tabs.length, ...before);
        failDecky4(state, "prepare_failed");
        tabs = null;
      }
    }
  }
  // Always called once per render: Decky's component reads its context with a hook.
  const out = render({ children });
  if (tabs && !state.failure) {
    try {
      finishDecky4Tabs(state, tabs, visible);
    } catch {
      failDecky4(state, "finish_failed");
    }
  }
  return out;
}

function adaptDecky4Tree(state: Decky4AdapterState, out: unknown): unknown {
  if (state.released) return out;
  const provider = out as ElementLike & { _decky?: unknown } | null;
  const wrapper = provider?.props?.children as ElementLike | undefined;
  if (
    !provider?._decky
    || provider.props?.deckyQAMState !== state.hook.qamState
    || typeof wrapper?.type !== "function"
  ) {
    return out;
  }
  return cloneElement(
    out as ReactElement,
    undefined,
    createElement(
      Decky4QamTabs,
      {
        state,
        render: wrapper.type as DeckyQamWrapper,
        visible: provider.props?.visible === true,
      },
      wrapper.props?.children as ReactNode,
    ),
  );
}

function onDecky4QamRendered(state: Decky4AdapterState, ret: unknown): unknown {
  if (state.released) return ret;
  try {
    const node = findInElementTree(ret, (candidate) => !!candidate?.props?.onFocusNavDeactivated);
    const original = node?.type;
    if (typeof original !== "function" || state.wrappers.has(original)) return ret;
    let wrapped = state.wrappedTypes.get(original);
    if (!wrapped) {
      wrapped = function (this: unknown, ...args: unknown[]) {
        return adaptDecky4Tree(state, (original as (...a: unknown[]) => unknown).apply(this, args));
      };
      state.wrappedTypes.set(original, wrapped);
      state.wrappers.add(wrapped);
    }
    node!.type = wrapped;
  } catch {}
  return ret;
}

// A rendered QAM keeps the component type it resolved at mount; point it at the current one,
// as Decky does after patching.
function refreshRenderedQam(host: unknown, renderers: object[]): void {
  try {
    const root = (host as { document?: Document } | null)?.document?.getElementById("root");
    if (!root) return;
    const key = Object.keys(root).find((name) => name.startsWith("__reactContainer"));
    type Fiber = { elementType?: unknown; type?: unknown; alternate?: Fiber; child?: Fiber; sibling?: Fiber };
    const stack: (Fiber | undefined)[] = [key ? (root as unknown as Record<string, Fiber>)[key] : undefined];
    for (let visited = 0; stack.length && visited < 200000; visited += 1) {
      const fiber = stack.pop();
      if (!fiber) continue;
      if (renderers.includes(fiber.elementType as object)) {
        fiber.type = (fiber.elementType as { type: unknown }).type;
        if (fiber.alternate) fiber.alternate.type = fiber.type;
      }
      stack.push(fiber.child, fiber.sibling);
    }
  } catch {}
}

function decky4Renderers(hook: Decky4TabsHook): object[] {
  return [hook.qamBrowserViewPatch?.object, hook.qamEmbeddedPatch?.object].filter(
    (renderer): renderer is object => !!renderer
      && typeof renderer === "object"
      && typeof (renderer as { type?: unknown }).type === "function",
  );
}

function installDecky4Adapter(hook: Decky4TabsHook, host: unknown): Decky4AdapterState | null {
  const existing = decky4AdapterOf(hook);
  if (existing) return existing;
  if (Object.prototype.hasOwnProperty.call(hook, QAM_DECKY4_ADAPTER)) return null;
  if (typeof (globalThis as { WeakRef?: unknown }).WeakRef !== "function") return null;
  const renderers = decky4Renderers(hook);
  if (renderers.length === 0) return null;
  const state: Decky4AdapterState = {
    protocol: QAM_DECKY4_ADAPTER_PROTOCOL,
    hook,
    host,
    patches: [],
    wrappedTypes: new WeakMap(),
    wrappers: new WeakSet(),
    arrayStates: new WeakMap(),
    observedArrays: [],
    provenance: new WeakMap(),
    registrations: 0,
    released: false,
    composition: null,
    failure: null,
    failureListeners: new Set(),
  };
  try {
    Object.defineProperty(hook, QAM_DECKY4_ADAPTER, { configurable: true, value: state });
    for (const renderer of renderers) {
      state.patches.push(afterPatch(renderer, "type", (_args, ret) => onDecky4QamRendered(state, ret)));
    }
  } catch {
    releaseDecky4Patches(state);
    return null;
  }
  refreshRenderedQam(host, renderers);
  return state;
}

function releaseDecky4Patches(state: Decky4AdapterState): boolean {
  state.released = true;
  let released = true;
  for (const patch of state.patches.splice(0)) {
    try {
      patch.unpatch();
    } catch {
      released = false;
    }
  }
  try {
    delete state.hook[QAM_DECKY4_ADAPTER];
  } catch {
    released = false;
  }
  refreshRenderedQam(state.host, decky4Renderers(state.hook));
  return released;
}

/** Rewrites every observed array from its last render, outside React's render. */
function reconcileDecky4Arrays(state: Decky4AdapterState, recoverFailure = false): boolean {
  if (state.failure) return false;
  state.observedArrays = state.observedArrays.filter((reference) => reference.deref());
  const snapshots = state.observedArrays.flatMap((reference) => {
    const tabs = reference.deref();
    return tabs ? [{ tabs, entries: [...tabs], arrayState: state.arrayStates.get(tabs) }] : [];
  });
  const rollback = () => snapshots.forEach(({ tabs, entries, arrayState }) => {
    tabs.splice(0, tabs.length, ...entries);
    if (arrayState) state.arrayStates.set(tabs, arrayState);
  });
  try {
    const registry = decky4Registry(state);
    for (const { tabs, arrayState } of snapshots) {
      if (!arrayState) continue;
      const nativeTabs = mergeObservedNativeTabs(
        arrayState,
        tabs.filter((tab) => tab.decky !== true),
      );
      const deckyTabs = registry.flatMap((tab) => {
        const entry = arrayState.deckyTabs.find((candidate) => state.provenance.get(candidate) === tab);
        return entry ? [entry] : [];
      });
      // A tab Decky has not rendered yet: its next render composes this array.
      if (deckyTabs.length < registry.length) continue;
      const failure = settleDecky4Tabs(state, tabs, nativeTabs, deckyTabs, registry, arrayState.visible);
      if (failure) {
        rollback();
        if (!recoverFailure) failDecky4(state, failure);
        return false;
      }
    }
    return true;
  } catch {
    rollback();
    if (!recoverFailure) failDecky4(state, "reconcile_failed");
    return false;
  }
}

/** Leaves Decky's own behavior in place once nothing of Panel remains; false if it could not. */
function releaseDecky4Adapter(state: Decky4AdapterState): boolean {
  if (state.released || state.registrations > 0 || state.composition) return true;
  if (state.failure || !reconcileDecky4Arrays(state)) return false;
  return releaseDecky4Patches(state);
}

function removeOwnedDecky4Tab(hook: Decky4TabsHook, id: number): boolean {
  const matching = hook.qamState._tabs.filter((tab) => tab.id === id);
  if (matching.some((tab) => !ownsQamTab(tab))) return false;
  if (matching.length > 0) hook.removeById(id);
  const remaining = hook.qamState._tabs;
  return !remaining.some((tab) => tab.id === id)
    && remaining.some((tab) => tab.id === DECKY_PLUGIN_TAB_ID);
}

function cleanupDecky4OwnedTabs(hook: Decky4TabsHook): boolean {
  const ids = [...new Set(hook.qamState._tabs.filter(ownsQamTab).map((tab) => tab.id))];
  const removed = ids.every((id) => removeOwnedDecky4Tab(hook, id));
  const state = decky4AdapterOf(hook);
  const released = !state || releaseDecky4Adapter(state);
  const restartRequired = !removed || !released;
  if (restartRequired) markCleanupFailure(hook);
  return restartRequired;
}

function registerDecky4QuickAccessTab(
  hook: Decky4TabsHook,
  id: number,
  view: QuickAccessTabView,
  host: unknown,
  onRuntimeFailure?: () => void,
): QuickAccessTabRegistration {
  let mutated = false;
  let state: Decky4AdapterState | null = null;
  const fail = (reason: QuickAccessTabReason, restartRequired: boolean) => {
    if (state && !releaseDecky4Adapter(state)) restartRequired = true;
    return unavailableAfterMutation(reason, hook as unknown as DeckyTabsHook, restartRequired);
  };
  try {
    if (hook.qamState._tabs.some((tab) => tab.id === id && !ownsQamTab(tab))) {
      return unavailableQamTab("cleanup_failed");
    }
    state = installDecky4Adapter(hook, host);
    if (!state || state.failure) return unavailableQamTab("unsafe_renderer");
    mutated = hook.qamState._tabs.some((tab) => tab.id === id);
    if (!removeOwnedDecky4Tab(hook, id)) return fail("cleanup_failed", mutated);
    const previous = snapshotTabRegistry(hook.qamState._tabs);
    const tab: DeckyQuickAccessTab = { ...view, id, __pdcOwner: PDC_QAM_TAB_OWNER };
    mutated = true;
    try {
      hook.add(tab);
    } catch {
      return fail("add_failed", !removeOwnedDecky4Tab(hook, id));
    }
    if (state.failure) return fail("add_failed", true);
    if (!matchesTabRegistry(hook.qamState._tabs, [...previous, ...snapshotTabRegistry([tab])])) {
      return fail("registry_mismatch", !removeOwnedDecky4Tab(hook, id));
    }
    lastQamTabReason = "registered";
    state.registrations += 1;
    if (onRuntimeFailure) state.failureListeners.add(onRuntimeFailure);
    const registered = state;
    let disposed = false;
    return {
      registered: true,
      restartRequired: false,
      reason: "registered",
      dispose() {
        if (disposed) return;
        disposed = true;
        if (onRuntimeFailure) registered.failureListeners.delete(onRuntimeFailure);
        registered.registrations -= 1;
        try {
          const cleaned = !hook.qamState._tabs.includes(tab) || removeOwnedDecky4Tab(hook, id);
          if (!cleaned || !releaseDecky4Adapter(registered)) {
            markCleanupFailure(hook);
            onRuntimeFailure?.();
          }
        } catch {
          markCleanupFailure(hook);
        }
      },
    };
  } catch {
    if (mutated) markCleanupFailure(hook);
    return unavailableQamTab("unexpected_error", mutated);
  }
}

function configureDecky4Composition(
  config: QuickAccessTabCompositionConfig,
  hook: Decky4TabsHook,
  host: unknown,
): QuickAccessTabCompositionRegistration {
  const state = installDecky4Adapter(hook, host);
  if (!state || state.failure || state.composition) return unavailableQamComposition();
  const registration = composeOn(state, config, host, {
    reconcile: (recoverFailure) => reconcileDecky4Arrays(state, recoverFailure),
    release: () => releaseDecky4Adapter(state),
    markFailure: () => markCleanupFailure(hook),
  });
  if (!registration.configured) releaseDecky4Adapter(state);
  return registration;
}

export function registerQuickAccessTab(
  view: QuickAccessTabView,
  host: unknown = window,
  onRuntimeFailure?: () => void,
): QuickAccessTabRegistration {
  return registerOwnedQuickAccessTab(PDC_QAM_TAB_ID, view, host, onRuntimeFailure);
}

type PluginListEntry = string | { name?: string; version?: string };

interface LoadedPlugin {
  name?: string;
  content?: unknown;
}

interface DeckyState {
  publicState?(): Partial<Record<"installedPlugins" | "disabledPlugins", PluginListEntry[]>> & {
    plugins?: LoadedPlugin[];
    activePlugin?: LoadedPlugin | null;
  };
  setActivePlugin?(name: string): void;
}

interface DeckyHost {
  DeckyPluginLoader?: { deckyState?: DeckyState };
  DeckyBackend?: { call?(method: string, ...args: unknown[]): Promise<unknown> };
}

function pluginNames(kind: "installedPlugins" | "disabledPlugins"): string[] {
  try {
    const state = (window as unknown as DeckyHost).DeckyPluginLoader?.deckyState?.publicState?.();
    return (state?.[kind] ?? [])
      .map((plugin) => typeof plugin === "string" ? plugin : plugin.name)
      .filter((name): name is string => typeof name === "string");
  } catch {
    return [];
  }
}

export interface DeckyPluginInfo {
  name: string;
  version?: string;
  disabled: boolean;
}

function normalizePluginEntry(
  plugin: PluginListEntry,
  collection: "installedPlugins" | "disabledPlugins",
  index: number,
): Omit<DeckyPluginInfo, "disabled"> {
  const name = typeof plugin === "string" ? plugin : plugin?.name;
  const version = typeof plugin === "string" ? undefined : plugin?.version;
  if (!name?.trim() || (version !== undefined && typeof version !== "string")) {
    throw new Error(`Decky ${collection} entry ${index} is invalid`);
  }
  return { name, ...(version ? { version } : {}) };
}

function readPluginInventory(host: unknown): DeckyPluginInfo[] {
  const state = (host as DeckyHost | null)?.DeckyPluginLoader?.deckyState?.publicState?.();
  const installed = state?.installedPlugins;
  const disabled = state?.disabledPlugins;
  if (!Array.isArray(installed) || !Array.isArray(disabled)) {
    throw new Error("Decky plugin inventory unavailable");
  }
  const byName = new Map<string, DeckyPluginInfo>();
  for (const [index, plugin] of installed.entries()) {
    const { name, version } = normalizePluginEntry(plugin, "installedPlugins", index);
    byName.set(name, { name, ...(version ? { version } : {}), disabled: false });
  }
  for (const [index, plugin] of disabled.entries()) {
    const { name, version } = normalizePluginEntry(plugin, "disabledPlugins", index);
    const existing = byName.get(name);
    byName.set(name, {
      name,
      ...(version ? { version } : existing?.version ? { version: existing.version } : {}),
      disabled: true,
    });
  }
  return [...byName.values()];
}

export function strictPluginInventory(host: unknown = window): DeckyPluginInfo[] {
  return readPluginInventory(host);
}

export function pluginInventory(host: unknown = window): DeckyPluginInfo[] {
  try {
    return readPluginInventory(host);
  } catch {
    return [];
  }
}

export function installedPlugins(): string[] {
  return pluginNames("installedPlugins");
}

export function disabledPlugins(): string[] {
  return pluginNames("disabledPlugins");
}

export async function callBackend(method: string, ...args: unknown[]): Promise<unknown> {
  const backend = (window as unknown as DeckyHost).DeckyBackend;
  if (typeof backend?.call !== "function") throw new Error("DeckyBackend unavailable");
  return backend.call(method, ...args);
}

export async function callLegacyPluginBackend(
  pluginName: string,
  method: string,
  kwargs: Readonly<Record<string, unknown>>,
  host: unknown = window,
): Promise<unknown> {
  const backend = (host as DeckyHost | null)?.DeckyBackend;
  if (typeof backend?.call !== "function") throw new Error("DeckyBackend unavailable");
  const response = await backend.call(
    "loader/call_legacy_plugin_method",
    pluginName,
    method,
    kwargs,
  );
  if (
    typeof response !== "object"
    || response === null
    || typeof (response as { success?: unknown }).success !== "boolean"
    || !Object.prototype.hasOwnProperty.call(response, "result")
  ) {
    throw new Error("Decky returned an invalid legacy response");
  }
  const result = (response as { success: boolean; result: unknown }).result;
  if (!(response as { success: boolean }).success) {
    throw new Error(typeof result === "string" ? result : `Decky rejected ${pluginName}.${method}`);
  }
  return result;
}

// Make a plugin the active QAM plugin. No-op (user lands on the Decky plugin list)
// if the setter is gone.
export function setActivePlugin(name: string): void {
  try {
    (window as unknown as DeckyHost).DeckyPluginLoader?.deckyState?.setActivePlugin?.(name);
  } catch {}
}

const ACTIVE_PLUGIN_CHECKS = 40;
const ACTIVE_PLUGIN_CHECK_MS = 250;

/**
 * After a reload Decky keeps the previous instance as the QAM's active plugin, whose aborted
 * lifecycle renders nothing. Once this instance is listed, take over only if the QAM is showing
 * an older copy of this plugin; another open plugin is never touched.
 */
export function adoptStaleActivePlugin(name: string, content: unknown, host: unknown = window): () => void {
  let checks = 0;
  let timer: ReturnType<typeof setTimeout> | null = null;
  const check = () => {
    timer = null;
    let state: ReturnType<NonNullable<DeckyState["publicState"]>> | undefined;
    try {
      state = (host as DeckyHost | null)?.DeckyPluginLoader?.deckyState?.publicState?.();
    } catch {
      return;
    }
    const current = state?.plugins?.find((plugin) => plugin.name === name && plugin.content === content);
    if (!current) {
      checks += 1;
      if (checks < ACTIVE_PLUGIN_CHECKS) timer = setTimeout(check, ACTIVE_PLUGIN_CHECK_MS);
      return;
    }
    const active = state?.activePlugin;
    if (active && active.name === name && active !== current) {
      try {
        (host as DeckyHost).DeckyPluginLoader?.deckyState?.setActivePlugin?.(name);
      } catch {}
    }
  };
  timer = setTimeout(check, 0);
  return () => {
    if (timer !== null) clearTimeout(timer);
    timer = null;
  };
}
