import { findModuleChild } from "@decky/ui";
import { useEffect, useState } from "react";
import { recordUiEvent } from "./uiEvents";
import { analyticsConsent, type Consent } from "./productAnalytics";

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
  const [control, setControl] = useState<{ available: boolean; enabled?: boolean; setEnabled(value: boolean): void }>();
  useEffect(() => {
    if (!watch) return;
    let active = true;
    let store: Store | undefined;
    let requested: boolean | undefined;
    let consent: Consent = null;
    let confirmation: ReturnType<typeof setTimeout> | undefined;
    let timer: ReturnType<typeof setTimeout> | undefined;
    let subscription: { unregister?(): void } | undefined;

    function refresh(final = false) {
      if (!active) return;
      try { store ??= displayStore(); } catch { return; }
      const available = store?.msgSettings?.is_adaptive_brightness_available;
      const enabled = store?.msgSettings?.display_adaptive_brightness_enabled;
      if (requested !== undefined && (final || enabled === requested)) {
        clearTimeout(confirmation);
        recordUiEvent("display", "adaptive_readback", { requested, enabled }, enabled === requested, consent);
        requested = undefined;
      }
      setControl(typeof available === "boolean" ? { available, enabled, setEnabled } : undefined);
    }

    function setEnabled(enabled: boolean) {
      if (!active || !store?.msgSettings?.is_adaptive_brightness_available) return;
      clearTimeout(confirmation);
      try {
        consent = analyticsConsent();
        store.SetDisplayAdaptiveBrightnessEnabled(enabled);
        requested = enabled;
        confirmation = setTimeout(() => refresh(true), 500);
        recordUiEvent("display", "adaptive_requested", { enabled });
      } catch {
        requested = undefined;
        recordUiEvent("display", "adaptive_requested", { enabled }, false);
      }
    }

    refresh();
    try {
      const system = SteamClient.System as unknown as {
        RegisterForSettingsChanges(cb: () => void): typeof subscription;
      };
      subscription = system.RegisterForSettingsChanges(() => {
        // Steam can notify before its store consumes the new settings.
        clearTimeout(timer);
        timer = setTimeout(refresh, 0);
      });
    } catch { /* Older clients only support direct readback. */ }
    return () => {
      active = false;
      clearTimeout(timer);
      clearTimeout(confirmation);
      subscription?.unregister?.();
    };
  }, [watch]);
  return watch && control ? control : { available: undefined, enabled: undefined, setEnabled: (_: boolean) => {} };
}
