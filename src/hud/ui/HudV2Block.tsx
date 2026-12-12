import { Focusable, NavEntryPositionPreferences, PanelSectionRow } from "@decky/ui";
import { FC, memo, ReactNode, useEffect, useMemo, useReducer, useRef, useState } from "react";
import { LuCheck, LuChevronDown, LuChevronRight, LuGamepad2, LuKeyboard, LuPencil, LuPlus, LuRadio, LuTrash2 } from "react-icons/lu";

import { iconChipStyle } from "../../components/chipStyle";
import { ConfirmDialog } from "../../components/ConfirmDialog";
import { OutlineAction } from "../../components/OutlineAction";
import { ListRow, RowList } from "../../components/editor/ListRow";
import { useElementSize } from "../../components/editor/useElementSize";
import { useNearView } from "../../components/editor/useNearView";
import { Skeleton } from "../../components/Skeleton";
import { NoticeRow } from "../../components/NoticeRow";
import { QamAction } from "../../components/QamAction";
import { segmentItemStyle } from "../../components/segmented";
import { useI18n } from "../../i18n";
import { steamOverlay } from "../../mangohud/steamOverlay";
import { focusControl, refocusWhenRemoved } from "../../navigation/refocusWhenRemoved";
import { showModal } from "../../navigation/showModal";
import { recordShortcut } from "../../platform/inputShortcut";
import { canDrawOverGames } from "../../platform/overGameComposition";
import { isCollapsed, setCollapsed } from "../../system/collapseState";
import { theme } from "../../theme";
import { deleteLayout, forkGallery, newLayout } from "../core/editor";
import { DEFAULT_GALLERY, EXPERIENCE_IDS, GALLERY, STYLE_IDS, galleryIdOf, isExperience, type GalleryId } from "../core/gallery";
import { resolveLayout } from "../core/restyle";
import { metricsOf } from "../core/groups";
import { MAX_LAYOUTS } from "../core/limits";
import type { Capabilities, HudLayout } from "../core/types";
import type { HudRuntime } from "../steam/runtime";
import { openHudEditor } from "./editor/openHudEditor";
import type { LiveSource } from "./pieces";
import { TemplateThumb } from "./TemplateThumb";
import { useHudView } from "./useHudRuntime";

const GLOBALS_GRACE_MS = 6000;
/** Height over width of a preview: the game screen's own 16:10. */
const RATIO = 0.625;
/** Template cards are wider than tall: the pieces of a design fill a band, so a 16:10 box only adds empty sky. */
const CARD_RATIO = 0.5;
/** A long strip or a tall column is zoomed past the whole-design fit and cut, so its figures stay legible in a half-width card. */
const CARD_BOOST = 2.4;
/** The design is the picture: a small one is zoomed until it fills the card. */
const CARD_MAX_SCALE = 3;
const LIVE_DELAY_MS = 150;
// The quick access menu takes a moment to slide in and puts the focus on its tab strip first.
const FOCUS_RETRY_MS = [60, 250, 600, 1000];
const EDIT_PART = `[data-pdc-part="hud-edit"]`;
const CREATE_PART = `[data-pdc-part="create-design"]`;
const designEdit = (id: string) => `[data-pdc-design="${id}"] [data-pdc-part="design-edit"]`;
const designPick = (id: string) => `[data-pdc-design="${id}"] .DialogButton`;
// Module-level: the block can be rebuilt (or remounted with the menu) before the control is back.
let focusAfter: string | null = null;
const focusWaiters = new Set<() => void>();
const focusSoon = (selector: string) => {
  focusAfter = selector;
  focusWaiters.forEach((wake) => wake());
};

