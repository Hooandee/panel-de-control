import { DialogButton, Focusable, PanelSectionRow, ToggleField } from "@decky/ui";
import { FC, useEffect, useRef, useState } from "react";
import { LuCheck, LuGrid3X3, LuNewspaper, LuPlug, LuSend, LuSun } from "react-icons/lu";

import { SectionLabel, SettingDropdown, StatusPill } from "../accessories/parts";
import { PixelPreview } from "../accessories/PixelPreview";
import { DecodedFrames } from "../accessories/pixelFrames";
import { SceneGallery } from "../accessories/SceneGallery";
import { SceneOptions } from "../accessories/SceneOptions";
import type { Block } from "../accessories/ComposerEditor";
import { forgetPreviews, loadPreview, setSceneDraft, useAccessories, usePreviewEpoch, useSceneDraft } from "../accessories/useAccessories";
import { getEInkState, pauseJsauxApp, retryAccessoryProbe, setAccessoryLanguage, type AccessoriesState } from "../api";
import { EInkPanel } from "../accessories/eink/EInkPanel";
import { iconChipStyle } from "../components/chipStyle";
import { FocusReturningDropdown } from "../components/FocusReturningDropdown";
import { useRefocusWhenRemoved } from "../navigation/refocusWhenRemoved";
import { Loading } from "../components/Loading";
import { ValueBar } from "../components/ValueBar";
import { useI18n } from "../i18n";
import { theme } from "../theme";


const HERO_PITCH = 4;
const HALF_HOURS = Array.from({ length: 48 }, (_, i) => {
  const value = `${String(Math.floor(i / 2)).padStart(2, "0")}:${i % 2 ? "30" : "00"}`;
  return { data: value, label: value };
});

type Status = "connected" | "detected" | "busy" | "searching";

const PixelStatus: FC<{ status: Status }> = ({ status }) => {
  const { t } = useI18n();
  const tone = status === "connected" ? "live" : status === "detected" ? "ok" : status === "busy" ? "warn" : "muted";
  return <StatusPill tone={tone} label={t(`accessories.status.${status}`)} />;
};

