import { DialogButton, Focusable, NavEntryPositionPreferences, PanelSectionRow, ToggleField } from "@decky/ui";
import { FC, useEffect, useRef, useState } from "react";
import { LuBluetoothOff, LuCheck, LuPencil, LuPlus, LuSearch, LuSend, LuTrash2 } from "react-icons/lu";

import {
  deleteEInkDesign, getEInkState, pauseJsauxEInkApp, searchEInk, setEInkPrefs,
  type EInkDesign, type EInkPrefs, type EInkScreen, type EInkStandbyFace, type EInkState, type EInkStyle,
} from "../../api";
import { BatteryGlyph } from "../../components/BatteryGlyph";
import { rowChipStyle } from "../../components/chipStyle";
import { ConfirmDialog } from "../../components/ConfirmDialog";
import { useLive } from "../../components/editor";
import { Loading } from "../../components/Loading";
import { useI18n } from "../../i18n";
import { showModal } from "../../navigation/showModal";
import { useRefocusWhenRemoved } from "../../navigation/refocusWhenRemoved";
import { theme } from "../../theme";
import { openCityModal } from "../CityModal";
import { openEditor } from "../editorRoute";
import { SectionLabel, SettingDropdown, StatusPill, type StatusTone } from "../parts";
import { OnPanelDot, TileRows, tileStyle } from "../tiles";
import { MAX_BLOCKS } from "./designGrid";
import { chosenDesign, designRevision, einkDesigns, forgetEInkDesigns, sceneOf, screenOfScene, TEMPLATES, templateDesign } from "./designs";
import { ROTATABLE } from "./director";
import { renderScreen, renderStyles, repaintEInk, showOnPanel, styleFor } from "./engine";
import { EINK_HEIGHT, EINK_WIDTH, digest } from "./frame";
import { InkPreview } from "./InkPreview";
import { lookTag } from "./styles";
import { STANDBY_FACES, STYLE_IDS } from "./styles/types";

const POLL_MS = 3000;
const SCREENS: EInkScreen[] = ["composer", "newspaper", "bonsai", "forgotten", "clock", "weather", "calendar", "dashboard", "game", "achievements", "photos", "notebook", "steam"];
const EVERY = [15, 30, 45, 60, 120];
// The same ceiling the store keeps: beyond it the backend refuses to write another design.
const MAX_DESIGNS = 12;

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
// One picture per screen: a new minute or a changed setting replaces it.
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

/** The whole strip of looks from one gathering of the page's content, queued behind the gallery. */
function styleThumbnails(screen: EInkScreen, prefs: EInkPrefs, design: EInkDesign | null,
  styles: readonly EInkStyle[]): Promise<Record<string, Uint8Array>> {
  const key = `${screen}|${Math.floor(Date.now() / THUMB_TTL_MS)}|${drawnWith(prefs, design)}`;
  const cached = stripCache;
  if (cached?.key === key) return Promise.resolve(cached.bits);
  const job = queue.then(() => new Promise((r) => setTimeout(r, THUMB_GAP_MS)))
    .then(() => renderStyles(screen, prefs, styles, Date.now(), THUMB_SCALE, design))
    .then((drawn) => {
      const bits = Object.fromEntries(drawn.map(({ style, bits: picture }) => [style, picture]));
      stripCache = { key, bits };
      return bits;
    });
  queue = job.catch(() => undefined);
  return job;
}
let stripCache: { key: string; bits: Record<string, Uint8Array> } | null = null;

