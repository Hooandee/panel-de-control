import { FC, ReactNode, useCallback, useEffect, useRef } from "react";
import { toaster } from "@decky/api";
import { Focusable, PanelSectionRow } from "@decky/ui";
import { LuCpu, LuPlugZap } from "react-icons/lu";

import {
  dismissChargerNotice,
  dismissKernelSupportNotice,
  setHideTdpSteamosCard,
  setSeenTdpConflictTakeover,
} from "../api";
import { useI18n } from "../i18n";
import { theme } from "../theme";
import { useColor } from "../display/useColor";
import { useHdr } from "../display/useHdr";
import { useNight } from "../display/useNight";
import { isNativeColor } from "../display/color";
import { PantallaProvider } from "../display/pantallaContext";
import { useController } from "../mandos/useController";
import { MandosProvider } from "../mandos/mandosContext";
import { useTdp } from "../tdp/useTdp";
import { useTdpConflict } from "../tdp/useTdpConflict";
import { conflictCardVisible, steamOnlyConflict } from "../tdp/conflict";
import { PotenciaProvider } from "../tdp/potenciaContext";
import { useModules, setModuleDisabled } from "../customize/modules";
import { effectiveEnabled } from "../customize/moduleLogic";
import { TdpConflictCard } from "../components/TdpConflictCard";
import { NoticeCard } from "../components/NoticeCard";
import { openTdpConflictModal } from "../components/TdpConflictModal";
import { ColorPreviewConfirm } from "../components/ColorPreviewConfirm";
import { ProfileSelector } from "../components/ProfileSelector";

// A section's shared hooks + context in one instance, shared by the section and any
// custom view hosting its blocks. Machinery-bound safety chrome travels with the
// mount (Pantalla confirm/perf, Potencia conflict card).

export const PantallaProviderMount: FC<{ children: ReactNode }> = ({ children }) => {
  const { t } = useI18n();
  const color = useColor();
  const { state, revertIn, saving, confirmCalibration, discardCalibration } = color;
  const hdr = useHdr(color.scope, color.game?.appid ?? null);
  const night = useNight();
  const active = !!state && !isNativeColor(state);
  const pending = revertIn !== null && !saving;
  return (
    <PantallaProvider value={{ color, hdr, night }}>
      {state?.perf_cost && active && (
        <PanelSectionRow>
          <div style={{
            fontSize: theme.font.caption, color: theme.color.textMuted, lineHeight: 1.4,
            padding: "8px 10px", margin: "2px 0 8px",
            borderRadius: theme.shape.container, background: "rgba(255,255,255,0.04)",
          }}>
            {t("display.perf_note", { device: state.device_name })}
          </div>
        </PanelSectionRow>
      )}
      <Focusable
        onSecondaryButton={pending ? () => void confirmCalibration() : undefined}
        onSecondaryActionDescription={pending ? t("display.confirm.save") : undefined}
        onOptionsButton={pending ? () => void discardCalibration() : undefined}
        onOptionsActionDescription={pending ? t("display.confirm.discard") : undefined}
      >
        {children}
      </Focusable>
      {revertIn !== null && (
        <ColorPreviewConfirm
          seconds={revertIn}
          saving={saving}
          onSave={confirmCalibration}
          onDiscard={discardCalibration}
        />
      )}
    </PantallaProvider>
  );
};

export const MandosProviderMount: FC<{ children: ReactNode }> = ({ children }) => {
  const controller = useController();
  // Provide the context regardless of load state (config resets to null on every
  // game change): the Mandos blocks each render null while config is absent, so a
  // custom view hosting a Mandos block alongside others never blanks its siblings.
  return <MandosProvider value={controller}>{children}</MandosProvider>;
};

