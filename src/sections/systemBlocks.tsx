import { FC } from "react";
import { PanelSectionRow } from "@decky/ui";
import { LuBatteryFull, LuCpu, LuSun, LuVolume2 } from "react-icons/lu";

import { useI18n } from "../i18n";
import { ValueBar } from "../components/ValueBar";
import { AdaptiveBrightness } from "../components/AdaptiveBrightness";
import { BatteryCard } from "../components/BatteryCard";
import { CpuCard } from "../components/CpuCard";
import { GpuClockCard } from "../components/GpuClockCard";
import { EcoCard } from "../components/EcoCard";
import { ColoresCard } from "../components/ColoresCard";
import { ConsoleLightCard } from "../components/ConsoleLightCard";
import { ConsoleTempsCard } from "../components/ConsoleTempsCard";
import { ConsoleThermalCard } from "../components/ConsoleThermalCard";
import { useConsole } from "../system/useConsole";
import { Collapsible } from "../components/Collapsible";
import { batteryStatusKey } from "../system/battery";
import { deviceHasRgb } from "../system/colores";
import { useModules } from "../customize/modules";
import { useDevice } from "../system/useDevice";
import { useBrightness, useVolume } from "../system/useScalar";
import { useBattery } from "../system/useBattery";
import { useCpu } from "../system/useCpu";
import { useEco } from "../system/useEco";
import { noteManualBrightness } from "../system/ecoAmbient";
import { useColores } from "../system/useColores";
import { registerBlock } from "../customize/blocks";
import { useLayout } from "../customize/store";
import { usePowerPresence } from "../power/presence";
import { subitemHidden } from "../customize/layout";

const EcoBlock: FC = () => {
  const eco = useEco();
  const brightness = useBrightness();
  if (!eco.state) return null;
  return (
    <EcoCard
      state={eco.state}
      onToggle={(en) => eco.toggle(en, brightness.percent)}
    />
  );
};

const BatteryBlock: FC = () => {
  const { t } = useI18n();
  const battery = useBattery();
  const layout = useLayout();
  if (!battery.state) return null;
  const b = battery.state.battery;
  const summary = b?.present
    ? `${b.percent === null ? "—" : `${b.percent}%`} · ${t(`system.battery.${batteryStatusKey(b.status, b.ac_online)}`)}`
    : "—";
  return (
    <Collapsible id="battery" icon={<LuBatteryFull size={16} />} title={t("system.battery.title")} summary={summary}>
      <BatteryCard
        state={battery.state}
        onSetLimit={battery.setLimit}
        onSetFullChargeOnce={battery.setFullChargeOnce}
        hideHealth={subitemHidden(layout.subitems, "battery", "health")}
        hideLimitControl={subitemHidden(layout.subitems, "battery", "limit")}
      />
    </Collapsible>
  );
};

const CpuControls: FC = () => {
  const { t } = useI18n();
  const cpu = useCpu();
  const cs = cpu.state;
  usePowerPresence("cpu", !!cs && (cs.smt.supported || cs.boost.supported || cs.cores_supported !== false || !!cs.frequency?.supported));
  if (!cs) return null;
  const summary = `${cs.cores ?? "—"} ${t("system.cpu.coresWord")} · ${t("system.cpu.turbo")} ${cs.boost.enabled ? t("system.on") : t("system.off")}`;
  return (
    <Collapsible id="cpu" icon={<LuCpu size={16} />} title={t("system.cpu.title")} summary={summary}>
      <CpuCard
        state={cs}
        onSetSmt={cpu.setSmt}
        onSetBoost={cpu.setBoost}
        onSetCores={cpu.setCores}
        onSetFrequencyManual={cpu.setFrequencyManual}
        onSetFrequency={cpu.setFrequency}
      />
    </Collapsible>
  );
};

const BrightnessBlock: FC = () => {
  const { t } = useI18n();
  const brightness = useBrightness();
  return (
    <PanelSectionRow>
      <ValueBar
        icon={<LuSun size={16} />}
        label={t("system.brightness")}
        percent={brightness.percent}
        onChange={(pct) => {
          noteManualBrightness(pct);
          brightness.set(pct);
        }}
        disabled={!brightness.supported}
        loading={brightness.loading}
        unavailableLabel={t("system.unavailable")}
      />
      {brightness.supported && <AdaptiveBrightness />}
    </PanelSectionRow>
  );
};

/** These cards live in Power, but System is what turns them on and off. */
const useProcessorOn = () => !useModules().has("system");

const CpuBlock: FC = () => (useProcessorOn() ? <CpuControls /> : null);

const GpuBlock: FC = () => (useProcessorOn() ? <GpuClockCard /> : null);

const VolumeBlock: FC = () => {
  const { t } = useI18n();
  const volume = useVolume();
  return (
    <PanelSectionRow>
      <ValueBar
        icon={<LuVolume2 size={16} />}
        label={t("system.volume")}
        percent={volume.percent}
        onChange={volume.set}
        disabled={!volume.supported}
        loading={volume.loading}
        unavailableLabel={t("system.unavailable")}
      />
    </PanelSectionRow>
  );
};

const ColoresBlock: FC = () => {
  const colores = useColores();
  if (!colores.hasRgb) return null;
  return (
    <ColoresCard
      state={colores.state}
      onInstall={colores.install}
      onOpen={colores.open}
      onOpenStore={colores.openStore}
    />
  );
};

const ConsoleLightBlock: FC = () => {
  const ps5 = useConsole();
  if (!ps5.state?.led?.supported) return null;
  return <ConsoleLightCard state={ps5.state} onPick={ps5.setLight} />;
};

const ConsoleTempsBlock: FC = () => {
  const ps5 = useConsole();
  const temps = ps5.state?.temps;
  if (!ps5.state?.supported || !temps) return null;
  return <ConsoleTempsCard apu={temps.apu} ssd={temps.ssd} apuHistory={ps5.apu} ssdHistory={ps5.ssd} />;
};

const ConsoleThermalBlock: FC = () => {
  const ps5 = useConsole();
  const guard = ps5.state?.guard;
  if (!ps5.state?.supported || !guard || !(guard.fan_supported || guard.alarm_supported)) return null;
  return <ConsoleThermalCard state={ps5.state} onChange={ps5.setGuard} />;
};

export function registerSystemBlocks(): void {
  registerBlock("eco", { sectionId: "system", Component: EcoBlock });
  registerBlock("battery", { sectionId: "system", Component: BatteryBlock });
  registerBlock("cpu", { sectionId: "power", Component: CpuBlock, useAvailable: useProcessorOn });
  registerBlock("gpu", { sectionId: "power", Component: GpuBlock, useAvailable: useProcessorOn });
  registerBlock("brightness", { sectionId: "system", Component: BrightnessBlock });
  registerBlock("volume", { sectionId: "system", Component: VolumeBlock });
  registerBlock("colores", {
    sectionId: "system",
    Component: ColoresBlock,
    useAvailable: () => deviceHasRgb(useDevice()),
  });
  const isPs5 = () => useDevice()?.key === "playstation_5";
  registerBlock("consoleLight", { sectionId: "system", Component: ConsoleLightBlock, useAvailable: isPs5 });
  registerBlock("consoleTemps", { sectionId: "system", Component: ConsoleTempsBlock, useAvailable: isPs5 });
  registerBlock("consoleThermal", { sectionId: "system", Component: ConsoleThermalBlock, useAvailable: isPs5 });
}
