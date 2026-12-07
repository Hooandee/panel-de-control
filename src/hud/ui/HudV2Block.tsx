import { PanelSectionRow } from "@decky/ui";
import { FC, ReactNode, useEffect, useState } from "react";

import { ConfirmDialog } from "../../components/ConfirmDialog";
import { QamAction } from "../../components/QamAction";
import { segmentItemStyle } from "../../components/segmented";
import { useI18n } from "../../i18n";
import { steamOverlay } from "../../mangohud/steamOverlay";
import { showModal } from "../../navigation/showModal";
import { canDrawOverGames } from "../../platform/overGameComposition";
import { theme } from "../../theme";
import { deleteLayout, forkGallery, newLayout } from "../core/editor";
import { GALLERY, GALLERY_IDS, resolveLayout, type GalleryId } from "../core/gallery";
import type { HudRuntime } from "../steam/runtime";
import { openHudEditor } from "./editor/openHudEditor";
import { HudPreview } from "./HudPreview";
import { useHudView } from "./useHudRuntime";

const GLOBALS_GRACE_MS = 6000;
const PREVIEW_HEIGHT = 168;

const Note: FC<{ children: ReactNode; tone?: "warn" }> = ({ children, tone }) => (
  <div style={{ fontSize: theme.font.caption, lineHeight: 1.4, color: tone === "warn" ? theme.color.warn : theme.color.textMuted }}>{children}</div>
);

export const HudV2Block: FC<{ runtime: HudRuntime; onUseClassic: () => void }> = ({ runtime, onUseClassic }) => {
  const { t, lang } = useI18n();
  const view = useHudView(runtime);
  const [graceOver, setGraceOver] = useState(false);
  const [, refreshSteam] = useState(0);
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
  const edit = () => {
    const own = settings.layouts[settings.active];
    if (own) {
      openHudEditor(runtime, { layout: own, created: false });
      return;
    }
    const id = (settings.active.startsWith("gallery:") ? settings.active.slice("gallery:".length) : "margen") as GalleryId;
    const fork = forkGallery(settings, id, t("hud2.editor.copyName", { name: t(`hud2.design.${id}`) }));
    if (fork) openHudEditor(runtime, { layout: fork.settings.layouts[fork.layoutId], created: true });
  };
  const create = () => {
    const made = newLayout(settings, t("hud2.editor.newName", { n: String(Object.keys(settings.layouts).length + 1) }));
    if (made) openHudEditor(runtime, { layout: made.settings.layouts[made.layoutId], created: true, start: true });
  };

  return (
    <>
      {(!drawable || globalsMissing) && (
        <PanelSectionRow>
          <div style={{ display: "flex", flexDirection: "column", gap: theme.space.sm }}>
            <Note tone="warn">{t(drawable ? "hud2.noGlobals" : "hud2.noOverlay")}</Note>
            <QamAction onPress={onUseClassic} style={{ ...segmentItemStyle(false), padding: "6px 0" }}>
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
      {steamHudOn && (
        <PanelSectionRow>
          <div style={{ display: "flex", flexDirection: "column", gap: theme.space.sm }}>
            <Note tone="warn">{t("hud2.steamHudOn")}</Note>
            <QamAction onPress={() => void steamOverlay.ensureHudHidden().then(() => refreshSteam((n) => n + 1))} style={{ ...segmentItemStyle(false), padding: "6px 0" }}>
              {t("hud2.hideSteamHud")}
            </QamAction>
          </div>
        </PanelSectionRow>
      )}
    </>
  );
};