export const PotenciaProviderMount: FC<{
  children: ReactNode;
  showProfileSelector?: boolean;
}> = ({ children, showProfileSelector = false }) => {
  const { t } = useI18n();
  const tdpCtl = useTdp();
  const { tdp, refresh } = tdpCtl;
  const conflict = useTdpConflict(tdp?.supported ?? false, tdp?.tdp_control_enabled ?? true);
  const disabled = useModules();
  const autoTdpEnabled = effectiveEnabled("autoTdp", disabled)
    && tdp?.supports_auto_tdp !== false;

  const powerDisabled = disabled.has("power");
  const lastPowerDisabled = useRef(powerDisabled);
  useEffect(() => {
    if (lastPowerDisabled.current === powerDisabled) return;
    lastPowerDisabled.current = powerDisabled;
    refresh();
  }, [powerDisabled, refresh]);

  const onReactivate = useCallback(() => setModuleDisabled("power", false), []);
  const onDisablePdcTdp = useCallback(async () => {
    await setModuleDisabled("power", true);
  }, []);
  const onHideSteamCard = useCallback(
    () => setHideTdpSteamosCard(true).then(() => refresh()).catch(() => {}),
    [refresh],
  );
  const onDismissCharger = useCallback(
    () => dismissChargerNotice().then(() => refresh()).catch(() => {}),
    [refresh],
  );
  const onDismissKernelSupport = useCallback(
    () => dismissKernelSupportNotice().then(() => refresh()).catch(() => {}),
    [refresh],
  );

  const shownTakeover = useRef(false);
  const conflictRef = useRef(conflict);
  conflictRef.current = conflict;
  useEffect(() => {
    if (!tdp || shownTakeover.current) return;
    if (
      conflict.conflict &&
      conflict.takeoverAvailable &&
      !tdp.seen_tdp_conflict_takeover
    ) {
      shownTakeover.current = true;
      openTdpConflictModal(
        () => void conflictRef.current.takeAll().then((left) => {
          if (left.length) toaster.toast({ title: t("tdp.conflict.card.title"), body: t("tdp.conflict.take.left", { names: left.join(", ") }) });
        }),
        () => void onDisablePdcTdp(),
      );
      setSeenTdpConflictTakeover(true).then(() => refresh()).catch(() => {});
    }
  }, [conflict.conflict, conflict.takeoverAvailable, tdp, refresh, onDisablePdcTdp, t]);

  return (
    <PotenciaProvider value={{
      ...tdpCtl,
      monitorOnly: conflict.monitorOnly,
      autoTdpEnabled,
      onReactivate,
      // With another TDP manager active, it is not SteamOS Manager that would be in charge.
      steamOsManagerActive: conflict.steamOsManagerActive && steamOnlyConflict({ ...conflict.rivals, steamOsManager: true }),
      onReleaseControl: onDisablePdcTdp,
    }}>
      {conflictCardVisible(conflict, tdp?.hide_tdp_steamos_card === true) && (
        <PanelSectionRow>
          <TdpConflictCard
            rivals={conflict.rivals}
            onDisableRival={(name) => void conflict.disableRival(name)}
            onTakeHhd={() => void conflict.takeHhd()}
            onDisablePdcTdp={() => void onDisablePdcTdp()}
            onHide={steamOnlyConflict(conflict.rivals) ? () => void onHideSteamCard() : undefined}
          />
        </PanelSectionRow>
      )}
      {tdp?.kernel_support?.visible && (
        <PanelSectionRow>
          <NoticeCard
            icon={<LuCpu size={16} color={theme.color.accent} />}
            tone={theme.color.accent}
            title={t("tdp.kernelSupport.title")}
            description={t("tdp.kernelSupport.desc")}
            dismissLabel={t("tdp.kernelSupport.dismiss")}
            onDismiss={() => void onDismissKernelSupport()}
          />
        </PanelSectionRow>
      )}
      {tdp?.charger_unstable?.visible && (
        <PanelSectionRow>
          <NoticeCard
            icon={<LuPlugZap size={16} color={theme.color.warn} />}
            tone={theme.color.warn}
            title={t("tdp.charger.title")}
            description={t("tdp.charger.desc", { n: tdp.charger_unstable.transitions })}
            dismissLabel={t("tdp.charger.dismiss")}
            onDismiss={() => void onDismissCharger()}
          />
        </PanelSectionRow>
      )}
      {tdp && showProfileSelector && (
        <PanelSectionRow>
          <ProfileSelector
            scope={tdpCtl.scope}
            gameName={tdpCtl.game?.name ?? null}
            hasGameProfile={tdp.has_game_profile}
            globalLabel={t("tdp.scope.global")}
            inheritHint={t(tdp.game_power_owner?.supported === true && tdp.game_power_owner.owner === "steam"
              ? "steam.performance.profile.game" : "tdp.inherit")}
            onScope={tdpCtl.onScope}
          />
        </PanelSectionRow>
      )}
      {children}
    </PotenciaProvider>
  );
};

export const SECTION_PROVIDERS: Record<string, FC<{ children: ReactNode }>> = {
  display: PantallaProviderMount,
  mandos: MandosProviderMount,
  power: PotenciaProviderMount,
};
