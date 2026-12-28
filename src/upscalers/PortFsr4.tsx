import { useState } from "react";
import { setMhguRecomp, setSotcPc } from "../api";
import { useI18n } from "../i18n";
import { upscalerErrorCode } from "./errorCode";
import { MHGU_FSR4, QUALITIES } from "./model";
import { Label, ListCard, ListRow, Note, SegmentRow } from "./parts";
import type { GameDetail, PortFsr4, Quality } from "./types";

type Port = "mhgu" | "sotc";

/** Status line of the game card: title, caption and tone from what the port logged. */
export function portStatusLine(port: Port, mod: PortFsr4, t: (key: string, params?: Record<string, string | number>) => string):
  { title: string; sub?: string; tone?: "warn"; ok?: boolean } {
  if (mod.state === "no_game_files") return { title: t("up.state.none"), sub: t(`up.${port}.noGameFiles`), tone: "warn" };
  if (mod.state === "off") return { title: t("up.state.none"), sub: t(`up.${port}.offer`) };
  const installed = t("up.state.installed", { name: MHGU_FSR4 });
  if (mod.state === "changed") return { title: installed, sub: t("up.mhgu.changed"), tone: "warn" };
  const verdict = mod.verdict?.state;
  if (verdict === "active") return { title: t("up.state.working", { name: `FSR ${mod.verdict?.version ?? "4"}` }), sub: mod.verdict?.model, ok: true };
  if (verdict === "fsr3") return { title: installed, sub: t("up.mhgu.fsr3"), tone: "warn" };
  if (verdict === "fsr1") return { title: installed, sub: t("up.sotc.fsr1"), tone: "warn" };
  if (verdict === "fsr_off") return { title: installed, sub: t(`up.${port}.fsrOff`), tone: "warn" };
  return { title: installed, sub: t("up.mhgu.notRun") };
}

/** FSR 4 switch and quality of a port that draws its own FSR. */
export function PortFsr4Switch({ appid, port, mod, disabled, onDetail }: {
  appid: string; port: Port; mod: PortFsr4; disabled: boolean; onDetail: (next: GameDetail) => void;
}) {
  const { t } = useI18n();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [picked, setPicked] = useState<Quality>(
    // MHGU Recomp ships at native resolution; FSR 4 earns its keep from Quality down.
    (mod.state !== "off" || mod.quality !== "native") ? mod.quality : "quality");
  if (mod.state === "no_game_files") return null;
  const on = mod.state !== "off";

  const change = async (quality: Quality | null) => {
    setBusy(true);
    setError(null);
    try {
      onDetail(await (port === "mhgu" ? setMhguRecomp : setSotcPc)(appid, quality));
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
        disabled={disabled || busy || (!on && !mod.bundled)} caption={on || port !== "mhgu" ? undefined : t("up.mhgu.download")}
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
