import { PanelSectionRow, ToggleField } from "@decky/ui";
import { FC, ReactNode, useEffect, useState } from "react";

import { QamAction } from "../../components/QamAction";
import { segmentGroupStyle, segmentItemStyle } from "../../components/segmented";
import { useI18n } from "../../i18n";
import { steamOverlay } from "../../mangohud/steamOverlay";
import { canDrawOverGames } from "../../platform/overGameComposition";
import { theme } from "../../theme";
import { GALLERY, GALLERY_IDS, resolveLayout } from "../core/gallery";
import type { HudRuntime } from "../steam/runtime";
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
      {capabilities.fps === false && <PanelSectionRow><Note>{t("hud2.noFps")}</Note></PanelSectionRow>}
      {steamHudOn && <PanelSectionRow><Note tone="warn">{t("hud2.steamHudOn")}</Note></PanelSectionRow>}
    </>
  );
};
