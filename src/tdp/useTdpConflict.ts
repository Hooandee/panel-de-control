import { useCallback, useEffect, useRef, useState } from "react";

import { getTdpConflict, takeTdpControl } from "../api";
import {
  ConflictResult,
  monitorOnly as computeMonitorOnly,
  tdpConflict,
} from "./conflict";
import { disablePlugin } from "./deckyPlugins";

export interface TdpConflictHook {
  conflict: boolean;
  rivals: ConflictResult["rivals"];
  steamOsManagerActive: boolean;
  takeoverAvailable: boolean;
  monitorOnly: boolean;
  // Turn off a rival plugin (Decky) — reversible from Decky.
  disableRival: (name: string) => Promise<void>;
  // Hand HHD's TDP module over to us (reversible; restored on release/unload).
  takeHhd: () => Promise<void>;
  // Turn off every active rival in one gesture; resolves to the ones still in charge.
  takeAll: () => Promise<string[]>;
}

// Detects rival TDP managers and exposes reversible actions to disable them.
// `supported`/`weControl` come from the caller's TDP state so this hook only polls
// the light get_tdp_conflict.
export function useTdpConflict(supported: boolean, weControl: boolean): TdpConflictHook {
  const [hhdManaging, setHhdManaging] = useState(false);
  const [powerstationActive, setPowerstationActive] = useState(false);
  const [steamOsManagerActive, setSteamOsManagerActive] = useState(false);
  const [plugins, setPlugins] = useState<string[]>([]);
  const alive = useRef(true);

  const refetch = useCallback(async () => {
    const res = await getTdpConflict().catch(() => null);
    if (!alive.current) return;
    if (res) {
      setHhdManaging(!!res.hhd_managing);
      setPowerstationActive(!!res.powerstation_active);
      setSteamOsManagerActive(res.steamos_manager_active === true);
      setPlugins(res.plugins ?? []);
    }
  }, []);

  useEffect(() => {
    alive.current = true;
    void refetch();
    const id = setInterval(() => void refetch(), 3000);
    return () => {
      alive.current = false;
      clearInterval(id);
    };
  }, [refetch]);

  const { conflict, rivals, takeoverAvailable } = tdpConflict({
    plugins,
    hhdManaging,
    powerstationActive,
    steamOsManagerActive,
    weControl,
    tdpSupported: supported,
  });

  const disableRival = useCallback(async (name: string) => {
    await disablePlugin(name);
    await refetch();
  }, [refetch]);

  const takeHhd = useCallback(async () => {
    await takeTdpControl().catch(() => {});
    await refetch();
  }, [refetch]);

  const takeAll = useCallback(async () => {
    const left: string[] = [];
    for (const name of plugins) if (!(await disablePlugin(name))) left.push(name);
    if (hhdManaging && !(await takeTdpControl().catch(() => null))?.ok) left.push("Handheld Daemon");
    await refetch();
    return left;
  }, [plugins, hhdManaging, refetch]);

  return {
    conflict,
    rivals,
    steamOsManagerActive,
    takeoverAvailable,
    monitorOnly: computeMonitorOnly(supported, weControl),
    disableRival,
    takeHhd,
    takeAll,
  };
}