/** A design drawn at the width its box has, so it stays crisp at every QAM size. Sample data unless `live` is given. */
const FitThumb: FC<{ layout: HudLayout; capabilities: Capabilities; locale: string; ratio?: number; padding?: number; live?: LiveSource; boost?: number; maxScale?: number }> = memo(({ layout, capabilities, locale, ratio = RATIO, padding = theme.space.sm, live, boost, maxScale }) => {
  const box = useRef<HTMLDivElement>(null);
  const { width } = useElementSize(box, true);
  // Some fifty previews: each is drawn once it nears the screen, so the menu opens without drawing them all.
  const near = useNearView(box) || !!live;
  const height = Math.round(width * ratio);
  return (
    <div ref={box} style={{ width: "100%", aspectRatio: `1 / ${ratio}`, minWidth: 0 }}>
      {!(width > 0 && near) && <Skeleton height="100%" />}
      {width > 0 && near && <TemplateThumb layout={layout} width={width} height={height} capabilities={capabilities} locale={locale} source={live} padding={padding} boost={boost} maxScale={maxScale} />}
    </div>
  );
});

/** The tick that marks the chosen design with a shape, not only a colour. */
const Chosen: FC = () => (
  <span aria-hidden style={{ position: "absolute", top: theme.space.xs, right: theme.space.xs, width: 18, height: 18, borderRadius: 9, display: "flex", alignItems: "center", justifyContent: "center",
    background: theme.color.selectedFill, color: theme.color.onAccent, fontSize: 12 }}>
    <LuCheck />
  </span>
);

const Heading: FC<{ children: ReactNode }> = ({ children }) => <span style={{ ...theme.sectionLabel, padding: 0 }}>{children}</span>;

/** A section of the HUD page. With `id` its title folds it away, and the choice is kept across reopens of the menu. */
const Group: FC<{ title: string; id?: string; summary?: string; children: ReactNode }> = ({ title, id, summary, children }) => {
  const [open, setOpen] = useState(() => !id || !isCollapsed(id));
  const toggle = () => {
    if (!id) return;
    setOpen(!open);
    setCollapsed(id, open);
  };
  const Chevron = open ? LuChevronDown : LuChevronRight;
  return (
    <PanelSectionRow>
      <div style={{ display: "flex", flexDirection: "column", gap: theme.space.sm, minWidth: 0, paddingTop: theme.space.md }}>
        {id ? (
          <QamAction onPress={toggle} label={title} expanded={open}
            style={{ display: "flex", alignItems: "center", gap: theme.space.sm, minHeight: 28, padding: `0 ${theme.space.xs}px`, margin: `0 -${theme.space.xs}px`, borderRadius: theme.radius.sm, lineHeight: 1 }}>
            <span style={{ flex: "1 1 0", minWidth: 0, display: "flex", alignItems: "center" }}><Heading>{title}</Heading></span>
            {!open && summary && <span style={{ fontSize: theme.font.caption, color: theme.color.textMuted, whiteSpace: "nowrap" }}>{summary}</span>}
            <Chevron aria-hidden size={16} color={theme.color.textMuted} style={{ flexShrink: 0 }} />
          </QamAction>
        ) : <Heading>{title}</Heading>}
        {open && children}
      </div>
    </PanelSectionRow>
  );
};

// A themed DialogButton can force full width and push a sibling action off the row.
const RowAction: FC<{
  label: string;
  part?: string;
  variant?: "quiet" | "button" | "icon";
  onPress: () => void;
  children: ReactNode;
}> = ({ label, part, variant = "quiet", onPress, children }) => {
  const quiet = variant === "quiet";
  const height = quiet ? 32 : 36;
  return (
    <QamAction onPress={onPress} label={label} part={part}
      style={{ flex: variant === "icon" ? `0 0 ${height}px` : "1 1 0", minWidth: 0, minHeight: height, boxSizing: "border-box",
        display: "flex", alignItems: "center", justifyContent: "center", gap: theme.space.sm, fontSize: quiet ? theme.font.caption : theme.font.body,
        padding: `${theme.space.xs}px ${theme.space.sm}px`, color: quiet ? theme.color.textMuted : theme.color.textPrimary,
        borderRadius: theme.radius.sm, background: theme.color.hairline }}>
      {children}
    </QamAction>
  );
};

