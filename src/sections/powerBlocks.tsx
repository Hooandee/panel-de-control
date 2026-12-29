import { FC } from "react";
import { PanelSectionRow } from "@decky/ui";

import { TdpSection } from "../components/TdpSection";
import { AutoTdpCard } from "../components/AutoTdpCard";
import { usePotencia } from "../tdp/potenciaContext";
import { registerBlock, useSectionBlockIds } from "../customize/blocks";
import { useDesktopState } from "../desktop/useDesktop";
import { desktopUiActive } from "../desktop/presentation";
import { resolveAutoView } from "../tdp/autoView";
import { DesktopPowerCard, DesktopPowerRecoveryCard } from "../components/DesktopPowerCard";
import { TdpWattsControl } from "../components/TdpWattsControl";
import { SteamPerformanceCard } from "../components/SteamPerformanceCard";
import { useDevice } from "../system/useDevice";
import { ChargerMaximumCard } from "../power/ChargerMaximumCard";
import { FpsLimitCard } from "../power/FpsLimitCard";
import { PowerOrigin } from "../power/PowerOrigin";
import { usePowerPresence } from "../power/presence";

const canSetPower = ({ tdp, monitorOnly }: ReturnType<typeof usePotencia>) =>
  !!tdp?.supported && tdp.tdp_control_enabled !== false && !monitorOnly;

const TdpCoreBlock: FC = () => {
  const c = usePotencia();
  const desktop = useDesktopState();
  const consoleManaged = useDevice()?.key === "playstation_5";
  const editable = canSetPower(c);
  usePowerPresence("tdp", editable && !desktop.error && !desktopUiActive(desktop.state));
  if (desktop.error) return <DesktopPowerRecoveryCard kind="unavailable" onRetry={desktop.refresh} />;
  if (desktopUiActive(desktop.state)) return <DesktopPowerCard />;
  const autoView = c.tdp
    ? resolveAutoView(c.tdp, c.power, c.scope, Boolean(c.game))
    : null;
  const power = autoView?.power && !c.autoTdpEnabled
    ? { ...autoView.power, auto_tdp: false }
    : autoView?.power ?? c.power;
  const tdp = c.tdp && c.autoTdpEnabled && autoView?.hideManualSuggestion
    ? { ...c.tdp, learned: { ...c.tdp.learned, enough: false } }
    : c.tdp;
  return (
    <>
    <TdpSection
      tdp={tdp}
      scope={c.scope}
      power={power}
      onWatts={c.onWatts}
      onGpuLevel={c.onGpuLevel}
      onSetLevels={c.onSetLevels}
      onSetMode={c.onSetMode}
      onApplySuggestion={c.onApplySuggestion}
      onFirmwareMode={c.onFirmwareMode}
      onLowBatteryHold={c.onLowBatteryHold}
      monitorOnly={c.monitorOnly}
      onReactivate={c.onReactivate}
      presets={c.presets}
      refreshPresets={c.refreshPresets}
      onApplyPreset={c.onApplyPreset}
      consoleManaged={consoleManaged}
      steamControlled={c.steamOsManagerActive}
      onReleaseControl={!c.monitorOnly ? () => void c.onReleaseControl() : undefined}
    />
    {editable && <PanelSectionRow><PowerOrigin kind="tdp" owner={c.tdp?.game_power_owner} /></PanelSectionRow>}
    {editable && <ChargerMaximumCard />}
    </>
  );
};

const TdpWattsBlock: FC = () => {
  const c = usePotencia();
  usePowerPresence("tdp", canSetPower(c));
  return (
    <TdpWattsControl
      tdp={c.tdp}
      scope={c.scope}
      power={c.power}
      onWatts={c.onWatts}
      monitorOnly={c.monitorOnly}
      steamControlled={c.steamOsManagerActive}
      onReactivate={c.onReactivate}
    />
  );
};

const AutoTdpBlock: FC = () => {
  const {
    tdp,
    power,
    scope,
    game,
    onAutoTdpToggle,
    onAutoTargetFps,
    onAutoInitialTdp,
    onAutoMinTdp,
    onAutoMaxTdp,
    autoTdpEnabled,
    monitorOnly,
  } = usePotencia();
  const present = !monitorOnly && autoTdpEnabled && !!tdp;
  usePowerPresence("auto", present);
  if (!present) return null;
  const view = resolveAutoView(tdp, power, scope, Boolean(game));
  return (
    <AutoTdpCard
      config={view.config}
      scope={scope}
      limits={tdp.auto_limits}
      requestLimits={tdp.auto_request_limits}
      onAc={tdp.on_ac}
      maxTargetFps={tdp.auto_target_max_fps}
      live={view.power?.auto ?? null}
      liveApplies={view.liveApplies && Boolean(power?.auto_tdp)}
      onToggle={onAutoTdpToggle}
      onTargetFps={onAutoTargetFps}
      onInitialTdp={onAutoInitialTdp}
      onMinTdp={onAutoMinTdp}
      onMaxTdp={onAutoMaxTdp}
      unit={tdp.unit}
    />
  );
};

const SteamPerformanceBlock: FC = () => {
  const { scope, game, tdpSettled } = usePotencia();
  const desktop = desktopUiActive(useDesktopState().state);
  const { visible } = useSectionBlockIds("power", desktop);
  // Rendering ahead of the TDP blocks above it would make this card the only
  // focusable node when Steam assigns entry focus, leaving focus off-screen.
  if (!tdpSettled) return null;
  return (
    <SteamPerformanceCard
      profileScope={scope}
      runningGameId={game?.liveAppid ?? null}
      fpsLimitShown={visible.includes("fpsLimit")}
    />
  );
};

export function registerPowerBlocks(): void {
  registerBlock("tdp", { sectionId: "power", Component: TdpCoreBlock });
  registerBlock("tdpWatts", { sectionId: "power", Component: TdpWattsBlock });
  registerBlock("desktopPower", { sectionId: "power", Component: DesktopPowerCard });
  registerBlock("fpsLimit", { sectionId: "power", Component: FpsLimitCard });
  registerBlock("steamPerformance", {
    sectionId: "power",
    Component: SteamPerformanceBlock,
  });
  // Availability = hardware capability, not the module on/off (block self-gates).
  registerBlock("autoTdp", {
    sectionId: "power",
    Component: AutoTdpBlock,
    useAvailable: () => {
      const tdp = usePotencia().tdp;
      return !!tdp?.supported && tdp.supports_auto_tdp;
    },
  });
}
