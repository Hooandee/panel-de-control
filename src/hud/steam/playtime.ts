import type { PlaytimeReader } from "./stream";

type Overview = { minutes_playtime_forever?: number };

/** Steam's own count of minutes played, as its library shows it; non-Steam shortcuts have it too when Steam tracks them. */
export const steamPlaytime: PlaytimeReader = (appid) => {
  try {
    const store = (window as unknown as { appStore?: { GetAppOverviewByAppID(id: number): Overview | null } }).appStore;
    const minutes = store?.GetAppOverviewByAppID(appid)?.minutes_playtime_forever;
    return typeof minutes === "number" && Number.isFinite(minutes) && minutes >= 0 ? minutes : null;
  } catch {
    return null;
  }
};
