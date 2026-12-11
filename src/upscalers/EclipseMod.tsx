import { openFilePicker } from "@decky/api";
import { useEffect, useState } from "react";
import { getUpscalerModCandidates, setEclipseMod } from "../api";
import { useI18n } from "../i18n";
import { upscalerErrorCode } from "./errorCode";
import { holdPage } from "./pageMemory";
import { ListCard, ListRow, Note } from "./parts";
import type { GameDetail } from "./types";
import { cancelUserFileWatch, downloadEclipse, onUserFileWatch, watchFailure, watchingFor } from "./userFileWatch";

export function EclipseMod({ appid, mod, disabled, onDetail }: {
  appid: string; mod: NonNullable<GameDetail["eclipse"]>; disabled: boolean; onDetail: (next: GameDetail) => void;
}) {
  const { t } = useI18n();
  const [expanded, setExpanded] = useState(false);
  const [busy, setBusy] = useState(false);
  const [waiting, setWaiting] = useState(() => watchingFor(appid, "eclipse"));
  const [error, setError] = useState(() => watchFailure(appid, "eclipse"));
  useEffect(() => onUserFileWatch((event) => {
    if (event.appid !== appid || event.dependency !== "eclipse") return;
    setWaiting(event.type === "watching");
    setError(event.type === "failed" ? event.code : null);
    if (event.type === "adopted") {
      setExpanded(false);
      onDetail(event.detail);
    }
  }), [appid, onDetail]);

  const change = async (enable: boolean) => {
    setBusy(true);
    setError(null);
    try {
      let path = null;
      if (enable) {
        if (waiting) cancelUserFileWatch();
        const { folder } = await getUpscalerModCandidates(appid);
        holdPage();
        const picked = await openFilePicker(0 as never, folder, true, true, undefined, ["zip", "7z", "rar"]).catch(() => null);
        if (!picked?.realpath) return;
        path = picked.realpath;
      }
      onDetail(await setEclipseMod(appid, path));
      setExpanded(false);
    } catch (failure) {
      setError(upscalerErrorCode(failure));
    } finally {
      setBusy(false);
    }
  };
  const inactive = mod.state === "off";
  return <ListCard>
    <ListRow first label={t(inactive ? "up.eclipse.enable" : "up.eclipse.disable")} on={!inactive} disabled={disabled || busy} busy={busy}
      caption={mod.state === "changed" ? t("up.eclipse.changed") : inactive && mod.older ? t("up.eclipse.older") : undefined}
      onPress={() => inactive ? setExpanded(!expanded) : void change(false)} />
    {inactive && (expanded || waiting) && <>
      {waiting
        ? <ListRow label={t("up.userFile.waiting")} detail={t("up.cancel")} spinner onPress={cancelUserFileWatch} />
        : <ListRow label={t("up.userFile.download")} chevron disabled={disabled || busy} onPress={() => void downloadEclipse(appid, mod.url)} />}
      <ListRow label={t("up.userFile.choose")} chevron disabled={disabled || busy} onPress={() => void change(true)} />
    </>}
    {error && <Note tone="warn">{t(error === "game_running" ? "up.engine.gameRunning" : error === "busy" ? "up.error.busy"
      : error === "updating" ? "up.error.updating" : error === "watch_expired" ? "up.error.watch_expired" : "up.eclipse.failed")}</Note>}
  </ListCard>;
}
