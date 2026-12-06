import { useEffect, useRef, useState } from "react";
import { LuCheck, LuTriangleAlert } from "react-icons/lu";

import recipe from "../../game-recipes/linux/489830.json";
import guide from "../../game-recipes/guides/489830.json";

import { getSkyrimUpscalingStatus } from "../api";
import { useI18n } from "../i18n";
import { theme } from "../theme";
import { ListCard, ListRow } from "./parts";
import type { SkyrimUpscaling as SkyrimStatus } from "./types";
import { openSkyrimDownload } from "./userFileWatch";

const downloads = [
  ["community_shaders", "Community Shaders", recipe.linux.source_urls[0]],
  ["upscaling", "Upscaling", guide.upscaling],
  ["skse", "SKSE", guide.skse],
  ["address_library", "Address Library All in One", guide.addressLibrary],
  ["engine_fixes", "up.skyrim.engineFixesMain", guide.engineFixes],
  ["preloader", "up.skyrim.engineFixesPreloader", guide.preloader],
] as const;

const POLL_DELAY = 2_000;
const STARTUP_WINDOW = 60_000;
const EXIT_WINDOW = 10_000;

export function useSkyrimUpscaling(initial: SkyrimStatus | undefined, gameRunning: boolean): SkyrimStatus | undefined {
  const request = useRef<Promise<SkyrimStatus | null> | null>(null);
  const wasRunning = useRef(false);
  const [observation, setObservation] = useState<{ initial: SkyrimStatus; current: SkyrimStatus } | null>(null);

  useEffect(() => {
    const changedOrRunning = gameRunning || wasRunning.current;
    wasRunning.current = !!initial && gameRunning;
    if (!initial || !changedOrRunning) return;

    const deadline = Date.now() + (gameRunning ? STARTUP_WINDOW : EXIT_WINDOW);
    let cancelled = false;
    let timer: ReturnType<typeof setTimeout>;
    const refresh = async () => {
      // An exit or restart waits for the previous read and ignores its stale result.
      if (request.current) await request.current.catch(() => null);
      if (cancelled) return;
      const reading = getSkyrimUpscalingStatus();
      request.current = reading;
      const status = await reading.catch(() => null);
      if (request.current === reading) request.current = null;
      if (cancelled) return;
      if (status) setObservation({ initial, current: status });
      const settled = gameRunning
        ? status?.running && downloads.every(([id]) => status.loaded_components?.includes(id))
        : status?.running === false;
      if (!settled && Date.now() + POLL_DELAY <= deadline) timer = setTimeout(refresh, POLL_DELAY);
    };

    void refresh();
    return () => { cancelled = true; clearTimeout(timer); };
  }, [gameRunning, initial]);

  return observation && observation.initial === initial ? observation.current : initial;
}

export function SkyrimUpscaling({ status }: { status: SkyrimStatus }) {
  const { t } = useI18n();
  return (
    <ListCard>
      {downloads.map(([id, label, url], index) => {
        const loaded = status.loaded_components?.includes(id);
        const waiting = id === "upscaling" && status.status === "not_loaded";
        const indication = loaded ? t("up.skyrim.loaded") : waiting ? t("up.skyrim.notLoaded") : null;
        return (
          <ListRow key={id} first={index === 0} label={label.startsWith("up.skyrim.") ? t(label) : label} chevron onPress={() => openSkyrimDownload(url)}
            detail={indication ? (
              <span role="img" aria-label={indication} title={indication} style={{ display: "flex" }}>
                {loaded ? <LuCheck aria-hidden size={16} color={theme.color.ok} />
                  : <LuTriangleAlert aria-hidden size={16} color={theme.color.warn} />}
              </span>
            ) : undefined} />
        );
      })}
    </ListCard>
  );
}
