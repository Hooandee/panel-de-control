import { useCallback, useEffect, useRef, useState, type SetStateAction } from "react";
import {
  getTdpState, setTdpWatts, setGpuLevel, setTdpLevels, setTdpBoostMode, setTdpFirmwareMode,
  getPowerDraw, setAutoTdp, setSeenAutotdpNotice,
  setLowBatteryTdpHold, getPowerPresets, applyPowerPreset, setAutoTdpConfig,
  GamePowerOwnerState, TdpState, TdpScope, PowerDraw, BoostMode, PowerPresetState, AutoTdpConfig,
} from "../api";
import { subscribePowerOwnershipChanged } from "./powerOwnershipInvalidation";
import { subscribeSteamTdpAdopted } from "./steamTdpAdoption";
import { PresetItem } from "./powerPresets";
import { openAutoTdpNoticeModal } from "../components/AutoTdpNoticeModal";
import { useRunningGame } from "./useRunningGame";
import { isLevelUnit } from "./unit";
import { notifyLearningStatusChanged } from "../learning/statusInvalidation";
import { effectiveAutoRange } from "./autoView";
import { sliderWrite } from "./sliderWrite";
import { holdPowerTab, subscribePowerTabsChanged, usePowerTarget } from "../power/powerTarget";
import { onPowerReset } from "../power/delayedWrites";
import { inTab, type PowerTabId, readInTab } from "../power/tabsApi";

import { useGamePowerChangeGuard } from "./confirmGamePowerChange";

const RECOVERY_RETRY_DELAYS_MS = [2000, 4000, 8000] as const;

interface AutoDraft {
  context: string | null;
  config: AutoTdpConfig;
  timer: ReturnType<typeof setTimeout> | null;
  send?: () => void;
  confirmed: boolean;
}

type AutoDrafts = Partial<Record<TdpScope, AutoDraft>>;

function confirmedAutoDrafts(drafts: AutoDrafts): AutoDrafts {
  return {
    global: drafts.global?.confirmed ? drafts.global : undefined,
    game: drafts.game?.confirmed ? drafts.game : undefined,
  };
}

const editKey = (tab: PowerTabId | null, context: string | null, scope: TdpScope) => `${tab}:${context}:${scope}`;

export interface TdpControl {
  tdp: TdpState | null;
  tdpSettled: boolean;
  power: PowerDraw | null;
  scope: TdpScope;
  game: ReturnType<typeof useRunningGame>;
  refresh: () => void;
  onScope: (s: TdpScope) => void;
  onWatts: (w: number) => void;
  onGpuLevel: (level: number | null) => void;
  onSetLevels: (off2: number, off3: number) => void;
  onSetMode: (mode: BoostMode) => void;
  onAutoTdpToggle: (enabled: boolean) => void;
  onAutoTargetFps: (fps: number) => void;
  onAutoInitialTdp: (watts: number) => void;
  onAutoMinTdp: (watts: number) => void;
  onAutoMaxTdp: (watts: number) => void;
  onFirmwareMode: (mode: string) => void;
  onLowBatteryHold: (enabled: boolean) => void;
  onApplySuggestion: (w: number) => void;
  // Custom power-preset library (order/hidden/custom); built-in watts come from `tdp`.
  presets: PowerPresetState | null;
  refreshPresets: () => void;
  onApplyPreset: (item: PresetItem) => void;
}

function levelsAtWatts(levels: TdpState["levels"], watts: number, mode: BoostMode): TdpState["levels"] {
  if (mode === "estable") return { pl1: watts, pl2: watts, pl3: watts };
  if (mode === "auto") {
    return { pl1: watts, pl2: Math.round(watts * 1.2), pl3: Math.round(watts * 1.4) };
  }
  const off2 = Math.max(0, levels.pl2 - levels.pl1);
  const off3 = Math.max(0, levels.pl3 - levels.pl2);
  return { pl1: watts, pl2: watts + off2, pl3: watts + off2 + off3 };
}

