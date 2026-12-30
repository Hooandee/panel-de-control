import { Focusable } from "@decky/ui";
import { type CSSProperties, useRef, useState } from "react";
import { LuDownload, LuSparkles, LuWifiOff } from "react-icons/lu";

import { useI18n } from "../i18n";
import { theme, themed } from "../theme";
import { themeSizeOverride } from "../system/themeTokens";
import { localizePublishedText } from "../themes/remotePublication";
import type { ThemeCardModel } from "../themes/state";
import { themeCoverFor, themePreviewFramingFor, themeTaglineFor, themeTaglineWraps } from "../themes/themePresentation";
import type { ThemesOperation } from "../themes/useThemes";

interface Props {
  card: ThemeCardModel;
  operation: ThemesOperation | null;
  onOpen(): void;
}

const PREVIEW_STYLE: CSSProperties = themed(() => ({
  height: 96,
  position: "relative",
  overflow: "hidden",
  borderRadius: theme.shape.inset,
  background: `linear-gradient(145deg, ${theme.color.surfaceRaised}, ${theme.color.surface})`,
  boxShadow: `inset 0 0 0 1px ${theme.color.hairline}`,
}));

const PREVIEW_LAYERS = [
  { left: "9%", top: 12, width: "19%", height: 52 },
  { left: "32%", top: 20, width: "19%", height: 44 },
  { left: "55%", top: 9, width: "19%", height: 55 },
] as const;

export const FIT_HEIGHT_COVER_STYLE: CSSProperties = {
  position: "absolute", left: "50%", top: 0, transform: "translateX(-50%)",
  height: "100%", width: "auto", maxWidth: "none",
  maskImage: "linear-gradient(to right, transparent, black 10%, black 90%, transparent)",
};

function ThemePreview({ card }: { card: ThemeCardModel }) {
  const cover = themeCoverFor(card.release);
  const framing = themePreviewFramingFor(card.release);
  const [failedCover, setFailedCover] = useState<string>();
  return (
    <div data-testid="theme-preview" aria-hidden style={PREVIEW_STYLE}>
      {cover && cover !== failedCover ? (
        <img
          data-testid="theme-preview-image"
          src={cover}
          alt=""
          aria-hidden
          draggable={false}
          width={960}
          height={240}
          onError={() => setFailedCover(cover)}
          style={framing === "fit-height" ? FIT_HEIGHT_COVER_STYLE : {
            position: "absolute", inset: 0, width: "100%", height: "100%",
            objectFit: "cover", objectPosition: `50% ${framing}%`,
          }}
        />
      ) : (
        <>
          <div style={{ position: "absolute", inset: 10, borderRadius: 8, background: theme.color.surface }} />
          {PREVIEW_LAYERS.map((layer) => (
            <div
              key={layer.left}
              style={{
                position: "absolute",
                ...layer,
                borderRadius: 5,
                background: `linear-gradient(160deg, rgba(${theme.color.accentRgb}, 0.34), ${theme.color.surfaceRaised})`,
                boxShadow: "0 5px 14px rgba(0,0,0,0.35)",
              }}
            />
          ))}
          <div style={{ position: "absolute", right: "8%", top: 15, width: "12%", height: 4, borderRadius: 4, background: theme.color.accent }} />
        </>
      )}
    </div>
  );
}

export function EarlyBadge() {
  const { t } = useI18n();
  return (
    <span
      data-pdc-early-badge="true"
      style={{
        fontSize: themeSizeOverride("fontCaption") ?? 9,
        lineHeight: 1.2,
        padding: "2px 6px",
        borderRadius: theme.shape.chip,
        color: theme.color.accent,
        boxShadow: `inset 0 0 0 1px ${theme.color.accent}`,
        fontWeight: 700,
        whiteSpace: "nowrap",
      }}
    >
      {t("themes.early.badge")}
    </span>
  );
}

