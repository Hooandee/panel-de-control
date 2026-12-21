import { useEffect, useState } from "react";
import { removeMhguHd, setMhguRecomp } from "../api";
import { useI18n } from "../i18n";
import { upscalerErrorCode } from "./errorCode";
import { MHGU_FSR4, QUALITIES } from "./model";
import { Label, ListCard, ListRow, Note, SegmentRow } from "./parts";
import type { JobGame } from "./jobRunner";
import type { GameDetail, MhguHdPack, MhguRecompWindows, Quality } from "./types";
import { cancelUserFileWatch, downloadMhguHd, forgetWatchFailure, installFoundMhguHd, MHGU_HD_WATCH, onUserFileWatch, watchFailure, watchingFor } from "./userFileWatch";

/** Status line of the game card: title, caption and tone from what the port logged. */
export function mhguStatusLine(mod: MhguRecompWindows, t: (key: string, params?: Record<string, string | number>) => string):
  { title: string; sub?: string; tone?: "warn"; ok?: boolean } {
  if (mod.state === "no_game_files") return { title: t("up.state.none"), sub: t("up.mhgu.noGameFiles"), tone: "warn" };
  if (mod.state === "off") return { title: t("up.state.none"), sub: t("up.mhgu.offer") };
  if (mod.state === "changed") return { title: t("up.state.installed", { name: MHGU_FSR4 }), sub: t("up.mhgu.changed"), tone: "warn" };
  const verdict = mod.verdict?.state;
  if (verdict === "active") return { title: t("up.state.working", { name: `FSR ${mod.verdict?.version ?? "4"}` }), sub: mod.verdict?.model, ok: true };
  if (verdict === "fsr3") return { title: t("up.state.installed", { name: MHGU_FSR4 }), sub: t("up.mhgu.fsr3"), tone: "warn" };
  if (verdict === "fsr_off") return { title: t("up.state.installed", { name: MHGU_FSR4 }), sub: t("up.mhgu.fsrOff"), tone: "warn" };
  return { title: t("up.state.installed", { name: MHGU_FSR4 }), sub: t("up.mhgu.notRun") };
}

export function MhguRecomp({ game, mod, disabled, onDetail }: {
  game: JobGame; mod: MhguRecompWindows; disabled: boolean; onDetail: (next: GameDetail) => void;
}) {
  const { appid } = game;
  const { t } = useI18n();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [picked, setPicked] = useState<Quality>(
    // The port ships at native resolution; FSR 4 earns its keep from Quality down.
    (mod.state !== "off" || mod.quality !== "native") ? mod.quality : "quality");
  if (mod.state === "no_game_files") return null;
  const on = mod.state !== "off";

  const change = async (quality: Quality | null) => {
    setBusy(true);
    setError(null);
    try {
      onDetail(await setMhguRecomp(appid, quality));
    } catch (failure) {
      setError(upscalerErrorCode(failure));
    } finally {
      setBusy(false);
    }
  };
  const errorKey = error && t(`up.error.${error}`) !== `up.error.${error}` ? `up.error.${error}` : "up.error.generic";
  return <>
    <ListCard>
      <ListRow first label={t(on ? "up.deactivate" : "up.activate", { name: MHGU_FSR4 })} on={on} busy={busy}
        disabled={disabled || busy || (!on && !mod.bundled)} caption={on ? undefined : t("up.mhgu.download")}
        onPress={() => void change(on ? null : picked)} />
    </ListCard>
    <Label>{t("up.section.quality")}</Label>
    <SegmentRow compact disabled={disabled || busy} value={on ? mod.quality : picked}
      onChange={(quality) => { setPicked(quality); if (on) void change(quality); }}
      options={QUALITIES.map((q) => ({ value: q, label: t(`up.quality.${q}`) }))} />
    <Note>{t("up.mhgu.quality")}</Note>
    {error && <Note tone="warn">{t(errorKey)}</Note>}
    {mod.hd && <MhguHd game={game} pack={mod.hd} disabled={disabled} onDetail={onDetail} />}
  </>;
}

/** PixelCover's HD Pixel Pack: MediaFire only serves it to a browser, so the user downloads it and Panel takes it from
 *  Downloads as a job with progress. */
function MhguHd({ game, pack, disabled, onDetail }: {
  game: JobGame; pack: MhguHdPack; disabled: boolean; onDetail: (next: GameDetail) => void;
}) {
  const { t, lang } = useI18n();
  const { appid } = game;
  const [busy, setBusy] = useState(false);
  const [waiting, setWaiting] = useState(() => watchingFor(appid, MHGU_HD_WATCH));
  const [error, setError] = useState<string | null>(() => watchFailure(appid, MHGU_HD_WATCH));
  useEffect(() => onUserFileWatch((event) => {
    if (event.appid !== appid || event.dependency !== MHGU_HD_WATCH) return;
    setWaiting(event.type === "watching");
    setError(event.type === "failed" ? event.code : null);
    if (event.type === "adopted") onDetail(event.detail);
  }), [appid, onDetail]);

  const size = (bytes: number) => (bytes / 1e9).toFixed(1).replace(".", lang === "en" ? "." : ",");
  const run = async (action: () => Promise<void>) => {
    setBusy(true);
    setError(null);
    forgetWatchFailure(appid, MHGU_HD_WATCH);
    try {
      await action();
    } catch (failure) {
      setError(upscalerErrorCode(failure));
    } finally {
      setBusy(false);
    }
  };
  const install = () => run(async () => {
    if (!await installFoundMhguHd(game)) await downloadMhguHd(game, pack.page);
  });
  const remove = () => run(async () => { onDetail(await removeMhguHd(appid)); });
  const errorKey = error && t(`up.error.${error}`) !== `up.error.${error}` ? `up.error.${error}` : "up.error.generic";
  const installed = pack.state !== "off";
  const caption = pack.state === "changed" ? t("up.mhgu.hd.changed")
    : pack.log === "loaded" ? t("up.mhgu.hd.loaded")
    : pack.log === "not_loaded" ? t("up.mhgu.hd.notLoaded")
    : t("up.mhgu.hd.notRun");
  return <>
    <Label>{t("up.mhgu.hd.section")}</Label>
    <ListCard>
      {installed
        ? <ListRow first label={t("up.mhgu.hd.name")} caption={caption} on />
        : waiting
          ? <ListRow first label={t("up.userFile.waiting")} caption={t("up.mhgu.hd.waiting")} spinner detail={t("up.cancel")}
            onPress={cancelUserFileWatch} />
          : <ListRow first label={t("up.mhgu.hd.install")} chevron busy={busy} disabled={disabled}
            caption={t("up.mhgu.hd.size", { download: size(pack.download_size), size: size(pack.size) })} onPress={() => void install()} />}
      {installed && <ListRow danger label={t("up.mhgu.hd.remove")} busy={busy} disabled={disabled} onPress={() => void remove()} />}
    </ListCard>
    <Note>{t("up.mhgu.hd.note")}</Note>
    {error && <Note tone="warn">{t(errorKey)}</Note>}
  </>;
}

