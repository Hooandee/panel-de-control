import { Focusable, TextField } from "@decky/ui";
import { useState } from "react";

import { useI18n } from "../../i18n";
import type { AmbientSettings, JingleEnd, JinglePack } from "../core/types";
import { checkJinglePack, COMMUNITY_PACK, type JinglePackStatus } from "../steam/rpc";
import type { AmbientRuntime } from "../steam/runtime";
import { Button, Caption, Hint, ToggleRow, ValueRow } from "./primitives";

type Props = { background: AmbientSettings["background"]; runtime: AmbientRuntime; statuses?: JinglePackStatus[] };
const MAX_PACKS = 8;
const ENDS: readonly JingleEnd[] = ["music", "soundtrack", "loop"];
const samePack = (a: string, b: string) => a.toLowerCase() === b.toLowerCase();
const packsOf = (bg: Props["background"]) => bg.jinglePacks ?? [{ slug: COMMUNITY_PACK, enabled: true }];

function updatePacks(runtime: AmbientRuntime, change: (packs: JinglePack[]) => JinglePack[]) {
  return runtime.updateSettings((s) => ({
    ...s, background: { ...s.background, jinglePacks: change(packsOf(s.background)) },
  }));
}

function togglePack(runtime: AmbientRuntime, slug: string, enabled: boolean) {
  void updatePacks(runtime, (packs) => {
    if (!packs.some((p) => samePack(p.slug, slug))) return [...packs, { slug, enabled }];
    return packs.map((p) => samePack(p.slug, slug) ? { ...p, enabled } : p);
  });
}

export function JingleSettings({ background, runtime, statuses }: Props) {
  const { t } = useI18n();
  const packs = packsOf(background);
  const community = packs.find((p) => samePack(p.slug, COMMUNITY_PACK));
  const active = packs.filter((p) => p.enabled);
  const preparing = active.some((p) => !statuses?.some((s) => samePack(s.slug, p.slug) && (s.updated || s.error)));
  const end = background.jingleEnd ?? "music";
  return (
    <>
      {community || packs.length < MAX_PACKS ? (
        <ToggleRow label={t("ambient.jingles.community")} description={t("ambient.jingles.credit")}
          checked={community?.enabled ?? false} onChange={(on) => togglePack(runtime, COMMUNITY_PACK, on)} />
      ) : <Hint>{t("ambient.jingles.limit")}</Hint>}
      {preparing && <Hint>{t("ambient.jingles.preparing")}</Hint>}
      {active.length > 0 && <ValueRow label={t("ambient.jingles.end")} value={end}
        options={ENDS.map((value) => ({ value, label: t(`ambient.jingles.${value}`) }))}
        onChange={(jingleEnd) => void runtime.updateSettings((s) => ({ ...s, background: { ...s.background, jingleEnd } }))} />}
      {active.length > 0 && end === "music" && <Hint>{t("ambient.jingles.resume")}</Hint>}
    </>
  );
}

export function JinglePacks({ background, runtime, statuses }: Props) {
  const { t } = useI18n();
  const packs = packsOf(background);
  const [added, setAdded] = useState<JinglePackStatus | null>(null);
  const [input, setInput] = useState("");
  const [checking, setChecking] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const errorKey = (code: string) => code === "network" ? "ambient.err.network" : `ambient.jingles.${code}`;
  const add = async () => {
    if (checking || !input.trim()) return;
    setChecking(true);
    setError(null);
    try {
      const pack = await checkJinglePack(input.trim());
      if (pack.error) return setError(errorKey(pack.error));
      const state = runtime.getSnapshot().state;
      if (!state) return setError("ambient.error.backend");
      const current = packsOf(state.settings.background);
      setAdded(pack);
      if (current.some((p) => samePack(p.slug, pack.slug))) return setError("ambient.jingles.duplicate");
      if (current.length >= MAX_PACKS) return setError("ambient.jingles.limit");
      await updatePacks(runtime, (list) => [...list, { slug: pack.slug, enabled: true }]);
      if (runtime.getSnapshot().error === "save_failed") return setError("params.saveError");
      setInput("");
    } catch {
      setError("ambient.err.network");
    } finally {
      setChecking(false);
    }
  };

  return (
    <>
      <Caption>{t("ambient.jingles.packs")}</Caption>
      {packs.map(({ slug, enabled }) => {
        const status = statuses?.find((s) => samePack(s.slug, slug)) ?? (added && samePack(added.slug, slug) ? added : null);
        const detail = status?.error ? t(errorKey(status.error)) : status?.count ? t("ambient.jingles.count", { n: status.count }) : undefined;
        if (samePack(slug, COMMUNITY_PACK)) return detail && <Hint key={slug}>Cocoon Community Jingles ({detail})</Hint>;
        return (
          <Focusable key={slug} flow-children="row" style={{ display: "grid", gridTemplateColumns: "minmax(0, 1fr) auto", alignItems: "center", overflowWrap: "anywhere" }}>
            <ToggleRow label={status?.name || slug} description={detail} checked={enabled} onChange={(on) => togglePack(runtime, slug, on)} />
            <Button label={t("ambient.coll.remove")} onActivate={() => void updatePacks(runtime, (list) => list.filter((p) => p.slug !== slug))} />
          </Focusable>
        );
      })}
      {packs.length >= MAX_PACKS ? <Hint>{t("ambient.jingles.limit")}</Hint> : (
        <>
          <TextField label={t("ambient.jingles.input")} value={input} disabled={checking} onChange={(e) => { setInput(e.target.value); setError(null); }} />
          <Button label={t(checking ? "ambient.lib.loading" : "ambient.jingles.add")} disabled={checking || !input.trim()} onActivate={() => void add()} />
        </>
      )}
      {error && <Hint><span role="alert">{t(error)}</span></Hint>}
    </>
  );
}
