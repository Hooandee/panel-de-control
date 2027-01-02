import { useEffect, useState } from "react";
import { getUpscalerModCandidates } from "../api";
import { changeEclipse, standaloneName } from "./eclipseLaunch";
import { useI18n } from "../i18n";
import { modErrorKey, upscalerErrorCode } from "./errorCode";
import { pendingGamePicks, pickUserFile } from "./pickUserFile";
import { ListCard, ListRow, Note } from "./parts";
import type { GameDetail } from "./types";
import { cancelUserFileWatch, canRetryEclipse, downloadEclipse, forgetWatchFailure, onUserFileWatch, recordWatchFailure, retryEclipse, watchFailure, watchingFor } from "./userFileWatch";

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

  const pick = async () => {
    const { folder } = await getUpscalerModCandidates(appid);
    const path = await pickUserFile(folder);
    return path ? changeEclipse(appid, path) : null;
  };

  const change = async (action: "pick" | "download" | "retry" | null) => {
    if (pendingGamePicks.has(appid)) return;
    setBusy(true);
    setError(null);
    recordWatchFailure(appid, "eclipse", null);
    if (watchingFor(appid, "eclipse")) cancelUserFileWatch();
    const selection = action === "pick" ? pick() : action === "retry" ? retryEclipse(appid) : changeEclipse(appid, action);
    pendingGamePicks.set(appid, selection);
    try {
      const next = await selection;
      if (!next) {
        if (action === "retry") setExpanded(true);
        return;
      }
      forgetWatchFailure(appid, "eclipse");
      onDetail(next);
      setExpanded(false);
    } catch (failure) {
      if (action === "download") setExpanded(true);
      const code = upscalerErrorCode(failure);
      // The file picker closes the QAM: this card may be gone by now, and the next one reads it from there.
      recordWatchFailure(appid, "eclipse", code);
      setError(code);
    } finally {
      pendingGamePicks.delete(appid);
      setBusy(false);
    }
  };
  const inactive = mod.state === "off";
  const name = appid === "2186680" ? "EnhancedGraphics 2.2" : standaloneName(appid);
  const label = name ? t(inactive ? "up.activate" : "up.deactivate", { name })
    : t(inactive ? "up.eclipse.enable" : "up.eclipse.disable");
  return <ListCard>
    <ListRow first label={label} on={!inactive} disabled={disabled || busy} busy={busy}
      caption={mod.state === "changed" ? t("up.eclipse.changed") : inactive && mod.older ? t("up.eclipse.older") : undefined}
      onPress={() => inactive && !mod.direct ? setExpanded(!expanded) : void change(inactive ? "download" : null)} />
    {inactive && !waiting && canRetryEclipse(appid) &&
      <ListRow label={t("up.retry")} disabled={disabled || busy} onPress={() => void change("retry")} />}
    {inactive && (expanded || waiting) && <>
      {waiting
        ? <ListRow label={t("up.userFile.waiting")} detail={t("up.cancel")} spinner onPress={cancelUserFileWatch} />
        : <ListRow label={t("up.userFile.download")} chevron disabled={disabled || busy} onPress={() => void downloadEclipse(appid, mod.url)} />}
      <ListRow label={t("up.userFile.choose")} chevron disabled={disabled || busy} onPress={() => void change("pick")} />
    </>}
    {error && <Note tone="warn">{t(modErrorKey(error, "eclipse"))}</Note>}
  </ListCard>;
}
