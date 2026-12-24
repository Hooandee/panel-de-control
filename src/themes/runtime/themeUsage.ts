import contract from "../../../shared/contracts/analytics/v1.json";
import { analyticsConsent, trackProductEvent } from "../../system/productAnalytics";

/**
 * Which parts of a theme get used, for the opt-out usage analytics. The theme names a part each time it is opened;
 * Panel counts it once a day, drops any name outside the shared contract and writes nothing to the journal.
 */
export interface ThemeUsageAccess {
  record(area: string): void;
}

export interface ThemeUsageProvider {
  forTheme(catalogId: string): Readonly<ThemeUsageAccess>;
}

const AREAS: ReadonlySet<string> = new Set(contract.values.theme_area);

export function createThemeUsage(today: () => string = () => new Date().toDateString()): ThemeUsageProvider {
  const counted = new Set<string>();
  let day = "", consent = analyticsConsent();
  return {
    forTheme: catalogId => Object.freeze({
      record(area: string) {
        const value = `${catalogId.replace(/^hooandee-/, "")}:${area}`, now = today(), allowed = analyticsConsent();
        if (now !== day || allowed !== consent) { counted.clear(); day = now; consent = allowed; }
        // Nothing is remembered before the preference is known: the theme names the part again next time.
        if (!allowed || counted.has(value) || !AREAS.has(value)) return;
        counted.add(value);
        trackProductEvent("theme_area_used", value, allowed);
      },
    }),
  };
}
