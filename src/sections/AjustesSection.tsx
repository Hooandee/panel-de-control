import { FC, useEffect, useRef, useState } from "react";
import { toaster } from "@decky/api";
import { ButtonItem, Focusable, Navigation, PanelSectionRow, ToggleField } from "@decky/ui";

import { useI18n } from "../i18n";
import { applyAnalyticsPreference, trackProductEvent } from "../system/productAnalytics";
import { productAnalyticsEnabled, setProductAnalytics } from "../api";
import { LanguageSelector } from "../components/LanguageSelector";
import { openCustomizeModal } from "../components/CustomizeModal";
import { openGameProfilesModal } from "../components/GameProfilesModal";
import { openGlossaryModal } from "../components/GlossaryModal";
import { openReportModal } from "../components/ReportModal";
import { getDeveloperOptions, setDeveloperOptions, getUnlockBatteryMax, setUnlockBatteryMax, getCoolerBoost, setCoolerBoost, getExperimentalTdpUnlock, setExperimentalTdpUnlock, resetTelemetry, getVersion, getDevice, getLearningStatus, DeviceInfo, isUnvalidated } from "../api";
import { useModules } from "../customize/modules";
import { setTdpControlFromSettings } from "../tdp/setTdpControlFromSettings";
import { effectiveEnabled } from "../customize/moduleLogic";
import { isValueToastEnabled, setValueToastEnabled } from "../system/valueToast";
import { UpdatePanel } from "../updater/UpdatePanel";
import { theme } from "../theme";
import { useDesktopState } from "../desktop/useDesktop";
import { QamShortcutSetting } from "../components/QamShortcutSetting";
import { KioskSetting } from "../components/KioskSetting";
import { ExperimentalTdpUnlock } from "../components/ExperimentalTdpUnlock";
import { desktopUiActive } from "../desktop/presentation";
import { DeveloperOptions } from "../components/DeveloperOptions";

const DEV_UNLOCK_TAPS = 7;
const DEV_UNLOCK_WINDOW_MS = 3000;

const AUTHOR = "Hooandee";
const CHANNEL_URL = "https://www.youtube.com/@Hooandee";

/** A persisted boolean setting: fetch on mount and reconcile every write result.
 *  Returns null until the first read lands (so the UI can hide the control). */
function useToggleSetting(
  getter: () => Promise<boolean>,
  setter: (v: boolean) => Promise<boolean>,
  fallback: boolean,
): [boolean | null, (next: boolean) => void] {
  const [value, setValue] = useState<boolean | null>(null);
  useEffect(() => {
    getter().then(setValue).catch(() => setValue(fallback));
  }, []);
  const onToggle = (next: boolean) => {
    setValue(next);
    setter(next)
      .then(setValue)
      .catch(() => getter().then(setValue).catch(() => setValue(fallback)));
  };
  return [value, onToggle];
}

