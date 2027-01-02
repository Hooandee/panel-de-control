import { useCallback, useEffect, useRef, useState, type SetStateAction } from "react";
import {
  getTdpState, setTdpWatts, setTdpFollowGlobal, setGpuLevel, setTdpLevels, setTdpBoostMode, setTdpFirmwareMode,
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
import { leftToWrite, sliderWrite } from "./sliderWrite";

import { confirmGamePowerChange, useGamePowerChangeGuard } from "./confirmGamePowerChange";

const RECOVERY_RETRY_DELAYS_MS = [2000, 4000, 8000] as const;

interface AutoDraft {
  context: string | null;
  config: AutoTdpConfig;
  timer: ReturnType<typeof setTimeout> | null;
  commit: () => Promise<void>;
  confirmed: boolean;
}

type AutoEdit = Partial<Pick<AutoTdpConfig, "target_fps" | "initial_tdp" | "min_tdp" | "max_tdp">>;

type AutoDrafts = Partial<Record<TdpScope, AutoDraft>>;

function confirmedAutoDrafts(drafts: AutoDrafts): AutoDrafts {
  return {
    global: drafts.global?.confirmed ? drafts.global : undefined,
    game: drafts.game?.confirmed ? drafts.game : undefined,
  };
}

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

function editedAutoConfig(base: AutoTdpConfig, next: AutoEdit, tdp: TdpState): AutoTdpConfig {
  const config = { ...base, ...next };
  if (next.min_tdp != null && next.min_tdp > (config.max_tdp ?? tdp.auto_request_limits.max_ac)) {
    config.max_tdp = next.min_tdp;
  }
  if (next.max_tdp != null && next.max_tdp < (config.min_tdp ?? tdp.auto_request_limits.min)) {
    config.min_tdp = next.max_tdp;
  }
  // Only a direct initial change is clamped and stored; moving min/max keeps the
  // player's initial value, which the card and the controller clamp on their own.
  if (next.initial_tdp !== undefined) {
    const range = effectiveAutoRange(config, tdp.auto_limits, tdp.on_ac);
    config.initial_tdp = Math.max(range.min, Math.min(config.initial_tdp, range.max));
  }
  return config;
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
  const [tdp, setTdpState] = useState<TdpState | null>(null);
  const [tdpSettled, setTdpSettled] = useState(false);
  const [power, setPower] = useState<PowerDraw | null>(null);
  const [presets, setPresets] = useState<PowerPresetState | null>(null);
  const [slider] = useState(sliderWrite);
  const commitTimerGpu = useRef<ReturnType<typeof setTimeout> | null>(null);
  const commitGpu = useRef<() => void>(() => {});
  const autoDrafts = useRef<AutoDrafts>({});
  const latestOwner = useRef<GamePowerOwnerState | undefined>(undefined);
  const ownershipRefreshEpoch = useRef(0);
  const editEpoch = useRef(0);
  const choiceEpoch = useRef(0);
  // The game's own Auto settings once its profile is chosen, and the edits made before they arrive.
  const ownAuto = useRef<AutoTdpConfig | null>(null);
  const heldAuto = useRef<AutoEdit[] | null>(null);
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

  const refresh = useCallback(() => {
    const intent = editEpoch.current;
    const confirmed = confirmedAutoDrafts(autoDrafts.current);
    const epoch = followEpoch.current;
    const ownershipEpoch = ownershipRefreshEpoch.current;
    getTdpState().then((next) => {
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
        getTdpState()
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
      getTdpState().then((next) => {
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
    slider.flush(appid);
    refresh();
    let alive = true;
    void leftToWrite(appid)?.then(() => { if (alive) refresh(); });
    return () => { alive = false; };
  }, [appid, refresh]);
  useEffect(() => slider.detach, [slider]);
  useEffect(() => subscribeSteamTdpAdopted(refresh), [refresh]);
  useEffect(() => () => {
    if (commitTimerGpu.current) clearTimeout(commitTimerGpu.current);
    for (const draft of Object.values(autoDrafts.current)) {
      if (draft.timer) clearTimeout(draft.timer);
    }
    commitTimerGpu.current = null;
    autoDrafts.current = {};
    ownAuto.current = heldAuto.current = null;
    followEpoch.current += 1;
  }, [appid]);

  const [view, setView] = useState<{ appid: string | undefined; scope: TdpScope | null }>({
    appid, scope: null,
  });
  useEffect(() => {
    setView((current) => current.appid === appid ? current : { appid, scope: null });
  }, [appid]);
  const initialScope: TdpScope = appid && tdp?.appid === appid && !tdp.follows_global
    ? "game" : "global";
  const scope = appid && view.appid === appid ? view.scope ?? initialScope : "global";
  const onScope = useCallback((next: TdpScope) => {
    if (next === "global" && tdp && !tdp.follows_global && !autoDrafts.current.game) {
      autoDrafts.current.game = { context: appid ?? null, config: tdp.auto_config, timer: null, confirmed: true, commit: async () => {} };
    }
    if (commitTimerGpu.current) {
      clearTimeout(commitTimerGpu.current);
      commitGpu.current();
    }
    const draft = autoDrafts.current[scope];
    if (draft?.timer) {
      clearTimeout(draft.timer);
      void draft.commit();
    }
    const chosen = { appid, scope: appid ? next : "global" };
    setView(chosen);
    // Without power control, with Steam's own game profile or before the game has one, they are only looked at.
    if (!appid || tdp?.appid !== appid || !tdp.has_game_profile || tdp.tdp_control_enabled === false
      || tdp.game_power_owner?.write_allowed === false) return;
    const follow = next === "global";
    if (next === scope && tdp.follows_global === follow) return;
    editEpoch.current += 1;
    const choice = ++choiceEpoch.current;
    const undo = () => setView((current) => current === chosen ? { appid, scope: null } : current);
    confirmGamePowerChange({
      scope: next, appid, owner: tdp.game_power_owner, readbackAvailable: tdp.steam_readback_available,
      isCurrent: () => choice === choiceEpoch.current,
      rejected: undo,
      apply: () => {
        editEpoch.current += 1;
        ownAuto.current = heldAuto.current = null;
        slider.choose(() => setTdpFollowGlobal(follow, appid, appid).then((state) => {
          if (state.follows_global !== follow) { undo(); return; }
          ownAuto.current = follow ? null : state.auto_config;
          setTdp((current) => current?.appid === appid
            ? { ...current, follows_global: follow, auto_config: state.auto_config } : current);
        }, undo), refresh);
      },
    });
  }, [appid, scope, tdp, slider, refresh]);

  const resolveTarget = useCallback((): {
    target: string | null;
    sc: TdpScope;
    context: string | null;
  } => {
    const target = scope === "game" && game ? game.appid : null;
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
      slider.schedule(sc, "watts", () => setTdpWatts(w, sc, target, context), refresh);
    },
    [resolveTarget, refresh],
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
        setGpuLevel(level, sc, target, context).then(refresh, refresh);
      };
      commitGpu.current = commit;
      if (level === null) commit();
      else commitTimerGpu.current = setTimeout(commit, 200);
    },
    [resolveTarget, refresh],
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
      slider.schedule(sc, "levels", () => setTdpLevels(off2, off3, sc, target, context), refresh);
    },
    [resolveTarget, refresh],
  );

  const onSetMode = useCallback((mode: BoostMode) => {
    const { target, sc, context } = resolveTarget();
    if (mode !== "custom") slider.cancel(sc, "levels");
    setTdpBoostMode(mode, sc, target, context).then(acceptSnapshot()).catch(() => {});
  }, [resolveTarget]);

  const onAutoTdp = useCallback(
    (enabled: boolean) => {
      const { target, sc, context } = resolveTarget();
      setAutoTdp(enabled, sc, target, context)
        .then(() => {
          notifyLearningStatusChanged();
          refresh();
        })
        .catch(() => {});
    },
    [resolveTarget, refresh],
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

  const onAutoConfig = useCallback((next: AutoEdit) => {
    const { target, sc, context } = resolveTarget();
    const selected = sc === "global" ? tdp?.global_auto_config : tdp?.auto_config;
    if (!selected || !tdp) return;
    const pending = autoDrafts.current[sc];
    const drafted = pending?.context === context ? pending.config : null;
    const send = (config: AutoTdpConfig) => setAutoTdpConfig(
      config.target_fps, config.initial_tdp, sc, target, context, config.min_tdp, config.max_tdp,
    );
    const draftEdit = (config: AutoTdpConfig) => {
      const choice = choiceEpoch.current;
      const draft: AutoDraft = { context, config, timer: null, confirmed: false, commit: () => {
        draft.timer = null;
        return send(config).then((updated) => {
          if (autoDrafts.current[sc] !== draft) return;
          const field = sc === "global" ? "global_auto_config" : "auto_config";
          if (sc === "global" || !updated.follows_global) draft.config = updated[field];
          draft.confirmed = true;
          setTdp((current) => {
            if (!current) return current;
            if (sc === "game" && current.follows_global) {
              if (choice !== choiceEpoch.current || updated.follows_global
                || updated.appid !== context || current.appid !== context) return current;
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
      } };
      autoDrafts.current[sc] = draft;
      setTdp((current) => {
        if (!current) return current;
        return sc === "global"
          ? { ...current, global_auto_config: config, ...(current.follows_global ? { auto_config: config } : {}) }
          : current.follows_global ? current : { ...current, auto_config: config };
      });
      return draft;
    };
    // Until the game's profile is in place the selected settings are still the global's.
    const arriving = !drafted && sc === "game" && tdp.follows_global;
    if (arriving && !ownAuto.current && slider.choosing) {
      setTdp((current) => current?.follows_global
        ? { ...current, auto_config: editedAutoConfig(current.auto_config, next, current) } : current);
      if (heldAuto.current) {
        heldAuto.current.push(next);
        return;
      }
      const held = heldAuto.current = [next];
      const epoch = followEpoch.current;
      slider.push({ refresh, write: async () => {
        if (heldAuto.current === held) heldAuto.current = null;
        let own = ownAuto.current;
        if (!own) {
          const state = await setTdpFollowGlobal(false, target, context);
          if (state.follows_global) return;
          own = state.auto_config;
        }
        const config = held.reduce<AutoTdpConfig>((base, edit) => editedAutoConfig(base, edit, tdp), own);
        await (epoch === followEpoch.current ? draftEdit(config).commit() : send(config));
      } });
      return;
    }
    const base = drafted ?? (arriving ? ownAuto.current : null) ?? selected;
    if (pending?.timer) clearTimeout(pending.timer);
    const draft = draftEdit(editedAutoConfig(base, next, tdp));
    draft.timer = setTimeout(draft.commit, 200);
  }, [resolveTarget, refresh, tdp]);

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
    slider.cancel();
    editEpoch.current += 1;
    setTdpFirmwareMode(mode).then(acceptSnapshot()).catch(() => {});
  }, []);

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
      slider.cancel(sc, "watts");
      if (item.boost) slider.cancel(sc, "levels");
      applyPowerPreset(item.watts, sc, target, item.boost, context).then(() => refresh()).catch(() => {});
    },
    [resolveTarget, refresh],
  );

  // A fixed PL1 is a distinct mode from dynamic auto-TDP → turn auto off first.
  const onApplySuggestion = useCallback(
    (w: number) => {
      const { target, sc, context } = resolveTarget();
      slider.cancel(sc, "watts");
      slider.push({
        scope: sc, rail: "suggestion", refresh,
        write: () => setAutoTdp(false, sc, target, context).then(() => setTdpWatts(w, sc, target, context)),
      });
    },
    [resolveTarget, refresh],
  );

  const guardChange = useGamePowerChangeGuard(scope, appid ?? null, tdp?.game_power_owner, tdp?.steam_readback_available);
  const guard = <Args extends unknown[]>(operation: (...args: Args) => void) => guardChange((...args: Args) => {
    editEpoch.current += 1;
    // Any edit in the game's view gives it a profile of its own.
    if (scope === "game") setTdp((current) => current && { ...current, has_game_profile: true });
    operation(...args);
  });
  const missingSteamReadback = scope === "game" && tdp?.game_power_owner?.owner === "steam" && tdp.steam_readback_available === false;
  return {
    tdp: missingSteamReadback ? { ...tdp!, supported: false } : tdp,
    tdpSettled,
    power,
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
