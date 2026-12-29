import type { CssLoaderPatch } from "./cssLoaderTypes";
import { patchLabelGroup, type ThemePatchLabels } from "./themePatchLabels";

export type ThemePatchGroupId = "appearance" | "gameDetails" | "grid" | "animations" | "performance" | "compatibility" | "sections" | "extra";

export interface ThemePatchGroup {
  id: ThemePatchGroupId;
  patches: CssLoaderPatch[];
}

const GROUP_ORDER: readonly ThemePatchGroupId[] = [
  "appearance",
  "gameDetails",
  "grid",
  "animations",
  "performance",
  "compatibility",
  "sections",
  "extra",
];

const GROUP_MATCHERS: Readonly<Record<Exclude<ThemePatchGroupId, "appearance" | "sections" | "extra">, RegExp>> = {
  gameDetails: /^ficha: /,
  grid: /grid|parrilla|cover|portada|carátula|caratula|column|row|fila|library|biblioteca|card|tarjeta/,
  animations: /anim|motion|movimiento|flota|float|transition|transición|transicion|spring|parallax/,
  performance: /performance|rendimiento|quality|calidad|blur|desenfoque|effect|efecto|fps|budget/,
  compatibility: /compat|navigation|navegación|navegacion|fallback|legacy|steam|decky/,
};

const SECTION_PATCH_PREFIX = "Estilizar ";

function groupForPatch(patch: CssLoaderPatch, themeId: string | undefined, labels: ThemePatchLabels): ThemePatchGroupId {
  if (patchLabelGroup(labels, patch.name) === "extra") return "extra";
  if (themeId?.startsWith("hooandee-") && patch.type === "checkbox" && patch.name.startsWith(SECTION_PATCH_PREFIX)) {
    return "sections";
  }
  const name = patch.name.toLocaleLowerCase();
  for (const group of Object.keys(GROUP_MATCHERS) as Exclude<ThemePatchGroupId, "appearance" | "sections" | "extra">[]) {
    if (GROUP_MATCHERS[group].test(name)) return group;
  }
  return "appearance";
}

export function groupThemePatches(
  patches: readonly CssLoaderPatch[],
  themeId?: string,
  labels: ThemePatchLabels = {},
): ThemePatchGroup[] {
  const grouped = new Map(GROUP_ORDER.map((id) => [id, [] as CssLoaderPatch[]]));
  const hooandeeTheme = themeId?.startsWith("hooandee-") ?? false;
  for (const patch of patches) {
    if (hooandeeTheme && patch.type === "none") continue;
    grouped.get(groupForPatch(patch, themeId, labels))?.push(patch);
  }
  return GROUP_ORDER
    .map((id) => ({ id, patches: grouped.get(id) ?? [] }))
    .filter((group) => group.patches.length > 0);
}