/** Plugin settings: language + usage-learning opt-out + battery-max unlock. */
export const AjustesSection: FC = () => {
  const { t, lang } = useI18n();
  const [battMax, onToggleBattMax] = useToggleSetting(getUnlockBatteryMax, setUnlockBatteryMax, false);
  const [coolerBoost, onToggleCoolerBoost] = useToggleSetting(getCoolerBoost, setCoolerBoost, false);
  const [experimentalTdp, setExperimentalTdp] = useState<boolean | null>(null);
  const [experimentalTdpFailed, setExperimentalTdpFailed] = useState(false);
  useEffect(() => {
    getExperimentalTdpUnlock()
      .then(setExperimentalTdp)
      .catch(() => setExperimentalTdp(false));
  }, []);
  const onToggleExperimentalTdp = (next: boolean) => {
    setExperimentalTdp(next);
    setExperimentalTdpFailed(false);
    setExperimentalTdpUnlock(next)
      .then((result) => {
        setExperimentalTdp(result.enabled);
        setExperimentalTdpFailed(!result.ok);
      })
      .catch(() => {
        setExperimentalTdpFailed(true);
        getExperimentalTdpUnlock()
          .then(setExperimentalTdp)
          .catch(() => setExperimentalTdp(false));
      });
  };
  const desktop = useDesktopState();
  const desktopActive = desktopUiActive(desktop.state);

  // Master TDP switch via the power module (shared with the layout editor): off hands
  // control back. Shown only on TDP-capable devices.
  const disabled = useModules();
  const tdpControlOn = effectiveEnabled("power", disabled);
  const [tdpSupported, setTdpSupported] = useState<boolean | null>(null);
  useEffect(() => {
    getLearningStatus().then((s) => setTdpSupported(!!s.tdp_supported)).catch(() => setTdpSupported(false));
  }, []);
  const [valueToast, setValueToast] = useState(isValueToastEnabled());
  const [analytics, setAnalytics] = useState<boolean | null>(null);
  const [savingAnalytics, setSavingAnalytics] = useState(false);
  useEffect(() => {
    productAnalyticsEnabled().then(setAnalytics).catch(() => {});
  }, []);
  const onAnalytics = async (next: boolean) => {
    if (savingAnalytics) return;
    setSavingAnalytics(true);
    if (!next) applyAnalyticsPreference(false);
    try {
      const saved = await setProductAnalytics(next);
      applyAnalyticsPreference(saved);
      setAnalytics(saved);
      if (saved !== next) throw new Error();
    } catch {
      toaster.toast({ title: t("settings.analytics"), body: t("settings.analytics.error") });
      void productAnalyticsEnabled().then(setAnalytics).catch(() => {});
    } finally {
      setSavingAnalytics(false);
    }
  };
  const onToggleValueToast = (next: boolean) => {
    setValueToast(next);
    setValueToastEnabled(next);
    trackProductEvent("feature_result", `value_toast:${isValueToastEnabled() === next ? "confirmed" : "mismatch"}`);
  };
  const [developer, setDeveloper] = useState(false);
  const devTaps = useRef({ count: 0, at: 0 });
  useEffect(() => {
    getDeveloperOptions().then(setDeveloper).catch(() => {});
  }, []);
  const onVersionTap = () => {
    if (developer) return;
    const now = Date.now();
    const count = now - devTaps.current.at < DEV_UNLOCK_WINDOW_MS ? devTaps.current.count + 1 : 1;
    devTaps.current = { count, at: now };
    if (count >= DEV_UNLOCK_TAPS) {
      setDeveloper(true);
      toaster.toast({ title: "Panel de Control", body: t("settings.devUnlocked") });
      setDeveloperOptions(true).then(setDeveloper).catch(() => setDeveloper(false));
    }
  };
  const hideDeveloper = () => {
    setDeveloper(false);
    devTaps.current = { count: 0, at: 0 };
    setDeveloperOptions(false).then(setDeveloper).catch(() => {});
  };
  const [version, setVersion] = useState("");
  useEffect(() => {
    getVersion().then(setVersion).catch(() => {});
  }, []);

  // One-time device read (same pattern as ReportModal — a single fetch, not a
  // poll) to add a note when this model isn't confirmed yet.
  const [device, setDevice] = useState<DeviceInfo | null>(null);
  useEffect(() => {
    getDevice().then(setDevice).catch(() => {});
  }, []);
  const unvalidated = !!device && isUnvalidated(device);


  // Destructive reset: a two-tap confirm avoids accidental wipes on the QAM.
  const [confirming, setConfirming] = useState(false);
  const [done, setDone] = useState(false);
  const onReset = () => {
    setDone(false);
    if (!confirming) {
      setConfirming(true);
      return;
    }
    resetTelemetry()
      .then(() => { setConfirming(false); setDone(true); })
      .catch(() => setConfirming(false));
  };
  const resetLabel = done
    ? t("settings.reset.done")
    : confirming
      ? t("settings.reset.confirm")
      : t("settings.reset");

  const openChannel = () => Navigation.NavigateToExternalWeb(CHANNEL_URL);
  const [madeByBefore, madeByAfter] = t("settings.madeBy").split("{name}");

  return (
    // One row holding a spaced column so the settings don't glue together. Null
    // children (not-yet-loaded toggles) collapse their slot — no double gaps.
    <PanelSectionRow>
      <div style={{ display: "flex", flexDirection: "column", gap: theme.space.section, marginTop: theme.space.section }}>
        <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", gap: theme.space.sm }}>
          <span style={{ fontSize: theme.font.body, color: theme.color.textPrimary }}>
            {t("settings.language")}
          </span>
          <LanguageSelector />
        </div>

        {(device?.is_generic || desktop.state?.automatic) && desktop.state && (
          <ToggleField
            label={t("settings.desktop")}
            description={t(desktop.state.automatic ? "settings.desktop.auto.desc" : "settings.desktop.desc")}
            checked={desktop.state.enabled}
            disabled={desktop.state.automatic}
            onChange={desktop.setEnabled}
            bottomSeparator="none"
          />
        )}

        {tdpSupported && !desktopActive && (
          <ToggleField
            label={t("settings.tdpcontrol")}
            description={t("settings.tdpcontrol.desc")}
            checked={tdpControlOn}
            onChange={(next) => void setTdpControlFromSettings(next, t)}
            bottomSeparator="none"
          />
        )}

        {!desktopActive && battMax !== null && device &&
          device.tdp_max_charger > device.tdp_max && !device.charger_only_extra && (
          <ToggleField
            label={t("settings.battmax")}
            description={t("settings.battmax.desc")}
            checked={battMax}
            onChange={onToggleBattMax}
            bottomSeparator="none"
          />
        )}

        {!desktopActive && coolerBoost !== null && device?.cooler_max != null && (
          <ToggleField
            label={t("settings.cooler")}
            description={t(
              device.cooler_charger_only ? "settings.cooler.charger.desc" : "settings.cooler.desc",
              { max: device.cooler_max, safe: device.tdp_max_charger },
            )}
            checked={coolerBoost}
            onChange={onToggleCoolerBoost}
            bottomSeparator="none"
          />
        )}

        {!desktopActive && experimentalTdp !== null && device?.experimental_tdp_max_ac != null && (
          <ExperimentalTdpUnlock
            enabled={experimentalTdp}
            failed={experimentalTdpFailed}
            maxWatts={device.experimental_tdp_max_ac}
            safeMaxWatts={device.tdp_max_charger}
            onToggle={onToggleExperimentalTdp}
          />
        )}

        <QamShortcutSetting />

        <KioskSetting />

        <ToggleField
          label={t("settings.valueToast")}
          description={t("settings.valueToast.desc")}
          checked={valueToast}
          onChange={onToggleValueToast}
          bottomSeparator="none"
        />

        {/* Open the full-screen plain-language glossary of terms. */}
        <ButtonItem layout="below" description={t("glossary.button.desc")} onClick={() => openGlossaryModal()}>
          {t("glossary.button")}
        </ButtonItem>

        {/* Open the full-screen tab + block layout editor. */}
        <ButtonItem layout="below" description={t("customize.button.desc")} onClick={() => openCustomizeModal()}>
          {t("customize.button")}
        </ButtonItem>

        <ButtonItem layout="below" description={t("gameProfiles.button.desc")} onClick={() => openGameProfilesModal()}>
          {t("gameProfiles.button")}
        </ButtonItem>

        {/* Note shown on an unconfirmed (experimental or generic) model. */}
        {unvalidated && (
          <div style={{ fontSize: theme.font.caption, color: theme.color.textMuted }}>
            {t("report.unvalidated.note")}
          </div>
        )}

        {/* Open the full-screen report flow. */}
        <ButtonItem layout="below" description={t("report.button.desc")} onClick={() => openReportModal()}>
          {t("report.button")}
        </ButtonItem>

        {/* Start-from-scratch: wipe all learned telemetry (TDP + fans). Two-tap
            confirm. Doesn't touch manual profiles/curves. */}
        <ButtonItem layout="below" description={t("settings.reset.desc")} onClick={onReset}>
          {resetLabel}
        </ButtonItem>

        {developer && <DeveloperOptions onHide={hideDeveloper} />}

        {/* In-plugin self-updater: version line + changelog + install/restart. */}
        <UpdatePanel lang={lang} version={version} onVersionActivate={onVersionTap} />

        {/* Authorship: opens the author's channel in an external browser. */}
        <div style={{ fontSize: theme.font.caption, color: theme.color.textMuted }}>
          {madeByBefore}
          <Focusable
            onActivate={openChannel}
            onClick={openChannel}
            aria-label={AUTHOR}
            style={{ display: "inline", color: theme.color.accent, cursor: "pointer", textDecoration: "underline" }}
          >
            {AUTHOR}
          </Focusable>
          {madeByAfter}
        </div>
        {analytics !== null && (
          <ToggleField
            label={t("settings.analytics")}
            description={t("settings.analytics.desc")}
            checked={analytics}
            disabled={savingAnalytics}
            onChange={onAnalytics}
            bottomSeparator="none"
          />
        )}
      </div>
    </PanelSectionRow>
  );
};
