import { useEffect, useState } from "react";
import { getUpscalerModCandidates } from "../api";
import { changeEclipse, recoverEclipse } from "./eclipseLaunch";
import { useI18n } from "../i18n";
import { upscalerErrorCode } from "./errorCode";
import { pendingGamePicks, pickUserFile } from "./pickUserFile";
import { ListCard, ListRow, Note } from "./parts";
import type { GameDetail } from "./types";
import { cancelUserFileWatch, downloadEclipse, forgetWatchFailure, onUserFileWatch, watchFailure, watchingFor } from "./userFileWatch";

export function standaloneName(appid: string) {
  return appid === "1790600" ? "DBSZ Upscaler 1.4.0" : appid === "12210" ? "DLSS-IV 1.3.0 + FusionFix 5.1.2" : null;
}

export function EclipseMod({ appid, mod, disabled, onDetail }: {
  appid: string; mod: NonNullable<GameDetail["eclipse"]>; disabled: boolean; onDetail: (next: GameDetail) => void;
}) {
  const { t } = useI18n();
  const [expanded, setExpanded] = useState(false);
  const [busy, setBusy] = useState(false);
  const [waiting, setWaiting] = useState(() => watchingFor(appid, "eclipse"));
  const [error, setError] = useState(() => watchFailure(appid, "eclipse"));
  useEffect(() => {
    if (disabled || !standaloneName(appid)) return;
    void recoverEclipse(appid, mod.state).catch(() => setError("mod_launch_conflict"));
  }, [appid, mod.state, disabled]);
  useEffect(() => onUserFileWatch((event) => {
    if (event.appid !== appid || event.dependency !== "eclipse") return;
    setWaiting(event.type === "watching");
    setError(event.type === "failed" ? event.code : null);
    if (event.type === "adopted") {
      setExpanded(false);
      onDetail(event.detail);
    }
  }), [appid, onDetail]);

  const pick = async () => {
    if (waiting) cancelUserFileWatch();
    const { folder } = await getUpscalerModCandidates(appid);
    const path = await pickUserFile(folder);
    return path ? changeEclipse(appid, path) : null;
  };

  const change = async (enable: boolean, direct = false) => {
    if (pendingGamePicks.has(appid)) return;
    setBusy(true);
    setError(null);
    const selection = enable && !direct ? pick() : changeEclipse(appid, enable ? "download" : null);
    if (enable) pendingGamePicks.set(appid, selection);
    try {
      const next = await selection;
      if (!next) return;
      forgetWatchFailure(appid, "eclipse");
      onDetail(next);
      setExpanded(false);
    } catch (failure) {
      if (direct) setExpanded(true);
      setError(upscalerErrorCode(failure));
    } finally {
      if (enable) pendingGamePicks.delete(appid);
      setBusy(false);
    }
  };
  const inactive = mod.state === "off";
  const rogue = appid === "2186680";
  const name = rogue ? "EnhancedGraphics 2.2" : standaloneName(appid);
  const label = name ? t(inactive ? "up.activate" : "up.deactivate", { name })
    : t(inactive ? "up.eclipse.enable" : "up.eclipse.disable");
  return <ListCard>
    <ListRow first label={label} on={!inactive} disabled={disabled || busy} busy={busy}
      caption={mod.state === "changed" ? t("up.eclipse.changed") : inactive && mod.older ? t("up.eclipse.older") : undefined}
      onPress={() => inactive && !mod.direct ? setExpanded(!expanded) : void change(inactive, !!mod.direct)} />
    {inactive && (expanded || waiting) && <>
      {waiting
        ? <ListRow label={t("up.userFile.waiting")} detail={t("up.cancel")} spinner onPress={cancelUserFileWatch} />
        : <ListRow label={t("up.userFile.download")} chevron disabled={disabled || busy} onPress={() => void downloadEclipse(appid, mod.url)} />}
      <ListRow label={t("up.userFile.choose")} chevron disabled={disabled || busy} onPress={() => void change(true)} />
    </>}
    {error && <Note tone="warn">{t(error === "mod_launch_conflict" ? "up.error.mod_launch_conflict" : error === "game_running" ? "up.engine.gameRunning" : error === "busy" ? "up.error.busy"
      : error === "updating" ? "up.error.updating" : error === "watch_expired" ? "up.error.watch_expired" : "up.eclipse.failed")}</Note>}
  </ListCard>;
}
