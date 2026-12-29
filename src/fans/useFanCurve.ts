import { useCallback, useEffect, useRef, useState } from "react";
import {
  getFanCurveState,
  setFanPreset,
  setFanCurvePoints,
  setFanCurveAuto,
  setFanSplit,
  setFanAdaptive,
  setFanAdaptiveBias,
  setFanExperimental,
  resetFanControl,
  FanCurveState,
  FanScope,
  FanPreset,
  SplitFanKey,
} from "../api";
import { useRunningGame } from "../tdp/useRunningGame";
import { holdPowerTab, subscribePowerTabsChanged, usePowerTarget } from "../power/powerTarget";
import { inTab, readInTab } from "../power/tabsApi";
import { useDelayedWrites } from "../power/delayedWrites";
import { scopeFor } from "../scope";
import { useMountedRef } from "../hooks/useMountedRef";
import { Point } from "./curve";

export interface FanCurveControl {
  state: FanCurveState | null;
  game: ReturnType<typeof useRunningGame>;
  saved: boolean;
  refresh: () => void;
  onPreset: (preset: FanPreset) => void;
  onCustomMode: () => void;
  onAdaptive: () => void;
  onAdaptiveBias: (bias: number) => void;
  onCurve: (points: Point[]) => void;
  onSplit: (split: boolean) => void;
  onChannelCurve: (channel: SplitFanKey, points: Point[]) => void;
  onExperimental: (enabled: boolean) => void;
  onReset: () => Promise<boolean>;
}

const BALANCED = "balanced";

/** Points currently shown for a state: the stored curve, else the balanced
 *  preset as a sensible starting shape. */
export function shownPoints(s: FanCurveState | null): Point[] | null {
  if (!s) return null;
  if (s.points) return s.points as Point[];
  return (s.presets.find((p) => p.id === BALANCED)?.points as Point[]) ?? null;
}

/**
 * Owns the fan-curve state (preset/points), the global/per-game scope, and the
 * debounced commit when dragging the curve. Mirrors PotenciaSection's pattern:
 * optimistic local update on drag, RPC commit after 200 ms; preset/auto are
 * discrete (no optimism — the returned state is the source of truth).
 */
