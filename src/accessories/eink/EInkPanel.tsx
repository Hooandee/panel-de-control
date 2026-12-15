import { Focusable, PanelSectionRow, ToggleField } from "@decky/ui";
import { CSSProperties, FC, useEffect, useRef, useState } from "react";
import { LuBluetoothOff, LuPencil, LuSearch, LuTrash2 } from "react-icons/lu";

import {
  deleteEInkDesign, getEInkState, pauseJsauxEInkApp, searchEInk, setEInkPrefs,
  type EInkDesign, type EInkPrefs, type EInkScreen, type EInkStandbyFace, type EInkState, type EInkStyle,
  type WeatherCity,
} from "../../api";
import { BatteryGlyph } from "../../components/BatteryGlyph";
import { ConfirmDialog } from "../../components/ConfirmDialog";
import { useI18n } from "../../i18n";
import { showModal } from "../../navigation/showModal";
import { useRefocusWhenRemoved } from "../../navigation/refocusWhenRemoved";
import { theme } from "../../theme";
import { openEditor } from "../editorRoute";
import { focusSoon, tileKey } from "../focusNeighbour";
import { AccessoryEmpty, AccessoryHero, VanishingAction } from "../Hero";
import {
  AccessoryLoading, chunk, CityButton, OptionSwatch, SectionLabel, Segmented, SettingDropdown, StatusPill,
  type StatusTone,
} from "../parts";
import { AccessoryGallery, AccessoryTile, ActionArt, TileRows } from "../tiles";
import { MAX_BLOCKS } from "./designGrid";
import {
  chosenDesign, designOfScene, designRevision, einkDesigns, forgetEInkDesigns, sceneOf, screenOfScene,
  TEMPLATES, templateDesign,
} from "./designs";
import { ROTATABLE, WEATHER_SCREENS } from "./director";
import { renderScreen, repaintEInk, showOnPanel, styleFor } from "./engine";
import { EINK_HEIGHT, EINK_WIDTH, digest } from "./frame";
import { InkPreview } from "./InkPreview";
import { lookTag } from "./styles";
import { writePrefs, writesAsked, writesSettled } from "./writes";
import { STANDBY_FACES, STYLE_IDS } from "./styles/types";

const POLL_MS = 3000;
const EVERY = [15, 30, 45, 60, 120];
// The same ceiling the store keeps: beyond it the backend refuses to write another design.
const MAX_DESIGNS = 12;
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

