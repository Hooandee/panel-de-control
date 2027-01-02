import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { toaster } from "@decky/api";

import { bumpLaunchUsage, getLaunchUsage } from "../api";
import { translate } from "../i18n";
import { Parsed, parse, shortcutLaunch } from "./compose";
import { CATALOG, Pill, Selections, Usage, buildLaunchOptions, detectSelections, isActive, splitSelections, updateSelection } from "./catalog";
import { repairCommands } from "./repairCommands";
import { GameEntry, readAppDetails, writeLaunchOptions } from "./steamApi";
import { withLosslessLaunch } from "../upscalers/losslessProfile";
import { confirmed } from "../upscalers/managedLaunch";

/** A busy Steam takes a while to answer. */
const READ_MS = 5000;
/** About 5 seconds: a busy Steam takes a while to give back what it was just sent. */
const CONFIRM_ATTEMPTS = 40;

interface Session {
  baseline: Parsed | null;
  /** What the player changed and Steam has not given back yet, the last change at the end. */
  edits: Map<string, string | boolean | null>;
  /** Steam was sent options it has not given back: undoing that change has to be written too. */
  sent: boolean;
  /** Grows with every change and save: an older save stops waiting for its answer. */
  turn: number;
  bumped: Set<string>;
}

const withEdits = (parsed: Parsed, edits: Session["edits"], catalog: Pill[]): Selections =>
  [...edits].reduce((current, [id, value]) => updateSelection(current, id, value, catalog), detectSelections(parsed, catalog));

export type SaveStatus = "saving" | "saved" | "error" | null;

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
  /** Something typed isn't a value, so it is not being saved. */
  invalid: boolean;
  /** Set a pill: boolean for toggles, a value string for value pills, null/false = off. */
  set: (id: string, value: string | boolean | null) => void;
}

/** Drives the launch-options editor for one game: read the Steam string, derive active pills, and on every toggle put
 *  the change on top of what Steam has by then. */