// Not a `DialogButton`: themes pad every one in the quick access menu (Duo: 1vh 1.8vh, !important), which spread the grid apart.
const TemplateCard: FC<{ id: GalleryId; name: string; active: boolean; entry: boolean; capabilities: Capabilities; locale: string; onPick: () => void }> = memo(({ id, name, active, entry, capabilities, locale, onPick }) => (
  <QamAction onPress={onPick} label={name} pressed={active} preferredFocus={entry}
    style={{ ...iconChipStyle(active), ...(active ? {} : { background: "transparent", boxShadow: "none" }), flex: "1 1 0", minWidth: 0, boxSizing: "border-box", gap: theme.space.xs, padding: theme.space.xs, fontSize: 13,
      color: active ? theme.color.textPrimary : theme.color.textMuted, borderRadius: theme.radius.sm, transition: "background 140ms ease, box-shadow 140ms ease, color 140ms ease" }}>
    <span style={{ position: "relative", display: "block", width: "100%" }}>
      <FitThumb layout={GALLERY[id]} capabilities={capabilities} locale={locale} ratio={CARD_RATIO} padding={theme.space.xs} boost={CARD_BOOST} maxScale={CARD_MAX_SCALE} />
      {active && <Chosen />}
    </span>
    <span style={{ fontWeight: active ? 700 : 500, lineHeight: 1.1, textAlign: "center", overflowWrap: "anywhere", paddingBottom: 2 }}>{name}</span>
  </QamAction>
));

/** An experience: the design over the whole width, with what it is for under its name. */
const ExperienceCard: FC<{ id: GalleryId; name: string; desc: string; active: boolean; entry: boolean; layout: HudLayout; capabilities: Capabilities; locale: string; onPick: () => void }> = memo(({ id, name, desc, active, entry, layout, capabilities, locale, onPick }) => (
  <QamAction onPress={onPick} label={name} pressed={active} preferredFocus={entry} part={`experience-${id}`}
    style={{ ...iconChipStyle(active), ...(active ? {} : { background: "transparent", boxShadow: `inset 0 0 0 1px ${theme.color.hairline}` }), width: "100%", minWidth: 0, boxSizing: "border-box", flexDirection: "column", alignItems: "stretch", gap: theme.space.xs, padding: theme.space.xs,
      color: active ? theme.color.textPrimary : theme.color.textMuted, borderRadius: theme.radius.sm, transition: "background 140ms ease, box-shadow 140ms ease, color 140ms ease" }}>
    <span style={{ position: "relative", display: "block", width: "100%" }}>
      <FitThumb layout={layout} capabilities={capabilities} locale={locale} ratio={CARD_RATIO} padding={theme.space.xs} boost={CARD_BOOST} maxScale={CARD_MAX_SCALE} />
      {active && <Chosen />}
    </span>
    <span style={{ display: "flex", flexDirection: "column", gap: 2, padding: `0 ${theme.space.xs}px ${theme.space.xs}px`, textAlign: "left" }}>
      <span style={{ fontSize: theme.font.body, fontWeight: 700, lineHeight: 1.2, color: theme.color.textPrimary }}>{name}</span>
      <span style={{ fontSize: theme.font.caption, lineHeight: 1.3 }}>{desc}</span>
    </span>
  </QamAction>
));