const Hero: FC<{
  status: Status;
  sceneId: string | null;
  options: Record<string, unknown>;
  labelKey: string | undefined;
  power: boolean;
  onPanel: boolean;
  canShow: boolean;
  onShow: () => void;
}> = ({ status, sceneId, options, labelKey, power, onPanel, canShow, onShow }) => {
  const { t } = useI18n();
  const [decoded, setDecoded] = useState<DecodedFrames | null>(null);
  const [sending, setSending] = useState(false);
  const epoch = usePreviewEpoch();
  useEffect(() => {
    let live = true;
    if (!sceneId) {
      setDecoded(null);
      return undefined;
    }
    void loadPreview(sceneId, options).then((value) => { if (live) setDecoded(value); });
    return () => { live = false; };
  }, [sceneId, JSON.stringify(options), epoch]);
  const title = labelKey ? t(labelKey) : t("accessories.pick");
  const badge = !sceneId ? null : onPanel ? t("accessories.badge.onPanel") : t("accessories.badge.preview");
  const show = () => {
    if (onPanel || !canShow || sending) return;
    setSending(true);
    Promise.resolve(onShow()).finally(() => setSending(false));
  };
  return (
    <div style={{ ...theme.card, padding: theme.space.md, display: "flex", flexDirection: "column", alignItems: "center",
      gap: theme.space.sm, background: `radial-gradient(120% 80% at 50% 0%, rgba(${theme.color.accentRgb},0.14), ${theme.color.surfaceRaised} 60%)` }}>
      <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", width: "100%" }}>
        <div style={{ display: "flex", flexDirection: "column", gap: 2, minWidth: 0 }}>
          <span style={{ fontSize: theme.font.body, fontWeight: 750, color: theme.color.textPrimary, letterSpacing: 0.2 }}>JSAUX PIXEL</span>
          <span style={{ fontSize: theme.font.caption, color: theme.color.textMuted }}>{t("accessories.device.subtitle")}</span>
        </div>
        <PixelStatus status={status} />
      </div>
      <PixelPreview decoded={decoded} pitch={HERO_PITCH} animate label={title}
        style={{ marginTop: theme.space.xs, opacity: power || !onPanel ? 1 : 0.45, transition: "opacity 240ms ease" }} />
      <div style={{ display: "flex", alignItems: "center", justifyContent: "center", gap: theme.space.sm, maxWidth: "100%" }}>
        {badge && (
          <span style={{ flex: "0 0 auto", whiteSpace: "nowrap", padding: "2px 8px", borderRadius: theme.shape.chip, fontSize: 10, fontWeight: 750,
            letterSpacing: 0.4, textTransform: "uppercase", background: onPanel ? "rgba(126,224,160,0.92)" : `rgba(${theme.color.accentRgb},0.92)`,
            color: "#08110c" }}>
            {badge}
          </span>
        )}
        <span style={{ minWidth: 0, overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap", fontSize: theme.font.body, fontWeight: 700, color: theme.color.textPrimary }}>
          {onPanel && !power ? t("accessories.power.off") : title}
        </span>
      </div>
      {/* Stays mounted while the panel is briefly away: an unmounted focused button strands the gamepad. */}
      {sceneId && (
        <DialogButton onClick={show} aria-disabled={!canShow}
          style={{ opacity: canShow ? 1 : 0.5, width: "100%", display: "flex", alignItems: "center", justifyContent: "center", gap: 8, fontWeight: 750,
            background: onPanel ? "rgba(255,255,255,0.06)" : theme.color.accent, color: onPanel ? theme.color.textMuted : theme.color.onAccent }}>
          {onPanel ? <LuCheck /> : <LuSend />}
          {onPanel ? t("accessories.show.done") : sending ? t("accessories.show.sending") : t("accessories.show")}
        </DialogButton>
      )}
    </div>
  );
};

// Goes away as soon as the JSAUX app lets go, before the panel answers; Steam would be left
// with no focus, so it hands focus on when it unmounts.
const TakeOverButton: FC<{ onDone: (ok: boolean) => void }> = ({ onDone }) => {
  const { t } = useI18n();
  const root = useRef<HTMLDivElement>(null);
  useRefocusWhenRemoved(root);
  return (
    <div ref={root} style={{ marginTop: theme.space.xs }}>
      <DialogButton onClick={() => void pauseJsauxApp().then((r) => onDone(!!r?.ok)).catch(() => onDone(false))}>
        {t("accessories.busy.takeOver")}
      </DialogButton>
    </div>
  );
};

const RETRY_ACK_MS = 1500;

// The press stays visibly acknowledged for a moment even when the probe answers at once.
const RetryButton: FC<{ onDone: () => void }> = ({ onDone }) => {
  const { t } = useI18n();
  const root = useRef<HTMLDivElement>(null);
  useRefocusWhenRemoved(root);
  const [retrying, setRetrying] = useState(false);
  const retry = () => {
    if (retrying) return;
    setRetrying(true);
    const wait = new Promise<void>((resolve) => setTimeout(resolve, RETRY_ACK_MS));
    void Promise.all([retryAccessoryProbe().catch(() => undefined), wait]).then(() => { setRetrying(false); onDone(); });
  };
  return (
    <div ref={root} style={{ marginTop: theme.space.xs }}>
      <DialogButton onClick={retry} aria-disabled={retrying} style={{ opacity: retrying ? 0.5 : 1 }}>
        {t(retrying ? "accessories.stuck.retrying" : "accessories.stuck.retry")}
      </DialogButton>
    </div>
  );
};

const STUCK_PROBES: ReadonlyArray<AccessoriesState["probe"]> = ["no_tty", "not_a_panel", "open_failed"];

const EmptyState: FC<{ busyBy: string | null; probe: AccessoriesState["probe"]; onTakeOver: () => void }> = ({ busyBy, probe, onTakeOver }) => {
  const { t } = useI18n();
  const busy = !!busyBy;
  const stuck = !busy && STUCK_PROBES.includes(probe);
  const official = !!busyBy && busyBy.startsWith("jsaux");
  const [failed, setFailed] = useState(false);
  return (
    <div style={{ ...theme.card, padding: theme.space.lg, display: "flex", flexDirection: "column", alignItems: "center", gap: theme.space.sm, textAlign: "center" }}>
      <LuPlug size={28} color={busy || stuck ? theme.color.warn : theme.color.accent} />
      <span style={{ fontSize: theme.font.body, fontWeight: 700, color: theme.color.textPrimary }}>
        {t(stuck ? "accessories.stuck.title" : !busy ? "accessories.empty.title" : official ? "accessories.busy.title" : "accessories.busy.other.title")}
      </span>
      <span style={{ fontSize: theme.font.caption, color: theme.color.textMuted, lineHeight: 1.45 }}>
        {stuck ? t("accessories.stuck.body") : !busy ? t("accessories.empty.body") : official ? t("accessories.busy.body") : t("accessories.busy.other.body", { name: busyBy ?? "" })}
      </span>
      {stuck && <RetryButton onDone={onTakeOver} />}
      {official && <TakeOverButton onDone={(ok) => { setFailed(!ok); if (ok) onTakeOver(); }} />}
      {failed && <span style={{ fontSize: theme.font.caption, color: theme.color.warn }}>{t("accessories.busy.failed")}</span>}
    </div>
  );
};

interface Draft {
  id: string;
  options: Record<string, unknown>;
}

const composedBlocks = (options: Record<string, unknown> | undefined): Block[] =>
  (options?.layout as { blocks?: Block[] } | undefined)?.blocks ?? [];

const sameOptions = (a: Record<string, unknown>, b: Record<string, unknown>) => JSON.stringify(a) === JSON.stringify(b);

let languageSent: string | null = null;

const PixelPanel: FC = () => {
  const { t, lang } = useI18n();
  const { state, failed, chooseScene, setBrightness, setPower, setNight, setGameScene, setAlerts, setOnSuspend, refresh } = useAccessories();
  // The words drawn on the panel (dates, "playing") follow Panel's language.
  useEffect(() => {
    if (languageSent === lang) return;
    languageSent = lang;
    void setAccessoryLanguage(lang).then(() => forgetPreviews()).catch(() => { languageSent = null; });
  }, [lang]);
  const { draft } = useSceneDraft();
  const setDraft = setSceneDraft;
  if (!state) {
    return failed
      ? <PanelSectionRow><span style={{ fontSize: theme.font.caption, color: theme.color.warn }}>{t("accessories.loadFailed")}</span></PanelSectionRow>
      : <PanelSectionRow><Loading /></PanelSectionRow>;
  }
  const ready = !state.present && state.probe === "idle_no_scene" && !state.busy_by;
  const status: Status = state.present ? "connected" : ready ? "detected" : state.busy_by ? "busy" : "searching";
  const current: Draft | null = draft ?? (state.scene ? { id: state.scene, options: state.options } : null);
  const meta = state.catalog.find((scene) => scene.id === current?.id);
  // While the panel is lit, a scene only counts as shown once it was actually written: a write
  // held back by the wear budget or refused as too large leaves the previous one on screen.
  const lit = state.present && state.power && !state.night_active;
  const onPanel = !!current && current.id === state.scene && sameOptions(current.options, state.options)
    && (!state.showing || (state.showing === state.scene
      && (!lit || !state.shown_options || sameOptions(state.shown_options, state.options))));
  const gameScenes = state.catalog.filter((scene) => scene.category === "game" || scene.id === "pet");
  const gameOptions = [{ data: "", label: t("accessories.gameScene.none") },
    ...gameScenes.flatMap((scene) => scene.id === "game_cover"
      ? [{ data: "game_cover|full", label: `${t(scene.labelKey)} · ${t("accessories.layout.full")}` },
        { data: "game_cover|side", label: `${t(scene.labelKey)} · ${t("accessories.layout.side")}` }]
      : [{ data: scene.id, label: t(scene.labelKey) }])];
  const gameSelected = state.game_scene === "game_cover"
    ? `game_cover|${state.game_options?.layout === "side" ? "side" : "full"}` : state.game_scene ?? "";
  const pickGameScene = (value: string) => {
    if (!value) return void setGameScene(null);
    const [id, layout] = value.split("|");
    void setGameScene(id, layout ? { layout } : {});
  };
  // Picking the tile of the scene already on the panel keeps its settings (city, theme, 12 h).
  const preview = (id: string, options: Record<string, unknown> = {}) =>
    setDraft({ id, options: id === state.scene && Object.keys(options).length === 0 ? state.options : options });
  const show = async () => {
    if (!current) return;
    if (await chooseScene(current.id, current.options)) setDraft(null);
  };
  const send = async (id: string, options: Record<string, unknown>) => {
    if (await chooseScene(id, options)) setDraft(null);
  };
  return (
    <>
      <PanelSectionRow>
        <div style={{ display: "flex", flexDirection: "column", gap: theme.space.section, marginTop: theme.space.sm }}>
          <Hero status={status} sceneId={current?.id ?? null} options={current?.options ?? {}} labelKey={meta?.labelKey}
            power={state.power && !state.night_active} onPanel={onPanel} canShow={state.present || ready} onShow={show} />
          {!state.present && !ready && <EmptyState busyBy={state.busy_by} probe={state.probe} onTakeOver={() => void refresh()} />}
          {state.present && state.refused && onPanel === false && current?.id === state.scene
            && <span style={{ fontSize: theme.font.caption, color: theme.color.warn }}>{t("accessories.tooLarge")}</span>}
        </div>
      </PanelSectionRow>
      <PanelSectionRow>
        <div style={{ display: "flex", flexDirection: "column", gap: theme.space.sm, marginTop: theme.space.sm }}>
          <SectionLabel>{t("accessories.gallery")}</SectionLabel>
          <SceneGallery catalog={state.catalog} selectedScene={current?.id ?? ""} panelScene={state.scene ?? ""}
            selectedDrawing={current?.id === "custom" && typeof current.options.drawing === "string" ? current.options.drawing : null}
            panelDrawing={state.scene === "custom" && typeof state.options.drawing === "string" ? state.options.drawing : null}
            layout={composedBlocks(current?.id === "composed" ? current.options : { layout: state.last_layout })}
            onPick={(id, options) => preview(id, options ?? {})} onSend={(id, options) => void send(id, options)}>
            {current && meta && meta.options.length > 0 && (
              <SceneOptions options={meta.options} values={current.options} speedrunPaused={state.speedrun_paused}
                onRunChanged={() => void refresh()} onChange={(values) => preview(current.id, values)} />
            )}
          </SceneGallery>
        </div>
      </PanelSectionRow>
      {/* Settings stay while the panel reconnects: they apply when it is back. */}
      {state.supported && (
        <>
          <PanelSectionRow>
            <ValueBar icon={<LuSun size={16} color={theme.color.brightness} />} label={t("accessories.brightness")}
              percent={state.brightness} onChange={(value) => void setBrightness(value)} />
          </PanelSectionRow>
          <PanelSectionRow>
            <ToggleField label={t("accessories.power")} checked={state.power} onChange={(on) => void setPower(on)} />
          </PanelSectionRow>
          <PanelSectionRow>
            <SettingDropdown id="accessories-game-scene" label={t("accessories.gameScene")} description={t("accessories.gameScene.desc")}
              options={gameOptions} selected={gameSelected} onChange={(option) => pickGameScene(String(option.data ?? ""))} />
          </PanelSectionRow>
          <PanelSectionRow>
            <ToggleField label={t("accessories.alerts.achievements")} description={t("accessories.alerts.achievements.desc")}
              checked={state.alerts.achievements} onChange={(on) => void setAlerts(on)} />
          </PanelSectionRow>
          <PanelSectionRow>
            <SettingDropdown id="accessories-suspend" label={t("accessories.suspend")} description={t("accessories.suspend.desc")}
              options={[{ data: "off", label: t("accessories.suspend.off") }, { data: "pet", label: t("accessories.suspend.pet") }]}
              selected={state.on_suspend ?? "off"} onChange={(option) => void setOnSuspend(option.data === "pet" ? "pet" : "off")} />
          </PanelSectionRow>
          <PanelSectionRow>
            <ToggleField label={t("accessories.night")} description={state.night.enabled ? t("accessories.night.range", { from: state.night.from, to: state.night.to }) : undefined}
              checked={state.night.enabled} onChange={(on) => void setNight({ ...state.night, enabled: on })} />
          </PanelSectionRow>
          {state.night.enabled && (
            <>
              <PanelSectionRow>
                <FocusReturningDropdown controlId="accessories-night-from" label={t("accessories.night.from")} rgOptions={HALF_HOURS}
                  selectedOption={state.night.from} onChange={(option) => void setNight({ ...state.night, from: String(option.data) })} />
              </PanelSectionRow>
              <PanelSectionRow>
                <FocusReturningDropdown controlId="accessories-night-to" label={t("accessories.night.to")} rgOptions={HALF_HOURS}
                  selectedOption={state.night.to} onChange={(option) => void setNight({ ...state.night, to: String(option.data) })} />
              </PanelSectionRow>
            </>
          )}
        </>
      )}
    </>
  );
};

type Device = "pixel" | "eink";
let chosenDevice: Device | null = null;

/** Both JSAUX faceplates fit the Steam Machine; each has its own page under one section. */
export const AccesoriosSection: FC = () => {
  const { t } = useI18n();
  const [device, setDevice] = useState<Device | null>(chosenDevice);
  useEffect(() => {
    if (device) return undefined;
    let live = true;
    void getEInkState().then((state) => {
      if (live && !chosenDevice) setDevice(state.remembered || state.detected ? "eink" : "pixel");
    }).catch(() => { if (live) setDevice("pixel"); });
    return () => { live = false; };
  }, [device]);
  const pick = (next: Device) => {
    chosenDevice = next;
    setDevice(next);
  };
  return (
    <>
      <PanelSectionRow>
        <Focusable flow-children="row" style={{ display: "flex", gap: theme.space.sm, marginTop: theme.space.sm }}>
          {([["pixel", LuGrid3X3], ["eink", LuNewspaper]] as const).map(([id, Icon]) => (
            <Focusable key={id} onActivate={() => pick(id)} onClick={() => pick(id)} aria-pressed={device === id}
              style={{ ...iconChipStyle(device === id), flexDirection: "row", justifyContent: "center", gap: theme.space.sm, padding: "8px 6px",
                fontSize: theme.font.body, fontWeight: 700 }}>
              <Icon size={16} />
              {t(`eink.ui.device.${id}`)}
            </Focusable>
          ))}
        </Focusable>
      </PanelSectionRow>
      {device === "eink" ? <EInkPanel /> : device === "pixel" ? <PixelPanel /> : null}
    </>
  );
};