export function useLaunchEditor(game: GameEntry, catalog: Pill[] = CATALOG): LaunchEditor {
  const launchAppid = game.isNonSteam ? undefined : String(game.liveAppid);
  const [baseline, setBaseline] = useState<Parsed | null>(null);
  const [error, setError] = useState(false);
  const [compat, setCompat] = useState<{ name: string; display: string }>({ name: "", display: "" });
  const [selections, setSelections] = useState<Selections>({});
  const [usage, setUsage] = useState<Usage>({});
  const [status, setStatus] = useState<SaveStatus>(null);
  const savedFlash = useRef<ReturnType<typeof setTimeout> | null>(null);
  /** The game on screen; null once the editor closes, while its last save goes on. */
  const session = useRef<Session | null>(null);
  const catalogRef = useRef(catalog);
  /** Whether the change on screen still has to reach Steam. */
  const unsaved = useRef(false);

  const report = useCallback((next: SaveStatus) => {
    if (savedFlash.current) clearTimeout(savedFlash.current);
    savedFlash.current = next === "saved" ? setTimeout(() => setStatus(null), 1500) : null;
    setStatus(next);
  }, []);

  /** Puts the player's changes on top of what Steam has now. True once Steam gives the result back. */
  const save = useCallback((current: Session): Promise<boolean> => {
    const turn = ++current.turn;
    const wanted = () => turn === current.turn;
    const appid = game.liveAppid;
    return withLosslessLaunch(String(appid), async () => {
      if (!current.edits.size) return true;
      const now = await readAppDetails(appid, READ_MS, false);
      if (now === null || now.launchKnown === false) return false;
      const fresh = parse(now.launch, launchAppid);
      const pills = catalogRef.current;
      const edits = new Map(current.edits);
      const { valid, rejected } = splitSelections(fresh, withEdits(fresh, edits, pills), pills, launchAppid);
      const composed = buildLaunchOptions(fresh, valid, pills);
      const changes = !fresh.malformed && (current.sent || composed !== buildLaunchOptions(fresh, detectSelections(fresh, pills), pills));
      const target = !changes ? now.launch : game.isNonSteam ? shortcutLaunch(composed) : composed;
      if (changes) {
        // The opened appid — never re-resolve by name (duplicate shortcut names → wrong game).
        if (!writeLaunchOptions(appid, target, game.isNonSteam, true)) return false;
        current.sent = true;
        if (!await confirmed(appid, target, CONFIRM_ATTEMPTS, wanted)) return false;
      }
      current.sent = false;
      const shown = new Map(fresh.malformed ? [] : current.edits);
      for (const [id, value] of edits) if (fresh.malformed || (!(id in rejected) && current.edits.get(id) === value)) current.edits.delete(id);
      current.baseline = parse(target, launchAppid);
      if (session.current === current) {
        setBaseline(current.baseline);
        setSelections(withEdits(fresh, shown, pills));
      }
      if (fresh.malformed) return false;
      const used = Object.keys(valid).filter((id) => isActive(valid[id]) && !current.bumped.has(id));
      if (used.length) {
        used.forEach((id) => current.bumped.add(id));
        setUsage((counts) => ({ ...counts, ...Object.fromEntries(used.map((id) => [id, (counts[id] ?? 0) + 1])) }));
        bumpLaunchUsage(used).catch(() => {});
      }
      return true;
    }).catch(() => false).then((ok) => {
      if (session.current === current && wanted()) report(ok ? "saved" : "error");
      return ok;
    });
  }, [game.isNonSteam, game.liveAppid, launchAppid, report]);

  useEffect(() => {
    const current: Session = { baseline: null, edits: new Map(), sent: false, turn: 0, bumped: new Set() };
    session.current = current;
    setBaseline(null);
    setError(false);
    report(null);
    readAppDetails(game.liveAppid, READ_MS, false).then((d) => {
      if (session.current !== current) return;
      // null = couldn't read → error, never a fake empty baseline (a write from ""
      // would erase the real options).
      if (d === null || d.launchKnown === false) {
        setError(true);
        return;
      }
      const p = current.baseline = parse(d.launch, launchAppid);
      // Seed baseline + selections together (no all-off frame that would strip + autosave).
      setBaseline(p);
      setSelections(detectSelections(p, catalogRef.current));
      setCompat({ name: d.compatName, display: d.compatDisplay });
    });
    return () => {
      session.current = null;
      if (savedFlash.current) clearTimeout(savedFlash.current);
      // Closed before Steam kept the last change.
      if (unsaved.current || current.sent) void save(current).then((ok) => {
        if (!ok) toaster.toast({ title: game.name, body: translate("params.saveError") });
      });
      unsaved.current = false;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [game.liveAppid, launchAppid]);

  // Custom pills load async → re-derive from memory (no re-read), edits not saved yet included.
  useEffect(() => {
    if (catalogRef.current === catalog) return;
    catalogRef.current = catalog;
    const current = session.current;
    if (current?.baseline) setSelections(withEdits(current.baseline, current.edits, catalog));
  }, [catalog]);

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
    () => (baseline ? splitSelections(baseline, selections, catalog, launchAppid) : { valid: selections, rejected: {} }),
    [baseline, selections, catalog, launchAppid],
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
  const repaired = useMemo(() => {
    const value = baseline?.malformed ? repairCommands(baseline.raw, launchAppid) : null;
    return value !== null && game.isNonSteam ? shortcutLaunch(value) : value;
  }, [baseline, game.isNonSteam, launchAppid]);

  const repair = useCallback(async () => {
    const current = session.current;
    if (repaired === null || !current) return;
    setStatus("saving");
    const launch = await withLosslessLaunch(String(game.liveAppid), async () => {
      const now = await readAppDetails(game.liveAppid, READ_MS, false);
      if (now === null || now.launchKnown === false) return null;
      // Changed elsewhere meanwhile: what is there now is shown instead.
      if (now.launch !== baseline?.raw) return now.launch;
      return writeLaunchOptions(game.liveAppid, repaired, game.isNonSteam, true)
        && await confirmed(game.liveAppid, repaired, CONFIRM_ATTEMPTS) ? repaired : null;
    }).catch(() => null);
    if (session.current !== current) return;
    if (launch !== null) {
      current.baseline = parse(launch, launchAppid);
      setBaseline(current.baseline);
      setSelections(detectSelections(current.baseline, catalogRef.current));
    }
    setStatus(launch === null ? "error" : null);
  }, [baseline, game.isNonSteam, game.liveAppid, launchAppid, repaired]);

  const set = useCallback((id: string, value: string | boolean | null) => {
    const current = session.current;
    if (!current) return;
    current.turn++;
    current.edits.delete(id);
    current.edits.set(id, value);
    setSelections((s) => updateSelection(s, id, value, catalog));
  }, [catalog]);

  // Debounced autosave; `save` reports whether Steam kept it.
  useEffect(() => {
    const current = session.current;
    unsaved.current = !!baseline && !baseline.malformed && dirty;
    if (!current || (!unsaved.current && !current.sent)) {
      setStatus((now) => now === "saving" ? null : now);
      return;
    }
    report("saving");
    const id = setTimeout(() => void save(current), 500);
    return () => clearTimeout(id);
  }, [baseline, dirty, preview, report, save, selections]);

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
    status,
    invalid: Object.keys(rejected).length > 0,
    set,
  };
}
