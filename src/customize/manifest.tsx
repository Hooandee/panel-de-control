import type { DeviceInfo } from "../api";
import { ReactNode } from "react";
import {
  LuGauge, LuSlidersHorizontal, LuFan, LuSettings,
  LuLeaf, LuBatteryCharging, LuBatteryFull, LuCpu, LuSun, LuVolume2, LuWind, LuThermometer, LuChartSpline,
  LuLightbulb, LuLamp, LuShieldAlert, LuPalette, LuGamepad2, LuMemoryStick, LuActivity, LuHeartPulse, LuAudioLines,
  LuSparkles, LuMoon, LuReplace, LuSlidersVertical, LuRocket, LuLayoutDashboard, LuPaintbrush, LuPuzzle, LuHardDrive, LuScaling,
  LuMonitorCog, LuTimer, LuImage, LuRadio, LuGrid3X3,
} from "react-icons/lu";
import type { SectionIcon } from "../sections/types";
import type { LearningTag } from "../learning/logic";
import type { ModuleId } from "./moduleLogic";

export interface ItemMeta {
  id: string;
  labelKey: string;
  icon: ReactNode;
}
export interface TabMeta {
  id: string;
  labelKey: string;
  descriptionKey: string;
  accent: string;
  icon: SectionIcon;
  learningTags?: readonly LearningTag[];
}
export interface BlockDef extends ItemMeta {
  desktopOnly?: boolean;
  handheldOnly?: boolean;
  alwaysPresent?: boolean;
  learningTags?: readonly LearningTag[];
}
export interface SubitemMeta extends ItemMeta {
  moduleId?: ModuleId;
  capability?: "chargeLimit";
}

export const PINNED_TAB = "settings";

// With its master switch off Potencia becomes monitor-only, so it is never auto-hidden.
export const POWER_TAB = "power";

const ICON = 15;

// Kept apart from the section components so the editor can read tabs without a circular import.
export const TABS: TabMeta[] = [
  { id: "power", labelKey: "nav.power", descriptionKey: "nav.power.desc", accent: "#287d8c", icon: (size) => <LuGauge size={size} />, learningTags: ["tdp"] },
  { id: "system", labelKey: "nav.system", descriptionKey: "nav.system.desc", accent: "#647084", icon: (size) => <LuSlidersHorizontal size={size} /> },
  { id: "display", labelKey: "nav.display", descriptionKey: "nav.display.desc", accent: "#a05f79", icon: (size) => <LuPalette size={size} /> },
  { id: "fans", labelKey: "nav.fans", descriptionKey: "nav.fans.desc", accent: "#39796e", icon: (size) => <LuFan size={size} />, learningTags: ["fans"] },
  { id: "audio", labelKey: "nav.audio", descriptionKey: "nav.audio.desc", accent: "#96713e", icon: (size) => <LuAudioLines size={size} /> },
  { id: "mandos", labelKey: "nav.mandos", descriptionKey: "nav.mandos.desc", accent: "#64609b", icon: (size) => <LuGamepad2 size={size} /> },
  { id: "hud", labelKey: "nav.hud", descriptionKey: "nav.hud.desc", accent: "#3e7e5e", icon: (size) => <LuLayoutDashboard size={size} /> },
  { id: "params", labelKey: "nav.params", descriptionKey: "nav.params.desc", accent: "#955e44", icon: (size) => <LuRocket size={size} /> },
  { id: "upscalers", labelKey: "nav.upscalers", descriptionKey: "nav.upscalers.desc", accent: "#b0533f", icon: (size) => <LuScaling size={size} /> },
  { id: "cleaner", labelKey: "nav.cleaner", descriptionKey: "nav.cleaner.desc", accent: "#507e86", icon: (size) => <LuHardDrive size={size} /> },
  { id: "accessories", labelKey: "nav.accessories", descriptionKey: "nav.accessories.desc", accent: "#7a5fb0", icon: (size) => <LuGrid3X3 size={size} /> },
  { id: "ambient", labelKey: "nav.ambient", descriptionKey: "nav.ambient.desc", accent: "#5f7fb0", icon: (size) => <LuImage size={size} /> },
  { id: "themes", labelKey: "nav.themes", descriptionKey: "nav.themes.desc", accent: "#925783", icon: (size) => <LuPaintbrush size={size} /> },
  { id: "settings", labelKey: "nav.settings", descriptionKey: "nav.settings.desc", accent: "#626b73", icon: (size) => <LuSettings size={size} /> },
];

