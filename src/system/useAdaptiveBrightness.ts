import { findModuleChild } from "@decky/ui";
import { useEffect, useRef, useState } from "react";
import { recordUiEvent } from "./uiEvents";

type Store = {
  msgSettings?: { is_adaptive_brightness_available?: boolean; display_adaptive_brightness_enabled?: boolean };
  SetDisplayAdaptiveBrightnessEnabled(enabled: boolean): void;
};

function displayStore(): Store | undefined {
  // Steam creates this singleton lazily when its display settings are opened.
  const live = (window as Window & { SystemStoragStore?: Store }).SystemStoragStore;
  if (typeof live?.SetDisplayAdaptiveBrightnessEnabled === "function") return live;
  return findModuleChild((module: Record<string, unknown>) => {
    if (!module || typeof module !== "object") return undefined;
    for (const key in module) {
      try {
        const candidate = module[key] as { Get?(): Store; prototype?: Store };
        if (typeof candidate?.prototype?.SetDisplayAdaptiveBrightnessEnabled === "function"
          && typeof candidate.Get === "function") return candidate.Get();
      } catch { /* Steam exports can be unavailable during startup. */ }
    }
    return undefined;
  });
}

export function useAdaptiveBrightness(watch = true) {
  const requested = useRef<boolean | null>(null);
  const [control, setControl] = useState<{ store: Store; available: boolean; enabled?: boolean } | null>(null);
  useEffect(() => {
    if (!watch) return undefined;
    let active = true;
    try {
      let store = displayStore();
      let confirmation: ReturnType<typeof setTimeout> | undefined;
      const refresh = (final = false) => {
        if (!active) return;
        if (!store) {
          try { store = displayStore(); } catch { return; }
        }
        if (!store) return;
        const settings = store.msgSettings;
        const enabled = settings?.display_adaptive_brightness_enabled;
        const available = settings?.is_adaptive_brightness_available;
        if (requested.current !== null && typeof enabled === "boolean" && (final || enabled === requested.current)) {
          recordUiEvent("display", "adaptive_readback", { requested: requested.current, enabled }, enabled === requested.current);
          requested.current = null;
        }
        setControl(typeof available === "boolean" ? { store, available, enabled } : null);
      };
      const system = SteamClient.System as unknown as {
        RegisterForSettingsChanges(cb: () => void): { unregister?(): void } | undefined;
      };
      // Steam can dispatch the notification before its own store consumes it.
      let timer: ReturnType<typeof setTimeout> | undefined;
      const subscription = system.RegisterForSettingsChanges(() => {
        clearTimeout(timer);
        timer = setTimeout(() => refresh(), 0);
        if (requested.current !== null) {
          clearTimeout(confirmation);
          confirmation = setTimeout(() => refresh(true), 500);
        }
      });
      refresh();
      return () => {
        active = false;
        clearTimeout(timer);
        clearTimeout(confirmation);
        subscription?.unregister?.();
      };
    } catch {
      return undefined;
    }
  }, [watch]);
  function setEnabled(enabled: boolean) {
    if (!control?.available) return;
    try {
      requested.current = enabled;
      control.store.SetDisplayAdaptiveBrightnessEnabled(enabled);
      recordUiEvent("display", "adaptive_requested", { enabled });
    } catch {
      requested.current = null;
      recordUiEvent("display", "adaptive_requested", { enabled }, false);
    }
  }
  return { available: control?.available, enabled: control?.enabled, setEnabled };
}