/** A page in the gallery: its real picture over its name. A design also opens its editor with Y. */
const Tile: FC<{ slot?: string; screen: EInkScreen; prefs: EInkPrefs; label: string; design?: EInkDesign | null;
  style?: EInkStyle; selected: boolean; onPanel: boolean; onPick: () => void; onEdit?: () => void }> = ({
  slot, screen, prefs, label, design = null, style, selected, onPanel, onPick, onEdit,
}) => {
  const { t } = useI18n();
  const [bits, setBits] = useState<Uint8Array | null>(null);
  const [focused, setFocused] = useState(false);
  const id = slot ?? screen;
  useEffect(() => {
    let live = true;
    void thumbnail(id, screen, prefs, design, style).then((value) => { if (live) setBits(value); }).catch(() => undefined);
    return () => { live = false; };
    // Only what reaches the paper: the look this page wears, and the few settings it is drawn from.
  }, [id, style, drawnWith(prefs, design)]);
  const pick = useLive(onPick);
  const edit = useLive(() => onEdit?.());
  return (
    <Focusable onActivate={pick} onClick={pick} onGamepadFocus={() => setFocused(true)} onGamepadBlur={() => setFocused(false)}
      onOKActionDescription={t("accessories.action.preview")}
      onSecondaryButton={onEdit ? edit : undefined} onSecondaryActionDescription={onEdit ? t("eink.design.edit") : undefined}
      style={tileStyle(focused, selected)}>
      <InkPreview bits={bits} label={label} width={THUMB_W} height={THUMB_H} style={{ padding: 3, boxShadow: "none" }} />
      <div style={{ display: "flex", alignItems: "center", gap: 5, width: "100%", justifyContent: "center", minWidth: 0 }}>
        {onPanel && <OnPanelDot />}
        <span style={{ fontSize: theme.font.caption, fontWeight: 650, color: selected || focused ? theme.color.textPrimary : theme.color.textMuted,
          whiteSpace: "nowrap", overflow: "hidden", textOverflow: "ellipsis" }}>{label}</span>
      </div>
    </Focusable>
  );
};

// The looks, with Surprise at the head: it is the default and the one that keeps the panel alive.
type StyleChoice = "surprise" | EInkStyle;
const STYLE_CHOICES: StyleChoice[] = ["surprise", ...STYLE_IDS];
const CHIP_W = 84;

/** One look, with the page as it is now painted in it. Tapping it shows it in the big preview. */
const StyleChip: FC<{ choice: StyleChoice; bits: Uint8Array | null; active: boolean; onPick: () => void }> = ({
  choice, bits, active, onPick,
}) => {
  const { t } = useI18n();
  const [focused, setFocused] = useState(false);
  const chip = useRef<HTMLDivElement>(null);
  const pick = useLive(onPick);
  return (
    <Focusable ref={chip} onActivate={pick} onClick={pick}
      onGamepadFocus={() => {
        setFocused(true);
        // The strip is wider than the menu: the look being looked at is brought into view.
        chip.current?.scrollIntoView({ block: "nearest", inline: "center" });
      }}
      onGamepadBlur={() => setFocused(false)} onOKActionDescription={t("accessories.action.preview")}
      style={{ ...tileStyle(focused, active), width: CHIP_W, flex: "0 0 auto", padding: theme.space.xs, gap: 2 }}>
      <InkPreview bits={bits} label={t(`eink.style.${choice}`)} width={THUMB_W} height={THUMB_H}
        style={{ padding: 2, boxShadow: "none" }} />
      <span style={{ fontSize: 10, fontWeight: 750, letterSpacing: 0.2, maxWidth: "100%", whiteSpace: "nowrap", overflow: "hidden",
        textOverflow: "ellipsis", color: active || focused ? theme.color.textPrimary : theme.color.textMuted }}>
        {t(`eink.style.${choice}`)}
      </span>
    </Focusable>
  );
};

/** The four clock faces of the Standby look. Its own component so that the row going away, when
 *  another look is chosen, hands the gamepad focus on instead of dropping it. */
const FaceRow: FC<{ face: EInkStandbyFace; onFace: (face: EInkStandbyFace) => void }> = ({ face, onFace }) => {
  const { t } = useI18n();
  const row = useRef<HTMLDivElement>(null);
  useRefocusWhenRemoved(row);
  return (
    <>
      <SectionLabel>{t("eink.ui.face")}</SectionLabel>
      <Focusable ref={row} flow-children="row" navEntryPreferPosition={NavEntryPositionPreferences.MAINTAIN_X}
        style={{ display: "flex", gap: theme.space.xs }}>
        {STANDBY_FACES.map((value) => (
          <DialogButton key={value} onClick={() => onFace(value)}
            style={{ ...rowChipStyle(value === face), flex: 1, minWidth: 0, justifyContent: "center", padding: "5px 6px",
              fontSize: 11, fontWeight: 700 }}>
            {t(`eink.face.${value}`)}
          </DialogButton>
        ))}
      </Focusable>
    </>
  );
};

