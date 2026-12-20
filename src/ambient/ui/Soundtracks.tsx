import { TextField } from "@decky/ui";
import { useEffect, useMemo, useState } from "react";

import { useI18n } from "../../i18n";
import type { AmbientSettings } from "../core/types";
import { soundtrackGames } from "../steam/librarySources";
import { searchSoundtracks, setSoundtrack, soundtrackStatus, type SoundtrackStatus } from "../steam/rpc";
import type { AmbientRuntime } from "../steam/runtime";
import { Button, Hint, MoreSettings, Row, ToggleRow, ValueRow } from "./primitives";

type Props = { background: AmbientSettings["background"]; runtime: AmbientRuntime };
const modes = ["focus", "installed", "all", "selected"] as const;
const mb = (bytes: number) => Math.ceil(bytes / 1e6);

export function Soundtracks({ background, runtime }: Props) {
  const { t } = useI18n();
  const mode = background.soundtracks ?? "off";
  const setMode = (soundtracks: typeof mode) => void runtime.updateSettings((s) => ({
    ...s, background: { ...s.background, soundtracks },
  }));
  return <>
    <ToggleRow label={t("ambient.ost.title")} description={t("ambient.ost.hint")}
      checked={mode !== "off"} onChange={(on) => setMode(on ? "focus" : "off")} />
    {mode !== "off" && <>
      <ValueRow label={t("ambient.ost.mode")} value={mode}
        options={modes.map((value) => ({ value, label: t(`ambient.ost.${value}`) }))} onChange={setMode} />
      <MoreSettings id="ost" label={t("ambient.ost.manage")}>
        <Manager background={background} runtime={runtime} />
      </MoreSettings>
    </>}
  </>;
}

function Manager({ background, runtime }: Props) {
  const { t } = useI18n();
  const [status, setStatus] = useState<SoundtrackStatus>();
  const [filter, setFilter] = useState("");
  const [page, setPage] = useState(0);
  const [open, setOpen] = useState("");
  const [error, setError] = useState(false);
  const games = useMemo(soundtrackGames, []);
  const selected = background.soundtrackIds ?? [];
  useEffect(() => {
    let active = true;
    const refresh = () => void soundtrackStatus().then((next) => {
      if (active) setStatus(next);
    }).catch(() => { if (active) setError(true); });
    refresh();
    const timer = setInterval(refresh, 3000);
    return () => { active = false; clearInterval(timer); };
  }, []);
  const list = useMemo(() => {
    const known = new Set(games.map((game) => game.id));
    const missing = Object.keys(status?.files ?? {}).filter((id) => !known.has(id)).map((id) => ({ id, name: id }));
    const search = filter.trim().toLowerCase();
    return [...missing, ...games].filter((game) => game.name.toLowerCase().includes(search));
  }, [games, status, filter]);
  const toggle = (id: string, on: boolean) => void runtime.updateSettings((s) => {
    const ids = s.background.soundtrackIds ?? [];
    return { ...s, background: { ...s.background, soundtrackIds: on ? [...ids, id] : ids.filter((i) => i !== id) } };
  });
  const update = (id: string, video: string | null = null) => {
    setError(false);
    void setSoundtrack(id, video).then(setStatus).catch(() => setError(true));
  };
  return <>
    {status && <Hint>{t("ambient.ost.progress", {
      n: Object.keys(status.files).length, pending: status.pending + Number(!!status.current),
      mb: mb(Object.values(status.files).reduce((a, b) => a + b, 0)),
    })}</Hint>}
    {status?.error === "full" && <Hint>{t("ambient.ost.full")}</Hint>}
    {(error || status?.error === "unavailable") && <Hint>{t("ambient.ost.error")}</Hint>}
    <TextField label={t("ambient.ost.games")} value={filter} onChange={(e) => { setFilter(e.target.value); setPage(0); }} />
    {!list.length && <Hint>{t("ambient.radio.noResults")}</Hint>}
    {list.slice(page * 8, page * 8 + 8).map(({ id, name }) => {
      const size = status?.files[id];
      const subtitle = status?.current === id ? t("ambient.ost.downloading") : size ? `${mb(size)} MB` :
        status?.failed.includes(id) ? t("ambient.ost.missing") : undefined;
      return <GameRow key={id} name={name} subtitle={subtitle} open={open === id}
        toggleOpen={() => setOpen(open === id ? "" : id)} remove={size ? () => update(id) : undefined}
        choose={(video) => update(id, video)}
        selected={background.soundtracks === "selected" ? selected.includes(id) : undefined}
        toggle={(on) => toggle(id, on)} />;
    })}
    {page > 0 && <Button label={t("ambient.player.previous")} onActivate={() => setPage(page - 1)} />}
    {(page + 1) * 8 < list.length && <Button label={t("ambient.player.next")} onActivate={() => setPage(page + 1)} />}
  </>;
}

function GameRow({ name, subtitle, open, toggleOpen, remove, choose, selected, toggle }: {
  name: string; subtitle?: string; open: boolean; toggleOpen: () => void; remove?: () => void;
  choose: (video: string) => void; selected?: boolean; toggle: (on: boolean) => void;
}) {
  const { t } = useI18n();
  const [query, setQuery] = useState(`${name} OST`);
  const [results, setResults] = useState<Awaited<ReturnType<typeof searchSoundtracks>>>();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(false);
  const search = async () => {
    setBusy(true);
    setError(false);
    setResults(undefined);
    try { setResults(await searchSoundtracks(query)); }
    catch { setError(true); }
    finally { setBusy(false); }
  };
  return <>
    <Row title={name} subtitle={subtitle} selected={open} onActivate={toggleOpen} />
    {open && <>
      {selected !== undefined && <ToggleRow label={t("ambient.ost.auto")} checked={selected} onChange={toggle} />}
      {remove && <Button label={t("ambient.lib.remove")} onActivate={remove} />}
      <TextField label="YouTube" value={query} disabled={busy} onChange={(e) => setQuery(e.target.value)} />
      <Button label={t(busy ? "ambient.radio.searching" : "ambient.radio.searchAction")}
        disabled={busy || !query.trim()} onActivate={() => void search()} />
      {error && <Hint>{t("ambient.ost.error")}</Hint>}
      {results?.length === 0 && <Hint>{t("ambient.radio.noResults")}</Hint>}
      {results?.map(({ id, title }) => <Row key={id} title={title} subtitle={t("ambient.ost.download")}
        onActivate={() => { choose(id); setResults(undefined); }} />)}
    </>}
  </>;
}
