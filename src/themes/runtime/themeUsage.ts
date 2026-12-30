import contract from "../../../shared/contracts/analytics/v1.json";
import { analyticsConsent, trackProductEvent } from "../../system/productAnalytics";

/**
 * Which parts of a theme get used, for the opt-out usage analytics. The theme names a part each time it is opened;
 * Panel counts it once a day, restarts included, drops any name outside the shared contract and writes nothing to the
 * journal.
 */
export interface ThemeUsageAccess {
  record(area: string): void;
}

export interface ThemeUsageProvider {
  forTheme(catalogId: string): Readonly<ThemeUsageAccess>;
}

const AREAS: ReadonlySet<string> = new Set(contract.values.theme_area);

const STORAGE_KEY = "pdc-theme-usage";

function countedOn(day: string): Set<string> {
  try {
    const saved = JSON.parse(localStorage.getItem(STORAGE_KEY) ?? "null");
    if (saved?.day === day && Array.isArray(saved.areas)) return new Set(saved.areas);
  } catch { /* unreadable: the day starts again */ }
  return new Set();
}

export function createThemeUsage(today: () => string = () => new Date().toDateString()): ThemeUsageProvider {
  let counted = new Set<string>(), day = "";
  return {
    forTheme: catalogId => Object.freeze({
      record(area: string) {
        const value = `${catalogId.replace(/^hooandee-/, "")}:${area}`, now = today(), allowed = analyticsConsent();
        if (now !== day) { day = now; counted = countedOn(day); }
        // Nothing is remembered before the preference is known: the theme names the part again next time.
        if (!allowed || counted.has(value) || !AREAS.has(value)) return;
        counted.add(value);
        try { localStorage.setItem(STORAGE_KEY, JSON.stringify({ day, areas: [...counted] })); } catch { /* counted in memory */ }
        trackProductEvent("theme_area_used", value, allowed);
      },
    }),
  };
}
