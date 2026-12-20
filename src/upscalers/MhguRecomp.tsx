import { useState } from "react";
import { setMhguRecomp } from "../api";
import { useI18n } from "../i18n";
import { upscalerErrorCode } from "./errorCode";
import { QUALITIES } from "./model";
import { Label, ListCard, ListRow, Note, SegmentRow } from "./parts";
import type { GameDetail, MhguRecompState, Quality } from "./types";

export const MHGU_FSR4 = "FSR 4.1.2";

/** Status line of the game card: title, caption and tone from what the port logged. */
export function mhguStatusLine(mod: MhguRecompState, t: (key: string, params?: Record<string, string | number>) => string):
  { title: string; sub?: string; tone?: "warn"; ok?: boolean } {
  if (mod.state === "linux_build") return { title: t("up.mhgu.linuxTitle"), sub: t("up.mhgu.linux"), tone: "warn" };
  if (mod.state === "no_game_files") return { title: t("up.state.none"), sub: t("up.mhgu.noGameFiles"), tone: "warn" };
  if (mod.state === "off") return { title: t("up.state.none"), sub: t("up.mhgu.offer") };
  if (mod.state === "changed") return { title: t("up.state.installed", { name: MHGU_FSR4 }), sub: t("up.mhgu.changed"), tone: "warn" };
  const verdict = mod.verdict?.state;
  if (verdict === "active") return { title: t("up.state.working", { name: `FSR ${mod.verdict?.version ?? "4"}` }), sub: mod.verdict?.model, ok: true };
  if (verdict === "fsr3") return { title: t("up.state.installed", { name: MHGU_FSR4 }), sub: t("up.mhgu.fsr3"), tone: "warn" };
  if (verdict === "fsr_off") return { title: t("up.state.installed", { name: MHGU_FSR4 }), sub: t("up.mhgu.fsrOff"), tone: "warn" };
  return { title: t("up.state.installed", { name: MHGU_FSR4 }), sub: t(verdict === "running" ? "up.mhgu.restart" : "up.mhgu.notRun") };
}

export function MhguRecomp({ appid, mod, disabled, onDetail }: {
  appid: string; mod: MhguRecompState; disabled: boolean; onDetail: (next: GameDetail) => void;
}) {
  const { t } = useI18n();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [picked, setPicked] = useState<Quality>(
    // The port ships at native resolution; FSR 4 earns its keep from Quality down.
    "quality" in mod && (mod.state !== "off" || mod.quality !== "native") ? mod.quality : "quality");
  if (mod.state === "linux_build" || mod.state === "no_game_files") return null;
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
  </>;
}

