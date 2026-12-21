import { useEffect, useRef, useState, type FC, type ReactNode } from "react";
import { GiPlasticDuck, GiSharkFin } from "react-icons/gi";
import { LuArrowLeftRight, LuLayers, LuSparkles, LuTriangleAlert } from "react-icons/lu";

import {
  refreshFrameGenEngine, type EngineUpdate, adoptForeignLsfg, confirmLsfgClear, getLsfgStatus, installLsfg, restoreForeignLsfg, setLsfgGame, type LsfgProfile, type LsfgStatus,
  getMakoRuntime, getMakoStatus, installMako, type MakoProfile, type MakoStatus,
} from "../api";
import { ExperimentalBadge } from "../components/ExperimentalBadge";
import { useI18n } from "../i18n";
import { theme } from "../theme";
import { readLosslessBranch, switchLosslessBranch, type LosslessBranchState } from "./losslessBranch";
import { convertMakoProfile, lossless3Profile, lossless4Profile, moveOtherGames, prepareVersion, type LosslessVersion, type Migration, type SwitchPhase } from "./losslessSwitch";
import { fgAddonRoute, fgOffer } from "./model";
import { ActionButton, focusFirstIn, Label, ListCard, ListRow, Note, Notice, PickerButton, Row } from "./parts";
import { FLOW_MODES, FLOW_PRESETS, FlowScale, flowMode, type FlowMode } from "./FlowScale";
import type { FgRoute } from "./types";

import { applyManagedLaunch } from "./managedLaunch";
import { showMakoLeftover, useMakoLeftover } from "./makoLeftover";
import { saveMakoProfile } from "./makoProfile";
import { analyticsConsent, type Consent } from "../system/productAnalytics";
import { transitionFrameGen, type FrameGenStep } from "./frameGenTransition";
import { upscalerErrorCode } from "./errorCode";
import { MakoControls } from "./MakoControls";
import { clearFrameGenRow, publishFrameGenRow } from "./frameGenContext";
import { MakoForeignNotice } from "./MakoForeignNotice";
import { makoName } from "./makoName";

type Pick = "off" | FgRoute | "lsfg" | "lsfg4" | "mako" | "mako5";
const LOSSLESS4 = "Lossless Scaling 4";
const MULTIPLIERS = [2, 3, 4, 5, 6] as const;

/** Waits before each read of Mako's runtime state after a save; it reloads conf.toml on its own schedule. */
const MAKO_RELOAD_DELAYS_MS = [1500, 1000, 1500, 2000];
type MakoRuntime = Awaited<ReturnType<typeof getMakoRuntime>>;

/** Mako reloads most edits live and flags the rest in `pending`; launch-only settings are compared with what the running process started with. */
function makoNeedsRestart(runtime: MakoRuntime | null, before: Partial<MakoProfile> | null, saved: Partial<MakoProfile> | null): boolean {
  if (!runtime?.observed) return true;
  if (Object.values(runtime.pending ?? {}).some(Boolean)) return true;
  if (!saved || saved.enabled === false) return false;
  const engine = saved.engine ?? 4;
  const launched = runtime.launched;
  const launchedHdr = launched?.hdr ?? before?.hdr ?? false;
  if (launchedHdr !== !!saved.hdr) return true;
  const lsfg4 = engine === 5 && !!saved.lsfg4;
  if (launched) return launched.engine !== engine || !!launched.lsfg4 !== lsfg4 || (engine === 5 && !lsfg4 && launched.fg_mode !== (saved.fg_mode ?? null));
  // Switching between MAKO FG, LSFG 3.1 and LSFG 4.0 needs a restart; a process already on LSFG 4.0 does not.
  if (lsfg4) return runtime.applied?.lsfg_model !== "lsfg-4.0" || runtime.applied?.frame_generation_model !== "lossless-scaling";
  const running = runtime.applied?.frame_generation_model === "mako-fg" ? 5 : 4;
  const appliedMode = runtime.applied?.mako_fg_mode;
  const modeChanged = appliedMode !== undefined ? appliedMode !== saved.fg_mode : !!before && before.fg_mode !== saved.fg_mode;
  return engine !== running || (engine === 5 && modeChanged);
}

/** True once the running Mako reports the saved profile as its requested one (nothing to compare when it reports none). */
function makoReloaded(runtime: MakoRuntime | null, saved: Partial<MakoProfile> | null): boolean {
  const requested = runtime?.requested;
  if (!runtime?.observed || !requested || !saved || saved.enabled === false) return true;
  if (saved.multiplier !== undefined && requested.multiplier !== undefined && requested.multiplier !== saved.multiplier) return false;
  const engine = saved.engine ?? 4;
  const lsfg4 = engine === 5 && !!saved.lsfg4;
  if (engine === 5 && !lsfg4 && saved.fg_mode && requested.mako_fg_mode !== undefined && requested.mako_fg_mode !== saved.fg_mode) return false;
  // After a fallback MAKO reports mako-fg as requested too: for Lossless Scaling 4 only the LSFG model tells.
  if (!lsfg4 && requested.frame_generation_model !== undefined && (requested.frame_generation_model === "mako-fg") !== (engine === 5)) return false;
  if (lsfg4 && requested.lsfg_model !== undefined && requested.lsfg_model !== "lsfg-4.0") return false;
  return true;
}

function showFrameGenIcon(element: HTMLSpanElement | null) {
  element?.querySelector("svg")?.style.setProperty("display", "inline-block", "important");
}