export const HudShortcutRow: FC<{ runtime: HudRuntime; shortcut?: string }> = ({ runtime, shortcut }) => {
  const { t } = useI18n();
  type Status = "idle" | "listening" | "unsupported" | "noPad" | "saved" | "failed" | "timeout" | "cancelled";
  const [status, setStatus] = useState<Status>("idle");
  const [preview, setPreview] = useState("");
  const recording = status === "listening" || status === "unsupported" || status === "noPad";
  const row = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (status !== "idle") row.current?.scrollIntoView?.({ block: "nearest" });
  }, [status, preview]);
  useEffect(() => {
    const win = row.current?.ownerDocument.defaultView;
    if (!recording || !win) return;
    const stopPreview = runtime.onPadPreview(setPreview);
    const stop = recordShortcut(win, (action) => runtime.recordPad(action), (next, reason) => {
      if (!next) return setStatus(reason ?? "cancelled");
      setStatus("idle");
      void runtime.setShortcut(next).then((ok) => {
        setStatus((current) => current === "idle" ? (ok ? "saved" : "failed") : current);
      });
    }, setStatus, (keys) => setPreview((current) => current.startsWith("Pad:") ? current : keys));
    return () => {
      stopPreview?.();
      stop();
    };
  }, [recording, runtime]);

  const hint = {
    idle: shortcut ? "hint" : "start", listening: "prompt", unsupported: "invalid", noPad: "noPad",
    saved: "saved", failed: "failed", timeout: "timeout", cancelled: "cancelled",
  }[status];
  const value = recording ? preview : shortcut;
  const Icon = status === "saved" ? LuCheck : value && !value.startsWith("Pad:") ? LuKeyboard : LuGamepad2;
  const label = value ? value.replace(/^Pad:/, "").split("+").join(" + ")
    : t(recording ? "hud2.shortcut.listening" : "hud2.shortcut.record");
  return (
    <Group title={t("hud2.shortcut.title")}>
      <div ref={row} style={{ display: "flex", flexDirection: "column", gap: theme.space.xs }}
        onBlur={(event) => { if (!event.currentTarget.contains(event.relatedTarget)) setStatus("idle"); }}>
        <Focusable flow-children="row" style={{ display: "flex", gap: theme.space.sm }}>
          <RowAction label={label} part="hud-shortcut" variant="button" onPress={() => {
            setPreview("");
            setStatus(recording ? "cancelled" : "listening");
          }}>
            <Icon aria-hidden size={16} style={{ flexShrink: 0 }} />
            <span aria-live="polite" style={{ overflowWrap: "anywhere", textAlign: "center", textWrap: "balance" }}>{label}</span>
          </RowAction>
          {shortcut && !recording && (
            <RowAction label={t("hud2.shortcut.clear")} part="hud-shortcut-clear" variant="icon"
              onPress={() => {
                refocusWhenRemoved(row.current?.querySelector<HTMLElement>('[data-pdc-part="hud-shortcut-clear"]') ?? null);
                setStatus("idle");
                void runtime.setShortcut(undefined).then((ok) => { if (!ok) setStatus("failed"); });
              }}>
              <LuTrash2 aria-hidden size={16} />
            </RowAction>
          )}
        </Focusable>
        <NoticeRow tone={status === "failed" || status === "noPad" || status === "unsupported" ? "warn" : "info"}>
          {t(`hud2.shortcut.${hint}`)}
        </NoticeRow>
      </div>
    </Group>
  );
};

