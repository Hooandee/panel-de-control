import { useEffect, useState } from "react";
import { getLsfgStatus, getMakoRuntime, getUpscalerLive, type LsfgProfile } from "../api";
import { makoName as labelMako } from "./makoName";

type Live = Awaited<ReturnType<typeof getUpscalerLive>>;
/** `reading` false keeps the last values and asks nothing: these reads reach the game's logs while it plays. */
export function useOverlayLive(appid: string | null, optiscaler: boolean, reading = true) {
  const [state, setState] = useState<{ live: Live | null; lossless: LsfgProfile | null }>({ live: null, lossless: null });
  useEffect(() => {
    setState({ live: null, lossless: null });
  }, [appid, optiscaler]);
  useEffect(() => {
    if (!appid || !reading) return;
    let alive = true;
    let timer: ReturnType<typeof setTimeout>;
    let expiry: ReturnType<typeof setTimeout>;
    const read = async () => {
      expiry = setTimeout(() => { if (alive) setState({ live: null, lossless: null }); }, 5000);
      const [live, lossless] = await Promise.all([
        optiscaler ? getUpscalerLive(appid).catch(() => null) : Promise.resolve(null),
        getLsfgStatus().catch(() => null),
      ]);
      clearTimeout(expiry);
      if (!alive) return;
      const profile = lossless?.profiles[appid] ?? null;
      // Without LSFG 4.0 in Steam's DLL lsfg-vk runs 3.1, so the pill doesn't name 4.
      const runs = profile?.model === "lsfg-4.0" && !lossless?.lsfg4 ? { ...profile, model: undefined } : profile;
      setState({ live: live?.result === "active" || live?.fg_provider_state ? live : null, lossless: runs });
      timer = setTimeout(read, 1500);
    };
    void read();
    return () => { alive = false; clearTimeout(timer); clearTimeout(expiry); };
  }, [appid, optiscaler, reading]);
  const [makoSpatial, setMakoSpatial] = useState<NonNullable<Awaited<ReturnType<typeof getMakoRuntime>>["spatial_resolution"]> | null>(null);
  // "adaptive": generating towards a target FPS. Mako doesn't publish the multiplier it picks, only the saved one.
  const [makoMultiplier, setMakoMultiplier] = useState<number | "adaptive" | null>(null);
  const [makoResolutionWarning, setMakoResolutionWarning] = useState(false);
  const [makoName, setMakoName] = useState<string | null>(null);
  // Frame generation's own label: Lossless Scaling 4 when Mako really runs LSFG 4.0, not after a fallback to MAKO FG.
  const [makoFgName, setMakoFgName] = useState<string | null>(null);
  useEffect(() => {
    setMakoResolutionWarning(false);
    setMakoMultiplier(null);
    setMakoSpatial(null);
    setMakoFgName(null);
  }, [appid]);
  useEffect(() => {
    if (!appid || !reading) return;
    let alive = true;
    let timer: ReturnType<typeof setTimeout>;
    let expiry: ReturnType<typeof setTimeout>;
    const read = async () => {
      let expired = false;
      expiry = setTimeout(() => {
        expired = true;
        if (alive) { setMakoResolutionWarning(false); setMakoMultiplier(null); setMakoSpatial(null); setMakoFgName(null); }
      }, 5000);
      const mako = await getMakoRuntime(appid).catch(() => null);
      clearTimeout(expiry);
      if (!alive) return;
      if (expired) {
        timer = setTimeout(read, 1500);
        return;
      }
      const spatial = mako?.spatial_resolution;
      setMakoSpatial(mako?.observed === true && mako.scaling_active === true
        && mako.spatial_methods?.active_method === "mako"
        && mako.requested?.scaling_enabled === true && mako.applied?.scaling_enabled === true
        && !mako.error && !Object.values(mako.pending ?? {}).some(Boolean)
        && spatial && spatial.render?.length === 2 && spatial.output?.length === 2
        && [...spatial.render, ...spatial.output].every(value => Number.isInteger(value) && value > 0 && value <= 32768)
        ? spatial : null);
      setMakoName(mako?.observed === true ? labelMako(mako.engine ?? (mako.applied?.frame_generation_model === "mako-fg" ? 5 : 4), mako.version) : null);
      setMakoFgName(mako?.observed === true && mako.applied?.frame_generation_model === "lossless-scaling" && mako.applied?.lsfg_model === "lsfg-4.0"
        ? "Lossless Scaling 4" : null);
      const multiplier = mako?.applied?.multiplier;
      setMakoMultiplier(mako?.observed === true && mako.active === true
        && mako.role === "frame-generation" && mako.applied?.frame_generation_enabled === true
        && typeof multiplier === "number" && Number.isFinite(multiplier) && multiplier > 1
        && !mako.error && !Object.values(mako.pending ?? {}).some(Boolean) ? (mako.applied?.adaptive === true ? "adaptive" : multiplier) : null);
      setMakoResolutionWarning(mako?.observed === true && mako.scaling_active === false
        && mako.requested?.scaling_enabled === true && mako.applied?.scaling_enabled === true
        && mako.scaling_inactive_reason === "gamescope-presentation-target-no-headroom"
        && !mako.error && !Object.values(mako.pending ?? {}).some(Boolean));
      timer = setTimeout(read, 1500);
    };
    void read();
    return () => { alive = false; clearTimeout(timer); clearTimeout(expiry); };
  }, [appid, reading]);
  return { ...state, makoResolutionWarning, makoMultiplier, makoSpatial, makoName, ...(makoFgName ? { makoFgName } : {}) };
}
