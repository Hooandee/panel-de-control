import type { CssLoaderSnapshot, CssLoaderTheme } from "./cssLoaderTypes";
import type { ThemeChannelOffer, ThemeChannels } from "./themeChannels";
import type { PublishedEarlyTheme, PublishedThemeRelease, ThemePublicationState } from "./remotePublication";

export interface ThemeCardModel {
  id: string;
  release: PublishedThemeRelease;
  installed: boolean;
  active: boolean;
  installedVersion?: string;
  targetVersion?: string;
  installable: boolean;
  versionRelation: "not-installed" | "current" | "update-available" | "local-newer" | "unknown";
  updateAvailable: boolean;
  cssLoaderTheme?: CssLoaderTheme;
  early?: { version: string; installable: boolean };
  earlyOnly?: boolean;
  /**
   * The installed copy is an early build and a newer early is published. It never comes as a download:
   * the user fetches the zip and uses «Instalar desde archivo».
   */
  earlyUpdateAvailable?: boolean;
  /**
   * The publication is the copy saved on this device because the channel could not be reached:
   * "no update" means "not checked", never "up to date".
   */
  offline?: boolean;
  /** Set when the signed list names this theme: what to install then comes from its channel, not from the catalog. */
  channel?: ThemeChannelOffer & { linked: boolean };
}

interface SemanticVersion {
  major: bigint;
  minor: bigint;
  patch: bigint;
  prerelease: string[];
}

const SEMANTIC_VERSION = /^v?(\d+)\.(\d+)\.(\d+)(?:-([0-9A-Za-z.-]+))?$/;

function parseSemanticVersion(value: string): SemanticVersion | null {
  const match = SEMANTIC_VERSION.exec(value);
  if (!match) return null;
  return {
    major: BigInt(match[1]),
    minor: BigInt(match[2]),
    patch: BigInt(match[3]),
    prerelease: match[4]?.split(".") ?? [],
  };
}

function compareIdentifier(left: string, right: string): number {
  const numeric = /^\d+$/;
  const leftNumber = numeric.test(left) ? BigInt(left) : null;
  const rightNumber = numeric.test(right) ? BigInt(right) : null;
  if (leftNumber !== null && rightNumber !== null) return leftNumber < rightNumber ? -1 : leftNumber > rightNumber ? 1 : 0;
  if (leftNumber !== null) return -1;
  if (rightNumber !== null) return 1;
  return left.localeCompare(right, "en");
}

export function compareVersions(leftValue: string, rightValue: string): number | null {
  const left = parseSemanticVersion(leftValue);
  const right = parseSemanticVersion(rightValue);
  if (!left || !right) return null;
  for (const key of ["major", "minor", "patch"] as const) {
    if (left[key] < right[key]) return -1;
    if (left[key] > right[key]) return 1;
  }
  if (left.prerelease.length === 0 || right.prerelease.length === 0) {
    return left.prerelease.length === right.prerelease.length ? 0 : left.prerelease.length ? -1 : 1;
  }
  for (let index = 0; index < Math.max(left.prerelease.length, right.prerelease.length); index += 1) {
    if (left.prerelease[index] === undefined) return -1;
    if (right.prerelease[index] === undefined) return 1;
    const comparison = compareIdentifier(left.prerelease[index], right.prerelease[index]);
    if (comparison !== 0) return comparison;
  }
  return 0;
}

function usableThemes(publication: ThemePublicationState): readonly PublishedThemeRelease[] {
  return publication.status === "published" || publication.status === "cached"
    ? publication.themes
    : [];
}

function earlyThemes(publication: ThemePublicationState): readonly PublishedEarlyTheme[] {
  return publication.status === "published" || publication.status === "cached"
    ? publication.early ?? []
    : [];
}

function earlyOnlyThemes(publication: ThemePublicationState): PublishedEarlyTheme[] {
  const stable = usableThemes(publication);
  const stableIds = new Set(stable.map((release) => release.catalogId));
  const early = new Map(earlyThemes(publication).map((theme) => [theme.catalogId, theme]));
  return [...early.values()].filter((theme) => !stableIds.has(theme.catalogId)
    && !stable.some((release) => release.cssLoaderName === theme.release.cssLoaderName));
}

/** Themes that only the signed list names. */
function channelOnlyThemes(publication: ThemePublicationState, channels: ThemeChannels | null): PublishedThemeRelease[] {
  if (!channels || (publication.status !== "published" && publication.status !== "cached")) return [];
  const listed = [...usableThemes(publication), ...earlyOnlyThemes(publication).map((theme) => theme.release)];
  return Object.values(channels.themes).flatMap(({ release }) => release && !listed.some((theme) => (
    theme.catalogId === release.catalogId || theme.cssLoaderName === release.cssLoaderName
  )) ? [release] : []);
}

/** Catalog group of the on-screen keyboard themes: listed under Keyboards, and only one of them is on at a time. */
export const KEYBOARD_THEME_GROUP = "keyboard";

export function isKeyboardTheme(release: Pick<PublishedThemeRelease, "exclusiveGroup">): boolean {
  return release.exclusiveGroup === KEYBOARD_THEME_GROUP;
}

