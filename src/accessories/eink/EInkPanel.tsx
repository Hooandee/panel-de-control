import { Focusable, PanelSectionRow, ToggleField } from "@decky/ui";
import { CSSProperties, FC, useEffect, useRef, useState } from "react";
import { LuBluetoothOff, LuPencil, LuSearch, LuTrash2 } from "react-icons/lu";

import {
  deleteEInkDesign, getEInkState, pauseJsauxEInkApp, searchEInk, setEInkPrefs,
  type EInkDesign, type EInkPrefs, type EInkScreen, type EInkStandbyFace, type EInkState, type EInkStyle,
} from "../../api";
import { BatteryGlyph } from "../../components/BatteryGlyph";
import { ConfirmDialog } from "../../components/ConfirmDialog";
import { Loading } from "../../components/Loading";
import { useI18n } from "../../i18n";
import { showModal } from "../../navigation/showModal";
import { useRefocusWhenRemoved } from "../../navigation/refocusWhenRemoved";
import { theme } from "../../theme";
import { openEditor } from "../editorRoute";
import { focusSoon, tileKey } from "../focusNeighbour";
import { AccessoryEmpty, AccessoryHero, VanishingAction } from "../Hero";
import { CityButton, OptionSwatch, SectionLabel, Segmented, SettingDropdown, StatusPill, type StatusTone } from "../parts";
import { AccessoryGallery, AccessoryTile, ActionArt, TileRows } from "../tiles";
import { MAX_BLOCKS } from "./designGrid";
import {
  chosenDesign, designOfScene, designRevision, einkDesigns, forgetEInkDesigns, sceneOf, screenOfScene,
  TEMPLATES, templateDesign,
} from "./designs";
import { ROTATABLE } from "./director";
import { renderScreen, repaintEInk, showOnPanel, styleFor } from "./engine";
import { EINK_HEIGHT, EINK_WIDTH, digest } from "./frame";
import { InkPreview } from "./InkPreview";
import { lookTag } from "./styles";
import { STANDBY_FACES, STYLE_IDS } from "./styles/types";

const POLL_MS = 3000;
const EVERY = [15, 30, 45, 60, 120];
// The same ceiling the store keeps: beyond it the backend refuses to write another design.
const MAX_DESIGNS = 12;
// The kinds of page, in the order they are offered. A design of your own is the last kind.
const CATEGORIES: { id: string; labelKey: string; screens: EInkScreen[] }[] = [
  { id: "info", labelKey: "eink.ui.category.info", screens: ["newspaper", "clock", "weather", "calendar", "dashboard", "steam"] },
  { id: "game", labelKey: "eink.ui.category.game", screens: ["game", "achievements", "notebook", "forgotten"] },
  { id: "images", labelKey: "eink.ui.category.images", screens: ["photos", "bonsai"] },
  { id: "mine", labelKey: "eink.design.mine", screens: ["composer"] },
];
const SCREENS: EInkScreen[] = CATEGORIES.flatMap((category) => category.screens);
const STYLE_CHOICES: StyleChoice[] = ["surprise", ...STYLE_IDS];
const STYLES_PER_ROW = 4;

type StyleChoice = "surprise" | EInkStyle;
type Status = "ready" | "searching" | "sending" | "off" | "notFound" | "busy";

function statusOf(state: EInkState): Status {
  if (state.bluetooth === "off" || state.bluetooth === "missing" || state.bluetooth === "error") return "off";
  if (state.official_active || state.probe === "busy") return "busy";
  if (state.probe === "sending") return "sending";
  if (state.probe === "searching") return "searching";
  if (state.detected) return "ready";
  return "notFound";
}

const TONE: Record<Status, StatusTone> = { ready: "ok", sending: "live", searching: "muted", off: "warn", notFound: "muted", busy: "warn" };

// A tile's thumbnail and the hero preview come from the same renderer; drawn one at a time so
// opening the section never stacks a dozen canvases in a single frame.
const THUMB_SCALE = 1 / 3;
const THUMB_W = Math.round(EINK_WIDTH * THUMB_SCALE);
const THUMB_H = Math.round(EINK_HEIGHT * THUMB_SCALE);
const THUMB_TTL_MS = 10 * 60_000;
// The renderer shares the thread that draws Steam's UI: a pause between thumbnails lets it breathe.
const THUMB_GAP_MS = 80;
const thumbs = new Map<string, { key: string; bits: Uint8Array }>();
let queue: Promise<unknown> = Promise.resolve();

