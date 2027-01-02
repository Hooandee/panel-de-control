export const THEME_RUNTIME_SURFACES = [
  "library",
  "library-grid",
  "game-details",
  "settings",
] as const;

export type ThemeRuntimeSurface = typeof THEME_RUNTIME_SURFACES[number];

export type ThemeInstallRequest =
  | {
    kind: "official-remote";
    channelId: "panel-pages-v1";
    catalogId: string;
    expectedVersion: string;
  }
  | { kind: "channel"; catalogId: string; expectedVersion: string }
  | { kind: "early-archive"; catalogId: string; archivePath: string };