export function useFanCurve(): FanCurveControl {
  const game = useRunningGame();
  const [state, setState] = useState<FanCurveState | null>(null);
  const [saved, setSaved] = useState(false);
  const savedTimer = useRef<ReturnType<typeof setTimeout> | null>(null);
  const writeGen = useRef(0);

  // Don't apply a late RPC response after the section/modal unmounts.
  const alive = useMountedRef();
  const { tab, scope: chosen } = usePowerTarget();
  // An answer that arrives after switching tabs belongs to the one before.
  const view = useRef("");
  const appid = game?.appid;
  const shown = `${appid}:${tab}:${chosen}`;
  view.current = shown;
  const setStateSafe = useCallback((s: FanCurveState) => {
    if (alive.current && view.current === shown) setState(s);
  }, [alive, shown]);

  const refresh = useCallback(() => {
    readInTab(tab, "fan", chosen ?? "game", getFanCurveState).then(setStateSafe).catch(() => {});
  }, [setStateSafe, tab, chosen]);
  useEffect(() => subscribePowerTabsChanged(refresh), [refresh]);

  // Flash a transient "Guardado" confirmation after a successful custom commit.
  const flashSaved = useCallback(() => {
    setSaved(true);
    if (savedTimer.current) clearTimeout(savedTimer.current);
    savedTimer.current = setTimeout(() => setSaved(false), 1500);
  }, []);

  // Declared before the reads below, so an edit still waiting goes out first.
  const scope: FanScope = chosen ?? scopeFor(appid, state?.follows_global);
  const writes = useDelayedWrites(appid, `${tab}:${scope}`, "fan");
  useEffect(() => {
    refresh();
  }, [appid, refresh]);

  useEffect(() => () => {
    if (savedTimer.current) clearTimeout(savedTimer.current);
  }, []);

  // Resolve which profile a write targets: the running game's id when in game
  // scope, else null (global).
  const resolveTarget = useCallback((): { appid: string | null; scope: FanScope } => {
    const targetAppid = scope === "game" && game ? game.appid : null;
    holdPowerTab();
    return { appid: targetAppid, scope: targetAppid ? "game" : "global" };
  }, [scope, game]);

  const onAdaptive = useCallback(() => {
    const { appid: targetAppid, scope: targetScope } = resolveTarget();
    inTab(tab, "set_fan_adaptive", setFanAdaptive)(targetScope, targetAppid).then(setStateSafe).catch(() => {});
  }, [resolveTarget, setStateSafe, tab]);

  const onPreset = useCallback(
    (preset: FanPreset) => {
      const { appid: targetAppid, scope: targetScope } = resolveTarget();
      if (preset === "auto") {
        inTab(tab, "set_fan_auto", setFanCurveAuto)(targetScope, targetAppid).then(setStateSafe).catch(() => {});
        return;
      }
      if (preset === "adaptive") {
        onAdaptive();
        return;
      }
      inTab(tab, "set_fan_preset", setFanPreset)(preset, targetScope, targetAppid).then(setStateSafe).catch(() => {});
    },
    [resolveTarget, onAdaptive, setStateSafe, tab],
  );

  // The silence↔cool dial in adaptive mode: optimistic local bias, debounced commit
  // (mirrors onCurve). The RPC drives the biased learned curve to the hardware.
  const onAdaptiveBias = useCallback(
    (bias: number) => {
      const { appid: targetAppid, scope: targetScope } = resolveTarget();
      setState((cur) => (cur ? { ...cur, preset: "adaptive", bias } : cur)); // optimistic
      writes.schedule("curve", () => {
        inTab(tab, "set_fan_adaptive_bias", setFanAdaptiveBias)(bias, targetScope, targetAppid).then(setStateSafe).catch(() => {});
      });
    },
    [resolveTarget, setStateSafe, tab, writes],
  );

  const onCustomMode = useCallback(() => {
    if (state?.preset === "custom") return; // already editing
    if (state?.split) {
      // Per-channel: each fan resumes ITS last manual curve (else the one it shows).
      const { appid: targetAppid, scope: targetScope } = resolveTarget();
      const seeds = (["cpu", "gpu"] as SplitFanKey[]).map((key) => ({
        key,
        points: (state.custom_points_by_channel?.[key]
          ?? state.channels?.find((c) => c.key === key)?.points
          ?? shownPoints(state)) as Point[] | null,
      }));
      if (seeds.some((seed) => !seed.points)) return;
      setState((cur) => (cur ? { ...cur, preset: "custom" } : cur));
      seeds
        .reduce(
          (chain, seed) => chain.then(() => inTab(tab, "set_fan_curve_points", setFanCurvePoints)(seed.points as Point[], targetScope, targetAppid, seed.key)),
          Promise.resolve(null as FanCurveState | null),
        )
        .then((next) => { if (next && alive.current) setStateSafe(next); })
        .catch(() => {});
      return;
    }
    const seed = state?.custom_points ?? shownPoints(state);
    if (!seed) return;
    const { appid: targetAppid, scope: targetScope } = resolveTarget();
    setState((cur) => (cur ? { ...cur, preset: "custom", points: seed } : cur));
    inTab(tab, "set_fan_curve_points", setFanCurvePoints)(seed, targetScope, targetAppid)
      .then((next) => {
        if (!alive.current) return;
        setStateSafe(next);
        flashSaved();
      })
      .catch(() => {});
  }, [state, resolveTarget, flashSaved, setStateSafe, tab]);

  const onCurve = useCallback(
    (points: Point[]) => {
      const { appid: targetAppid, scope: targetScope } = resolveTarget();
      setState((cur) => (cur ? { ...cur, preset: "custom", points } : cur)); // optimistic
      writes.schedule("curve", () => {
        const gen = ++writeGen.current;
        inTab(tab, "set_fan_curve_points", setFanCurvePoints)(points, targetScope, targetAppid)
          .then((next) => {
            if (!alive.current || gen !== writeGen.current) return;
            setStateSafe(next);
            flashSaved();
          })
          .catch(() => {});
      });
    },
    [resolveTarget, flashSaved, setStateSafe, tab, writes],
  );

  // Joined <-> per-channel. The returned state is the source of truth (the backend seeds
  // both channels from the current curve), so no optimism.
  const onSplit = useCallback(
    (split: boolean) => {
      const { appid: targetAppid, scope: targetScope } = resolveTarget();
      inTab(tab, "set_fan_split", setFanSplit)(split, targetScope, targetAppid).then(setStateSafe).catch(() => {});
    },
    [resolveTarget, setStateSafe, tab],
  );

  const onChannelCurve = useCallback(
    (channel: SplitFanKey, points: Point[]) => {
      const { appid: targetAppid, scope: targetScope } = resolveTarget();
      setState((cur) => (cur ? {
        ...cur,
        preset: "custom",
        channels: cur.channels?.map((c) => (c.key === channel ? { ...c, preset: "custom", points } : c)),
      } as FanCurveState : cur)); // optimistic
      writes.schedule(channel, () => {
        const gen = ++writeGen.current;
        inTab(tab, "set_fan_curve_points", setFanCurvePoints)(points, targetScope, targetAppid, channel)
          .then((next) => {
            if (!alive.current || gen !== writeGen.current) return;
            setStateSafe(next);
            flashSaved();
          })
          .catch(() => {});
      });
    },
    [resolveTarget, flashSaved, setStateSafe, tab, writes],
  );

  // Opt in/out of experimental EC fan control (Legion Go S). The returned state is
  // the source of truth (backend swaps the fan backend), so no optimism.
  const onExperimental = useCallback((enabled: boolean) => {
    setFanExperimental(enabled).then(setStateSafe).catch(() => {});
  }, [setStateSafe]);

  const onReset = useCallback(
    () =>
      resetFanControl()
        .then((next) => {
          setStateSafe(next);
          return next.reset_ok ?? false;
        })
        .catch(() => false),
    [setStateSafe],
  );

  return { state, game, saved, refresh, onPreset, onCustomMode, onAdaptive, onAdaptiveBias, onCurve, onSplit, onChannelCurve, onExperimental, onReset };
}