/**
 * What a drawing of a page depends on. Only the settings that reach the paper are in it, so turning
 * a page off the rotation, or pinning one, does not send a dozen pages back through the renderer.
 */
function drawnWith(prefs: EInkPrefs, design: EInkDesign | null, style?: EInkStyle, face?: EInkStandbyFace): string {
  return [style ?? "", face ?? prefs.standby_face ?? "", prefs.city?.name ?? "", prefs.rotate_minutes,
    JSON.stringify(prefs.bonsai), design ? JSON.stringify(design.blocks) : ""].join("|");
}

function thumbnail(slot: string, screen: EInkScreen, prefs: EInkPrefs, design: EInkDesign | null,
  style?: EInkStyle): Promise<Uint8Array> {
  const key = `${slot}|${Math.floor(Date.now() / THUMB_TTL_MS)}|${drawnWith(prefs, design, style)}`;
  const cached = thumbs.get(slot);
  if (cached?.key === key) return Promise.resolve(cached.bits);
  const job = queue.then(() => new Promise((r) => setTimeout(r, THUMB_GAP_MS)))
    .then(() => renderScreen(screen, prefs, Date.now(), THUMB_SCALE, design, style)).then(({ bits }) => {
    thumbs.set(slot, { key, bits });
    return bits;
  });
  queue = job.catch(() => undefined);
  return job;
}

/** A page of the faceplate in the gallery, drawn as it would go up. */
const InkTile: FC<{ slot?: string; screen: EInkScreen; prefs: EInkPrefs; label: string; design?: EInkDesign | null;
  style?: EInkStyle; selected: boolean; onPanel?: boolean; onPick: () => void; onEdit?: () => void; onDelete?: () => void }> = ({
  slot, screen, prefs, label, design = null, style, selected, onPanel, onPick, onEdit, onDelete,
}) => {
  const { t } = useI18n();
  const [bits, setBits] = useState<Uint8Array | null>(null);
  const id = slot ?? screen;
  useEffect(() => {
    let live = true;
    void thumbnail(id, screen, prefs, design, style).then((value) => { if (live) setBits(value); }).catch(() => undefined);
    return () => { live = false; };
    // Only what reaches the paper: the look this page wears, and the few settings it is drawn from.
  }, [id, style, drawnWith(prefs, design)]);
  return (
    <AccessoryTile label={label} focusKey={slot} okLabel={t("accessories.action.preview")} selected={selected}
      onPanel={onPanel} onPanelLabel={t("eink.ui.badge.onPanel")} onChoose={onPick} onEdit={onEdit} onDelete={onDelete}>
      <InkPreview bits={bits} label={label} width={THUMB_W} height={THUMB_H} style={{ padding: 3, boxShadow: "none" }} />
    </AccessoryTile>
  );
};

const PAPER = `rgb(${theme.eink.paper.join(",")})`;
const INK = `rgb(${theme.eink.ink.join(",")})`;
/**
 * The mark on a look's swatch: what that look does with the two colours this panel has. A band
 * across the middle for the giant datum of Reposo, the ink itself for Negativo, a thick rule and a
 * column for Suizo, a title band for Póster, a frame for Retro, a round shape for Juguetón, fine
 * columns for Periódico, and stripes for the panel choosing by itself.
 */
const MARK: Record<string, CSSProperties> = {
  surprise: { background: `linear-gradient(135deg, ${PAPER} 33%, ${INK} 33% 66%, ${PAPER} 66%)` },
  standby: { background: `linear-gradient(${PAPER} 0 30%, ${INK} 30% 70%, ${PAPER} 70%)` },
  negative: { background: `linear-gradient(${INK} 0 42%, ${PAPER} 42% 58%, ${INK} 58%)` },
  swiss: { background: `linear-gradient(${INK} 0 18%, transparent 18%), linear-gradient(90deg, ${INK} 0 38%, transparent 38%), ${PAPER}` },
  poster: { background: `linear-gradient(${PAPER} 0 58%, ${INK} 58%)` },
  retro: { background: `conic-gradient(${INK} 0 25%, ${PAPER} 0 50%, ${INK} 0 75%, ${PAPER} 0)` },
  playful: { background: `radial-gradient(circle, ${INK} 0 42%, ${PAPER} 42%)` },
  editorial: { background: `repeating-linear-gradient(90deg, ${INK} 0 2px, ${PAPER} 2px 6px)` },
};