export const CATEGORY_IDS = TABS.map((t) => t.id).filter((id) => id !== PINNED_TAB);

export const SECTION_BLOCKS: Record<string, BlockDef[]> = {
  power: [
    { id: "desktopPower", labelKey: "desktop.power.title", icon: <LuGauge size={ICON} />, desktopOnly: true, learningTags: ["tdp"] },
    { id: "autoTdp", labelKey: "tdp.auto.title", icon: <LuActivity size={ICON} />, handheldOnly: true, learningTags: ["tdp"] },
    { id: "fpsLimit", labelKey: "power.fps.title", icon: <LuTimer size={ICON} />, handheldOnly: true },
    { id: "cpu", labelKey: "system.cpu.title", icon: <LuCpu size={ICON} /> },
    { id: "gpu", labelKey: "gpu.clock.title", icon: <LuMemoryStick size={ICON} /> },
    {
      id: "steamPerformance",
      labelKey: "steam.performance.title",
      icon: <LuMonitorCog size={ICON} />,
      alwaysPresent: true,
      learningTags: [],
    },
  ],
  system: [
    { id: "eco", labelKey: "system.eco.title", icon: <LuLeaf size={ICON} /> },
    { id: "battery", labelKey: "system.battery.title", icon: <LuBatteryFull size={ICON} /> },
    { id: "brightness", labelKey: "system.brightness", icon: <LuSun size={ICON} /> },
    { id: "volume", labelKey: "system.volume", icon: <LuVolume2 size={ICON} /> },
    { id: "colores", labelKey: "system.rgb.title", icon: <LuLightbulb size={ICON} /> },
    { id: "consoleLight", labelKey: "console.light.title", icon: <LuLamp size={ICON} /> },
    { id: "consoleTemps", labelKey: "console.temps.title", icon: <LuThermometer size={ICON} /> },
    { id: "consoleThermal", labelKey: "console.guard.title", icon: <LuShieldAlert size={ICON} /> },
  ],
  fans: [
    { id: "fanRpm", labelKey: "customize.block.fanRpm", icon: <LuWind size={ICON} />, learningTags: ["fans"] },
    { id: "temps", labelKey: "customize.block.temps", icon: <LuThermometer size={ICON} />, learningTags: ["fans"] },
    { id: "curve", labelKey: "fans.curve.title", icon: <LuChartSpline size={ICON} />, learningTags: ["fans"] },
  ],
  display: [
    { id: "oled", labelKey: "display.oled.title", icon: <LuSparkles size={ICON} /> },
    { id: "color", labelKey: "customize.block.color", icon: <LuPalette size={ICON} /> },
    { id: "hdr", labelKey: "display.hdr", icon: <LuSun size={ICON} /> },
    { id: "night", labelKey: "display.night", icon: <LuMoon size={ICON} /> },
  ],
  mandos: [
    { id: "manager", labelKey: "customize.block.manager", icon: <LuGamepad2 size={ICON} /> },
    { id: "remap", labelKey: "mandos.remap.title", icon: <LuReplace size={ICON} /> },
    { id: "settings", labelKey: "mandos.settings.title", icon: <LuSlidersVertical size={ICON} /> },
    { id: "magicModules", labelKey: "mandos.modules.title", icon: <LuPuzzle size={ICON} /> },
  ],
};