export const HudV2Block: FC<{ runtime: HudRuntime; onUseClassic: () => void }> = ({ runtime, onUseClassic }) => {
  const { t, lang } = useI18n();
  const view = useHudView(runtime);
  const [graceOver, setGraceOver] = useState(false);
  const [, refreshSteam] = useState(0);
  const [limitHit, setLimitHit] = useState(false);
  useEffect(() => {
    const timer = window.setTimeout(() => setGraceOver(true), GLOBALS_GRACE_MS);
    return () => window.clearTimeout(timer);
  }, []);
  const state = view.state;
  const settings = state?.settings;
  const layout = useMemo(() => (settings ? resolveLayout(settings) : null), [settings]);

  // Deleting a design drops the focus with its row; it goes to the row that takes its place (or the one above, or "create").
  // Closing the editor reopens the menu: the focus goes back to the control that opened it.
  const ownKey = settings ? Object.keys(settings.layouts).join(",") : "";
  const designs = useRef<HTMLDivElement>(null);
  const [focusWake, wakeFocus] = useReducer((n: number) => n + 1, 0);
  useEffect(() => {
    focusWaiters.add(wakeFocus);
    return () => { focusWaiters.delete(wakeFocus); };
  }, []);
  useEffect(() => {
    const block = designs.current;
    if (!focusAfter || !block) return;
    const scope = block.closest(".pdc-root") ?? block.ownerDocument;
    const win = block.ownerDocument.defaultView ?? window;
    const wanted = focusAfter;
    // Steam hands the focus back to the dialog's opener as the dialog closes, so the move is retried until it sticks.
    const timers = FOCUS_RETRY_MS.map((delay, index) => win.setTimeout(() => {
      if (focusAfter !== wanted) return;
      const element = scope.querySelector<HTMLElement>(wanted);
      if (element && !element.classList.contains("gpfocus")) focusControl(element);
      if (index === FOCUS_RETRY_MS.length - 1) focusAfter = null;
    }, delay));
    return () => timers.forEach((timer) => win.clearTimeout(timer));
  }, [ownKey, focusWake]);

  // Only the design in use is live, and only while a game runs; every other preview is drawn once from sample data.
  const gameId = view.game ? (view.game.liveAppid ?? 0) : null;
  const live = !!(settings?.enabled && gameId !== null && layout);
  const metrics = useMemo(() => (layout ? metricsOf(layout, state?.capabilities) : []), [layout, state?.capabilities]);
  const metricsKey = metrics.join(",");
  useEffect(() => {
    if (!live) return undefined;
    // The overlay lets go of the stream when Steam comes to the front; asking after it avoids being undone.
    const timer = window.setTimeout(() => void runtime.stream.watch(true, metrics, view.game?.liveAppid ?? null), LIVE_DELAY_MS);
    return () => window.clearTimeout(timer);
    // metricsKey stands for metrics.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [runtime, live, metricsKey, view.game?.liveAppid, view.steamInFront, view.hiddenByShortcut]);
  useEffect(() => {
    if (!live) return undefined;
    return () => {
      // When Steam hands the screen back the overlay watches again by itself; only stop what nobody else needs.
      window.setTimeout(() => {
        const now = runtime.snapshot();
        const overlayWatching = !!(now.state?.settings.enabled && now.state.settings.mode === "v2" && now.game && !now.steamInFront && !now.hiddenByShortcut);
        if (!overlayWatching) void runtime.stream.watch(false, []);
      }, LIVE_DELAY_MS * 2);
    };
  }, [runtime, live]);

  if (!state || !settings || !layout) return null;
  const { capabilities } = state;
  const save = (patch: Partial<typeof settings>) => void runtime.save({ ...settings, ...patch });
  const drawable = canDrawOverGames();
  const globalsMissing = drawable && graceOver && !view.overlayMounted;
  const steamHudOn = settings.enabled && steamOverlay.diagnostics().master_enabled === true;
  const own = Object.values(settings.layouts);
  const full = own.length >= MAX_LAYOUTS;
  const active = settings.layouts[settings.active];
  // Coming down from the design in use, the grid is entered at the template in use, or at the first one.
  const template = galleryIdOf(settings.active);
  const experience = template && isExperience(template) ? template : null;
  // The look in use: the style an experience wears, or the template itself when it is a style.
  const look = experience ? (settings.skin ? galleryIdOf(`gallery:${settings.skin}`) : null) : template;
  const entryExperience = experience ?? EXPERIENCE_IDS[0];
  const entryStyle = look ?? STYLE_IDS[0];
  const activeName = active ? active.name : t(`hud2.design.${template ?? DEFAULT_GALLERY}`);

  const edit = () => {
    const back = () => focusSoon(EDIT_PART);
    if (active) {
      openHudEditor(runtime, { layout: active, created: false, onClosed: back });
      return;
    }
    const id = template ?? DEFAULT_GALLERY;
    const fork = forkGallery(settings, id, t("hud2.editor.copyName", { name: t(`hud2.design.${id}`) }));
    if (fork) openHudEditor(runtime, { layout: fork.settings.layouts[fork.layoutId], created: true, onClosed: back });
    else setLimitHit(true);
  };
  const create = () => {
    if (full) return;
    const made = newLayout(settings, t("hud2.editor.newName", { n: String(own.length + 1) }));
    // A design put to use is the one in use now: its card's "Edit" is where to land. Otherwise it is gone again.
    if (made) openHudEditor(runtime, { layout: made.settings.layouts[made.layoutId], created: true, start: true, onClosed: (used) => focusSoon(used ? EDIT_PART : CREATE_PART) });
  };
  const pickExperience = (id: GalleryId) => save({ active: `gallery:${id}`, skin: id === experience ? settings.skin : undefined });
  // On an experience a style is worn as a skin (picked again, it comes off); otherwise it is the design in use.
  const pickStyle = (id: GalleryId) => {
    if (experience) save({ skin: id === settings.skin ? undefined : id });
    else save({ active: `gallery:${id}` });
  };
  const remove = (id: string, name: string) => void showModal(
    <ConfirmDialog
      destructive
      title={t("hud2.editor.deleteTitle", { name })}
      desc={t("hud2.editor.deleteDesc")}
      confirmLabel={t("hud2.editor.delete")}
      cancelLabel={t("hud2.editor.cancel")}
      onConfirm={() => {
        const at = own.findIndex((design) => design.id === id);
        const next = (own[at + 1] ?? own[at - 1])?.id;
        focusAfter = next ? designPick(next) : CREATE_PART;
        void runtime.save(deleteLayout(runtime.snapshot().state?.settings ?? settings, id));
      }}
    />,
  );

  return (
    <>
      {(!drawable || globalsMissing) && (
        <PanelSectionRow>
          <NoticeRow tone="warn" action={{ label: t("hud2.useClassic"), onPress: onUseClassic }}>{t(drawable ? "hud2.noGlobals" : "hud2.noOverlay")}</NoticeRow>
        </PanelSectionRow>
      )}
      {steamHudOn && (
        <PanelSectionRow>
          <NoticeRow tone="warn" action={{ label: t("hud2.hideSteamHud"), onPress: () => steamOverlay.ensureHudHidden().then(() => refreshSteam((n) => n + 1)) }}>{t("hud2.steamHudOn")}</NoticeRow>
        </PanelSectionRow>
      )}

      <Group title={t("hud2.inUse")}>
        <div style={{ ...theme.card, display: "flex", flexDirection: "column", gap: theme.space.sm, padding: theme.space.xs, minWidth: 0 }}>
          <FitThumb layout={layout} ratio={0.45} capabilities={capabilities} locale={lang} live={live ? runtime.stream : undefined} />
          <div style={{ display: "flex", alignItems: "center", gap: theme.space.sm, padding: `0 ${theme.space.xs}px ${theme.space.xs}px`, minWidth: 0 }}>
            <div style={{ display: "flex", flexDirection: "column", gap: 2, flex: "1 1 0", minWidth: 0 }}>
              <span style={{ fontSize: theme.font.body, fontWeight: 650, lineHeight: 1.2, overflowWrap: "anywhere" }}>{activeName}</span>
              <span style={{ display: "flex", alignItems: "center", gap: theme.space.sm, fontSize: theme.font.caption, color: theme.color.textMuted }}>
                {t(active ? "hud2.kind.mine" : "hud2.kind.template")}
                {live && <span style={{ display: "flex", alignItems: "center", gap: theme.space.xs, color: theme.color.ok }}><LuRadio aria-hidden />{t("hud2.live")}</span>}
              </span>
            </div>
            <QamAction onPress={edit} label={t("hud2.editor.edit")} part="hud-edit"
              style={{ ...segmentItemStyle(true), flex: "0 0 auto", gap: theme.space.sm, padding: `${theme.space.sm}px ${theme.space.md}px`, fontWeight: 650, color: theme.color.onAccent }}>
              <LuPencil aria-hidden />
              {t("hud2.editor.edit")}
            </QamAction>
          </div>
        </div>
        {capabilities.fps === false && <NoticeRow>{t("hud2.noFps")}</NoticeRow>}
        {limitHit && full && <NoticeRow tone="warn">{t("hud2.editor.limit")}</NoticeRow>}
      </Group>

      <Group title={t("hud2.experiences")} id="hud2.experiences" summary={experience ? t(`hud2.design.${experience}`) : undefined}>
        <Focusable flow-children="column" navEntryPreferPosition={NavEntryPositionPreferences.PREFERRED_CHILD} style={{ display: "flex", flexDirection: "column", gap: theme.space.sm }}>
          {EXPERIENCE_IDS.map((id) => (
            <ExperienceCard key={id} id={id} name={t(`hud2.design.${id}`)} desc={t(`hud2.editor.start.desc.${id}`)} active={experience === id} entry={id === entryExperience}
              layout={experience === id ? layout : GALLERY[id]} capabilities={capabilities} locale={lang} onPick={() => pickExperience(id)} />
          ))}
        </Focusable>
      </Group>

      <Group title={t("hud2.style")} id="hud2.templates" summary={look ? t(`hud2.design.${look}`) : t("hud2.styleOwn")}>
        {experience && <span style={{ fontSize: theme.font.caption, color: theme.color.textMuted }}>{t("hud2.styleHint")}</span>}
        <Focusable flow-children="column" navEntryPreferPosition={NavEntryPositionPreferences.PREFERRED_CHILD} style={{ display: "flex", flexDirection: "column", gap: theme.space.sm }}>
          {STYLE_IDS.filter((_, index) => index % 2 === 0).map((_, row) => row * 2).map((from) => (
            <Focusable key={from} flow-children="row" navEntryPreferPosition={NavEntryPositionPreferences.MAINTAIN_X} style={{ display: "flex", gap: theme.space.sm }}>
              {STYLE_IDS.slice(from, from + 2).map((id) => (
                <TemplateCard key={id} id={id} name={t(`hud2.design.${id}`)} active={look === id} entry={id === entryStyle} capabilities={capabilities} locale={lang}
                  onPick={() => pickStyle(id)} />
              ))}
            </Focusable>
          ))}
        </Focusable>
      </Group>

      <Group title={t("hud2.editor.mine")} id="hud2.mine" summary={String(own.length)}>
        <div ref={designs} style={{ display: "contents" }}>
        {own.length === 0 && <NoticeRow>{t("hud2.empty")}</NoticeRow>}
        {own.length > 0 && (
          <RowList gap={theme.space.sm}>
            {own.map((design) => (
              // The name gets the whole width; its actions sit on their own line under it, where they always fit.
              <Focusable key={design.id} flow-children="column" data-pdc-design={design.id} style={{ display: "flex", flexDirection: "column", gap: theme.space.xs }}>
                <ListRow dense clamp={2} label={design.name} ariaLabel={t("hud2.useNamed", { name: design.name })} active={settings.active === design.id}
                  leading={<TemplateThumb layout={design} width={44} height={28} capabilities={capabilities} locale={lang} padding={theme.space.xs} />}
                  onPick={() => save({ active: design.id })} />
                <Focusable flow-children="row" navEntryPreferPosition={NavEntryPositionPreferences.MAINTAIN_X} style={{ display: "flex", gap: theme.space.xs }}>
                  <RowAction label={t("hud2.editNamed", { name: design.name })} part="design-edit" onPress={() => openHudEditor(runtime, { layout: design, created: false, onClosed: () => focusSoon(designEdit(design.id)) })}>
                    <LuPencil aria-hidden />{t("hud2.editor.edit")}
                  </RowAction>
                  <RowAction label={t("hud2.deleteNamed", { name: design.name })} onPress={() => remove(design.id, design.name)}>
                    <LuTrash2 aria-hidden />{t("hud2.delete")}
                  </RowAction>
                </Focusable>
              </Focusable>
            ))}
          </RowList>
        )}
        <OutlineAction onPress={create} label={t("hud2.create")} part="create-design" icon={<LuPlus aria-hidden />} dimmed={full} />
        {full && <NoticeRow>{t("hud2.editor.limit")}</NoticeRow>}
        </div>
      </Group>
    </>
  );
};
