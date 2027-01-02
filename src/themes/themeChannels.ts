import { publicationTheme, type PublishedNotes, type PublishedThemeRelease } from "./remotePublication";

export type ChannelName = "stable" | "early";

export interface ThemeChannelOffer {
  channel: ChannelName;
  versions: Readonly<Partial<Record<ChannelName, string>>>;
  action: "none" | "install" | "update" | "return" | "needs_panel";
  version: string | null;
  source: "pages" | "connect" | null;
  notes: PublishedNotes;
  /** An early build that may not stay on, and why. Only for themes with no stable version to go back to. */
  hold: { version: string; reason: HoldReason } | null;
  /** The early build this person may install again without access to the newer ones. */
  kept: string | null;
  /** How the list presents the theme, for the ones no catalog names. */
  release: PublishedThemeRelease | null;
}

export type HoldReason = "no_access" | "relink" | "unlinked";

/** What each theme's channel offers on this device. Null when the release list cannot be read: only the catalog counts. */
export interface ThemeChannels {
  linked: boolean;
  themes: Readonly<Record<string, ThemeChannelOffer>>;
}

export interface ConnectLink {
  userCode: string;
  url: string;
  expiresIn: number;
  interval: number;
}

export type ConnectAccess = "granted" | "none" | "relink" | "unverified";

/** Why this console stopped waiting. `cancelled`: its button. `closed`: left with Back. `gone`: the window went away with nobody closing it. */
export type LinkEnd = "cancelled" | "closed" | "gone" | "expired" | "failed";

export interface ThemeChannelsHost {
  check(force: boolean): Promise<unknown>;
  review(): Promise<unknown>;
  choose(themeId: string, channel: ChannelName): Promise<unknown>;
  access(themeId: string): Promise<unknown>;
  startLink(): Promise<unknown>;
  checkLink(userCode: string): Promise<unknown>;
  cancelLink(reason: LinkEnd, userCode: string): Promise<unknown>;
  unlink(): Promise<unknown>;
}

export class ConnectRefusal extends Error {
  constructor(readonly code: string, readonly retryAfter: number | null = null) {
    super(`Connect refused: ${code}`);
    this.name = "ConnectRefusal";
  }
}

const VERSION = /^(?:0|[1-9]\d*)\.(?:0|[1-9]\d*)\.(?:0|[1-9]\d*)$/;
const ACTIONS = new Set(["none", "install", "update", "return", "needs_panel"]);
const HOLDS = new Set(["no_access", "relink", "unlinked"]);
const ACCESS = new Set(["granted", "none", "relink", "unverified"]);

let configuredHost: ThemeChannelsHost | undefined;

export function configureThemeChannelsHost(host: ThemeChannelsHost): () => void {
  configuredHost = host;
  return () => {
    if (configuredHost === host) configuredHost = undefined;
  };
}

function record(value: unknown): Record<string, unknown> | null {
  return typeof value === "object" && value !== null && !Array.isArray(value) ? value as Record<string, unknown> : null;
}

function presented(fields: Record<string, unknown>): PublishedThemeRelease | null {
  try {
    return publicationTheme(fields);
  } catch {
    return null;
  }
}

function offer(value: unknown): [string, ThemeChannelOffer] | null {
  const raw = record(value);
  const versions = record(raw?.versions);
  if (!raw || !versions || typeof raw.catalogId !== "string" || !ACTIONS.has(raw.action as string)) return null;
  const channel = raw.channel;
  if ((channel !== "stable" && channel !== "early") || typeof (versions[channel] ?? versions.stable) !== "string") return null;
  if (Object.values(versions).some((version) => typeof version !== "string" || !VERSION.test(version))) return null;
  if (raw.action !== "none" && (typeof raw.version !== "string" || !VERSION.test(raw.version))) return null;
  const hold = record(raw.hold);
  return [raw.catalogId, {
    channel,
    versions: versions as ThemeChannelOffer["versions"],
    action: raw.action as ThemeChannelOffer["action"],
    version: raw.action === "none" ? null : raw.version as string,
    source: raw.source === "pages" || raw.source === "connect" ? raw.source : null,
    notes: (record(raw.notes) ?? {}) as PublishedNotes,
    hold: typeof hold?.version === "string" && HOLDS.has(hold.reason as string) ? hold as ThemeChannelOffer["hold"] : null,
    kept: typeof raw.kept === "string" && VERSION.test(raw.kept) ? raw.kept : null,
    release: presented({
      ...record(raw.theme),
      catalogId: raw.catalogId,
      publishedVersion: versions[channel] ?? versions.stable,
      notes: raw.notes,
    }),
  }];
}

export function parseThemeChannels(value: unknown): ThemeChannels | null {
  const raw = record(value);
  if (raw?.status !== "published" || !Array.isArray(raw.themes)) return null;
  return {
    linked: raw.linked === true,
    themes: Object.fromEntries(raw.themes.map(offer).filter((entry) => entry !== null)),
  };
}

async function answer(call: (host: ThemeChannelsHost) => Promise<unknown>): Promise<Record<string, unknown>> {
  if (!configuredHost) throw new ConnectRefusal("unavailable");
  const result = record(await call(configuredHost).catch(() => null));
  if (result?.ok === true) return result;
  throw new ConnectRefusal(
    typeof result?.code === "string" ? result.code : "unavailable",
    typeof result?.retryAfter === "number" ? result.retryAfter : null,
  );
}

/** Everything the screens ask of Connect. Each call answers or throws a ConnectRefusal. */
export const themeChannels = {
  async check(force: boolean): Promise<ThemeChannels | null> {
    return parseThemeChannels(await configuredHost?.check(force).catch(() => null));
  },
  /** True when what may stay on this device may have changed. */
  async review(): Promise<boolean> {
    return await configuredHost?.review().catch(() => false) === true;
  },
  async choose(themeId: string, channel: ChannelName): Promise<void> {
    await answer((host) => host.choose(themeId, channel));
  },
  async access(themeId: string): Promise<ConnectAccess> {
    const { access } = await answer((host) => host.access(themeId));
    if (!ACCESS.has(access as string)) throw new ConnectRefusal("unavailable");
    return access as ConnectAccess;
  },
  async startLink(): Promise<ConnectLink> {
    const { userCode, url, expiresIn, interval } = await answer((host) => host.startLink());
    if (typeof userCode !== "string" || typeof url !== "string" || typeof expiresIn !== "number" || typeof interval !== "number") {
      throw new ConnectRefusal("unavailable");
    }
    return { userCode, url, expiresIn, interval: Math.max(1, interval) };
  },
  async checkLink(userCode: string): Promise<boolean> {
    return (await answer((host) => host.checkLink(userCode))).linked === true;
  },
  async cancelLink(reason: LinkEnd, userCode: string): Promise<void> {
    await answer((host) => host.cancelLink(reason, userCode)).catch(() => undefined);
  },
  async unlink(): Promise<void> {
    await answer((host) => host.unlink());
  },
};

export type ThemeChannelsClient = Pick<typeof themeChannels, "check" | "review" | "choose" | "unlink">;
