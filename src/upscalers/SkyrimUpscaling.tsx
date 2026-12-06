import { useState, type FC } from "react";

import recipe from "../../game-recipes/games/489830.json";
import guide from "../../game-recipes/guides/489830.json";

import { useI18n } from "../i18n";
import { ListCard, ListRow, Note } from "./parts";
import type { GameDetail } from "./types";
import { openManualDownload } from "./userFileWatch";

const downloads = [
  ["Community Shaders 2.0.3", recipe.linux.source_urls[0]],
  ["Upscaling 1.4", guide.upscaling],
  ["SKSE 2.3.1", guide.skse],
  ["Address Library All in One (1.7.104.0)", guide.addressLibrary],
] as const;

const dependencies: Record<string, string> = {
  community_shaders: "Community Shaders", skse: "SKSE", address_library: "Address Library All in One",
  engine_fixes: "Engine Fixes", runtime: "SkyrimSE.exe",
};

function copyFromQam(document: Document): boolean {
  const previous = document.activeElement as HTMLElement | null;
  const field = document.createElement("textarea");
  field.value = guide.launch;
  field.readOnly = true;
  field.tabIndex = -1;
  field.style.position = "fixed";
  field.style.opacity = "0";
  document.body.appendChild(field);
  try {
    field.focus({ preventScroll: true });
    field.select();
    return document.execCommand?.("copy") === true;
  } catch {
    return false;
  } finally {
    field.remove();
    previous?.focus({ preventScroll: true });
  }
}

export const SkyrimUpscaling: FC<{ status: NonNullable<GameDetail["skyrim_upscaling"]>; recommended: boolean }> = ({ status, recommended }) => {
  const { t } = useI18n();
  const [copyState, setCopyState] = useState<"copied" | "failed" | null>(null);
  const copy = async () => {
    try {
      if (!copyFromQam(document)) await navigator.clipboard.writeText(guide.launch);
      setCopyState("copied");
    } catch {
      setCopyState("failed");
    }
  };
  const missing = status.missing_dependencies.map(id => dependencies[id]).filter(Boolean).join(", ");
  return (
    <ListCard>
      <ListRow first label={t("up.skyrim.fsr31")} caption={t("up.skyrim.manual")} />
      {status.status === "not_loaded" && <Note tone="warn">{status.running || missing
        ? t("up.skyrim.notLoaded", { needs: missing || "SKSE" }) : t("up.skyrim.awaitingLoad")}</Note>}
      {recommended && <Note>{t("up.skyrim.optiscaler")}</Note>}
      {downloads.map(([label, url]) => <ListRow key={label} label={label} chevron onPress={() => openManualDownload(url)} />)}
      <ListRow label={t("up.skyrim.engineFixesMain")} caption={t("up.skyrim.engineFixesMainHint")} chevron
        onPress={() => openManualDownload(guide.engineFixes)} />
      <ListRow label={t("up.skyrim.engineFixesPreloader")} caption={t("up.skyrim.engineFixesPreloaderHint")} chevron
        onPress={() => openManualDownload(guide.preloader)} />
      <ListRow label={t("up.skyrim.launch")} caption={<code style={{ overflowWrap: "anywhere", userSelect: "text" }}>{guide.launch}</code>}
        detail={t(copyState === "copied" ? "report.copied" : "report.copy")} onPress={() => void copy()} />
      {copyState === "failed" && <Note tone="warn">{t("up.skyrim.copyFailed")}</Note>}
    </ListCard>
  );
};