// Thumbnails and the hero preview share one renderer, drawn one at a time so opening the section
// never stacks a dozen canvases in a single frame.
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
  style: EInkStyle | undefined, wanted: () => boolean): Promise<Uint8Array | null> {
  const key = `${slot}|${Math.floor(Date.now() / THUMB_TTL_MS)}|${drawnWith(prefs, design, style)}`;
  const cached = thumbs.get(slot);
  if (cached?.key === key) return Promise.resolve(cached.bits);
  const job = queue.then(() => new Promise((r) => setTimeout(r, THUMB_GAP_MS)))
    // The tile that asked may be gone by now: the menu closed, or the gallery turned to another
    // kind. Drawing a page nobody is looking at costs the renderer a turn for nothing.
    .then(() => (wanted() ? renderScreen(screen, prefs, Date.now(), THUMB_SCALE, design, style) : null)).then((drawn) => {
    if (!drawn) return null;
    thumbs.set(slot, { key, bits: drawn.bits });
    return drawn.bits;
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
    void thumbnail(id, screen, prefs, design, style, () => live)
      .then((value) => { if (live && value) setBits(value); })
      .catch(() => undefined);
    return () => { live = false; };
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

/** What can be chosen about the page that is selected: its look, and what that look is drawn from. */
const InkOptions: FC<{ choice: StyleChoice; style: EInkStyle; face: EInkStandbyFace;
  city: { name: string | null; onPick: (city: WeatherCity) => void } | null;
  onChoose: (choice: StyleChoice) => void; onFace: (face: EInkStandbyFace) => void }> = ({
  choice, style, face, city, onChoose, onFace,
}) => {
  const { t } = useI18n();
  // Both can vanish under the gamepad: a design has no look, and the faces belong to Reposo alone.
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
      {city && <CityButton city={city.name} onPick={city.onPick} />}
    </div>
  );
};

// Kept across the remounts Steam gives the menu: the page being looked at and its kind.
let lastDraft: EInkScreen | null = null;
let lastCategory: string | null = null;
// Whether a look is meant for every page: a choice about choosing, never written to disk.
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
  // What went wrong with the last thing the user asked for, said under the preview.
  const [warning, setWarning] = useState<string | null>(null);
  const [designs, setDesigns] = useState<EInkDesign[]>([]);
  const [picked, setPicked] = useState<string | null>(null);
  // Tried on in the menu: none of it reaches the panel or the settings until «Mostrar en la placa».
  const [styleDraft, setStyleDraft] = useState<{ screen: EInkScreen; choice: StyleChoice } | null>(null);
  const [faceDraft, setFaceDraft] = useState<EInkStandbyFace | null>(null);
  const [forAll, setForAllState] = useState(lastForAll);
  const setForAll = (on: boolean) => { lastForAll = on; setForAllState(on); };
  const settled = useRef<Promise<unknown>>(Promise.resolve());
  // Polls are numbered, and the newest answer heard is the one the menu holds.
  const polled = useRef(0);
  const heard = useRef(0);
  const refresh = () => {
    // What the menu shows is the answer to the last thing it asked for. A poll is worth listening
    // to only if it left while nothing was being written and nothing has been written since
    // (anything else is the settings as they were before the user's last change), and only if no
    // newer poll has already been heard: two of them can answer the wrong way round.
    const quiet = writesSettled();
    const at = writesAsked();
    const id = (polled.current += 1);
    void getEInkState().then((value) => {
      if (!quiet || writesAsked() !== at || !writesSettled() || id <= heard.current) return;
      heard.current = id;
      setState(value);
      setFailed(false);
    }).catch(() => setFailed(true));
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
  // The pick counts before the backend answers: the page on screen must not wait for the round trip.
  const mine = prefs ? chosenDesign(designs, { design: picked ?? prefs.design }) : null;
  const page = current === "composer" ? mine : null;

  // Surprise shows the look the panel would wear for this page today, so it is steady under the hand.
  const saved: StyleChoice = prefs ? prefs.styles?.[current] ?? prefs.style ?? "surprise" : "surprise";
  const choice: StyleChoice = (styleDraft?.screen === current ? styleDraft.choice : null) ?? saved;
  const face = faceDraft ?? prefs?.standby_face ?? "round";
  const look: EInkStyle = !prefs || current === "composer" ? "editorial"
    : choice === "surprise" ? styleFor(current, { ...prefs, style: "surprise", styles: {} }, Date.now()) : choice;
  const dirty = !!prefs && ((choice !== saved) || (!!faceDraft && faceDraft !== prefs.standby_face)
    || (!!picked && picked !== prefs.design));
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

  if (!state || !prefs) return <AccessoryLoading failed={failed} />;
  const status = statusOf(state);
  const full = designs.length >= MAX_DESIGNS;
  const currentName = current === "composer" ? mine?.name || t("eink.screen.composer") : t(`eink.screen.${current}`);
  const kind = category ?? CATEGORIES.find((entry) => entry.screens.includes(current))?.id ?? CATEGORIES[0].id;
  const active = CATEGORIES.find((entry) => entry.id === kind) ?? CATEGORIES[0];
  const showOptions = current !== "composer" && active.id !== "mine";
  // A live page redraws every minute, so the frame that was sent names the page, the design and the
  // look rather than matching pixels; with something tried on, only the picture itself can match.
  const onPanel = (!!preview && preview.sum === state.shown)
    || (!dirty && !!state.last_push?.ok && scene === sceneOf(current, page, lookTag(look, face)));
  /** Whether a page of the gallery is the one the plate is showing, whatever is being tried on here. */
  const isOnPanel = (screen: EInkScreen, design: EInkDesign | null = null) => !!state.last_push?.ok
    && screenOfScene(scene) === screen && (screen !== "composer" || designOfScene(scene) === (design?.id ?? null));
  const update = (changes: Parameters<typeof setEInkPrefs>[0]) => {
    const job = writePrefs(changes).then(({ result }) => {
      // A setting the backend could not write is a setting that will be back as it was: say so
      // rather than show it as taken, and stop saying it once one does get through.
      if (result.ok) {
        // Newer than every poll sent so far, so none of their late answers may undo it.
        heard.current = polled.current;
        setState(result as unknown as EInkState);
        setWarning(null);
      } else {
        setWarning(t("eink.ui.saveFailed"));
      }
    }).catch(() => setWarning(t("eink.ui.saveFailed")));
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
      // Through the same queue as every other write, so it cannot cross one of them.
      if (!design.id) void update({ design: saved });
      repaintEInk();
    },
  });
  // Looking is only looking: «Mostrar en la placa» is what writes the design down and sends it.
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
        void deleteEInkDesign(design.id).then((result) => {
          if (!result?.ok) throw new Error("kept");
          forgetEInkDesigns();
          if (picked === design.id) setPicked(null);
          setWarning(null);
          repaintEInk();
          refresh();
        }).catch(() => setWarning(t("eink.design.deleteFailed")));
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
              <span style={{ fontSize: theme.font.caption, color: warning ? theme.color.warn : theme.color.textMuted,
                textAlign: "center", lineHeight: 1.35 }}>
                {warning ?? (state.remembered ? t("eink.ui.refreshes", { n: state.writes.last_day }) : t("eink.ui.firstUse"))}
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
            {showOptions && (
              <InkOptions choice={choice} style={look} face={face}
                city={WEATHER_SCREENS.includes(current) ? { name: prefs.city?.name ?? null, onPick: (city) => update({ city }) } : null}
                onChoose={(value) => setStyleDraft({ screen: current, choice: value })} onFace={setFaceDraft} />
            )}
          </AccessoryGallery>
        </div>
      </PanelSectionRow>
      {showOptions && (
        <PanelSectionRow>
          <ToggleField label={t("eink.ui.style.all")} description={t("eink.ui.style.all.desc")} checked={forAll}
            onChange={setForAll} />
        </PanelSectionRow>
      )}
      <PanelSectionRow>
        <ToggleField label={t("eink.ui.enabled")} checked={prefs.enabled} onChange={(on) => update({ enabled: on })} />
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
    </>
  );
};