export function useTdp(): TdpControl {
  const game = useRunningGame();
  const appid = game?.appid;
  const target = usePowerTarget();
  const { tab } = target;
  const tabNow = useRef(tab);
  tabNow.current = tab;
  // The state carries both what the game uses and everyone's, so it is read the same for either.
  const readState = useCallback(() => readInTab(tabNow.current, "tdp", "game", getTdpState), []);
  const [tdp, setTdpState] = useState<TdpState | null>(null);
  const [tdpSettled, setTdpSettled] = useState(false);
  const [power, setPower] = useState<PowerDraw | null>(null);
  const [presets, setPresets] = useState<PowerPresetState | null>(null);
  const [slider] = useState(sliderWrite);
  const commitTimerGpu = useRef<ReturnType<typeof setTimeout> | null>(null);
  const commitGpu = useRef<() => void>(() => {});
  const gpuScope = useRef<TdpScope>("global");
  const autoDrafts = useRef<AutoDrafts>({});
  const latestOwner = useRef<GamePowerOwnerState | undefined>(undefined);
  const ownershipRefreshEpoch = useRef(0);
  const editEpoch = useRef(0);
  const setTdp = useCallback((update: SetStateAction<TdpState | null>) => {
    setTdpState((current) => {
      const next = typeof update === "function" ? update(current) : update;
      const owner = latestOwner.current;
      const incoming = next?.game_power_owner;
      if (owner && incoming?.context_appid === owner.context_appid && incoming.revision < owner.revision) {
        return { ...next!, game_power_owner: owner };
      }
      if (incoming) latestOwner.current = incoming;
      return next;
    });
  }, []);
  const followEpoch = useRef(0);
  const reconcileAutoState = useCallback((next: TdpState, confirmed: AutoDrafts): TdpState => {
    const owner = latestOwner.current;
    let updated = owner && next.game_power_owner?.context_appid === owner.context_appid
      && next.game_power_owner.revision < owner.revision ? { ...next, game_power_owner: owner } : next;
    for (const sc of ["global", "game"] as const) {
      if (sc === "game" && next.follows_global) continue;
      const draft = autoDrafts.current[sc];
      if (!draft) continue;
      if (draft === confirmed[sc]) {
        const field = sc === "global" ? "global_auto_config" : "auto_config";
        autoDrafts.current[sc] = { ...draft, config: next[field] };
      } else {
        const field = sc === "global" ? "global_auto_config" : "auto_config";
        updated = { ...updated, [field]: { ...draft.config, enabled: next[field].enabled } };
      }
    }
    return updated.follows_global
      ? { ...updated, auto_config: updated.global_auto_config }
      : updated;
  }, []);

  const closed = useRef(false);
  const refresh = useCallback(() => {
    if (closed.current) return;
    const intent = editEpoch.current;
    const confirmed = confirmedAutoDrafts(autoDrafts.current);
    const epoch = followEpoch.current;
    const ownershipEpoch = ownershipRefreshEpoch.current;
    readState().then((next) => {
      if (epoch !== followEpoch.current || ownershipEpoch !== ownershipRefreshEpoch.current) return;
      if (intent !== editEpoch.current) {
        // An edit outdated this answer. A pending slider edit refreshes on its own when it lands.
        if (!slider.busy && !commitTimerGpu.current) refresh();
        return;
      }
      setTdp(reconcileAutoState(next, confirmed));
      setTdpSettled(true);
    }).catch(() => setTdpSettled(true));
  }, [reconcileAutoState]);

  const acceptSnapshot = useCallback(() => {
    const intent = editEpoch.current;
    const epoch = followEpoch.current;
    return (next: TdpState) => {
      if (epoch !== followEpoch.current || slider.busy || commitTimerGpu.current) return;
      if (intent === editEpoch.current) setTdp(next);
      else refresh();
    };
  }, [slider, setTdp, refresh]);

  const refreshPresets = useCallback(() => {
    getPowerPresets().then(setPresets).catch(() => {});
  }, []);
  useEffect(() => {
    refreshPresets();
  }, [refreshPresets]);
  useEffect(() => {
    if (!tdp?.recovery_pending) return;
    let cancelled = false;
    let attempts = 0;
    let timer: ReturnType<typeof setTimeout> | null = null;
    const retry = () => {
      const delay = RECOVERY_RETRY_DELAYS_MS[attempts];
      if (delay === undefined) return;
      timer = setTimeout(() => {
        attempts += 1;
        const accept = acceptSnapshot();
        readState()
          .then((next) => {
            if (cancelled) return;
            accept(next);
            if (next.recovery_pending) retry();
          })
          .catch(() => {
            if (!cancelled) retry();
          });
      }, delay);
    };
    retry();
    return () => {
      cancelled = true;
      if (timer) clearTimeout(timer);
    };
  }, [tdp?.recovery_pending, appid, acceptSnapshot]);

  // Re-fetch TDP on a charger flip so the ceiling (battery vs charger) updates.
  const lastAc = useRef<boolean | null>(null);
  useEffect(() => {
    let active = true;
    setPower(null);
    const tick = () =>
      getPowerDraw()
        .then((p) => {
          if (!active) return;
          setPower(p);
          setTdp((current) =>
            current ? { ...current, ownership: p.ownership } : current
          );
          if (lastAc.current !== null && lastAc.current !== p.on_ac) refresh();
          lastAc.current = p.on_ac;
        })
        .catch(() => {});
    tick();
    const id = setInterval(tick, 1000);
    return () => {
      active = false;
      clearInterval(id);
    };
  }, [refresh, appid]);

  useEffect(() => {
    let alive = true;
    const unsubscribe = subscribePowerOwnershipChanged((owner) => {
      if (owner.context_appid !== (appid ?? null) || (latestOwner.current?.context_appid === owner.context_appid
        && latestOwner.current.revision > owner.revision)) return;
      latestOwner.current = owner;
      const ownershipEpoch = ++ownershipRefreshEpoch.current;
      const intentEpoch = editEpoch.current;
      setTdp((current) => current ? { ...current, game_power_owner: owner } : current);
      const epoch = followEpoch.current;
      const pendingEdit = slider.busy || !!commitTimerGpu.current
        || Object.values(autoDrafts.current).some((draft) => !draft.confirmed);
      readState().then((next) => {
        if (!alive || epoch !== followEpoch.current || ownershipEpoch !== ownershipRefreshEpoch.current
          || next.game_power_owner?.context_appid !== owner.context_appid
          || next.game_power_owner.revision < owner.revision
          || (latestOwner.current?.context_appid === owner.context_appid
            && latestOwner.current.revision > next.game_power_owner.revision)) return;
        setTdp((current) => !pendingEdit && editEpoch.current === intentEpoch ? next : current ? {
          ...current, game_power_owner: next.game_power_owner,
          steam_readback_available: next.steam_readback_available,
        } : current);
      }).catch(() => {});
    });
    return () => { alive = false; unsubscribe(); };
  }, [appid]);
  useEffect(() => {
    slider.flush();
    refresh();
  }, [appid, refresh]);
  /** Whatever still waits goes out now, to where it was meant. */
  const sendWaiting = useCallback(() => {
    slider.send();
    if (commitTimerGpu.current) {
      clearTimeout(commitTimerGpu.current);
      commitGpu.current();
    }
    for (const draft of Object.values(autoDrafts.current)) {
      if (!draft.timer) continue;
      clearTimeout(draft.timer);
      draft.send?.();
    }
    autoDrafts.current = {};
    followEpoch.current += 1;
  }, [slider]);
  const lastTab = useRef(tab);
  useEffect(() => {
    if (lastTab.current === tab) return;
    lastTab.current = tab;
    sendWaiting();
    refresh();
  }, [tab, sendWaiting, refresh]);
  useEffect(() => onPowerReset("tdp", (sc) => {
    slider.cancel(editKey(tab, appid ?? null, sc));
    if (commitTimerGpu.current && gpuScope.current === sc) {
      clearTimeout(commitTimerGpu.current);
      commitTimerGpu.current = null;
    }
    const draft = autoDrafts.current[sc];
    if (draft?.timer) clearTimeout(draft.timer);
    delete autoDrafts.current[sc];
  }), [slider, tab, appid]);
  // Before the clean-up of the game below: closing the menu right after a change does not undo it.
  useEffect(() => {
    closed.current = false;
    return () => { closed.current = true; sendWaiting(); };
  }, [sendWaiting]);
  useEffect(() => subscribePowerTabsChanged(refresh), [refresh]);
  useEffect(() => subscribeSteamTdpAdopted(refresh), [refresh]);
  useEffect(() => () => {
    if (commitTimerGpu.current) clearTimeout(commitTimerGpu.current);
    for (const draft of Object.values(autoDrafts.current)) {
      if (draft.timer) clearTimeout(draft.timer);
    }
    commitTimerGpu.current = null;
    autoDrafts.current = {};
    followEpoch.current += 1;
  }, [appid]);

  const initialScope: TdpScope = appid && tdp?.appid === appid && !tdp.follows_global
    ? "game" : "global";
  const scope = target.scope ?? initialScope;
  const setScope = target.onScope;
  const onScope = useCallback((next: TdpScope) => {
    if (next === "global" && tdp && !tdp.follows_global && !autoDrafts.current.game) {
      autoDrafts.current.game = { context: appid ?? null, config: tdp.auto_config, timer: null, confirmed: true };
    }
    if (next !== scope && commitTimerGpu.current) {
      clearTimeout(commitTimerGpu.current);
      commitGpu.current();
    }
    setScope(next);
  }, [appid, scope, tdp, setScope]);

  const resolveTarget = useCallback((): {
    target: string | null;
    sc: TdpScope;
    context: string | null;
  } => {
    const target = scope === "game" && game ? game.appid : null;
    holdPowerTab();
    return {
      target,
      sc: target ? "game" : "global",
      context: game?.appid ?? null,
    };
  }, [scope, game]);

  const onWatts = useCallback(
    (w: number) => {
      const { target, sc, context } = resolveTarget();
      setTdp((cur) => {
        if (!cur) return cur;
        if (sc === "global") {
          const levels = cur.global_requested_levels ?? cur.global_levels;
          return {
            ...cur,
            global_watts: w,
            global_requested_levels: levelsAtWatts(levels, w, cur.global_boost_mode),
          };
        }
        const levels = cur.requested_levels ?? cur.levels;
        return {
          ...cur,
          watts: w,
          requested_levels: levelsAtWatts(levels, w, cur.boost_mode),
        };
      });
      slider.schedule(editKey(tab, context, sc), "watts", () => inTab(tab, "set_tdp_watts", setTdpWatts)(w, sc, target, context), refresh);
    },
    [resolveTarget, refresh, tab],
  );

  const onGpuLevel = useCallback(
    (level: number | null) => {
      const { target, sc, context } = resolveTarget();
      setTdp((cur) => {
        if (!cur) return cur;
        return sc === "global" ? { ...cur, global_gpu_level: level } : { ...cur, gpu_level: level };
      });
      if (commitTimerGpu.current) clearTimeout(commitTimerGpu.current);
      const commit = () => {
        commitTimerGpu.current = null;
        inTab(tab, "set_gpu_level", setGpuLevel)(level, sc, target, context).then(refresh, refresh);
      };
      commitGpu.current = commit;
      gpuScope.current = sc;
      if (level === null) commit();
      else commitTimerGpu.current = setTimeout(commit, 200);
    },
    [resolveTarget, refresh, tab],
  );

  const onSetLevels = useCallback(
    (off2: number, off3: number) => {
      const { target, sc, context } = resolveTarget();
      setTdp((cur) => {
        if (!cur) return cur;
        const base = sc === "global"
          ? (cur.global_requested_levels ?? cur.global_levels)
          : (cur.requested_levels ?? cur.levels);
        const nl = { pl1: base.pl1, pl2: base.pl1 + off2, pl3: base.pl1 + off2 + off3 };
        return sc === "global"
          ? { ...cur, global_requested_levels: nl, global_boost_mode: "custom" }
          : { ...cur, requested_levels: nl, boost_mode: "custom" };
      });
      slider.schedule(editKey(tab, context, sc), "levels", () => inTab(tab, "set_tdp_levels", setTdpLevels)(off2, off3, sc, target, context), refresh);
    },
    [resolveTarget, refresh, tab],
  );

  const onSetMode = useCallback((mode: BoostMode) => {
    const { target, sc, context } = resolveTarget();
    if (mode !== "custom") slider.cancel(editKey(tab, context, sc), "levels");
    inTab(tab, "set_tdp_boost_mode", setTdpBoostMode)(mode, sc, target, context).then(acceptSnapshot()).catch(() => {});
  }, [resolveTarget, tab]);

  const onAutoTdp = useCallback(
    (enabled: boolean) => {
      const { target, sc, context } = resolveTarget();
      inTab(tab, "set_auto_tdp", setAutoTdp)(enabled, sc, target, context)
        .then(() => {
          notifyLearningStatusChanged();
          refresh();
        })
        .catch(() => {});
    },
    [resolveTarget, refresh, tab],
  );

  // First enable is gated behind the one-time notice; disabling isn't.
  const onAutoTdpToggle = useCallback(
    (enabled: boolean) => {
      if (enabled && tdp && !tdp.seen_autotdp_notice) {
        openAutoTdpNoticeModal({
          onConfirm: () => {
            setSeenAutotdpNotice(true).then(() => refresh()).catch(() => {});
            onAutoTdp(true);
          },
          onCancel: () => {},
          levels: isLevelUnit(tdp.unit),
        });
        return;
      }
      onAutoTdp(enabled);
    },
    [tdp, onAutoTdp, refresh],
  );

  const onAutoConfig = useCallback((next: {
    target_fps?: number;
    initial_tdp?: number;
    min_tdp?: number;
    max_tdp?: number;
  }) => {
    const { target, sc, context } = resolveTarget();
    const selected = sc === "global" ? tdp?.global_auto_config : tdp?.auto_config;
    if (!selected || !tdp) return;
    const pending = autoDrafts.current[sc];
    const config = {
      ...(pending?.context === context ? pending.config : selected),
      ...next,
    };
    if (next.min_tdp !== undefined && next.min_tdp > (config.max_tdp ?? tdp.auto_request_limits.max_ac)) {
      config.max_tdp = next.min_tdp;
    }
    if (next.max_tdp !== undefined && next.max_tdp < (config.min_tdp ?? tdp.auto_request_limits.min)) {
      config.min_tdp = next.max_tdp;
    }
    // Only a direct initial change is clamped and stored; moving min/max keeps the
    // player's initial value, which the card and the controller clamp on their own.
    if (next.initial_tdp !== undefined) {
      const range = effectiveAutoRange(config, tdp.auto_limits, tdp.on_ac);
      config.initial_tdp = Math.max(range.min, Math.min(config.initial_tdp, range.max));
    }
    const draft: AutoDraft = { context, config, timer: null, confirmed: false };
    autoDrafts.current[sc] = draft;
    setTdp((current) => {
      if (!current) return current;
      return sc === "global"
        ? { ...current, global_auto_config: config, ...(current.follows_global ? { auto_config: config } : {}) }
        : current.follows_global ? current : { ...current, auto_config: config };
    });
    if (pending?.timer) clearTimeout(pending.timer);
    draft.send = () => {
      draft.timer = null;
      inTab(tab, "set_auto_tdp_config", setAutoTdpConfig)(
        config.target_fps,
        config.initial_tdp,
        sc,
        target,
        context,
        config.min_tdp,
        config.max_tdp,
      ).then((updated) => {
        if (autoDrafts.current[sc] !== draft) return;
        const field = sc === "global" ? "global_auto_config" : "auto_config";
        if (sc === "global" || !updated.follows_global) draft.config = updated[field];
        draft.confirmed = true;
        setTdp((current) => {
          if (!current) return current;
          if (sc === "game" && current.follows_global) {
            if (updated.follows_global || updated.appid !== context || current.appid !== context) return current;
            return { ...current, follows_global: false, has_game_profile: updated.has_game_profile, auto_config: draft.config };
          }
          return {
            ...current,
            [field]: draft.config,
            ...(sc === "global" && current.follows_global ? { auto_config: draft.config } : {}),
          };
        });
      }).catch(() => {
        if (autoDrafts.current[sc] !== draft) return;
        delete autoDrafts.current[sc];
        refresh();
      });
    };
    draft.timer = setTimeout(draft.send, 200);
  }, [resolveTarget, refresh, tdp, tab]);

  const onAutoTargetFps = useCallback(
    (fps: number) => onAutoConfig({ target_fps: fps }),
    [onAutoConfig],
  );
  const onAutoInitialTdp = useCallback(
    (watts: number) => onAutoConfig({ initial_tdp: watts }),
    [onAutoConfig],
  );
  const onAutoMinTdp = useCallback(
    (watts: number) => onAutoConfig({ min_tdp: watts }),
    [onAutoConfig],
  );
  const onAutoMaxTdp = useCallback(
    (watts: number) => onAutoConfig({ max_tdp: watts }),
    [onAutoConfig],
  );

  const onFirmwareMode = useCallback((mode: string) => {
    for (const sc of ["global", "game"] as const) slider.cancel(editKey(tab, appid ?? null, sc));
    editEpoch.current += 1;
    setTdpFirmwareMode(mode).then(acceptSnapshot()).catch(() => {});
  }, [slider, tab, appid, acceptSnapshot]);

  const onLowBatteryHold = useCallback((enabled: boolean) => {
    editEpoch.current += 1;
    return setLowBatteryTdpHold(enabled).then(acceptSnapshot()).catch(() => {});
  }, []);

  // Apply a preset chip: sustained watts (+ optional boost) to the current scope,
  // atomically server-side, then refresh so the arc/slider reflect it. Cancel any pending
  // debounced slider/levels write first, or its stale value would land after and override.
  const onApplyPreset = useCallback(
    (item: PresetItem) => {
      const { target, sc, context } = resolveTarget();
      slider.cancel(editKey(tab, context, sc), "watts");
      if (item.boost) slider.cancel(editKey(tab, context, sc), "levels");
      inTab(tab, "apply_power_preset", applyPowerPreset)(item.watts, sc, target, item.boost, context).then(() => refresh()).catch(() => {});
    },
    [resolveTarget, refresh, tab],
  );

  // A fixed PL1 is a distinct mode from dynamic auto-TDP → turn auto off first.
  const onApplySuggestion = useCallback(
    (w: number) => {
      const { target, sc, context } = resolveTarget();
      slider.cancel(editKey(tab, context, sc), "watts");
      inTab(tab, "set_auto_tdp", setAutoTdp)(false, sc, target, context)
        .then(() => inTab(tab, "set_tdp_watts", setTdpWatts)(w, sc, target, context))
        .then(() => refresh())
        .catch(() => {});
    },
    [resolveTarget, refresh, tab],
  );

  const guardChange = useGamePowerChangeGuard(scope, appid ?? null, tdp?.game_power_owner, tdp?.steam_readback_available);
  const guard = <Args extends unknown[]>(operation: (...args: Args) => void) => guardChange((...args: Args) => {
    editEpoch.current += 1;
    operation(...args);
  });
  const missingSteamReadback = scope === "game" && tdp?.game_power_owner?.owner === "steam" && tdp.steam_readback_available === false;
  return {
    tdp: missingSteamReadback ? { ...tdp!, supported: false } : tdp,
    tdpSettled,
    power: power && !target.inUse
      ? { ...power, auto_tdp: false, setpoint: null }
      : power,
    scope,
    game,
    refresh,
    onScope,
    onWatts: guard(onWatts),
    onGpuLevel: guard(onGpuLevel),
    onSetLevels: guard(onSetLevels),
    onSetMode: guard(onSetMode),
    onAutoTdpToggle: guard(onAutoTdpToggle),
    onAutoTargetFps: guard(onAutoTargetFps),
    onAutoInitialTdp: guard(onAutoInitialTdp),
    onAutoMinTdp: guard(onAutoMinTdp),
    onAutoMaxTdp: guard(onAutoMaxTdp),
    onFirmwareMode,
    onLowBatteryHold,
    onApplySuggestion: guard(onApplySuggestion),
    presets,
    refreshPresets,
    onApplyPreset: guard(onApplyPreset),
  };
}
