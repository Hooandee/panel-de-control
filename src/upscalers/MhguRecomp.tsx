import { useEffect, useState } from "react";
import { removeMhguHd } from "../api";
import { useI18n } from "../i18n";
import { upscalerErrorCode } from "./errorCode";
import { Label, ListCard, ListRow, Note } from "./parts";
import { PortFsr4Switch } from "./PortFsr4";
import type { JobGame } from "./jobRunner";
import type { GameDetail, MhguHdPack, MhguRecompWindows } from "./types";
import { cancelUserFileWatch, downloadMhguHd, forgetWatchFailure, installFoundMhguHd, MHGU_HD_WATCH, onUserFileWatch, watchFailure, watchingFor } from "./userFileWatch";

export function MhguRecomp({ game, mod, disabled, onDetail }: {
  game: JobGame; mod: MhguRecompWindows; disabled: boolean; onDetail: (next: GameDetail) => void;
}) {
  return <>
    <PortFsr4Switch appid={game.appid} port="mhgu" mod={mod} disabled={disabled} onDetail={onDetail} />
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

