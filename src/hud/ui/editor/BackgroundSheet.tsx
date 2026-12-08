import { DialogButton, Focusable, NavEntryPositionPreferences } from "@decky/ui";
import { FC } from "react";
import { LuCheck } from "react-icons/lu";

import { SheetActions, SheetButton, Sheet, useEditorMetrics } from "../../../components/editor";
import { gameName, type InstalledGame } from "../../../ambient/steam/librarySources";
import { useI18n } from "../../../i18n";
import { theme } from "../../../theme";
import { THUMB_WIDTH, type HudShot } from "../../steam/screenshots";
import { useGameArt } from "./gameArt";
import { backdrop, useShot, type BgChoice, type Resolved } from "./previewBackground";

const COLUMNS = 3;
const MAX_LIBRARY = 6;

/** A quiet pulse for a picture still on its way, in place of a dark box. */
const SKELETON_CSS = "@keyframes pdcHudSkeleton { 0%,100% { opacity: .55; } 50% { opacity: 1; } }";
const SKELETON = { background: `linear-gradient(135deg, ${theme.color.surfaceRaised}, ${theme.color.outline})`, animation: "pdcHudSkeleton 1.2s ease-in-out infinite" } as const;

function useBgArt(source: Resolved): { url: string | null; loading: boolean } {
  const shot = useShot(source.kind === "shot" ? source.id : null, THUMB_WIDTH);
  const art = useGameArt(source.kind === "art" ? source.appid : null);
  if (source.kind === "shot") return shot;
  if (source.kind === "art") return { url: art.url, loading: !art.settled };
  return { url: null, loading: false };
}

/** A small picture of a background: the plain scene, a screenshot of the user's or a game's library art. */
export const BgThumb: FC<{ source: Resolved; width: number; height: number }> = ({ source, width, height }) => {
  const { url, loading } = useBgArt(source);
  return <div aria-hidden style={{ flex: "0 0 auto", width, height, borderRadius: theme.radius.sm / 2, ...(loading ? SKELETON : { background: backdrop(url, source.kind === "bright" ? "bright" : "dark") }), boxShadow: `inset 0 0 0 1px ${theme.color.outline}` }}>{loading && <style>{SKELETON_CSS}</style>}</div>;
};

export const bgName = (source: Resolved, t: (key: string) => string): string => {
  if (source.kind === "dark" || source.kind === "bright") return t(`hud2.editor.scene.${source.kind}`);
  return gameName(source.appid) || `#${source.appid}`;
};

