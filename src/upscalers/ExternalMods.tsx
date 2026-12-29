import { FC, useEffect, useRef, useState } from "react";

import { removeExternalUpscalerMod, restoreExternalUpscalerMod } from "../api";
import { confirmDestructive } from "../components/editor/confirmDestructive";
import { useI18n } from "../i18n";
import { recordUiEvent } from "../system/uiEvents";
import { upscalerErrorCode } from "./errorCode";
import { holdPage } from "./pageMemory";
import { Label, ListCard, ListRow, Note } from "./parts";
import type { ExternalMods as Mods } from "./types";

interface Props {
  appid: string;
  mods: Mods;
  disabled?: boolean;
  errorText: (code: string) => string;
  onChanged: () => Promise<void> | void;
}

interface Item { id: string; name: string; removable: boolean; copy?: string }

// The confirmation remounts the panel, so the row that asked is gone when its answer arrives: the next one follows it.
const FOLLOW_MS = 5000;
let last: { appid: string; id: string; done: Promise<string | null>; settledAt?: number } | null = null;

/** Mods found beside the game that Panel didn't install. A removed one keeps its row, to be put back from there. */
export const ExternalMods: FC<Props> = ({ appid, mods, disabled, errorText, onChanged }) => {
  const { t } = useI18n();
  const [busy, setBusy] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const mounted = useRef(true);
  const changed = useRef(onChanged);
  changed.current = onChanged;

  const follow = async (job: NonNullable<typeof last>) => {
    setBusy(job.id);
    setError(null);
    const code = await job.done;
    if (!mounted.current) return;
    if (code) setError(errorText(code));
    await changed.current();
    if (mounted.current) setBusy(null);
  };
  useEffect(() => {
    mounted.current = true;
    if (last?.appid === appid && (last.settledAt === undefined || Date.now() - last.settledAt < FOLLOW_MS)) void follow(last);
    return () => { mounted.current = false; };
  }, [appid]);

  const items: Item[] = [
    ...mods.found,
    ...mods.saved.map(({ id, copy, name, at, restorable }) => ({
      id, copy, removable: restorable,
      name: mods.saved.filter((mod) => mod.id === id).length > 1 ? `${name} (${new Date(at * 1000).toLocaleString()})` : name,
    })),
  ].sort((a, b) => Number(b.removable) - Number(a.removable) || a.name.localeCompare(b.name));
  if (!items.length) return null;

  // A removed mod keeps its row: focus and progress follow it from one state to the other.
  const rowKey = (item: Item) => items.find((other) => other.id === item.id) === item ? item.id : item.copy ?? item.id;
  const change = async (item: Item): Promise<string | null> => {
    const action = item.copy ? "external_mod_restore" : "external_mod_remove";
    try {
      await (item.copy ? restoreExternalUpscalerMod(appid, item.copy) : removeExternalUpscalerMod(appid, item.id));
      recordUiEvent("upscalers", action, { appid, mod: item.id });
      return null;
    } catch (cause) {
      const code = upscalerErrorCode(cause);
      recordUiEvent("upscalers", action, { appid, mod: item.id, code }, false);
      return code;
    }
  };
  const run = (item: Item) => {
    const job: NonNullable<typeof last> = { appid, id: rowKey(item), done: change(item) };
    last = job;
    void job.done.then(() => { job.settledAt = Date.now(); });
    if (mounted.current) void follow(job);
  };
  const press = (item: Item) => {
    if (item.copy) return run(item);
    holdPage();
    confirmDestructive({
      title: t("up.external.confirm.title", { name: item.name }),
      desc: t("up.external.confirm.body", { name: item.name }),
      confirmLabel: t("up.external.remove"),
      cancelLabel: t("up.cancel"),
      onConfirm: () => run(item),
    });
  };
  const locked = mods.locked && items.some((item) => item.removable);

  return (
    <>
      <Label>{t("up.external.title")}</Label>
      <ListCard>
        {items.map((item, index) => (
          <ListRow
            key={rowKey(item)}
            returnKey={`external-${rowKey(item)}`}
            first={index === 0}
            label={item.name}
            caption={item.copy ? t(item.removable ? "up.external.saved" : "up.external.savedLinked") : item.removable ? undefined
              : t(item.id.startsWith("file:") ? "up.external.unknown" : item.id === "helixsr" ? "up.external.helixsr" : "up.external.linked")}
            detail={item.removable && !mods.locked ? t(item.copy ? "up.external.restore" : "up.external.remove") : undefined}
            busy={busy === rowKey(item)}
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
