import { PanelSectionRow, ToggleField } from "@decky/ui";
import { FC, ReactNode, useEffect, useState } from "react";

import { ConfirmDialog } from "../../components/ConfirmDialog";
import { QamAction } from "../../components/QamAction";
import { segmentGroupStyle, segmentItemStyle } from "../../components/segmented";
import { useI18n } from "../../i18n";
import { steamOverlay } from "../../mangohud/steamOverlay";
import { showModal } from "../../navigation/showModal";
import { canDrawOverGames } from "../../platform/overGameComposition";
import { theme } from "../../theme";
import { deleteLayout, forkGallery, newLayout } from "../core/editor";
import { GALLERY, GALLERY_IDS, resolveLayout, type GalleryId } from "../core/gallery";
import type { HudRuntime } from "../steam/runtime";
import { HudEditor } from "./editor/HudEditor";
import { HudPreview } from "./HudPreview";
import { useHudView } from "./useHudRuntime";

const GLOBALS_GRACE_MS = 6000;
const PREVIEW_HEIGHT = 168;

const Note: FC<{ children: ReactNode; tone?: "warn" }> = ({ children, tone }) => (
  <div style={{ fontSize: theme.font.caption, lineHeight: 1.4, color: tone === "warn" ? theme.color.warn : theme.color.textMuted }}>{children}</div>
);

export const HudModeSwitch: FC<{ mode: "v2" | "classic"; onChange: (mode: "v2" | "classic") => void }> = ({ mode, onChange }) => {
  const { t } = useI18n();
  return (
    <PanelSectionRow>
      <div style={{ ...segmentGroupStyle }}>
        {(["v2", "classic"] as const).map((option) => (
          <QamAction
            key={option}
            onPress={() => onChange(option)}
            pressed={mode === option}
            style={{ ...segmentItemStyle(mode === option), flex: 1, padding: "6px 0" }}
          >
            {t(`hud2.mode.${option}`)}
          </QamAction>
        ))}
      </div>
    </PanelSectionRow>
  );
};

