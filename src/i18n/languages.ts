export const LANGUAGE_OPTIONS = [
  { data: "es", label: "Español" },
  { data: "en", label: "English" },
  { data: "it", label: "Italiano" },
  { data: "de", label: "Deutsch" },
  { data: "pt-BR", label: "Português (Brasil)" },
  { data: "fr", label: "Français" },
  { data: "zh-TW", label: "繁體中文 (台灣)" },
] as const;

export type Lang = (typeof LANGUAGE_OPTIONS)[number]["data"];

export const SUPPORTED_LANGUAGES: readonly Lang[] = LANGUAGE_OPTIONS.map(({ data }) => data);
