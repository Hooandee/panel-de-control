import type { Lang } from "./languages";

// Generic Portuguese intentionally stays unmatched so pt-PT is never mistaken for pt-BR.
// Traditional Chinese (tchinese, zh-TW, zh-Hant) intentionally stays unmatched too.
export function steamLangToLang(raw: string | null | undefined): Lang {
  const v = (raw ?? "").trim().toLowerCase().replace(/_/g, "-");
  if (v === "en" || v.startsWith("english")) return "en";
  if (v === "it" || v.startsWith("italian")) return "it";
  if (v === "de" || v.startsWith("german")) return "de";
  if (v === "fr" || v.startsWith("french")) return "fr";
  if (v === "pt-br" || v === "brazilian" || v === "brazilian portuguese") return "pt-BR";
  if (
    v === "zh-cn" || v === "zh-hans" || v === "zh" || v === "schinese"
    || v === "chinese" || v === "simplified chinese" || v === "simplified"
  ) return "zh-CN";
  return "es";
}