/** The row of looks under the preview, and the clock face when the look on show is the Standby one. */
const StylePicker: FC<{ screen: EInkScreen; prefs: EInkPrefs; design: EInkDesign | null; choice: StyleChoice;
  style: EInkStyle; face: EInkStandbyFace; forAll: boolean; onChoose: (choice: StyleChoice) => void;
  onForAll: (on: boolean) => void; onFace: (face: EInkStandbyFace) => void }> = ({
  screen, prefs, design, choice, style, face, forAll, onChoose, onForAll, onFace,
}) => {
  const { t } = useI18n();
  const [strip, setStrip] = useState<Record<string, Uint8Array>>({});
  useEffect(() => {
    let live = true;
    setStrip({});
    void styleThumbnails(screen, prefs, design, STYLE_IDS)
      .then((value) => { if (live) setStrip(value); }).catch(() => undefined);
    return () => { live = false; };
    // One gathering of the page for the whole strip; the chosen look is not part of what it draws.
  }, [screen, drawnWith(prefs, design, undefined, face)]);
  return (
    <div style={{ display: "flex", flexDirection: "column", gap: theme.space.xs }}>
      <SectionLabel>{t("eink.ui.style")}</SectionLabel>
      <Focusable flow-children="row" navEntryPreferPosition={NavEntryPositionPreferences.MAINTAIN_X}
        style={{ display: "flex", gap: theme.space.xs, overflowX: "auto", scrollbarWidth: "none", paddingBottom: 2 }}>
        {STYLE_CHOICES.map((value) => (
          <StyleChip key={value} choice={value} bits={strip[value === "surprise" ? style : value] ?? null}
            active={value === choice} onPick={() => onChoose(value)} />
        ))}
      </Focusable>
      <span style={{ fontSize: theme.font.caption, color: theme.color.textMuted, lineHeight: 1.35 }}>{t("eink.ui.style.desc")}</span>
      {style === "standby" && <FaceRow face={face} onFace={onFace} />}
      <ToggleField label={t("eink.ui.style.all")} description={t("eink.ui.style.all.desc")} checked={forAll}
        onChange={onForAll} />
    </div>
  );
};

/**
 * What can be done to the chosen design. Its own component so that removing the last one, which
 * takes this row away with it, hands the gamepad focus on instead of dropping it.
 */
const DesignActions: FC<{ onEdit: () => void; onRemove: () => void }> = ({ onEdit, onRemove }) => {
  const { t } = useI18n();
  const row = useRef<HTMLDivElement>(null);
  useRefocusWhenRemoved(row);
  return (
    <Focusable ref={row} flow-children="row" style={{ display: "flex", gap: theme.space.sm }}>
      <DialogButton onClick={onEdit} style={{ flex: 1, minWidth: 0, display: "flex", alignItems: "center", justifyContent: "center", gap: 6 }}>
        <LuPencil /> {t("eink.design.edit")}
      </DialogButton>
      <DialogButton onClick={onRemove} style={{ flex: 1, minWidth: 0, display: "flex", alignItems: "center", justifyContent: "center",
        gap: 6, color: theme.color.danger }}>
        <LuTrash2 /> {t("eink.design.remove")}
      </DialogButton>
    </Focusable>
  );
};

