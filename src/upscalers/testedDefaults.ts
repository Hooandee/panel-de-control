import skyrim from "../../game-recipes/guides/489830.json";
import { SKYRIM_STEAM_APP_ID } from "../launch/compose";
import catalog from "../../shared/upscalers/tested-profiles.json";
import { buildBlocker, supportsDllTargets } from "./model";
import type { BuildInfo, GameDetail, UpscalersOverview } from "./types";

type TestedModel = { build: string; model: string | null };
export type TestedDefault = (TestedModel & { mode: "dll" | "optiscaler" }) | { mode: "mako"; render?: number[] };

interface Route {
  input?: string;
  menuName?: string;
  menuEngine?: string;
  dependency?: string;
  userFile?: string;
  modRelease?: string;
  fixedQuality?: boolean;
  requiresTemporalInput?: boolean;
  requiresSkyrimUpscaling?: boolean;
  requiresManagedLaunch?: boolean;
  proxy?: string;
  api?: string;
  exe?: string;
  requiresDx12Config?: boolean;
  signedOnly?: boolean;
  installedOptiScaler?: string;
}

interface DeviceProfile extends Route {
  gpu: string;
  build?: string;
  model?: string | null;
  mode?: string;
  output?: number[];
  render?: number[];
}

interface GameGuidance extends Route {
  name: string;
  profiles: Partial<Record<string, DeviceProfile>>;
}

const games: Partial<Record<string, GameGuidance>> = catalog;

export function gameUpscalerGuidance(detail: GameDetail | null, appid: string, device?: string): GameGuidance | undefined {
  if (!detail || detail.native || (detail.shortcut && !detail.identity?.steam_appid)) return;
  if (appid === SKYRIM_STEAM_APP_ID && (detail.shortcut || !detail.skyrim_upscaling)) return;
  const game: GameGuidance | undefined = appid === SKYRIM_STEAM_APP_ID ? skyrim.testedProfile : games[String(detail.identity?.steam_appid ?? appid)];
  return game && { ...game, ...game.profiles[device ?? ""] };
}

function hasInput(guide: GameGuidance, detail: GameDetail, build: BuildInfo): boolean {
  const plan = detail.solutions?.[build.id];
  const inputs: Record<string, string[] | undefined> = plan?.inputs ?? detail.analysis.inputs;
  if (guide.requiresSkyrimUpscaling && !detail.skyrim_upscaling?.install_ready) return false;
  if (guide.requiresManagedLaunch && !detail.recipe_info?.automatic_builds?.includes(build.id)) return false;
  if (guide.dependency && (!plan?.input_reconciled || !plan.dependencies.includes(guide.dependency))) return false;
  if (guide.requiresTemporalInput && !["dlss", "fsr31", "fsr2", "xess"].some(key => inputs[key]?.length)) return false;
  return !guide.input || !!inputs[guide.input]?.length;
}

export function detectedGameInput(guide: GameGuidance, detail: GameDetail, build: BuildInfo): string | null {
  if (!guide.menuName || !detail.analysis.target || (build.engine ?? "optiscaler") !== (guide.menuEngine ?? "optiscaler")
    || detail.recipe_info?.luma_detected || detail.recipe_info?.automatic?.includes("Luma")) return null;
  return hasInput(guide, detail, build) ? guide.menuName : null;
}

export function needsManualGameConfig(detail: GameDetail): boolean {
  return detail.shortcut || detail.recipe_info?.game_config_matches !== true;
}

type Hardware = Pick<UpscalersOverview, "builds" | "device" | "gpu">;

function availableProfileBuild(detail: GameDetail, overview: Hardware, profile: DeviceProfile): BuildInfo | undefined {
  const build = (detail.builds ?? overview.builds).find(({ id }) => id === profile.build);
  if (!build?.available || !build.supported || detail.failed_builds?.some(entry => entry.build === build.id)) return;
  if (profile.model != null ? !build.models?.includes(profile.model) : build.models?.length) return;
  return build;
}

export function initialBuild(preferred: string, tested?: TestedDefault, keepPreferred = false): TestedModel {
  if (keepPreferred || !tested || tested.mode === "mako") return { build: preferred, model: null };
  return { build: tested.build, model: tested.model };
}

export function skyrimInitialBuild(detail: GameDetail | null, appid: string, overview: Hardware): TestedModel | undefined {
  if (appid !== SKYRIM_STEAM_APP_ID || !detail?.analysis.target) return;
  const profile = gameUpscalerGuidance(detail, appid, overview.device)?.profiles[overview.device ?? ""];
  if (!profile?.build || !profile.model || profile.gpu !== overview.gpu) return;
  if (!availableProfileBuild(detail, overview, profile)) return;
  return { build: profile.build, model: profile.model };
}

export function testedDefault(detail: GameDetail | null, appid: string, overview: Hardware, spatialOutput: [number, number] | null = null, reshadeRedirected = false): TestedDefault | undefined {
  const guide = gameUpscalerGuidance(detail, appid, overview.device);
  const tested = guide?.profiles[overview.device ?? ""];
  if (!detail?.analysis.target || !guide || !tested || tested.gpu !== overview.gpu || detail.recipe_info?.broken) return;
  if (tested.mode === "mako") {
    if (spatialOutput && !detail.analysis.foreign && tested.output?.every((pixels, i) => pixels === spatialOutput[i])) return { mode: "mako", render: tested.render };
    return;
  }
  if (!tested.build || tested.model === undefined) return;
  const build = availableProfileBuild(detail, overview, tested);
  if (!build) return;
  if (detail.install?.build === tested.build && detail.install.status === "broken") return;
  const mode = build.engine ?? "optiscaler";
  if (mode !== "optiscaler" && mode !== "dll") return;
  if (mode === "dll" && !supportsDllTargets(build, detail.analysis.dll_targets ?? [])) return;
  const plan = detail.solutions?.[build.id];
  if (plan?.blocked_reason || plan?.warning_reason === "recipe_api_conflict" || detail.recipe_info?.blocked
    || buildBlocker(build, plan?.inputs ?? detail.analysis.inputs) || !hasInput(guide, detail, build)) return;
  if (guide.menuName && mode === "optiscaler" && !detectedGameInput(guide, detail, build)) return;
  if (guide.installedOptiScaler) {
    const install = detail.install;
    const release = install?.components?.find(component => component.id === install.archive)?.version;
    if (install?.build !== tested.build || release?.match(/\d+\.\d+\.\d+/)?.[0] !== guide.installedOptiScaler) return;
  }
  if (guide.signedOnly && detail.analysis.anti_cheat_kind !== "signed_only") return;
  if (guide.api && plan?.effective_api !== guide.api) return;
  if (guide.exe && detail.analysis.exe?.split("/").pop()?.toLowerCase() !== guide.exe) return;
  if (guide.proxy && detail.recipe_info?.proxy !== guide.proxy) return;
  if (guide.userFile && !detail.recipe_info?.user_files?.some(file => file.id === guide.userFile && file.state === "ready"
    && file.installed_version === file.version && plan?.dependencies.includes(file.id))) return;
  if (guide.modRelease && detail.mod?.tested_release !== guide.modRelease) return;
  if ((guide.dependency || guide.userFile) && reshadeRedirected) return;
  const components = detail.recipe_info?.windows_components;
  if (guide.dependency && detail.install && components && components !== "ready") return;
  if (guide.requiresDx12Config && needsManualGameConfig(detail)) return;
  return { mode, build: tested.build, model: tested.model };
}
