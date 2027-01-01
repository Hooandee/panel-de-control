import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { toaster } from "@decky/api";

import { bumpLaunchUsage, getLaunchUsage } from "../api";
import { translate } from "../i18n";
import { Parsed, parse, shortcutLaunch } from "./compose";
import { AMBIGUOUS, CATALOG, Pill, Selections, Usage, buildLaunchOptions, detectSelections, invalidFreeText, updateSelection } from "./catalog";
import { pendingSave } from "./editorSave";
import { repairCommands } from "./repairCommands";
import { GameEntry, readAppDetails, writeLaunchOptions } from "./steamApi";

export type SaveStatus = "saving" | "saved" | "error" | "invalid" | null;

export interface LaunchEditor {
  loading: boolean;
  /** The Steam string couldn't be read — do not edit (a write would erase it). */
  error: boolean;
  malformed: boolean;
  raw: string;
  /** What `repair` would write in place of options with %command% more than once; null when there is no safe way. */
  repaired: string | null;
  repair: () => Promise<void>;
  /** Proton compat tool id + label for this game ("" when native / none). Read from
   *  the same details callback so Proton gating doesn't depend on a warm cache. */
  compatName: string;
  compatDisplay: string;
  selections: Selections;
  /** Per-pill apply counts (drives the Frecuentes row). */
  usage: Usage;
  preview: string;
  /** Autosave state for the subtle status line (no manual button). */
  status: SaveStatus;
  /** Set a pill: boolean for toggles, a value string for value pills, null/false = off. */
  set: (id: string, value: string | boolean | null) => void;
}

const isActive = (v: string | boolean | undefined): boolean => v !== undefined && v !== false && v !== AMBIGUOUS;

/** The selections to write, and the texts left out of them because they aren't a value: what Steam has stays meanwhile. */
function splitFreeText(baseline: Parsed, selections: Selections, catalog: Pill[]): { valid: Selections; rejected: Selections } {
  const original = detectSelections(baseline, catalog);
  const valid = { ...selections };
  const rejected: Selections = {};
  for (const id of invalidFreeText(original, selections, catalog)) {
    rejected[id] = selections[id];
    if (original[id] === undefined) delete valid[id];
    else valid[id] = original[id];
  }
  return { valid, rejected };
}

/** Drives the launch-options editor for one game: read the Steam string once
 *  (baseline), derive active pills, recompose + autosave on every toggle. */
