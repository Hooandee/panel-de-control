import { useCallback, useEffect, useRef, useState } from "react";
import {
  CpuState,
  TdpScope,
  getCpuState,
  setActiveCores,
  setCpuBoost,
  setCpuFrequency,
  setCpuFrequencyAuto,
  setSmt,
} from "../api";
import { useRunningGame } from "../tdp/useRunningGame";
import { holdPowerTab, subscribePowerTabsChanged, usePowerTarget } from "../power/powerTarget";
import { inTab, readInTab } from "../power/tabsApi";
import { useDelayedWrites } from "../power/delayedWrites";
import { scopeFor } from "../scope";

const POLL_MS = 3000; // topology/freq change rarely

export interface CpuController {
  state: CpuState | null;
  setSmt: (enabled: boolean) => void;
  setBoost: (enabled: boolean) => void;
  setCores: (count: number) => void;
  setFrequencyManual: (manual: boolean) => void;
  setFrequency: (minimumKhz: number, maximumKhz: number) => void;
}

/**
 * Polls get_cpu_state() every ~3 s while mounted. SMT/boost setters are optimistic
 * (flip the toggle immediately) with a pending guard so an in-flight write isn't
 * clobbered by a poll landing mid-flight. Never throws.
 */
export function useCpu(): CpuController {
  const game = useRunningGame();
  const [state, setState] = useState<CpuState | null>(null);
  const pending = useRef(false);
  const requestEpoch = useRef(0);
  const appid = game?.appid;
  const { tab, scope: chosen } = usePowerTarget();
  const scope: TdpScope = chosen ?? scopeFor(appid, state?.follows_global);
  const read = useCallback(() => readInTab(tab, "cpu", chosen ?? "game", getCpuState), [tab, chosen]);

  const writes = useDelayedWrites(appid, `${tab}:${scope}`, "cpu");

  useEffect(() => {
    let alive = true;
    ++requestEpoch.current;
    pending.current = false;
    const tick = () => {
      const epoch = requestEpoch.current;
      read()
        .then((s) => {
          if (
            alive
            && epoch === requestEpoch.current
            && !pending.current
            && !writes.pending
          ) setState(s);
        })
        .catch(() => {
          /* keep last values */
        });
    };
    tick();
    const poll = setInterval(tick, POLL_MS);
    const unsubscribe = subscribePowerTabsChanged(tick);
    return () => {
      alive = false;
      clearInterval(poll);
      unsubscribe();
    };
  }, [appid, read, writes]);

  const target = scope === "game" ? (appid ?? null) : null;

  const apply = useCallback(
    (optimistic: (s: CpuState) => CpuState, rpc: () => Promise<CpuState>) => {
      holdPowerTab();
      setState((prev) => (prev ? optimistic(prev) : prev));
      const epoch = ++requestEpoch.current;
      pending.current = true;
      rpc()
        .then((s) => {
          if (epoch === requestEpoch.current) setState(s);
        })
        .catch(() => read().then((next) => {
          if (epoch === requestEpoch.current) setState(next);
        }).catch(() => {}))
        .finally(() => {
          if (epoch === requestEpoch.current) pending.current = false;
        });
    },
    [read],
  );

  const doSmt = useCallback(
    (enabled: boolean) =>
      apply((s) => ({ ...s, smt: { ...s.smt, enabled } }), () => inTab(tab, "set_smt", setSmt)(enabled, scope, target, appid ?? null)),
    [appid, apply, scope, tab, target],
  );
  const doBoost = useCallback(
    (enabled: boolean) =>
      apply((s) => ({ ...s, boost: { ...s.boost, enabled } }), () => inTab(tab, "set_cpu_boost", setCpuBoost)(enabled, scope, target, appid ?? null)),
    [appid, apply, scope, tab, target],
  );
  const doCores = useCallback(
    (count: number) =>
      apply((s) => ({ ...s, active_cores: count }), () => inTab(tab, "set_active_cores", setActiveCores)(count, scope, target, appid ?? null)),
    [appid, apply, scope, tab, target],
  );

  const doFrequency = useCallback(
    (minimumKhz: number, maximumKhz: number) => {
      holdPowerTab();
      setState((previous) => previous ? {
        ...previous,
        frequency: {
          ...previous.frequency,
          manual: true,
          requested_min_khz: minimumKhz,
          requested_max_khz: maximumKhz,
          status: "configured",
        },
      } : previous);
      writes.schedule("frequency", () => {
        const epoch = ++requestEpoch.current;
        pending.current = true;
        inTab(tab, "set_cpu_frequency", setCpuFrequency)(minimumKhz, maximumKhz, scope, target, appid ?? null)
          .then((next) => {
            if (epoch === requestEpoch.current) setState(next);
          })
          .catch(() => read().then((next) => {
            if (epoch === requestEpoch.current) setState(next);
          }).catch(() => {}))
          .finally(() => {
            if (epoch === requestEpoch.current) pending.current = false;
          });
      });
    },
    [appid, writes, read, scope, tab, target],
  );

  const doFrequencyManual = useCallback(
    (manual: boolean) => {
      writes.cancel();
      if (!manual) {
        apply(
          (s) => ({ ...s, frequency: { ...s.frequency, manual: false, status: "automatic" } }),
          () => inTab(tab, "set_cpu_frequency_auto", setCpuFrequencyAuto)(scope, target, appid ?? null),
        );
        return;
      }
      const frequency = state?.frequency;
      const minimum = frequency?.requested_min_khz ?? frequency?.applied_min_khz ?? frequency?.range_min_khz;
      const maximum = frequency?.requested_max_khz ?? frequency?.applied_max_khz ?? frequency?.range_max_khz;
      if (minimum !== null && minimum !== undefined && maximum !== null && maximum !== undefined) {
        apply(
          (s) => ({ ...s, frequency: { ...s.frequency, manual: true, status: "configured" } }),
          () => inTab(tab, "set_cpu_frequency", setCpuFrequency)(minimum, maximum, scope, target, appid ?? null),
        );
      }
    },
    [appid, apply, writes, scope, state?.frequency, tab, target],
  );

  return {
    state,
    setSmt: doSmt,
    setBoost: doBoost,
    setCores: doCores,
    setFrequencyManual: doFrequencyManual,
    setFrequency: doFrequency,
  };
}