/** The card that starts a design from nothing: the same shape as a page, with an empty sheet on it. */
const NewTile: FC<{ label: string; onPick: () => void }> = ({ label, onPick }) => {
  const [focused, setFocused] = useState(false);
  const pick = useLive(onPick);
  return (
    <Focusable onActivate={pick} onClick={pick} onGamepadFocus={() => setFocused(true)} onGamepadBlur={() => setFocused(false)}
      aria-label={label} style={tileStyle(focused, false)}>
      <div style={{ width: "100%", height: THUMB_H + 6, borderRadius: theme.radius.sm, display: "flex", alignItems: "center",
        justifyContent: "center", background: theme.eink.bezel, color: theme.color.accent }}>
        <LuPlus size={26} />
      </div>
      <span style={{ fontSize: theme.font.caption, fontWeight: 650, color: focused ? theme.color.textPrimary : theme.color.textMuted,
        whiteSpace: "nowrap", overflow: "hidden", textOverflow: "ellipsis", maxWidth: "100%" }}>{label}</span>
    </Focusable>
  );
};

const Empty: FC<{ status: Status; onDone: () => void }> = ({ status, onDone }) => {
  const { t } = useI18n();
  const root = useRef<HTMLDivElement>(null);
  useRefocusWhenRemoved(root);
  const [working, setWorking] = useState(false);
  const key = status === "off" ? "off" : status === "busy" ? "busy" : "notFound";
  const act = () => {
    if (working) return;
    setWorking(true);
    const action = status === "busy" ? pauseJsauxEInkApp() : searchEInk();
    void Promise.resolve(action).catch(() => undefined).finally(() => { setWorking(false); onDone(); });
  };
  return (
    <div ref={root} style={{ ...theme.card, padding: theme.space.lg, display: "flex", flexDirection: "column", alignItems: "center", gap: theme.space.sm, textAlign: "center" }}>
      {status === "off" ? <LuBluetoothOff size={26} color={theme.color.warn} /> : <LuSearch size={26} color={status === "busy" ? theme.color.warn : theme.color.accent} />}
      <span style={{ fontSize: theme.font.body, fontWeight: 700, color: theme.color.textPrimary }}>{t(`eink.ui.${key}.title`)}</span>
      <span style={{ fontSize: theme.font.caption, color: theme.color.textMuted, lineHeight: 1.45 }}>{t(`eink.ui.${key}.body`)}</span>
      {status !== "off" && (
        <DialogButton onClick={act} aria-disabled={working} style={{ opacity: working ? 0.5 : 1, marginTop: theme.space.xs }}>
          {status === "busy" ? t("accessories.busy.takeOver") : working ? t("eink.ui.status.searching") : t("eink.ui.search")}
        </DialogButton>
      )}
    </div>
  );
};

let lastDraft: EInkScreen | null = null;
// Whether a look the user picks is meant for every page or only for the one on show. A choice about
// how to choose, not a setting: it is remembered while the menu is open, not written to disk.
let lastForAll = true;

