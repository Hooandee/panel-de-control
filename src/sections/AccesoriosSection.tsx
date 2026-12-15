import { PanelSectionRow, ToggleField } from "@decky/ui";
import { FC, type ReactNode, useEffect, useState } from "react";
import { LuPlug, LuSun } from "react-icons/lu";

import { AccessoryEmpty, AccessoryHero, VanishingAction } from "../accessories/Hero";
import { SectionLabel, Segmented, SettingDropdown, StatusPill } from "../accessories/parts";
import { PixelPreview } from "../accessories/PixelPreview";
import { DecodedFrames } from "../accessories/pixelFrames";
import { SceneGallery } from "../accessories/SceneGallery";
import { SceneOptions } from "../accessories/SceneOptions";
import type { Block } from "../accessories/ComposerEditor";
import { forgetPreviews, loadPreview, setSceneDraft, useAccessories, usePreviewEpoch, useSceneDraft } from "../accessories/useAccessories";
import { getEInkState, pauseJsauxApp, retryAccessoryProbe, setAccessoryLanguage, type AccessoriesState } from "../api";
import { EInkPanel } from "../accessories/eink/EInkPanel";
import { FocusReturningDropdown } from "../components/FocusReturningDropdown";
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
  return (
    <AccessoryHero
      title="JSAUX PIXEL"
      subtitle={t("accessories.device.subtitle")}
      status={<PixelStatus status={status} />}
      preview={(
        <PixelPreview decoded={decoded} pitch={HERO_PITCH} animate label={title}
          style={{ marginTop: theme.space.xs, opacity: power || !onPanel ? 1 : 0.45, transition: "opacity 240ms ease" }} />
      )}
      badge={!sceneId ? null : onPanel ? t("accessories.badge.onPanel") : t("accessories.badge.preview")}
      onPanel={onPanel}
      name={onPanel && !power ? t("accessories.power.off") : title}
      send={sceneId ? { label: t("accessories.show"), sending: t("accessories.show.sending"), done: t("accessories.show.done"),
        can: canShow, onShow } : null}
    />
  );
};

const RETRY_ACK_MS = 1500;
const STUCK_PROBES: ReadonlyArray<AccessoriesState["probe"]> = ["no_tty", "not_a_panel", "open_failed"];

const EmptyState: FC<{ busyBy: string | null; probe: AccessoriesState["probe"]; onTakeOver: () => void }> = ({ busyBy, probe, onTakeOver }) => {
  const { t } = useI18n();
  const busy = !!busyBy;
  const stuck = !busy && STUCK_PROBES.includes(probe);
  const official = !!busyBy && busyBy.startsWith("jsaux");
  const [failed, setFailed] = useState(false);
  // The press stays visibly acknowledged for a moment even when the probe answers at once.
  const retry = () => Promise.all([retryAccessoryProbe().catch(() => undefined),
    new Promise<void>((resolve) => setTimeout(resolve, RETRY_ACK_MS))]).then(() => onTakeOver());
  return (
    <AccessoryEmpty
      icon={<LuPlug size={28} color={busy || stuck ? theme.color.warn : theme.color.accent} />}
      title={t(stuck ? "accessories.stuck.title" : !busy ? "accessories.empty.title" : official ? "accessories.busy.title" : "accessories.busy.other.title")}
      body={stuck ? t("accessories.stuck.body") : !busy ? t("accessories.empty.body") : official ? t("accessories.busy.body") : t("accessories.busy.other.body", { name: busyBy ?? "" })}
    >
      {stuck && <VanishingAction label={t("accessories.stuck.retry")} busyLabel={t("accessories.stuck.retrying")} onPick={retry} />}
      {official && (
        <VanishingAction label={t("accessories.busy.takeOver")}
          onPick={() => pauseJsauxApp().then((r) => { setFailed(!r?.ok); if (r?.ok) onTakeOver(); }).catch(() => setFailed(true))} />
      )}
      {failed && <span style={{ fontSize: theme.font.caption, color: theme.color.warn }}>{t("accessories.busy.failed")}</span>}
    </AccessoryEmpty>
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
  // The cover has two layouts: the name of the scene and the name of the layout are two things on
  // the line, one at each end, and not one string joined by a character.
  const layoutOption = (labelKey: string, layout: "full" | "side"): { data: string; label: ReactNode } => ({
    data: `game_cover|${layout}`,
    label: (
      <span style={{ display: "flex", justifyContent: "space-between", alignItems: "baseline", gap: theme.space.sm }}>
        <span>{t(labelKey)}</span>
        <span style={{ color: theme.color.textMuted }}>{t(`accessories.layout.${layout}`)}</span>
      </span>
    ),
  });
  const gameOptions: { data: string; label: ReactNode }[] = [{ data: "", label: t("accessories.gameScene.none") },
    ...gameScenes.flatMap((scene): { data: string; label: ReactNode }[] => scene.id === "game_cover"
      ? [layoutOption(scene.labelKey, "full"), layoutOption(scene.labelKey, "side")]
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

const DEVICES = ["pixel", "eink"] as const;
type Device = (typeof DEVICES)[number];
let chosenDevice: Device | null = null;

/** Both JSAUX faceplates fit the Steam Machine; each has its own page under one section. */
export const AccesoriosSection: FC = () => {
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
      {/* Not drawn until it is known which plate is there: a switch that corrects itself flickers. */}
      {device && (
        <PanelSectionRow>
          <div style={{ ...theme.card, padding: `${theme.space.sm}px ${theme.space.md}px`, marginTop: theme.space.sm }}>
            <Segmented values={DEVICES} current={device} labelPrefix="eink.ui.device" onPick={(id) => pick(id as Device)} />
          </div>
        </PanelSectionRow>
      )}
      {device === "eink" ? <EInkPanel /> : device === "pixel" ? <PixelPanel /> : null}
    </>
  );
};
