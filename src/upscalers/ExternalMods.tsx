import { FC, useState } from "react";

import { removeExternalUpscalerMod, restoreExternalUpscalerMod } from "../api";
import { confirmDestructive } from "../components/editor/confirmDestructive";
import { useI18n } from "../i18n";
import { recordUiEvent } from "../system/uiEvents";
import { upscalerErrorCode } from "./errorCode";
import { Label, ListCard, ListRow, Note } from "./parts";
import type { ExternalMods as Mods } from "./types";

interface Props {
  appid: string;
  mods: Mods;
  disabled?: boolean;
  errorText: (code: string) => string;
  onChanged: () => Promise<void> | void;
}

interface Item { id: string; name: string; removable: boolean; saved: boolean }

/** Mods found beside the game that Panel didn't install. A removed one keeps its row, to be put back from there. */
export const ExternalMods: FC<Props> = ({ appid, mods, disabled, errorText, onChanged }) => {
  const { t } = useI18n();
  const [busy, setBusy] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const items: Item[] = [
    ...mods.found.map((mod) => ({ ...mod, saved: false })),
    ...mods.saved.filter((mod) => !mods.found.some((found) => found.id === mod.id)).map((mod) => ({ ...mod, removable: true, saved: true })),
  ].sort((a, b) => Number(b.removable) - Number(a.removable) || a.name.localeCompare(b.name));
  if (!items.length) return null;

  const run = async (item: Item) => {
    const action = item.saved ? "external_mod_restore" : "external_mod_remove";
    setBusy(item.id);
    setError(null);
    try {
      await (item.saved ? restoreExternalUpscalerMod : removeExternalUpscalerMod)(appid, item.id);
      recordUiEvent("upscalers", action, { appid, mod: item.id });
      await onChanged();
    } catch (cause) {
      const code = upscalerErrorCode(cause);
      recordUiEvent("upscalers", action, { appid, mod: item.id, code }, false);
      setError(errorText(code));
    } finally {
      setBusy(null);
    }
  };
  const press = (item: Item) => item.saved ? void run(item) : void confirmDestructive({
    title: t("up.external.confirm.title", { name: item.name }),
    desc: t("up.external.confirm.body", { name: item.name }),
    confirmLabel: t("up.external.remove"),
    cancelLabel: t("up.cancel"),
    onConfirm: () => void run(item),
  });
  const locked = mods.locked && items.some((item) => item.removable);

  return (
    <>
      <Label>{t("up.external.title")}</Label>
      <ListCard>
        {items.map((item, index) => (
          <ListRow
            key={item.id}
            first={index === 0}
            label={item.name}
            caption={item.saved ? t("up.external.saved") : item.removable ? undefined
              : t(item.id === "helixsr" ? "up.external.helixsr" : "up.external.unknown")}
            detail={item.removable && !mods.locked ? t(item.saved ? "up.external.restore" : "up.external.remove") : undefined}
            busy={busy === item.id}
            disabled={item.removable && !mods.locked && (disabled || busy !== null)}
            onPress={item.removable && !mods.locked ? () => press(item) : undefined}
          />
        ))}
      </ListCard>
      {locked && <Note>{t("up.external.locked")}</Note>}
      {error && <Note tone="warn">{error}</Note>}
    </>
  );
};
