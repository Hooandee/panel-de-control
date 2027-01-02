export interface ListPref {
  /** Explicit id order. Ids not in `defaults` are ignored; missing defaults append. */
  order: string[];
  hidden: string[];
}

export interface Layout {
  showHome: boolean;
  showDeviceHeader: boolean;
  tabs: ListPref;
  blocks: Record<string, ListPref>;
  /**
   * Hidden sub-item ids per block (keyed by block id). Sub-items are a fixed
   * part of their block — they can only be hidden, not reordered — so this is a
   * plain hidden-id list, not a full ListPref.
   */
  subitems: Record<string, string[]>;
  /** The CPU and GPU cards already moved to Power in this layout. */
  processorInPower: true;
}

export const createDefaultLayout = (): Layout => ({
  showHome: true,
  showDeviceHeader: true,
  tabs: { order: [], hidden: [] },
  blocks: {},
  subitems: {},
  processorInPower: true,
});

/**
 * Resolve the full ordered id list from a stored order against the current
 * defaults. Tolerant by design: stale ids (dropped from the code) disappear,
 * and NEW defaults the saved pref never saw get appended at the end (visible)
 * so a future release that adds a block/tab never loses or hides it.
 */
export function orderIds(defaults: string[], order: string[] | undefined): string[] {
  const known = new Set(defaults);
  const seen = new Set<string>();
  const result: string[] = [];
  for (const id of order ?? []) {
    if (known.has(id) && !seen.has(id)) {
      result.push(id);
      seen.add(id);
    }
  }
  for (const id of defaults) {
    if (!seen.has(id)) result.push(id);
  }
  return result;
}

/**
 * The ids to actually render: ordered, minus hidden ones. `pinned` ids stay
 * visible even if the pref marks them hidden (the escape-hatch tab).
 */
export function visibleIds(
  defaults: string[],
  pref: ListPref | undefined,
  pinned: string[] = [],
): string[] {
  const hidden = new Set(pref?.hidden ?? []);
  const pin = new Set(pinned);
  return orderIds(defaults, pref?.order).filter((id) => pin.has(id) || !hidden.has(id));
}

export function move(list: string[], id: string, dir: -1 | 1): string[] {
  const i = list.indexOf(id);
  if (i < 0) return list;
  const j = i + dir;
  if (j < 0 || j >= list.length) return list;
  const copy = list.slice();
  [copy[i], copy[j]] = [copy[j], copy[i]];
  return copy;
}

export function toggle(set: string[], id: string): string[] {
  return set.includes(id) ? set.filter((x) => x !== id) : [...set, id];
}

export function ensure(set: string[], id: string): string[] {
  return set.includes(id) ? set : [...set, id];
}

/** Keep the pinned id last even after new tabs append to a saved order. */
export function pinnedLast(ids: string[], pinned: string): string[] {
  return ids.includes(pinned) ? [...ids.filter((x) => x !== pinned), pinned] : ids;
}

export function subitemHidden(
  subitems: Record<string, string[]>,
  group: string,
  id: string,
): boolean {
  return (subitems[group] ?? []).includes(id);
}

export const strArray = (v: unknown): string[] =>
  Array.isArray(v) ? v.filter((x): x is string => typeof x === "string") : [];

const PROCESSOR_BLOCKS = ["cpu", "gpu"];

const asPref = (v: unknown): ListPref => {
  const o = (v && typeof v === "object" ? v : {}) as { order?: unknown; hidden?: unknown };
  return { order: strArray(o.order), hidden: strArray(o.hidden) };
};

/** The CPU and GPU cards went from System to Power, next to what else changes with the charger. */
function migrateProcessorBlocks(blocks: Record<string, ListPref>): Record<string, ListPref> {
  const { system } = blocks;
  const moved = PROCESSOR_BLOCKS.filter((id) => system?.order.includes(id) || system?.hidden.includes(id));
  if (!moved.length) return blocks;
  const power = blocks.power ?? { order: [], hidden: [] };
  const hidden = moved.filter((id) => system.hidden.includes(id) && !power.order.includes(id) && !power.hidden.includes(id));
  const stays = (id: string) => !PROCESSOR_BLOCKS.includes(id);
  return {
    ...blocks,
    system: { order: system.order.filter(stays), hidden: system.hidden.filter(stays) },
    ...(hidden.length ? { power: { ...power, hidden: [...power.hidden, ...hidden] } } : {}),
  };
}

/** With Power hidden those cards would vanish, so it shows again once. */
function showMovedProcessor(tabs: ListPref, system: ListPref | undefined): ListPref {
  const seen = !tabs.hidden.includes("system") && PROCESSOR_BLOCKS.some((id) => !system?.hidden.includes(id));
  return seen ? { ...tabs, hidden: tabs.hidden.filter((id) => id !== "power") } : tabs;
}

/**
 * Coerce arbitrary parsed JSON into a valid Layout. localStorage can hold a
 * corrupt or old-shape value (valid JSON but wrong types, e.g. `order: 5`);
 * without this, `for..of` / `new Set` on a non-array throws during render and,
 * caught by the top-level ErrorBoundary with no in-UI recovery, permanently
 * bricks the panel. Everything unrecognized degrades to the empty layout.
 */
export function coerceLayout(parsed: unknown): Layout {
  if (!parsed || typeof parsed !== "object" || Array.isArray(parsed)) {
    return createDefaultLayout();
  }
  const p = parsed as { showHome?: unknown; showDeviceHeader?: unknown; tabs?: unknown; blocks?: unknown; subitems?: unknown; processorInPower?: unknown };
  const asRecordOf = <T>(v: unknown, mapVal: (x: unknown) => T): Record<string, T> => {
    const out: Record<string, T> = {};
    if (v && typeof v === "object" && !Array.isArray(v)) {
      for (const [k, val] of Object.entries(v)) out[k] = mapVal(val);
    }
    return out;
  };
  const blocks = asRecordOf(p.blocks, asPref);
  const tabs = asPref(p.tabs);
  return {
    showHome: p.showHome !== false,
    showDeviceHeader: p.showDeviceHeader !== false,
    tabs: p.processorInPower ? tabs : showMovedProcessor(tabs, blocks.system),
    blocks: migrateProcessorBlocks(blocks),
    subitems: asRecordOf(p.subitems, strArray),
    processorInPower: true,
  };
}