export const HudV2Block: FC<{ runtime: HudRuntime }> = ({ runtime }) => {
  const { t, lang } = useI18n();
  const view = useHudView(runtime);
  const [graceOver, setGraceOver] = useState(false);
  useEffect(() => {
    const timer = window.setTimeout(() => setGraceOver(true), GLOBALS_GRACE_MS);
    return () => window.clearTimeout(timer);
  }, []);
  const state = view.state;
  if (!state) return null;
  const { settings, capabilities } = state;
  const save = (patch: Partial<typeof settings>) => void runtime.save({ ...settings, ...patch });
  const layout = resolveLayout(settings);
  const drawable = canDrawOverGames();
  const globalsMissing = drawable && graceOver && !view.overlayMounted;
  const steamHudOn = settings.enabled && steamOverlay.diagnostics().master_enabled === true;
  const full = Object.keys(settings.layouts).length >= 30;
  const openEditor = (layoutId: string) => void showModal(<HudEditor runtime={runtime} layoutId={layoutId} />);
  const edit = async () => {
    if (settings.layouts[settings.active]) {
      openEditor(settings.active);
      return;
    }
    const id = (settings.active.startsWith("gallery:") ? settings.active.slice("gallery:".length) : "cristal") as GalleryId;
    const fork = forkGallery(settings, id, t("hud2.editor.copyName", { name: t(`hud2.design.${id}`) }));
    if (!fork) return;
    void runtime.save(fork.settings);
    openEditor(fork.layoutId);
  };
  const create = async () => {
    const made = newLayout(settings, t("hud2.editor.newName", { n: String(Object.keys(settings.layouts).length + 1) }));
    if (!made) return;
    void runtime.save(made.settings);
    openEditor(made.layoutId);
  };

  return (
    <>
      <PanelSectionRow>
        <ToggleField label={t("hud2.show")} description={t("hud2.show.desc")} checked={settings.enabled} disabled={!drawable} onChange={(enabled) => save({ enabled })} />
      </PanelSectionRow>
      {(!drawable || globalsMissing) && (
        <PanelSectionRow>
          <div style={{ display: "flex", flexDirection: "column", gap: theme.space.sm }}>
            <Note tone="warn">{t(drawable ? "hud2.noGlobals" : "hud2.noOverlay")}</Note>
            <QamAction onPress={() => save({ mode: "classic" })} style={{ ...segmentItemStyle(false), padding: "6px 0" }}>
              {t("hud2.useClassic")}
            </QamAction>
          </div>
        </PanelSectionRow>
      )}
      <PanelSectionRow>
        <div style={{ display: "flex", flexDirection: "column", gap: theme.space.sm }}>
          <HudPreview layout={layout} capabilities={capabilities} locale={lang} height={PREVIEW_HEIGHT} />
          <Note>{t("hud2.preview")}</Note>
        </div>
      </PanelSectionRow>
      <PanelSectionRow>
        <div style={{ display: "flex", flexDirection: "column", gap: theme.space.sm }}>
          <div style={{ fontSize: theme.font.caption, color: theme.color.textMuted, textTransform: "uppercase", letterSpacing: "0.06em" }}>{t("hud2.designs")}</div>
          <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 6 }}>
            {GALLERY_IDS.map((id) => {
              const active = settings.active === `gallery:${id}`;
              return (
                <QamAction
                  key={id}
                  label={t(`hud2.design.${id}`)}
                  onPress={() => save({ active: `gallery:${id}` })}
                  pressed={active}
                  style={{ ...segmentItemStyle(active), padding: "8px 0", border: `1px solid ${active ? "transparent" : theme.color.hairline}` }}
                >
                  {t(`hud2.design.${id}`) || GALLERY[id].name}
                </QamAction>
              );
            })}
          </div>
        </div>
      </PanelSectionRow>
      {Object.keys(settings.layouts).length > 0 && (
        <PanelSectionRow>
          <div style={{ display: "flex", flexDirection: "column", gap: theme.space.sm }}>
            <div style={{ fontSize: theme.font.caption, color: theme.color.textMuted, textTransform: "uppercase", letterSpacing: "0.06em" }}>{t("hud2.editor.mine")}</div>
            {Object.values(settings.layouts).map((own) => {
              const active = settings.active === own.id;
              return (
                <div key={own.id} style={{ display: "flex", gap: 6 }}>
                  <QamAction onPress={() => save({ active: own.id })} pressed={active} style={{ ...segmentItemStyle(active), flex: 1, padding: "8px 0" }}>
                    {own.name}
                  </QamAction>
                  <QamAction label={`${t("hud2.editor.delete")} ${own.name}`} onPress={() => void showModal(
                    <ConfirmDialog
                      title={t("hud2.editor.deleteTitle", { name: own.name })}
                      desc={t("hud2.editor.deleteDesc")}
                      confirmLabel={t("hud2.editor.delete")}
                      cancelLabel={t("hud2.editor.cancel")}
                      onConfirm={() => void runtime.save(deleteLayout(runtime.snapshot().state?.settings ?? settings, own.id))}
                    />,
                  )} style={{ ...segmentItemStyle(false), padding: "8px 10px" }}>
                    {t("hud2.editor.delete")}
                  </QamAction>
                </div>
              );
            })}
          </div>
        </PanelSectionRow>
      )}
      <PanelSectionRow>
        <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 6 }}>
          <QamAction onPress={edit} style={{ ...segmentItemStyle(false), padding: "8px 0", border: `1px solid ${theme.color.hairline}` }}>{t("hud2.editor.edit")}</QamAction>
          <QamAction onPress={create} style={{ ...segmentItemStyle(false), padding: "8px 0", border: `1px solid ${theme.color.hairline}` }}>{t("hud2.editor.new")}</QamAction>
        </div>
      </PanelSectionRow>
      {full && <PanelSectionRow><Note>{t("hud2.editor.limit")}</Note></PanelSectionRow>}
      {capabilities.fps === false && <PanelSectionRow><Note>{t("hud2.noFps")}</Note></PanelSectionRow>}
      {steamHudOn && <PanelSectionRow><Note tone="warn">{t("hud2.steamHudOn")}</Note></PanelSectionRow>}
    </>
  );
};