export function blocksForSection(sectionId: string, desktopMode = false): BlockDef[] {
  return (SECTION_BLOCKS[sectionId] ?? []).filter((block) =>
    (!block.desktopOnly || desktopMode) && (!block.handheldOnly || !desktopMode));
}

export function customizationBlocks(
  sectionId: string,
  desktopMode: boolean,
  presentIds: string[] | null,
): BlockDef[] {
  const blocks = blocksForSection(sectionId, desktopMode);
  if (!presentIds) return blocks;
  return blocks.filter((block) => (
    block.desktopOnly || block.alwaysPresent || presentIds.includes(block.id)
  ));
}

export const SUBITEMS: Record<string, SubitemMeta[]> = {
  battery: [
    { id: "health", labelKey: "system.battery.healthGroup", icon: <LuHeartPulse size={ICON} /> },
    {
      id: "limit",
      labelKey: "system.battery.limit",
      icon: <LuBatteryCharging size={ICON} />,
      moduleId: "chargeLimit",
      capability: "chargeLimit",
    },
  ],
};

export function subitemsFor(blockId: string, chargeLimitSupported: boolean): SubitemMeta[] {
  return (SUBITEMS[blockId] ?? []).filter(
    (item) => item.capability !== "chargeLimit" || chargeLimitSupported,
  );
}

export function blockOrder(sectionId: string, desktopMode = false): string[] {
  return blocksForSection(sectionId, desktopMode).map((b) => b.id);
}

export const PICKABLE_BLOCKS: Record<string, BlockDef[]> = {
  ...SECTION_BLOCKS,
  power: [
    { id: "tdp", labelKey: "customize.block.tdp", icon: <LuGauge size={ICON} />, handheldOnly: true, learningTags: ["tdp"] },
    { id: "tdpWatts", labelKey: "customize.block.tdpWatts", icon: <LuGauge size={ICON} />, handheldOnly: true, learningTags: ["tdp"] },
    ...SECTION_BLOCKS.power,
  ],
  ambient: [
    { id: "ambientPlayer", labelKey: "ambient.player.title", icon: <LuRadio size={ICON} /> },
  ],
};

export function blockAvailableInMode(id: string, desktopMode: boolean): boolean {
  for (const blocks of Object.values(PICKABLE_BLOCKS)) {
    const block = blocks.find((candidate) => candidate.id === id);
    if (!block) continue;
    return (!block.desktopOnly || desktopMode) && (!block.handheldOnly || !desktopMode);
  }
  return true;
}

type PowerCapabilities = Pick<DeviceInfo, "monitor_only_power_fans" | "capped_ryzenadj_max_w">;

export function powerMonitorOnlyOnDevice(device: PowerCapabilities | null): boolean {
  return device?.monitor_only_power_fans === true && device.capped_ryzenadj_max_w == null;
}

const MONITOR_ONLY_CONTROL_BLOCKS = new Set(["curve", "desktopPower", "gpu"]);
const TDP_CONTROL_BLOCKS = new Set(["autoTdp", "tdpWatts"]);

export function blockAvailableOnDevice(id: string, device: PowerCapabilities | null): boolean {
  if (!device?.monitor_only_power_fans) return true;
  return !MONITOR_ONLY_CONTROL_BLOCKS.has(id)
    && (!TDP_CONTROL_BLOCKS.has(id) || !powerMonitorOnlyOnDevice(device));
}

export function pickableBlocksForSection(
  sectionId: string,
  desktopMode: boolean,
  presentIds: string[] | null,
): BlockDef[] {
  if (sectionId === "power" && !desktopMode) {
    const tdpBlocks = PICKABLE_BLOCKS.power.filter((block) => block.id === "tdp" || block.id === "tdpWatts");
    return [...tdpBlocks, ...customizationBlocks(sectionId, false, presentIds)];
  }
  return customizationBlocks(sectionId, desktopMode, presentIds);
}