/** Every Hooandee theme Panel manages: the stable catalog, the early list and the signed list. */
export function managedThemeReleases(
  publication: ThemePublicationState,
  channels: ThemeChannels | null,
): readonly PublishedThemeRelease[] {
  return [
    ...usableThemes(publication),
    ...earlyOnlyThemes(publication).map((theme) => theme.release),
    ...channelOnlyThemes(publication, channels),
  ];
}

/**
 * An installed early build is behind the published early. A solo-early install is always an early build;
 * on a catalog theme only an install newer than the stable release can be one. Like stable updates, only
 * an early this Panel can install is offered.
 */
function earlyUpdateAvailable(
  installed: CssLoaderTheme | undefined,
  early: PublishedEarlyTheme | undefined,
  onlyEarly: boolean,
  versionRelation: ThemeCardModel["versionRelation"],
): boolean {
  if (!installed || !early || early.release.compatibility !== "compatible") return false;
  if (!onlyEarly && versionRelation !== "local-newer") return false;
  const comparison = compareVersions(installed.version, early.earlyVersion);
  return comparison !== null && comparison < 0;
}

const CHANNEL_RELATION = { install: "not-installed", update: "update-available", return: "local-newer", needs_panel: "unknown", none: "current" } as const;

function channelCard(
  release: PublishedThemeRelease,
  installed: CssLoaderTheme | undefined,
  offer: ThemeChannelOffer,
  linked: boolean,
  earlyOnly: boolean,
  offline: boolean,
): ThemeCardModel {
  // The offer was worked out a moment ago: it does not apply to a theme installed or removed since.
  const current = offer.action === "none" || offer.action === "needs_panel" || (offer.action === "install") === !installed;
  const action = current && offer.version !== installed?.version ? offer.action : "none";
  const { stable, early } = offer.versions;
  return {
    id: release.catalogId,
    release: {
      ...release,
      publishedVersion: (offer.versions[offer.channel] ?? stable)!,
      notes: offer.notes,
    },
    installed: installed !== undefined,
    active: installed?.enabled ?? false,
    installable: action !== "needs_panel",
    versionRelation: installed ? CHANNEL_RELATION[action] : "not-installed",
    updateAvailable: action === "update",
    ...(installed ? { installedVersion: installed.version, cssLoaderTheme: installed } : {}),
    ...(offer.version && action !== "none" && action !== "needs_panel" ? { targetVersion: offer.version } : {}),
    ...(early && early !== stable ? { early: { version: early, installable: action !== "needs_panel" } } : {}),
    earlyOnly,
    earlyUpdateAvailable: action === "update" && offer.channel === "early" && early !== stable,
    offline,
    channel: { ...offer, action, linked, hold: offer.hold && offer.hold.version === installed?.version ? offer.hold : null },
  };
}

export function deriveThemeCards(
  publication: ThemePublicationState,
  snapshot: CssLoaderSnapshot,
  channels: ThemeChannels | null = null,
): ThemeCardModel[] {
  const installed = snapshot.status === "ready"
    ? new Map(snapshot.themes.map((theme) => [theme.name, theme]))
    : new Map<string, CssLoaderTheme>();
  const early = new Map(earlyThemes(publication).map((theme) => [theme.catalogId, theme]));
  const stable = usableThemes(publication);
  const earlyOnly = earlyOnlyThemes(publication);
  return [
    ...stable.map((release) => ({ release, earlyOnly: false })),
    ...earlyOnly.map((theme) => ({ release: theme.release, earlyOnly: true })),
    ...channelOnlyThemes(publication, channels).map((release) => ({
      release,
      earlyOnly: channels?.themes[release.catalogId]?.versions.stable === undefined,
    })),
  ].map(({ release, earlyOnly: onlyEarly }) => {
    const cssLoaderTheme = installed.get(release.cssLoaderName);
    const earlyTheme = early.get(release.catalogId);
    const offer = channels?.themes[release.catalogId];
    if (offer && channels) return channelCard(release, cssLoaderTheme, offer, channels.linked, onlyEarly, publication.status === "cached");
    const installable = !onlyEarly && release.compatibility === "compatible";
    const targetVersion = installable ? release.publishedVersion : undefined;
    const comparison = cssLoaderTheme && targetVersion
      ? compareVersions(cssLoaderTheme.version, targetVersion)
      : null;
    const versionRelation: ThemeCardModel["versionRelation"] = !cssLoaderTheme
      ? "not-installed"
      : !targetVersion || comparison === null
        ? "unknown"
        : comparison < 0
          ? "update-available"
          : comparison > 0
            ? "local-newer"
            : "current";
    return {
      id: release.catalogId,
      release,
      installed: cssLoaderTheme !== undefined,
      active: cssLoaderTheme?.enabled ?? false,
      installable,
      versionRelation,
      updateAvailable: versionRelation === "update-available",
      ...(cssLoaderTheme ? { installedVersion: cssLoaderTheme.version, cssLoaderTheme } : {}),
      ...(targetVersion ? { targetVersion } : {}),
      ...(earlyTheme ? { early: { version: earlyTheme.earlyVersion, installable: earlyTheme.release.compatibility === "compatible" } } : {}),
      earlyOnly: onlyEarly,
      earlyUpdateAvailable: earlyUpdateAvailable(cssLoaderTheme, earlyTheme, onlyEarly, versionRelation),
      offline: publication.status === "cached",
    };
  });
}