function StatePill({ card, id }: { card: ThemeCardModel; id: string }) {
  const { t } = useI18n();
  const active = card.active;
  const installed = card.installed;
  const StateIcon = active || installed ? LuSparkles : LuDownload;
  const label = active
    ? "themes.state.active"
    : installed
      ? "themes.state.installed"
      : "themes.state.notInstalled";
  return (
    <span id={id} style={{ fontSize: theme.font.caption, color: active ? theme.color.ok : theme.color.textMuted, fontWeight: 700, display: "flex", alignItems: "center", gap: 4 }}>
      <StateIcon size={12} aria-hidden /> {t(label)}
    </span>
  );
}

export function ThemeCard({ card, operation, onOpen }: Props) {
  const { lang, t } = useI18n();
  const activating = useRef(false);
  const busy = operation !== null;
  const name = localizePublishedText(card.release.displayName, lang);
  const tagline = themeTaglineFor(card.release, lang);
  const nameId = `theme-card-${card.id}-name`;
  const statusId = `theme-card-${card.id}-status`;
  const descriptionId = `theme-card-${card.id}-description`;
  const earlyUpdate = card.earlyUpdateAvailable && card.early ? card.early : null;
  const versionLabel = earlyUpdate
    ? "themes.early.card.update"
    : card.earlyOnly
    ? "themes.early.version"
    : !card.installable
    ? "themes.remote.card.incompatible"
    : card.updateAvailable
      ? "themes.remote.card.update"
      : "themes.remote.card.version";
  const activate = () => {
    if (busy || activating.current) return;
    activating.current = true;
    queueMicrotask(() => { activating.current = false; });
    onOpen();
  };
  return (
    <Focusable
      data-testid={`theme-card-${card.id}`}
      data-pdc-part="surface-action"
      data-pdc-focus-radius="true"
      data-pdc-return-key={`theme-card-${card.id}`}
      role="button"
      aria-labelledby={`${nameId} ${statusId}`}
      aria-describedby={descriptionId}
      aria-disabled={busy}
      onActivate={activate}
      onClick={activate}
      style={{
        display: "block",
        width: "100%",
        minWidth: 0,
        cursor: busy ? "default" : "pointer",
        "--pdc-focus-radius": `${theme.shape.container}px`,
      } as CSSProperties}
    >
      <div style={{ ...theme.card, padding: theme.space.sm, opacity: busy ? 0.62 : 1, overflow: "hidden" }}>
        <ThemePreview card={card} />
        <div style={{ padding: `${theme.space.sm}px ${theme.space.xs}px ${theme.space.xs}px` }}>
          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "baseline", flexWrap: "wrap", gap: theme.space.sm }}>
            <span id={nameId} style={{ color: theme.color.textPrimary, fontSize: theme.font.body, fontWeight: 750, minWidth: 0, overflowWrap: "anywhere", display: "inline-flex", alignItems: "center", gap: 6 }}>
              {name}
              {card.early ? <EarlyBadge /> : null}
            </span>
            <StatePill card={card} id={statusId} />
          </div>
          <div id={descriptionId} style={{ marginTop: 5, color: theme.color.textMuted, fontSize: theme.font.caption, lineHeight: 1.35,
            whiteSpace: themeTaglineWraps(card.release) ? "normal" : "nowrap", overflow: "hidden", textOverflow: "ellipsis" }}>
            {tagline}
          </div>
          <div style={{ display: "flex", flexWrap: "wrap", gap: 6, marginTop: 5, color: card.installable || card.earlyOnly ? theme.color.accent : theme.color.warn, fontSize: theme.font.caption, fontWeight: 700 }}>
            <span>{t(versionLabel, { version: earlyUpdate?.version ?? card.release.publishedVersion })}</span>
            {card.offline ? (
              <span data-pdc-theme-offline="true" style={{ color: theme.color.textMuted, display: "inline-flex", alignItems: "center", gap: 4 }}>
                <LuWifiOff size={12} aria-hidden /> {t("themes.remote.card.offline")}
              </span>
            ) : null}
          </div>
        </div>
      </div>
    </Focusable>
  );
}