const chunk = <T,>(list: readonly T[], size: number): T[][] =>
  Array.from({ length: Math.ceil(list.length / size) }, (_, i) => list.slice(i * size, i * size + size));

/** What can be chosen about the page that is selected: its look, and how that look is worn. */
const InkOptions: FC<{ choice: StyleChoice; style: EInkStyle; face: EInkStandbyFace; forAll: boolean;
  onChoose: (choice: StyleChoice) => void; onFace: (face: EInkStandbyFace) => void; onForAll: (on: boolean) => void }> = ({
  choice, style, face, forAll, onChoose, onFace, onForAll,
}) => {
  const { t } = useI18n();
  // The card goes away when the gallery turns to the user's own designs, which have no look, and
  // the clock faces go with any look that is not Reposo: whoever was on them is given a neighbour.
  const card = useRef<HTMLDivElement>(null);
  const faces = useRef<HTMLDivElement>(null);
  useRefocusWhenRemoved(card);
  useRefocusWhenRemoved(faces);
  return (
    <div ref={card} style={{ ...theme.card, padding: `${theme.space.sm}px ${theme.space.md}px`, display: "flex", flexDirection: "column", gap: theme.space.xs }}>
      {chunk(STYLE_CHOICES, STYLES_PER_ROW).map((row) => (
        <Focusable key={row[0]} flow-children="row" style={{ display: "flex", gap: 4 }}>
          {row.map((value) => (
            <OptionSwatch key={value} label={t(`eink.style.${value}`)} mark={MARK[value]} selected={value === choice}
              onPick={() => onChoose(value)} />
          ))}
          {row.length < STYLES_PER_ROW && <div style={{ flex: STYLES_PER_ROW - row.length }} />}
        </Focusable>
      ))}
      {/* Two by two: four clock faces in one row cut their own names short. */}
      {style === "standby" && (
        <div ref={faces} style={{ display: "flex", flexDirection: "column", gap: theme.space.xs }}>
          {chunk(STANDBY_FACES, 2).map((row) => (
            <Segmented key={row[0]} values={row} current={face} labelPrefix="eink.face" onPick={(value) => onFace(value as EInkStandbyFace)} />
          ))}
        </div>
      )}
      <ToggleField label={t("eink.ui.style.all")} description={t("eink.ui.style.all.desc")} checked={forAll}
        onChange={onForAll} bottomSeparator="none" />
    </div>
  );
};

// What the menu remembers between the remounts Steam gives it: the page being looked at and the
// kind it was found under. It lives as long as the plugin does.
let lastDraft: EInkScreen | null = null;
let lastCategory: string | null = null;
// Whether a look the user picks is meant for every page or only for the one on show. A choice about
// how to choose, not a setting: it is remembered while the menu is open, not written to disk.
let lastForAll = true;

/** Forgets all of that, as if the menu were being opened for the first time. */
export function forgetEInkMenu(): void {
  lastDraft = null;
  lastCategory = null;
  lastForAll = true;
}