export const EInkPanel: FC = () => {
  const { t } = useI18n();
  const [state, setState] = useState<EInkState | null>(null);
  const [draft, setDraftState] = useState<EInkScreen | null>(lastDraft);
  const [preview, setPreview] = useState<{ bits: Uint8Array; sum: string } | null>(null);
  const [sending, setSending] = useState(false);
  const searched = useRef(false);
  const setDraft = (screen: EInkScreen | null) => { lastDraft = screen; setDraftState(screen); };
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
  // is the one the panel would be wearing for this page today: it does not move under the hand.
  const saved: StyleChoice = prefs ? prefs.styles?.[current] ?? prefs.style ?? "surprise" : "surprise";
  const choice: StyleChoice = (styleDraft?.screen === current ? styleDraft.choice : null) ?? saved;
  const face = faceDraft ?? prefs?.standby_face ?? "round";
  const look: EInkStyle = !prefs || current === "composer" ? "editorial"
    : choice === "surprise" ? styleFor(current, prefs, Date.now()) : choice;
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
  // Live pages (a clock, friends online) redraw slightly differently every minute: what is on the panel
  // is the page that was last sent, not a pixel-identical copy of this preview. Two designs are both
  // the "composer" screen, so the frame is named after the very design that was sent.
  const onPanel = (!!preview && preview.sum === state.shown)
    || (!!state.last_push?.ok && scene === sceneOf(current, page, lookTag(look, face)));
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
    if (faceDraft && faceDraft !== prefs.standby_face) await update({ standby_face: faceDraft });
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
      await showOnPanel(current, { ...prefs, standby_face: face, mode: prefs.mode === "auto" ? "auto" : current,
        design: page?.id ?? prefs.design }, "user", page, look);
      setDraft(null);
      setStyleDraft(null);
      setFaceDraft(null);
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
  const pickDesign = (design: EInkDesign) => {
    setPicked(design.id);
    void update({ design: design.id }).then(repaintEInk);
    setDraft("composer");
  };
  const askDelete = () => {
    if (!mine) return;
    showModal(<ConfirmDialog title={t("eink.design.deleteTitle")} desc={t("eink.design.deleteDesc", { name: mine.name || t("eink.design.untitled") })}
      confirmLabel={t("eink.design.remove")} cancelLabel={t("accessories.editor.back")} destructive icon={<LuTrash2 />}
      onConfirm={() => void deleteEInkDesign(mine.id).then(() => {
        forgetEInkDesigns();
        repaintEInk();
        refresh();
      })} />);
  };

  return (
    <>
      <PanelSectionRow>
        <div style={{ display: "flex", flexDirection: "column", gap: theme.space.section, marginTop: theme.space.sm }}>
          <div style={{ ...theme.card, padding: theme.space.md, display: "flex", flexDirection: "column", gap: theme.space.sm,
            background: `radial-gradient(120% 80% at 50% 0%, rgba(${theme.color.accentRgb},0.10), ${theme.color.surfaceRaised} 60%)` }}>
            <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", gap: theme.space.sm }}>
              <div style={{ display: "flex", flexDirection: "column", gap: 2, minWidth: 0 }}>
                <span style={{ fontSize: theme.font.body, fontWeight: 750, color: theme.color.textPrimary, letterSpacing: 0.2 }}>{t("eink.title")}</span>
                <span style={{ fontSize: theme.font.caption, color: theme.color.textMuted, display: "flex", alignItems: "center", gap: 6 }}>
                  {state.battery !== null && (
                    <>
                      <BatteryGlyph percent={state.battery} color={state.battery <= 15 ? theme.color.warn : theme.color.textMuted}
                        style={{ width: 22, height: 10 }} />
                      {t("eink.ui.battery", { p: state.battery })}
                    </>
                  )}
                  {state.battery === null && t("eink.subtitle")}
                </span>
              </div>
              <StatusPill tone={TONE[status]} label={t(`eink.ui.status.${status}`)} />
            </div>
            <InkPreview bits={preview?.bits ?? null} label={currentName} />
            <div style={{ display: "flex", alignItems: "center", justifyContent: "center", gap: theme.space.sm, minWidth: 0 }}>
              <span style={{ flex: "0 0 auto", padding: "2px 8px", borderRadius: theme.shape.chip, fontSize: 10, fontWeight: 750, letterSpacing: 0.4,
                textTransform: "uppercase", background: onPanel ? theme.color.ok : `rgba(${theme.color.accentRgb},0.92)`, color: theme.color.onAccent }}>
                {onPanel ? t("eink.ui.badge.onPanel") : t("eink.ui.badge.preview")}
              </span>
              <span style={{ minWidth: 0, overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap", fontSize: theme.font.body, fontWeight: 700,
                color: theme.color.textPrimary }}>
                {currentName}{pinned === current ? ` · ${t("eink.ui.pinned")}` : ""}
              </span>
            </div>
            {current !== "composer" && (
              <StylePicker screen={current} prefs={prefs} design={page} choice={choice} style={look} face={face}
                forAll={forAll} onChoose={(value) => setStyleDraft({ screen: current, choice: value })}
                onForAll={setForAll} onFace={setFaceDraft} />
            )}
            <DialogButton onClick={() => void show()} aria-disabled={!canShow || onPanel}
              style={{ opacity: canShow ? 1 : 0.5, width: "100%", display: "flex", alignItems: "center", justifyContent: "center", gap: 8, fontWeight: 750,
                background: onPanel ? theme.color.hairline : theme.color.accent, color: onPanel ? theme.color.textMuted : theme.color.onAccent }}>
              {onPanel ? <LuCheck /> : <LuSend />}
              {onPanel ? t("eink.ui.shown") : sending || status === "sending" ? t("eink.ui.sending") : t("eink.ui.show")}
            </DialogButton>
            <span style={{ fontSize: theme.font.caption, color: theme.color.textMuted, textAlign: "center", lineHeight: 1.35 }}>
              {state.remembered ? t("eink.ui.refreshes", { n: state.writes.last_day }) : t("eink.ui.firstUse")}
            </span>
          </div>
          {(status === "off" || status === "busy" || (status === "notFound" && !state.remembered)) && <Empty status={status} onDone={refresh} />}
        </div>
      </PanelSectionRow>
      <PanelSectionRow>
        <ToggleField label={t("eink.ui.auto")} description={t("eink.ui.auto.desc")} checked={prefs.mode === "auto"}
          onChange={(on) => update({ mode: on ? "auto" : current })} />
      </PanelSectionRow>
      <PanelSectionRow>
        <div style={{ display: "flex", flexDirection: "column", gap: theme.space.sm, marginTop: theme.space.sm }}>
          <SectionLabel>{t("eink.ui.screens")}</SectionLabel>
          <TileRows>
            {SCREENS.map((screen) => (
              <Tile key={screen} screen={screen} prefs={prefs} label={t(`eink.screen.${screen}`)}
                design={screen === "composer" ? mine ?? templateDesign(TEMPLATES[0], t("eink.design.template.cover")) : null}
                style={styleFor(screen, prefs, Date.now())}
                selected={screen === current} onPanel={onPanel && screen === current} onPick={() => setDraft(screen)} />
            ))}
          </TileRows>
        </div>
      </PanelSectionRow>
      {current === "composer" && (
        <PanelSectionRow>
          <div style={{ display: "flex", flexDirection: "column", gap: theme.space.sm, marginTop: theme.space.sm }}>
            <SectionLabel>{t("eink.design.mine")}</SectionLabel>
            <TileRows>
              {designs.map((design) => (
                <Tile key={design.id} slot={`design:${design.id}`} screen="composer" prefs={prefs} design={design}
                  label={design.name || t("eink.design.untitled")} selected={design.id === mine?.id}
                  onPanel={onPanel && design.id === mine?.id} onPick={() => pickDesign(design)} onEdit={() => openDesign(design)} />
              ))}
              {!full && <NewTile label={t("eink.design.new")} onPick={() => openDesign({ id: "", name: "", blocks: [] })} />}
            </TileRows>
            {mine && <DesignActions onEdit={() => openDesign(mine)} onRemove={askDelete} />}
            {full ? (
              <span style={{ fontSize: theme.font.caption, color: theme.color.textMuted, lineHeight: 1.35 }}>
                {t("eink.design.limit", { n: MAX_DESIGNS })}
              </span>
            ) : (
              <>
                <SectionLabel>{t("eink.design.templates")}</SectionLabel>
                <span style={{ fontSize: theme.font.caption, color: theme.color.textMuted, lineHeight: 1.35 }}>
                  {t("eink.design.templates.desc", { n: MAX_BLOCKS })}
                </span>
                <TileRows>
                  {TEMPLATES.map((template) => {
                    const design = templateDesign(template, t(`eink.design.template.${template.key}`));
                    return (
                      <Tile key={template.key} slot={`template:${template.key}`} screen="composer" prefs={prefs} design={design}
                        label={design.name} selected={false} onPanel={false} onPick={() => openDesign(design)} />
                    );
                  })}
                </TileRows>
              </>
            )}
          </div>
        </PanelSectionRow>
      )}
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
        <DialogButton onClick={() => openCityModal((city) => update({ city }))}
          style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: theme.space.sm }}>
          <span>{t("eink.ui.city")}</span>
          <span style={{ color: theme.color.textMuted, overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>
            {prefs.city?.name ?? t("eink.ui.city.none")}
          </span>
        </DialogButton>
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