const Tile: FC<{ source: Resolved; active: boolean; onPick: () => void }> = ({ source, active, onPick }) => {
  const m = useEditorMetrics();
  const { t } = useI18n();
  const name = bgName(source, t);
  const { url, loading } = useBgArt(source);
  return (
    <DialogButton onClick={onPick} aria-label={name} aria-pressed={active}
      style={{ flex: "1 1 0", minWidth: 0, width: "auto", height: "auto", minHeight: 0, padding: theme.space.xs, boxSizing: "border-box", display: "flex", flexDirection: "column", alignItems: "stretch", gap: theme.space.xs,
        textAlign: "left", borderRadius: theme.radius.md, background: theme.color.surfaceRaised, boxShadow: `inset 0 0 0 ${active ? 2 : 1}px ${active ? theme.color.accent : theme.color.outline}` }}>
      <div style={{ position: "relative", width: "100%", paddingTop: "56.25%", borderRadius: theme.radius.sm, overflow: "hidden", ...(loading ? SKELETON : { background: backdrop(url) }) }}>
        <style>{SKELETON_CSS}</style>
        {active && <span aria-hidden style={{ position: "absolute", top: theme.space.xs, right: theme.space.xs, width: 20, height: 20, borderRadius: 10, display: "flex", alignItems: "center", justifyContent: "center", background: theme.color.accent, color: theme.color.onAccent, fontSize: 13 }}><LuCheck /></span>}
      </div>
      <span style={{ fontSize: m.caption, lineHeight: 1.25, padding: `0 ${theme.space.xs}px`, overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap", fontWeight: active ? 700 : 400 }}>{name}</span>
    </DialogButton>
  );
};

const Grid: FC<{ items: { key: string; source: Resolved; choice: BgChoice }[]; current: BgChoice; onPick: (choice: BgChoice) => void; first?: boolean }> = ({ items, current, onPick, first }) => {
  const rows: (typeof items)[] = [];
  for (let i = 0; i < items.length; i += COLUMNS) rows.push(items.slice(i, i + COLUMNS));
  return (
    <Focusable flow-children="column" navEntryPreferPosition={first ? NavEntryPositionPreferences.FIRST : undefined} style={{ display: "flex", flexDirection: "column", gap: theme.space.sm }}>
      {rows.map((row, r) => (
        <Focusable key={r} flow-children="row" navEntryPreferPosition={NavEntryPositionPreferences.MAINTAIN_X} style={{ display: "flex", gap: theme.space.sm }}>
          {row.map((item) => <Tile key={item.key} source={item.source} active={item.choice === current} onPick={() => onPick(item.choice)} />)}
          {Array.from({ length: COLUMNS - row.length }, (_, i) => <div key={`pad${i}`} style={{ flex: "1 1 0", minWidth: 0 }} />)}
        </Focusable>
      ))}
    </Focusable>
  );
};

/** Opens over the editor to choose what the stage is drawn on: the user's own screenshots first, then library art, then the plain scenes. */
export const BackgroundSheet: FC<{
  shots: HudShot[];
  games: InstalledGame[];
  choice: BgChoice;
  current: Resolved;
  onPick: (choice: BgChoice) => void;
  onBack: () => void;
}> = ({ shots, games, choice, current, onPick, onBack }) => {
  const { t } = useI18n();
  const m = useEditorMetrics();
  // "Auto" shows as the thing it resolves to, so the ticked tile is the one on stage.
  const active: BgChoice = choice === "auto"
    ? (current.kind === "shot" ? `shot:${current.id}` : current.kind === "art" ? `art:${current.appid}` : current.kind)
    : choice;
  const pick = (next: BgChoice) => { onPick(next); onBack(); };
  const shotItems = shots.map((s) => ({ key: s.id, source: { kind: "shot", id: s.id, appid: s.appid } as Resolved, choice: `shot:${s.id}` as BgChoice }));
  const gameItems = games.slice(0, MAX_LIBRARY).map((g) => ({ key: String(g.appid), source: { kind: "art", appid: g.appid } as Resolved, choice: `art:${g.appid}` as BgChoice }));
  const label = (text: string) => <span style={theme.sectionLabel}>{text}</span>;
  const note = (text: string) => <span style={{ fontSize: m.caption, color: theme.color.textMuted, lineHeight: 1.35 }}>{text}</span>;
  return (
    <Sheet title={t("hud2.editor.scene.label")} onClose={onBack} width={640}>
      {label(t("hud2.editor.bg.shots"))}
      {shotItems.length ? <Grid items={shotItems} current={active} onPick={pick} first /> : note(t("hud2.editor.bg.none"))}
      {gameItems.length > 0 && (
        <>
          {label(t("hud2.editor.bg.library"))}
          <Grid items={gameItems} current={active} onPick={pick} />
        </>
      )}
      <SheetActions>
        <SheetButton label={t("hud2.editor.bg.auto")} tone={choice === "auto" ? "primary" : undefined} onPress={() => pick("auto")} />
        <SheetButton label={t("hud2.editor.scene.dark")} tone={choice === "dark" ? "primary" : undefined} onPress={() => pick("dark")} />
        <SheetButton label={t("hud2.editor.scene.bright")} tone={choice === "bright" ? "primary" : undefined} onPress={() => pick("bright")} />
        <SheetButton label={t("hud2.editor.back")} onPress={onBack} />
      </SheetActions>
    </Sheet>
  );
};