export function useLaunchEditor(game: GameEntry, catalog: Pill[] = CATALOG): LaunchEditor {
  const launchAppid = game.isNonSteam ? undefined : String(game.liveAppid);
  const [baseline, setBaseline] = useState<Parsed | null>(null);
  const [error, setError] = useState(false);
  const [compat, setCompat] = useState<{ name: string; display: string }>({ name: "", display: "" });
  const [selections, setSelections] = useState<Selections>({});
  const [usage, setUsage] = useState<Usage>({});
  const [status, setStatus] = useState<SaveStatus>(null);
  const bumped = useRef<Set<string>>(new Set());
  const savedFlash = useRef<ReturnType<typeof setTimeout> | null>(null);
  // Flushed on unmount so closing before the debounce fires doesn't drop the change.
  const pending = useRef<string | null>(null);
  // The catalog `selections` was read with: rebuilding with another one drops the pills it did not know.
  const derivedWith = useRef(catalog);

  useEffect(() => {
    let cancelled = false;
    setBaseline(null);
    setError(false);
    setStatus(null);
    bumped.current = new Set();
    readAppDetails(game.liveAppid).then((d) => {
      if (cancelled) return;
      // null = couldn't read → error, never a fake empty baseline (a write from ""
      // would erase the real options).
      if (d === null) {
        setError(true);
        return;
      }
      const p = parse(d.launch, launchAppid);
      // Seed baseline + selections together (no all-off frame that would strip + autosave).
      setBaseline(p);
      setSelections(detectSelections(p, derivedWith.current));
      setCompat({ name: d.compatName, display: d.compatDisplay });
    });
    return () => {
      cancelled = true;
    };
  }, [game.liveAppid, launchAppid]);

  // Custom pills load async → re-derive from memory (no re-read), edits not saved yet included.
  useEffect(() => {
    const previous = derivedWith.current;
    if (!baseline || previous === catalog) return;
    derivedWith.current = catalog;
    setSelections((current) => {
      const { valid, rejected } = splitFreeText(baseline, current, previous);
      return { ...detectSelections(parse(buildLaunchOptions(baseline, valid, previous), launchAppid), catalog), ...rejected };
    });
  }, [baseline, catalog, launchAppid]);

  useEffect(() => {
    let cancelled = false;
    getLaunchUsage()
      .then((u) => !cancelled && setUsage(u))
      .catch(() => {});
    return () => {
      cancelled = true;
    };
  }, []);

  const { valid, rejected } = useMemo(
    () => (baseline ? splitFreeText(baseline, selections, catalog) : { valid: selections, rejected: {} }),
    [baseline, selections, catalog],
  );
  const preview = useMemo(
    () => (baseline ? buildLaunchOptions(baseline, valid, catalog) : ""),
    [baseline, valid, catalog],
  );
  // Compared with its own rebuild: composing reorders tokens and drops repeats, which is not an edit.
  const untouched = useMemo(
    () => (baseline ? buildLaunchOptions(baseline, detectSelections(baseline, catalog), catalog) : ""),
    [baseline, catalog],
  );
  const dirty = preview !== untouched;
  // Written, the options could not be read back.
  const unreadable = useMemo(() => dirty && !baseline?.malformed && parse(preview, launchAppid).malformed, [baseline, dirty, launchAppid, preview]);
  const repaired = useMemo(() => {
    const value = baseline?.malformed ? repairCommands(baseline.raw, launchAppid) : null;
    return value !== null && game.isNonSteam ? shortcutLaunch(value) : value;
  }, [baseline, game.isNonSteam, launchAppid]);

  const repair = useCallback(async () => {
    if (repaired === null) return;
    const now = await readAppDetails(game.liveAppid);
    const changed = now !== null && now.launch !== baseline?.raw;
    if (now === null || (!changed && !writeLaunchOptions(game.liveAppid, repaired, game.isNonSteam))) {
      setStatus("error");
      return;
    }
    // Changed elsewhere meanwhile: what is there now is shown instead.
    const next = parse(changed ? now.launch : repaired, launchAppid);
    setBaseline(next);
    setSelections(detectSelections(next, derivedWith.current));
    setStatus(null);
  }, [baseline, game.isNonSteam, game.liveAppid, launchAppid, repaired]);

  const set = useCallback((id: string, value: string | boolean | null) => {
    setSelections((s) => updateSelection(s, id, value, catalog));
  }, [catalog]);

  // Debounced autosave. Baseline/usage/"saved" adopted ONLY on a successful write;
  // a missing/throwing setter surfaces as "error", never a fake "Saved".
  useEffect(() => {
    // Recomputed every render so the unmount flush never writes a stale value.
    pending.current = pendingSave({ loaded: !!baseline, malformed: !!baseline?.malformed, dirty, invalid: unreadable, preview: game.isNonSteam ? shortcutLaunch(preview) : preview });
    if (pending.current === null) {
      setStatus((current) => current === "saving" ? null : current);
      return;
    }
    setStatus("saving");
    const target = pending.current;
    const id = setTimeout(() => {
      // The opened appid — never re-resolve by name (duplicate shortcut names → wrong game).
      const appid = game.liveAppid;
      if (!writeLaunchOptions(appid, target, game.isNonSteam)) {
        setStatus("error"); // keep `pending` so the unmount flush can retry
        return;
      }
      pending.current = null;
      setBaseline(parse(target, launchAppid));
      const fresh = Object.keys(selections).filter((k) => isActive(selections[k]) && !bumped.current.has(k));
      if (fresh.length) {
        fresh.forEach((k) => bumped.current.add(k));
        setUsage((u) => {
          const n = { ...u };
          for (const k of fresh) n[k] = (n[k] ?? 0) + 1;
          return n;
        });
        bumpLaunchUsage(fresh).catch(() => {});
      }
      setStatus("saved");
      if (savedFlash.current) clearTimeout(savedFlash.current);
      savedFlash.current = setTimeout(() => setStatus(null), 1500);
    }, 500);
    return () => clearTimeout(id);
  }, [preview, dirty, unreadable, baseline, selections, game.stableKey, game.liveAppid, game.isNonSteam, launchAppid]);

  // Flush a pending change on unmount (closed before the debounce fired).
  useEffect(
    () => () => {
      if (savedFlash.current) clearTimeout(savedFlash.current);
      if (pending.current !== null && !writeLaunchOptions(game.liveAppid, pending.current, game.isNonSteam)) {
        toaster.toast({ title: game.name, body: translate("params.saveError") });
      }
    },
    // eslint-disable-next-line react-hooks/exhaustive-deps
    [],
  );

  return {
    loading: baseline === null && !error,
    error,
    malformed: !!baseline?.malformed,
    raw: baseline?.raw ?? "",
    repaired,
    repair,
    compatName: compat.name,
    compatDisplay: compat.display,
    selections,
    usage,
    preview,
    status: unreadable || Object.keys(rejected).length ? "invalid" : status,
    set,
  };
}