/** Frame generation where Panel de Control adds something: the game's own on another GPU, OptiScaler's, or Lossless Scaling. */
export const FrameGenRow: FC<{
  appid: string;
  liveAppid: number;
  isNonSteam: boolean;
  gameRunning: boolean;
  duo?: boolean;
  routes: Partial<Record<FgRoute, unknown>>;
  recommendedRoutes?: Partial<Record<FgRoute, unknown>>;
  inputs: Record<string, unknown>;
  optiscaler: { fg: "on" | "off"; route: FgRoute };
  fgMultiplier?: 2 | 3 | 4;
  installedRoute: FgRoute | null;
  gpu: string;
  xemfgAvailable?: boolean;
  renderAdvanced?: (restore: ReactNode) => ReactNode;
  onOptiscaler: (fg: "on" | "off", route: FgRoute | null) => void;
  onMultiplier?: (multiplier: 2 | 3 | 4) => void;
  onApplyMultiplier?: (multiplier: 2 | 3 | 4) => Promise<void>;
  onApplyOptiscaler?: (fg: "on" | "off", route: FgRoute | null, consent: Consent) => Promise<void>;
  disabled?: boolean;
  optiscalerDisabled?: boolean;
  canConfigureModFg?: boolean;
  anrSettings?: { setting: string; value: string }[];
}> = ({ anrSettings = [], appid, liveAppid, isNonSteam, gameRunning, routes, recommendedRoutes, inputs, optiscaler, fgMultiplier = 2, installedRoute, gpu, xemfgAvailable = false, onOptiscaler, onMultiplier, onApplyMultiplier, onApplyOptiscaler, disabled = false, optiscalerDisabled = false, canConfigureModFg = true, renderAdvanced, duo = false }) => {
  const { t } = useI18n();
  const [status, setStatus] = useState<LsfgStatus | null>(null);
  const [mako, setMako] = useState<MakoStatus | null>(null);
  const picker = useRef<HTMLDivElement>(null);
  const [branch, setBranch] = useState<LosslessBranchState | null>(null);
  const branchAbort = useRef<AbortController | null>(null);
  const [selection, setSelection] = useState<Pick | null>(null);
  const [busy, setBusy] = useState(false);
  const restartCheck = useRef<{ before: Partial<MakoProfile> | null; saved: Partial<MakoProfile> | null } | null>(null);
  const restartToken = useRef(0);
  const gameRunningNow = useRef(gameRunning);
  gameRunningNow.current = gameRunning;
  useEffect(() => () => { restartToken.current += 1; }, []);
  const updating = useRef(false);
  const [enginePhase, setEnginePhase] = useState<"checking" | "updating" | null>(null);
  const [activating, setActivating] = useState(false);
  const [engineUpdate, setEngineUpdate] = useState<{ engine: string; available: string } | null>(null);
  const [message, setMessage] = useState<{ key: string; params?: Record<string, string> } | null>(null);
  const [switching, setSwitching] = useState<{ phase: SwitchPhase; version: LosslessVersion } | null>(null);
  // Not aborted on unmount: closing the menu while Steam downloads must not undo the switch.
  const switchAbort = useRef<AbortController | null>(null);

  useEffect(() => {
    let alive = true;
    setSelection(null);
    setStatus(null);
    setMako(null);
    getLsfgStatus().then((next) => { if (alive) setStatus(next); }).catch(() => {});
    const reload = () => { void getMakoStatus(appid).then((next) => { if (alive) setMako(next); }).catch(() => {}); };
    reload();
    window.addEventListener("pdc-mako-changed", reload);
    return () => { alive = false; window.removeEventListener("pdc-mako-changed", reload); };
  }, [appid]);

  const makoLeftover = useMakoLeftover(appid, liveAppid, !!isNonSteam);
  const profile = status?.profiles[appid] ?? null;
  const storedMako = mako?.profiles[appid] ?? null;
  const makoNames = { mako: `${makoName(4, mako?.version)} Lossless`, mako5: makoName(5, mako?.v5?.version), lsfg4: LOSSLESS4 } as const;
  const makoProfile = storedMako?.enabled === false ? null : storedMako;
  const lossless = !!status && status.lossless;
  const offer = fgOffer(routes, inputs, gpu, lossless || !!profile, installedRoute, xemfgAvailable);
  const gameInput = (routes.game as { input?: string } | undefined)?.input;
  const dlssBridge = !offer.own && (gameInput === "dlssg" || gameInput === "nukems");
  const makoPick = makoProfile ? (makoProfile.engine === 5 ? (makoProfile.lsfg4 ? "lsfg4" : "mako5") : "mako") : null;
  // Lossless Scaling 4 runs on Mako 5.9 (x86_64) with the user's own copy of Lossless Scaling.
  const lossless4Offered = !!mako?.supported && !status?.arm && (lossless || makoPick === "lsfg4");
  const current: Pick = selection ?? (makoPick ?? (profile ? "lsfg" : optiscaler.fg === "on" && offer.options.includes(optiscaler.route) ? optiscaler.route : "off"));
  const isMako = current === "mako" || current === "mako5";
  const makoEngine = current === "mako5" ? 5 : 4;
  const isLossless4 = current === "lsfg4";
  const blocked = busy || disabled || enginePhase !== null;
  const lossless3Name = lossless4Offered ? "Lossless Scaling 3.1" : "Lossless Scaling";
  const engineName = current === "lsfg" ? lossless3Name : isLossless4 ? LOSSLESS4 : isMako ? makoNames[current] : "";
  // Lossless Scaling 4 keeps the Mako 5 line up to date like Mako 5 itself.
  const engineKey = isLossless4 ? "mako5" : current;
  const engineInstalled = engineKey === "mako" ? mako?.installed : engineKey === "mako5" ? mako?.v5?.installed : current === "lsfg" ? status?.installed : false;
  const pendingUpdate = engineInstalled && engineUpdate?.engine === engineKey ? engineUpdate.available : null;
  const updateName = !pendingUpdate ? "" : current === "lsfg" ? `Lossless Scaling ${pendingUpdate}` : engineKey === "mako5" ? makoName(5, pendingUpdate) : `${makoName(4, pendingUpdate)} Lossless`;
  const showUpdate = !!pendingUpdate && !(current === "lsfg" && status?.foreign);
  const engineMessage = (result: EngineUpdate) => {
    if (result.state === "deferred") {
      if (result.blocker === "game_running") return { key: "up.engine.gameRunning" };
      if (result.blocker?.startsWith("in_use:")) return { key: "up.engine.busy", params: { name: engineName } };
      return { key: result.blocker === "proc_unreadable" ? "up.engine.failed" : "up.engine.deferred", params: { name: engineName } };
    }
    if (result.state === "failed") return { key: ["engine_network", "engine_metadata", "engine_download_limit"].includes(result.code ?? "") ? "up.engine.updateFailed" : "up.engine.failed" };
    return null;
  };
  const reloadEngine = async (engine: string) => {
    if (engine === "lsfg") setStatus(await getLsfgStatus());
    else setMako(await getMakoStatus(appid));
  };
  const updateEngine = async () => {
    if (engineKey !== "mako" && engineKey !== "mako5" && engineKey !== "lsfg") return;
    const engine = engineKey;
    updating.current = true;
    setEnginePhase("updating");
    setMessage(null);
    try {
      const result = await refreshFrameGenEngine(engine, true);
      if (result.state === "updated" || result.state === "current") {
        setEngineUpdate(null);
        await reloadEngine(engine).catch(() => setMessage({ key: "up.engine.failed" }));
      } else setMessage(engineMessage(result));
    } catch {
      setMessage({ key: "up.engine.updateFailed" });
    } finally {
      updating.current = false;
      setEnginePhase(null);
    }
  };

  useEffect(() => {
    if (current !== "lsfg") return;
    const abort = new AbortController();
    branchAbort.current = abort;
    void readLosslessBranch(1500, abort.signal).then((next) => { if (!abort.signal.aborted) setBranch(next); }).catch(() => {});
    return () => { abort.abort(); };
  }, [current]);

  useEffect(() => {
    if (current !== "lsfg" || status?.dll) return;
    let alive = true;
    let timer: ReturnType<typeof setTimeout>;
    const refresh = async () => {
      const next = await getLsfgStatus().catch(() => null);
      if (!alive) return;
      if (next) setStatus(next);
      timer = setTimeout(refresh, 3000);
    };
    timer = setTimeout(refresh, 3000);
    return () => { alive = false; clearTimeout(timer); };
  }, [current, !!status?.dll]);

  useEffect(() => {
    if (current !== "mako" || mako?.dll) return;
    let alive = true;
    const timer = setInterval(() => { void getMakoStatus(appid).then((next) => { if (alive) setMako(next); }).catch(() => {}); }, 3000);
    return () => { alive = false; clearInterval(timer); };
  }, [current, !!mako?.dll]);

  useEffect(() => {
    if (engineKey !== "mako" && engineKey !== "mako5" && engineKey !== "lsfg") { setEnginePhase(null); return; }
    const engine = engineKey;
    const loaded = engine === "lsfg" ? status !== null : mako !== null;
    if (!loaded || (engine === "lsfg" && status?.foreign) || (engine !== "lsfg" && !mako?.supported)) return;
    let alive = true;
    let timer: ReturnType<typeof setTimeout> | undefined;
    const refresh = async () => {
      if (updating.current) { timer = setTimeout(refresh, 30000); return; }
      setEnginePhase("checking");
      try {
        let result = await refreshFrameGenEngine(engine, false);
        if (!alive) return;
        let available = result.available;
        const installed = engine === "mako" ? mako?.installed : engine === "mako5" ? mako?.v5?.installed : status?.installed;
        if (result.state === "available" && installed) {
          setEnginePhase("updating");
          result = await refreshFrameGenEngine(engine, true);
          if (!alive) return;
          available = result.available ?? available;
        }
        if (result.state === "updated") {
          if (engine !== "lsfg") { const next = await getMakoStatus(appid); if (alive) setMako(next); }
          else { const next = await getLsfgStatus(); if (alive) setStatus(next); }
        }
        if (!alive) return;
        setEngineUpdate(available && result.state !== "updated" ? { engine, available } : null);
        setMessage(engineMessage(result));
        if (result.state === "deferred") timer = setTimeout(refresh, 30000);
      } catch {
        if (alive) setMessage({ key: "up.engine.failed" });
      } finally {
        if (alive) setEnginePhase(null);
      }
    };
    void refresh();
    return () => { alive = false; if (timer) clearTimeout(timer); };
  }, [engineKey, appid, mako !== null, status !== null, mako?.installed, mako?.v5?.installed, status?.installed]);

  const foreignNotice = showMakoLeftover(isMako || isLossless4, !!makoProfile, makoLeftover.leftover, mako?.foreign_hdr);
  const rowLabel = engineName || t(`up.fg.pick.${current}`);
  const rowInstalled = (current === "mako" ? mako?.version : engineKey === "mako5" ? mako?.v5?.version : current === "lsfg" ? status?.version : null) ?? null;
  const anrOffered = offer.options.includes("anr");
  useEffect(() => {
    publishFrameGenRow({ appid: liveAppid, engine: current, label: rowLabel, installed: rowInstalled, available: pendingUpdate || null, phase: enginePhase, message: message?.key ?? null, foreign_notice: foreignNotice, anr_offered: anrOffered });
  }, [liveAppid, current, rowLabel, rowInstalled, pendingUpdate, enginePhase, message?.key, foreignNotice, anrOffered]);
  useEffect(() => () => clearFrameGenRow(liveAppid), [liveAppid]);

  const saveLsfg = async (next: Partial<LsfgProfile> | null, consent = analyticsConsent(), restoring = false) => {
    const result = await setLsfgGame(appid, next);
    let pending = false;
    try {
      const applied = await applyManagedLaunch(appid, liveAppid, "lsfg", { env: result.env }, { isNonSteam, requireComplete: next !== null, consent, restoring });
      pending = !!applied.pending;
      if (!applied.ok) throw new Error("launch_failed");
      window.dispatchEvent(new Event("pdc-lsfg-changed"));
      if (applied.preserved.env.length || applied.preserved.wrappers.length) setMessage({ key: "up.launch.preserved" });
      else if (gameRunning && next) setMessage({ key: "up.lsfg.restart" });
    } catch (error) {
      if (!pending || next === null) await setLsfgGame(appid, profile);
      throw error;
    }
  };

  const saveMako = async (next: Partial<MakoProfile> | null, reclaim = false, consent = analyticsConsent()) => {
    restartToken.current += 1;
    if (next?.engine === 5 && next.shaders_enabled && !mako?.v5?.shaders_ready) setMako(await installMako(5));
    const patch = next ? {
      enabled: next.enabled ?? true, engine: next.engine ?? 4, lsfg4: next.engine === 5 && !!next.lsfg4, mode: next.mode, multiplier: next.multiplier, target_fps: next.target_fps,
      max_multiplier: next.max_multiplier, flow: next.flow, performance: next.performance,
      ...(next.fg_mode ? { fg_mode: next.fg_mode } : {}), ...(next.flow_scale !== undefined ? { flow_scale: next.flow_scale } : {}),
      ...(next.hdr !== undefined ? { hdr: next.hdr } : {}),
      shaders_enabled: next.engine === 5 && !!next.shaders_enabled,
      ...(next.shader_effect ? { shader_effect: next.shader_effect } : {}),
    } : { enabled: false, ...(makoProfile?.shaders_enabled ? { shaders_enabled: false } : {}) };
    const before = storedMako;
    const saved = await saveMakoProfile(appid, liveAppid, patch, isNonSteam, { reclaim, restoreMissing: reclaim, consent });
    restartCheck.current = next && gameRunning ? { before, saved } : null;
  };

  /** Runs after `run` released the controls, so a slow Mako reload never keeps the dropdown disabled; a newer save drops older answers. */
  const checkMakoRestart = async ({ before, saved }: { before: Partial<MakoProfile> | null; saved: Partial<MakoProfile> | null }) => {
    const token = ++restartToken.current;
    let runtime: MakoRuntime | null = null;
    for (const delay of MAKO_RELOAD_DELAYS_MS) {
      await new Promise(resolve => setTimeout(resolve, delay));
      if (token !== restartToken.current) return;
      runtime = await getMakoRuntime(appid).catch(() => null);
      if (token !== restartToken.current) return;
      if (makoReloaded(runtime, saved)) break;
    }
    // A game that closed while waiting has nothing left to restart; a message another action set is not this check's to touch.
    const needs = gameRunningNow.current && (!makoReloaded(runtime, saved) || makoNeedsRestart(runtime, before, saved));
    // MAKO FG is running instead of LSFG 4.0: restarting only helps once Lossless Scaling is up to date, which the message says.
    if (gameRunningNow.current && saved?.lsfg4 && runtime?.lsfg4_fallback) { setMessage(current => current === null || current.key === "up.mako.restart" ? { key: "up.lsfg4.fallback" } : current); return; }
    const restart = "up.mako.restart";
    setMessage(current => (needs ? (current === null ? { key: restart } : current) : current?.key === restart ? null : current));
  };

  // Puts back exactly what was stored, engine and spatial scaling included, not a fresh frame generation profile.
  const restoreMako = async (consent: Consent) => { await saveMakoProfile(appid, liveAppid, storedMako, isNonSteam, { restoring: true, consent }); };

  const run = async (work: () => Promise<void>, activate = false) => {
    setBusy(true);
    setActivating(activate);
    setMessage(null);
    try {
      await work();
    } catch (error) {
      restartCheck.current = null;
      const code = upscalerErrorCode(error);
      const lossless4Error: Record<string, string> = {
        lsfg4_timeout: "up.switch.timeout", lsfg4_offline: "up.switch.offline", mako_lsfg4_unavailable: "up.lsfg4.unavailable", lsfg_branch_failed: "up.switch.branchFailed",
        lsfg_branch_timeout: "up.switch.branchFailed", lsfg_branch_update_failed: "up.switch.branchFailed", lsfg_branch_unsupported: "up.switch.branchFailed",
        mako_arch: "up.mako.unsupported", lsfg4_engine_deferred: "up.engine.gameRunning", lsfg4_game_running: "up.engine.gameRunning", lsfg4_engine_failed: "up.engine.updateFailed", mako_update: "up.engine.updateFailed",
      };
      if (code === "lsfg4_cancelled" || code === "lsfg_branch_cancelled") return;
      setMessage({ key: lossless4Error[code] ?? (code === "mako_identity_ambiguous" ? "up.mako.identity" : code === "mako_foreign" ? "up.mako.foreignProfile" : code === "launch_failed" ? "up.lsfg.launchFailed" : ["mako_dll_missing", "mako_dll_incompatible"].includes(code) ? "up.mako.requirement" : "up.error.generic") });
    } finally {
      await Promise.allSettled([getLsfgStatus().then(setStatus), getMakoStatus(appid).then(setMako)]);
      setBusy(false);
      setActivating(false);
      setSwitching(null);
      const check = restartCheck.current;
      restartCheck.current = null;
      if (check) void checkMakoRestart(check);
    }
  };

  const ensureMako = async (engine: 4 | 5) => {
    if (!(engine === 5 ? mako?.v5?.installed : mako?.installed)) setMako(await installMako(engine));
  };

  const startMako = async (engine: 4 | 5, consent: Consent) => {
    const start: MakoProfile = engine === 5
      ? { engine: 5, mode: "fixed", multiplier: 2, target_fps: 120, max_multiplier: 3, flow: "balanced", fg_mode: "balanced", performance: false }
      : { engine: 4, mode: "fixed", multiplier: 2, target_fps: 120, max_multiplier: 3, flow: "balanced", performance: true };
    await transitionFrameGen([
      { apply: () => saveMako(start, true, consent), restore: () => restoreMako(consent) },
      ...retireOther("mako", consent),
    ]);
    onOptiscaler("off", null);
  };

  const retireOther = (keep: "lsfg" | "mako" | "opti", consent: Consent): FrameGenStep[] => [
    ...(profile && keep !== "lsfg" ? [{ apply: () => saveLsfg(null, consent), restore: () => saveLsfg(profile, consent, true) }] : []),
    ...(makoProfile && keep !== "mako" ? [{ apply: () => saveMako(null, false, consent), restore: () => restoreMako(consent) }] : []),
    ...(installedRoute && onApplyOptiscaler && keep !== "opti" ? [{ apply: () => onApplyOptiscaler("off", null, consent), restore: () => onApplyOptiscaler("on", installedRoute, null) }] : []),
  ];
  const enableLossless = async (consent: Consent) => {
    const ready = await getLsfgStatus();
    if (!ready.installed) setStatus(await installLsfg());
    const saved = ready.saved_profiles?.[appid];
    const settings = makoProfile?.lsfg4 ? lossless3Profile(makoProfile, saved) : saved ?? { multiplier: 2, flow_scale: 0.75, flow_manual: false, performance: true };
    await transitionFrameGen([
      { apply: () => saveLsfg(settings, consent), restore: () => saveLsfg(profile, consent, true) },
      ...retireOther("lsfg", consent),
    ]);
    onOptiscaler("off", null);
    setSelection("lsfg");
  };

  const versionName = (version: LosslessVersion) => version === "lsfg4" ? LOSSLESS4 : version === "mako4" ? makoNames.mako : lossless3Name;
  const switchText = ({ phase, version }: { phase: SwitchPhase; version: LosslessVersion }) =>
    t(`up.switch.${phase}`, { name: phase === "engine" ? (version === "lsfg4" ? "Mako 5.9" : "Mako 4.6") : versionName(version) });

  const reportMigration = ({ moved, failed, skipped }: Migration, version: LosslessVersion) => {
    if (failed) setMessage({ key: "up.switch.someFailed", params: { count: String(failed) } });
    // A game that isn't installed keeps the other version: say so, or it would run without generation once reinstalled.
    else if (skipped) setMessage({ key: "up.switch.skipped", params: { count: String(skipped) } });
    else if (moved) setMessage({ key: "up.switch.moved", params: { count: String(moved), name: versionName(version) } });
  };

  /**
   * One click for the options that read Lossless Scaling: Steam on the branch `version` needs, this game, then the
   * games that relied on the other branch. If this game can't be switched, the branch goes back for the others.
   */
  const switchVersion = async (version: LosslessVersion, activate: (consent: Consent) => Promise<void>) => {
    const consent = analyticsConsent();
    switchAbort.current?.abort();
    const abort = new AbortController();
    switchAbort.current = abort;
    const rollback = await prepareVersion(version, appid, (phase) => setSwitching({ phase, version }), abort.signal);
    try {
      await activate(consent);
    } catch (error) {
      await rollback();
      throw error;
    }
    setSwitching({ phase: "migrate", version });
    reportMigration(await moveOtherGames(version, appid, consent), version);
  };

  /** `beforeSave` runs once Steam is ready and before this game changes, e.g. to retire another plugin's Mako setup. */
  const enableLossless4 = (beforeSave?: () => Promise<void>) => switchVersion("lsfg4", async (consent) => {
    await beforeSave?.();
    await transitionFrameGen([
      { apply: () => saveMako(makoProfile ? convertMakoProfile(makoProfile, "lsfg4") : lossless4Profile(profile), true, consent), restore: () => restoreMako(consent) },
      ...retireOther("mako", consent),
    ]);
    onOptiscaler("off", null);
    setSelection("lsfg4");
  });

  const choose = (pick: Pick) => {
    if (blocked) return;
    setSelection(pick);
    if (pick !== "lsfg" && pick !== "lsfg4" && pick !== "mako" && pick !== "mako5") onOptiscaler(pick === "off" ? "off" : "on", pick === "off" ? null : pick);
  };
  const lsfgNeedsRepair = current === "lsfg" && !!profile && !status?.installed;
  const selectedActive = isMako || isLossless4 ? makoPick === current : current === "lsfg" ? !!profile && !lsfgNeedsRepair : current !== "off" && current === installedRoute && !profile && !makoProfile;
  const xemfg = xemfgAvailable && gpu === "intel" && (current === "game" || current === "optiscaler")
    && (routes[current] as { output?: string } | undefined)?.output === "xefg";
  const modFgNeedsInstall = current === "skyrim" && !canConfigureModFg;
  const modFgGameRunning = gameRunning && (current === "skyrim" || installedRoute === "skyrim");
  const applySelection = () => run(async () => {
    const consent = analyticsConsent();
    if (blocked || modFgNeedsInstall || modFgGameRunning) return;
    if (isLossless4) {
      if (selectedActive) { await saveMako(null); setSelection("off"); }
      else if (mako?.supported && mako.reason !== "mako_identity_ambiguous" && (!installedRoute || !!makoProfile || onApplyOptiscaler)) await enableLossless4();
      return;
    }
    if (isMako) {
      if (selectedActive) { await saveMako(null); setSelection("off"); }
      else {
        if (!mako?.supported || (makoEngine === 4 && !mako.dll) || mako.reason === "mako_identity_ambiguous") return;
        if (makoEngine === 4) {
          await switchVersion("mako4", (consent) => makoProfile ? saveMako(convertMakoProfile(makoProfile, "mako4"), true, consent) : startMako(4, consent));
          return;
        }
        await ensureMako(makoEngine);
        if (makoProfile) await saveMako({ ...makoProfile, engine: makoEngine, lsfg4: false }, true, consent);
        else await startMako(makoEngine, consent);
      }
      return;
    }
    if (current === "lsfg") {
      if (lsfgNeedsRepair) {
        if (!status?.foreign && !status?.unavailable) setStatus(await installLsfg());
      } else if (profile) {
        await saveLsfg(null);
        setSelection("off");
      } else if (!status?.foreign && (status?.dll || lsfgAutoBranch) && (!installedRoute || onApplyOptiscaler)) {
        await switchVersion("lsfg3", enableLossless);
      }
      return;
    }
    if (current === "off" && (profile || makoProfile) && !installedRoute) {
      if (profile) await saveLsfg(null);
      if (makoProfile) await saveMako(null, false, consent);
      return;
    }
    if (!onApplyOptiscaler || optiscalerDisabled) return;
    const next = selectedActive ? "off" : current;
    if (gameRunning && next !== "off" && (profile || makoProfile)) {
      setMessage({ key: "up.engine.gameRunning" });
      return;
    }
    await transitionFrameGen([
      ...retireOther("opti", consent),
      { apply: () => onApplyOptiscaler(next === "off" ? "off" : "on", next === "off" ? null : next, consent), restore: () => onApplyOptiscaler(installedRoute ? "on" : "off", installedRoute, null) },
    ]);
    if (selectedActive) {
      setSelection("off");
      onOptiscaler("off", null);
    }
  }, !selectedActive && current !== "off");

  const action = lsfgNeedsRepair ? "up.repair" : selectedActive || current === "off" ? "up.deactivate" : installedRoute || profile || makoProfile ? "up.save" : "up.activate";
  const startEngine: 4 | 5 = isMako ? makoEngine : mako?.v5?.installed ? 5 : 4;
  const makoCanStart = !!mako?.supported && (startEngine === 5 || !!mako.dll) && mako.reason !== "mako_identity_ambiguous" && (!!makoProfile || !installedRoute || !!onApplyOptiscaler);
  const lsfgUnavailable = current === "lsfg" && !!status?.unavailable;
  const needBranch = current === "lsfg" && !!status && !status.arm && status.lossless && !status.dll;
  // Panel can switch the branch itself when Steam lets it; the manual instructions stay for when it cannot.
  const lsfgAutoBranch = needBranch && !status?.foreign && !!branch?.supported && branch.available && branch.selected !== "lsfg-vk";
  const foreignBackup = !!status?.foreign_backup || !!status?.pending_clear?.length;
  const showControls = !!mako || !!offer.own || !!installedRoute || offer.options.length > 0 || !!profile || !!status?.foreign || foreignBackup || needBranch || lsfgUnavailable;

  const optionLabel = (label: string, icon?: ReactNode) => (
    <span ref={showFrameGenIcon} style={{ display: "inline-flex", alignItems: "center", gap: theme.space.xs }}>
      <span aria-hidden style={{ display: "inline-flex", width: 16, flexShrink: 0 }}>{icon}</span>
      <span>{label}</span>
    </span>
  );
  const lossless4Option = lossless4Offered ? [{ value: "lsfg4" as Pick, label: optionLabel(LOSSLESS4, <GiPlasticDuck className="pdc-up-lossless-icon" size={16} />) }] : [];
  const makoOption = (value: "mako" | "mako5") => mako ? [{ value: value as Pick, label: optionLabel(makoNames[value], <GiSharkFin className="pdc-up-mako-icon" size={16} />) }] : [];
  // The four that run Mako or Lossless Scaling come first, newest of each family first: Panel switches Steam's
  // Lossless Scaling branch for whichever is picked, so the list itself is the explanation.
  const options: { value: Pick; label: ReactNode }[] = [
    { value: "off", label: optionLabel(t("up.fg.pick.off")) },
    ...makoOption("mako5"),
    ...lossless4Option,
    ...makoOption("mako"),
    ...(offer.options.includes("lsfg") ? [{ value: "lsfg" as Pick, label: optionLabel(lossless3Name, <GiPlasticDuck className="pdc-up-lossless-icon" size={16} />) }] : []),
    ...offer.options.filter((value) => value !== "lsfg").map((value) => ({ value: value as Pick, label:
      value === "optiscaler" || value === "game" ? optionLabel(t("up.fg.pick.optiscaler"), <LuLayers className="pdc-up-optiscaler-icon" size={16} />) :
      fgAddonRoute(value) ? optionLabel(t(`up.fg.pick.${value}`), <LuSparkles className="pdc-up-anr-icon" size={16} />) :
      optionLabel(t(`up.fg.pick.${value}`)),
    })),
  ];

  const restore = current === "lsfg" && foreignBackup && (
    <ListRow label={t("up.lsfg.restore")} busy={busy} onPress={() => void run(async () => {
      const consent = analyticsConsent();
      const restored = await restoreForeignLsfg();
      await clearLsfgLaunch(restored.cleared ?? [], consent);
      setStatus(restored);
    })} />
  );

  return (
    <>
      {showControls && <div style={{ display: "flex", flexDirection: "column", gap: theme.space.xs }}>
        <Label>{t("up.fg.title")}</Label>
        {options.length > 1 && (
          <div ref={picker}><PickerButton duo={duo} controlId={`${appid}:fg`} ready={status !== null}
            label={t("up.fg.title")}
            value={current}
            disabled={blocked}
            onChange={(pick) => void choose(pick)}
            options={options}
            badge={current === "optiscaler" ? <ExperimentalBadge>{t("up.fg.experimental")}</ExperimentalBadge>
              : fgAddonRoute(current) ? <ExperimentalBadge>{t("up.fg.beta")}</ExperimentalBadge>
              : isLossless4 ? <ExperimentalBadge>{t("up.fg.new")}</ExperimentalBadge> : undefined}
          /></div>
        )}
        {(isMako || isLossless4) && selectedActive && makoProfile && <MakoControls appid={appid} duo={duo} showHdr={!!mako?.display_hdr} lossless4={isLossless4}
          shadersSupported={!!mako?.supported && /^5\.(?:[5-9]|[1-9]\d+)\./.test(mako.v5?.version ?? "")}
          shaderInstallBlocked={gameRunning}
          profile={makoProfile} disabled={blocked} onChange={(next) => void run(() => saveMako(next, true))} />}
        {(isMako || isLossless4) && mako?.reason === "mako_identity_ambiguous" && <Notice icon={<LuTriangleAlert size={16} />}>{t("up.mako.identity")}</Notice>}
        {current === "mako" && !mako?.dll && <Notice icon={<LuTriangleAlert size={16} />}>{t("up.mako.requirement")}</Notice>}
        {(isMako || isLossless4) && mako && !mako.supported && <Notice icon={<LuTriangleAlert size={16} />}>{t("up.mako.unsupported")}</Notice>}
        {current === "lsfg" && profile && (
          <ListCard>
              <PickerButton
                duo={duo} controlId={`${appid}:multiplier`} showLabel label={t("up.lsfg.multiplier")}
                value={String(profile.multiplier)}
                disabled={blocked || lsfgNeedsRepair || !!status?.foreign}
                options={MULTIPLIERS.map((m) => ({ value: String(m), label: `×${m}` }))}
                onChange={(m) => void run(() => saveLsfg({ ...profile, multiplier: Number(m) as LsfgProfile["multiplier"] }))}
              />
              <PickerButton
                duo={duo} controlId={`${appid}:flow`} showLabel label={t("up.lsfg.flow")}
                value={flowMode(profile)}
                disabled={blocked || lsfgNeedsRepair || !!status?.foreign}
                options={FLOW_MODES.map((mode) => ({ value: mode, label: t(`up.lsfg.flow.${mode}`) }))}
                onChange={(mode) => void run(() => saveLsfg(mode === "manual"
                  ? { ...profile, flow_manual: true, flow_scale: profile.manual_scale ?? profile.flow_scale }
                  : { ...profile, flow_manual: false, flow_scale: FLOW_PRESETS[mode as Exclude<FlowMode, "manual">], manual_scale: flowMode(profile) === "manual" ? profile.flow_scale : profile.manual_scale }))}
              />
              {flowMode(profile) === "manual" && <>
                <FlowScale appid={appid} value={profile.flow_scale} disabled={blocked || lsfgNeedsRepair || !!status?.foreign}
                  onCommit={(flowScale) => void run(() => saveLsfg({ ...profile, flow_manual: true, flow_scale: flowScale, manual_scale: flowScale }))} />
                <Note>{t("up.lsfg.flowScaleHint")}</Note>
              </>}
            <ListRow label={t("up.lsfg.light")} caption={t("up.lsfg.lightHint")} on={profile.performance} disabled={blocked || lsfgNeedsRepair || !!status?.foreign}
              onPress={() => void run(() => saveLsfg({ ...profile, performance: !profile.performance }))} />
          </ListCard>
        )}
        {xemfg && <ListCard>
          <PickerButton duo={duo} controlId={`${appid}:xemfg`} showLabel label={t("up.lsfg.multiplier")}
            value={String(fgMultiplier)} disabled={blocked || optiscalerDisabled || gameRunning}
            options={([2, 3, 4] as const).map((value) => ({ value: String(value), label: `×${value}` }))}
            onChange={(value) => {
              const multiplier = Number(value) as 2 | 3 | 4;
              if (selectedActive && onApplyMultiplier) void run(() => onApplyMultiplier(multiplier));
              else onMultiplier?.(multiplier);
            }} />
          <Note>{t("up.fg.xemfg.arcOnly")}</Note>
        </ListCard>}
        {current === "off" && offer.own && !routes.skyrim && <Notice icon={<LuLayers size={16} />}>{t("up.fg.own", { name: t(`up.fg.own.${offer.own}`) })}</Notice>}
        {(current === "game" || current === "optiscaler") && recommendedRoutes && !recommendedRoutes[current] && <Notice icon={<LuTriangleAlert size={16} />} tone="warn">{t("up.fg.notRecommended")}</Notice>}
        {current === "game" && dlssBridge && <Notice icon={<LuLayers size={16} />}>{t("up.fg.hint.dlss")}</Notice>}
        {modFgNeedsInstall && <Note>{t("up.fg.skyrimNeedsInstall")}</Note>}
        {modFgGameRunning && <Note>{t("up.engine.gameRunning")}</Note>}
        {current === "optiscaler" && <Notice icon={<LuTriangleAlert size={16} />}>{t("up.fg.hint.opti")}</Notice>}
        {current === "anr" && <Notice icon={<LuSparkles size={16} />}>{t(installedRoute === "anr" ? "up.fg.hint.anrGame" : "up.fg.hint.anr")}</Notice>}
        {current === "helixsr-fg" && <Notice icon={<LuSparkles size={16} />}>{t(installedRoute === "helixsr-fg" ? "up.fg.hint.anrGame" : "up.fg.hint.helixsr-fg")}</Notice>}
        {current === "anr" && anrSettings.map((entry) => <Notice key={entry.setting} icon={<LuTriangleAlert size={16} />} tone="warn">{t("up.recipe.gameSetting", entry)}</Notice>)}
        {foreignNotice && (
          <>
            <MakoForeignNotice hdr={mako?.foreign_hdr} />
            {!isMako && !makoCanStart && <Notice icon={<LuTriangleAlert size={16} />}>{t(mako?.supported ? "up.mako.requirement" : "up.mako.unsupported")}</Notice>}
            {makoLeftover.clearable && <Row><ActionButton primary label={switching ? switchText(switching) : activating ? t("up.activating") : t("up.mako.usePanel")} busy={busy} disabled={disabled || gameRunning || !makoCanStart}
              onPress={() => void run(async () => {
                if (isLossless4) {
                  await enableLossless4(() => makoLeftover.clear());
                  focusFirstIn(picker.current);
                  return;
                }
                const consent = analyticsConsent();
                try { await ensureMako(startEngine); } catch { setMessage({ key: "up.engine.failed" }); return; }
                await makoLeftover.clear();
                await startMako(startEngine, consent);
                setSelection(startEngine === 5 ? "mako5" : "mako");
                focusFirstIn(picker.current);
              }, true)} /></Row>}
          </>
        )}
        {lsfgUnavailable && <Notice icon={<LuTriangleAlert size={16} />}>{t("up.lsfg.armNoLayer")}</Notice>}
        {current === "lsfg" && status?.foreign && (
          <>
            <Notice icon={<LuArrowLeftRight size={16} />}>{t("up.lsfg.foreign")}</Notice>
            {!status.foreign_backup && <Row><ActionButton label={t("up.lsfg.adopt")} busy={busy} disabled={disabled || !status.dll} onPress={() => void run(async () => { const adopted = await adoptForeignLsfg(); setStatus(adopted); })} /></Row>}
          </>
        )}
        {showUpdate && (
          <Row><ActionButton label={enginePhase === "updating" ? t("up.engine.downloading", { name: updateName }) : t("up.engine.update", { name: updateName })} busy={enginePhase === "updating"} disabled={disabled || busy || enginePhase !== null} onPress={() => void updateEngine()} /></Row>
        )}
        {(current !== "off" || !!profile || !!makoProfile || !!installedRoute) && !(current === "lsfg" && status?.foreign) && !((isMako || isLossless4) && !makoProfile && makoLeftover.leftover) && (
          <ActionButton
            label={switching ? switchText(switching) : enginePhase && !(showUpdate && enginePhase === "updating") ? t(`up.engine.${enginePhase}`) : activating ? t("up.activating") : t(action, { name: isMako || isLossless4 ? makoNames[current] : current === "off" && makoPick ? makoNames[makoPick] : current === "lsfg" || (current === "off" && profile) ? lossless3Name : t(`up.fg.pick.${current === "off" ? installedRoute ?? "optiscaler" : current}`) })}
            busy={busy || (enginePhase !== null && !(showUpdate && enginePhase === "updating"))}
            disabled={disabled || enginePhase !== null || modFgNeedsInstall || modFgGameRunning || (isLossless4 ? (!selectedActive && (!mako?.supported || mako.reason === "mako_identity_ambiguous" || (!makoProfile && !!installedRoute && !onApplyOptiscaler))) : isMako ? (!selectedActive && (!mako?.supported || (makoEngine === 4 && !mako.dll) || mako.reason === "mako_identity_ambiguous" || (!makoProfile && !!installedRoute && !onApplyOptiscaler))) : current === "lsfg" ? (lsfgUnavailable || !profile && ((!status?.dll && !lsfgAutoBranch) || (!!installedRoute && !onApplyOptiscaler))) : !(current === "off" && (profile || makoProfile) && !installedRoute) && (!onApplyOptiscaler || optiscalerDisabled))}
            onPress={() => void applySelection()}
          />
        )}
        {current === "lsfg" && !lsfgAutoBranch && !status?.arm && branch?.supported && branch.available && branch.selected !== null && branch.selected !== "lsfg-vk" && (
          <ActionButton label={t("up.lsfg.switchBranch")} busy={busy} disabled={disabled} onPress={() => void run(async () => {
            const next = await switchLosslessBranch(15000, branchAbort.current?.signal);
            setBranch(next);
            setMessage({ key: "up.lsfg.branchChanged" });
          })} />
        )}
        {!lsfgAutoBranch && (needBranch || (current === "lsfg" && !status?.arm && branch?.selected !== null && branch?.selected !== undefined && branch.selected !== "lsfg-vk")) && <Notice icon={<LuTriangleAlert size={16} />}>{t(branch?.selected === "lsfg-vk" ? "up.lsfg.branchWaiting" : "up.lsfg.needBranch")}</Notice>}
        {message && <span style={{ fontSize: theme.font.caption, color: theme.color.warn }}>{t(message.key, message.params)}</span>}
      </div>}
      {renderAdvanced?.(restore)}
    </>
  );
};

async function clearLsfgLaunch(appids: string[], consent: Consent) {
  let failed = false;
  for (const id of appids) {
    const live = Number(id);
    try {
      const result = await applyManagedLaunch(id, live, "lsfg", {}, { isNonSteam: live > 0x7fffffff, consent, restoring: true });
      if (!result.ok || result.pending || !await confirmLsfgClear(id)) failed = true;
    } catch {
      failed = true;
    }
  }
  if (failed) throw new Error("launch_failed");
}