export const EInkPanel: FC = () => {
  const { t } = useI18n();
  const [state, setState] = useState<EInkState | null>(null);
  const [draft, setDraftState] = useState<EInkScreen | null>(lastDraft);
  const [preview, setPreview] = useState<{ bits: Uint8Array; sum: string } | null>(null);
  const [sending, setSending] = useState(false);
  const searched = useRef(false);
  const setDraft = (screen: EInkScreen | null) => { lastDraft = screen; setDraftState(screen); };
  const [category, setCategoryState] = useState<string | null>(lastCategory);
  const setCategory = (id: string) => { lastCategory = id; setCategoryState(id); };
  const [failed, setFailed] = useState(false);
  const [designs, setDesigns] = useState<EInkDesign[]>([]);
  const [picked, setPicked] = useState<string | null>(null);
  // What the user is trying on: nothing of this reaches the panel, or the settings, until they say
  // «Mostrar en la placa».
  const [styleDraft, setStyleDraft] = useState<{ screen: EInkScreen; choice: StyleChoice } | null>(null);
  const [faceDraft, setFaceDraft] = useState<EInkStandbyFace | null>(null);
  const [forAll, setForAllState] = useState(lastForAll);
  const setForAll = (on: boolean) => { lastForAll = on; setForAllState(on); };
  // The last change sent to the backend: what is shown waits for it.
  const settled = useRef<Promise<unknown>>(Promise.resolve());
  const refresh = () => {
    void getEInkState().then((value) => { setState(value); setFailed(false); }).catch(() => setFailed(true));
    // Cheap: the list is kept for a while and only fetched again after an edit.
    void einkDesigns().then(setDesigns).catch(() => undefined);
  };

  useEffect(() => {
    refresh();
    const timer = setInterval(refresh, POLL_MS);
    return () => clearInterval(timer);
  }, []);
  // Opening the section is the moment to look for a panel BlueZ has not seen lately.
  useEffect(() => {
    if (state && !searched.current && state.bluetooth === "on" && !state.detected && !state.official_active) {
      searched.current = true;
      void searchEInk().catch(() => undefined);
    }
  }, [state?.bluetooth, state?.detected]);

  const prefs = state?.prefs ?? null;
  const pinned = prefs && prefs.mode !== "auto" ? prefs.mode : null;
  const scene = state?.last_push?.ok ? state.last_push.scene ?? "" : "";
  const lastScene = SCREENS.includes(screenOfScene(scene) as EInkScreen) ? screenOfScene(scene) as EInkScreen : null;
  const current: EInkScreen = draft ?? pinned ?? lastScene ?? "newspaper";
  // What the user just picked counts at once: the backend hears about it, but the page on screen
  // (and the one "Show" would send) must not wait for the round trip.
  const mine = prefs ? chosenDesign(designs, { design: picked ?? prefs.design }) : null;
  const page = current === "composer" ? mine : null;

  // What was chosen for this page, and what the user is trying on over it. The look Surprise wears
  // is the one the panel would be wearing for this page today: it does not move under the hand, and
  // it is worked out from what is being tried on, not from what is still on disk.
  const saved: StyleChoice = prefs ? prefs.styles?.[current] ?? prefs.style ?? "surprise" : "surprise";
  const choice: StyleChoice = (styleDraft?.screen === current ? styleDraft.choice : null) ?? saved;
  const face = faceDraft ?? prefs?.standby_face ?? "round";
  const look: EInkStyle = !prefs || current === "composer" ? "editorial"
    : choice === "surprise" ? styleFor(current, { ...prefs, style: "surprise", styles: {} }, Date.now()) : choice;
  // Something is being tried on that the panel has not been told about yet.
  const dirty = !!prefs && ((choice !== saved) || (!!faceDraft && faceDraft !== prefs.standby_face)
    || (!!picked && picked !== prefs.design));
  // The page is drawn with the clothes being tried on, not with the ones on disk.
  const shownPrefs = prefs ? { ...prefs, standby_face: face } : null;

  useEffect(() => {
    if (!shownPrefs) return undefined;
    let live = true;
    void renderScreen(current, shownPrefs, Date.now(), 1, page, look).then(async ({ bits, frame }) => {
      const sum = await digest(frame);
      if (live) setPreview({ bits, sum });
    }).catch(() => undefined);
    return () => { live = false; };
    // The design's own pieces are part of what is drawn: editing one has to redraw the preview.
  }, [current, look, face, JSON.stringify(prefs), page ? designRevision(page) : "", Math.floor(Date.now() / 60_000)]);

  if (!state || !prefs) {
    return failed
      ? <PanelSectionRow><span style={{ fontSize: theme.font.caption, color: theme.color.warn }}>{t("accessories.loadFailed")}</span></PanelSectionRow>
      : <PanelSectionRow><Loading /></PanelSectionRow>;
  }
  const status = statusOf(state);
  const full = designs.length >= MAX_DESIGNS;
  const currentName = current === "composer" ? mine?.name || t("eink.screen.composer") : t(`eink.screen.${current}`);
  const kind = category ?? CATEGORIES.find((entry) => entry.screens.includes(current))?.id ?? CATEGORIES[0].id;
  const active = CATEGORIES.find((entry) => entry.id === kind) ?? CATEGORIES[0];
  // Live pages (a clock, friends online) redraw slightly differently every minute: what is on the panel
  // is the page that was last sent, not a pixel-identical copy of this preview. Two designs are both
  // the "composer" screen, so the frame is named after the very design that was sent. While something
  // is being tried on, only the picture itself can say it is already up there.
  const onPanel = (!!preview && preview.sum === state.shown)
    || (!dirty && !!state.last_push?.ok && scene === sceneOf(current, page, lookTag(look, face)));
  /** Whether a page of the gallery is the one the plate is showing, whatever is being tried on here. */
  const isOnPanel = (screen: EInkScreen, design: EInkDesign | null = null) => !!state.last_push?.ok
    && screenOfScene(scene) === screen && (screen !== "composer" || designOfScene(scene) === (design?.id ?? null));
  const update = (changes: Parameters<typeof setEInkPrefs>[0]) => {
    const job = setEInkPrefs(changes).then((r) => { if (r.ok) setState(r as unknown as EInkState); }).catch(() => undefined);
    settled.current = job;
    return job;
  };

  /**
   * The look being tried on becomes the chosen one: for every page, or for this one alone. «Para
   * todas» lets go of what any page had of its own, since a page would go on wearing that instead;
   * with it off, the look chosen for everything is left exactly as it was.
   */
  const keepStyle = async () => {
    const value = styleDraft?.screen === current ? styleDraft.choice : null;
    // The clock face belongs to the Standby look: it is only written when that is the look going up.
    if (look === "standby" && faceDraft && faceDraft !== prefs.standby_face) await update({ standby_face: faceDraft });
    if (!value || value === saved) return;
    // Surprise is the panel choosing for itself: it always lets go of every page, not just this one.
    if (forAll || value === "surprise") await update({ style: value, styles: {} });
    else await update({ styles: { ...(prefs.styles ?? {}), [current]: value } });
  };

  const show = async () => {
    if (sending || onPanel) return;
    setSending(true);
    try {
      // A design chosen a moment ago may still be on its way to the backend: send what the user sees.
      await settled.current;
      if (prefs.mode !== "auto") await update({ mode: current, ...(page ? { design: page.id } : {}) });
      else if (page && prefs.design !== page.id) await update({ design: page.id });
      await keepStyle();
      const outcome = await showOnPanel(current, { ...prefs, standby_face: face, mode: prefs.mode === "auto" ? "auto" : current,
        design: page?.id ?? prefs.design }, "user", page, look);
      // What was being tried on is only let go of once the plate has taken it.
      if (outcome !== "failed") {
        setDraft(null);
        setStyleDraft(null);
        setFaceDraft(null);
      }
      refresh();
    } finally {
      setSending(false);
    }
  };
  // Nothing to send while the gallery shows the design tile and there is no design yet.
  const canShow = (status === "ready" || status === "notFound" || status === "searching") && !(current === "composer" && !mine);
  const rotation = new Set(prefs.rotation);
  const toggleRotation = (screen: EInkScreen) => {
    const next = rotation.has(screen) ? prefs.rotation.filter((s) => s !== screen) : [...prefs.rotation, screen];
    if (next.length) update({ rotation: next });
  };

  const openDesign = (design: EInkDesign) => openEditor({
    kind: "design",
    design,
    prefs,
    onSaved: (saved) => {
      forgetEInkDesigns();
      // A design made from nothing (or from a template) becomes the chosen one.
      if (!design.id) void setEInkPrefs({ design: saved });
      repaintEInk();
    },
  });
  // Looking at a design is only looking: it is written down, and sent, by «Mostrar en la placa».
  const pickDesign = (design: EInkDesign) => {
    setPicked(design.id);
    setDraft("composer");
  };
  const askDelete = (design: EInkDesign) => {
    showModal(<ConfirmDialog title={t("eink.design.deleteTitle")} desc={t("eink.design.deleteDesc", { name: design.name || t("eink.design.untitled") })}
      confirmLabel={t("eink.design.remove")} cancelLabel={t("accessories.editor.back")} destructive icon={<LuTrash2 />}
      onConfirm={() => {
        // The tile being thrown away is the one the gamepad is on: its neighbour takes the focus.
        const at = designs.findIndex((entry) => entry.id === design.id);
        const neighbour = designs[at + 1] ?? designs[at - 1];
        focusSoon(neighbour ? tileKey("design", neighbour.id) : t("eink.design.new"));
        void deleteEInkDesign(design.id).then(() => {
          forgetEInkDesigns();
          if (picked === design.id) setPicked(null);
          repaintEInk();
          refresh();
        });
      }} />);
  };

  const empty = status === "off" ? { key: "off", icon: <LuBluetoothOff size={28} color={theme.color.warn} /> }
    : status === "busy" ? { key: "busy", icon: <LuSearch size={28} color={theme.color.warn} /> }
      : status === "notFound" && !state.remembered ? { key: "notFound", icon: <LuSearch size={28} color={theme.color.accent} /> }
        : null;

  return (
    <>
      <PanelSectionRow>
        <div style={{ display: "flex", flexDirection: "column", gap: theme.space.section, marginTop: theme.space.sm }}>
          <AccessoryHero
            title={t("eink.title")}
            subtitle={state.battery === null ? t("eink.subtitle") : (
              <span style={{ display: "inline-flex", alignItems: "center", gap: 6 }}>
                <BatteryGlyph percent={state.battery} color={state.battery <= 15 ? theme.color.warn : theme.color.textMuted}
                  style={{ width: 22, height: 10 }} />
                {t("eink.ui.battery", { p: state.battery })}
              </span>
            )}
            status={<StatusPill tone={TONE[status]} label={t(`eink.ui.status.${status}`)} />}
            preview={<InkPreview bits={preview?.bits ?? null} label={currentName} style={{ marginTop: theme.space.xs }} />}
            badge={onPanel ? t("eink.ui.badge.onPanel") : t("eink.ui.badge.preview")}
            onPanel={onPanel}
            name={currentName}
            send={{ label: t("eink.ui.show"), sending: t("eink.ui.sending"), done: t("eink.ui.shown"), can: canShow,
              busy: status === "sending", onShow: show }}
            footer={(
              <span style={{ fontSize: theme.font.caption, color: theme.color.textMuted, textAlign: "center", lineHeight: 1.35 }}>
                {state.remembered ? t("eink.ui.refreshes", { n: state.writes.last_day }) : t("eink.ui.firstUse")}
              </span>
            )}
          />
          {empty && (
            <AccessoryEmpty icon={empty.icon} title={t(`eink.ui.${empty.key}.title`)} body={t(`eink.ui.${empty.key}.body`)}>
              {status !== "off" && (
                <VanishingAction label={status === "busy" ? t("accessories.busy.takeOver") : t("eink.ui.search")}
                  busyLabel={status === "busy" ? undefined : t("eink.ui.status.searching")}
                  onPick={() => Promise.resolve(status === "busy" ? pauseJsauxEInkApp() : searchEInk()).catch(() => undefined).then(refresh)} />
              )}
            </AccessoryEmpty>
          )}
        </div>
      </PanelSectionRow>
      <PanelSectionRow>
        <div style={{ display: "flex", flexDirection: "column", gap: theme.space.sm, marginTop: theme.space.sm }}>
          <SectionLabel>{t("eink.ui.screens")}</SectionLabel>
          <AccessoryGallery categories={CATEGORIES.map((entry) => ({ id: entry.id, label: t(entry.labelKey) }))}
            active={active.id} onPick={setCategory}>
            {active.id === "mine" ? (
              <>
                <TileRows>
                  {!full && (
                    <AccessoryTile label={t("eink.design.new")} selected={false} vanishing
                      onChoose={() => openDesign({ id: "", name: "", blocks: [] })}>
                      <ActionArt icon={<LuPencil size={30} />} ratio={`${EINK_WIDTH} / ${EINK_HEIGHT}`} />
                    </AccessoryTile>
                  )}
                  {designs.map((design) => (
                    <InkTile key={design.id} slot={tileKey("design", design.id)} screen="composer" prefs={prefs} design={design}
                      label={design.name || t("eink.design.untitled")} selected={design.id === mine?.id && current === "composer"}
                      onPanel={isOnPanel("composer", design)} onPick={() => pickDesign(design)}
                      onEdit={() => openDesign(design)} onDelete={() => askDelete(design)} />
                  ))}
                  {!full && TEMPLATES.map((template) => {
                    const design = templateDesign(template, t(`eink.design.template.${template.key}`));
                    return (
                      <InkTile key={template.key} slot={`template:${template.key}`} screen="composer" prefs={prefs} design={design}
                        label={design.name} selected={false} onPick={() => openDesign(design)} />
                    );
                  })}
                </TileRows>
                <span style={{ fontSize: theme.font.caption, color: theme.color.textMuted, lineHeight: 1.35 }}>
                  {full ? t("eink.design.limit", { n: MAX_DESIGNS }) : t("eink.design.templates.desc", { n: MAX_BLOCKS })}
                </span>
              </>
            ) : (
              <TileRows>
                {active.screens.map((screen) => (
                  <InkTile key={screen} screen={screen} prefs={prefs} label={t(`eink.screen.${screen}`)}
                    style={styleFor(screen, prefs, Date.now())} selected={screen === current}
                    onPanel={isOnPanel(screen)} onPick={() => setDraft(screen)} />
                ))}
              </TileRows>
            )}
            {current !== "composer" && active.id !== "mine" && (
              <InkOptions choice={choice} style={look} face={face} forAll={forAll}
                onChoose={(value) => setStyleDraft({ screen: current, choice: value })}
                onFace={setFaceDraft} onForAll={setForAll} />
            )}
          </AccessoryGallery>
        </div>
      </PanelSectionRow>
      <PanelSectionRow>
        <ToggleField label={t("eink.ui.auto")} description={t("eink.ui.auto.desc")} checked={prefs.mode === "auto"}
          onChange={(on) => update({ mode: on ? "auto" : current })} />
      </PanelSectionRow>
      {prefs.mode === "auto" && (
        <PanelSectionRow>
          <Focusable flow-children="column" style={{ display: "flex", flexDirection: "column", gap: theme.space.xs, marginTop: theme.space.sm }}>
            <SectionLabel>{t("eink.ui.rotation")}</SectionLabel>
            <span style={{ fontSize: theme.font.caption, color: theme.color.textMuted, lineHeight: 1.35 }}>{t("eink.ui.rotation.desc")}</span>
            {ROTATABLE.map((screen) => (
              <ToggleField key={screen} label={t(`eink.screen.${screen}`)} checked={rotation.has(screen as EInkScreen)}
                onChange={() => toggleRotation(screen as EInkScreen)} />
            ))}
          </Focusable>
        </PanelSectionRow>
      )}
      {prefs.mode === "auto" && (
        <PanelSectionRow>
          <SettingDropdown id="eink-every" label={t("eink.ui.every")} description={t("eink.ui.every.desc")}
            options={EVERY.map((m) => ({ data: m, label: t("eink.ui.minutes", { m }) }))}
            selected={prefs.rotate_minutes} onChange={(option) => update({ rotate_minutes: Number(option.data) })} />
        </PanelSectionRow>
      )}
      <PanelSectionRow>
        <CityButton city={prefs.city?.name ?? null} onPick={(city) => update({ city })} />
      </PanelSectionRow>
      <PanelSectionRow>
        <ToggleField label={t("eink.ui.followGame")} description={t("eink.ui.followGame.desc")} checked={prefs.follow_game}
          onChange={(on) => update({ follow_game: on })} />
      </PanelSectionRow>
      <PanelSectionRow>
        <ToggleField label={t("eink.ui.notebook")} description={t("eink.ui.notebook.desc")} checked={prefs.notebook}
          onChange={(on) => update({ notebook: on })} />
      </PanelSectionRow>
      <PanelSectionRow>
        <SettingDropdown id="eink-sleep" label={t("eink.ui.sleep")} description={t("eink.ui.sleep.desc")}
          options={(["bonsai", "newspaper", "game", "off"] as const).map((value) => ({ data: value, label: t(`eink.ui.sleep.${value}`) }))}
          selected={prefs.sleep} onChange={(option) => update({ sleep: option.data as EInkPrefs["sleep"] })} />
      </PanelSectionRow>
      <PanelSectionRow>
        <ToggleField label={t("eink.ui.enabled")} checked={prefs.enabled} onChange={(on) => update({ enabled: on })} />
      </PanelSectionRow>
    </>
  );
};
