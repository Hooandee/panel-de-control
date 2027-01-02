import { DuoDockEditorButton } from "./DuoDockEditorButton";
import { GameArtworkEditorButton } from "./GameArtworkEditor";
import { ButtonItem, DialogButton, Focusable, ModalRoot, Navigation } from "@decky/ui";
import { focusControl, PREFERRED_FOCUS, refocusWhenRemoved } from "../navigation/refocusWhenRemoved";
import { createThemeNavigationAccess } from "../themes/runtime/navigationAccess";
import { showModal } from "../navigation/showModal";
import { type CSSProperties, useEffect, useRef, useState } from "react";
import type { IconType } from "react-icons";
import { LuCheck, LuDownload, LuFileArchive, LuPaintbrush, LuPower, LuRefreshCw, LuSparkles, LuTrash2, LuTriangleAlert, LuUndo2, LuZap } from "react-icons/lu";

import { useI18n } from "../i18n";
import type { Lang } from "../i18n/languages";
import { theme, themed } from "../theme";
import { groupThemePatches } from "../themes/patchGroups";
import { localizePublishedText } from "../themes/remotePublication";
import { themeCoverFor, themeDescriptionFor, themePreviewFramingFor } from "../themes/themePresentation";
import { labelsForPatch } from "../themes/themePatchLabels";
import { useThemePatchLabels } from "../themes/useThemePatchLabels";
import { compareVersions } from "../themes/state";
import { type ChannelName, ConnectRefusal } from "../themes/themeChannels";
import { useThemes } from "../themes/useThemes";
import { themeActionText, useThemeActionsListening, type ThemeAction } from "../themes/themeActions";
import { useThemeActions } from "../themes/useThemeActions";
import { themeActionsChannel } from "../themes/runtime/themeActions";
import { recordUiEvent } from "../system/uiEvents";
import { analyticsConsent, trackProductEvent } from "../system/productAnalytics";
import { FocusRoot } from "./FocusRoot";
import { EarlyBadge, FIT_HEIGHT_COVER_STYLE } from "./ThemeCard";
import { connectRefusalKey, withEarlyAccess } from "./ConnectModal";
import { ThemeChannelSection } from "./ThemeChannelSection";
import { ThemeHoldNotice } from "./ThemeHoldNotice";
import { ThemePatchControl } from "./ThemePatchControl";

interface ThemeDetailsModalProps {
  themeId: string;
  /** What was left halfway to sign in with the console's own browser. */
  resume?: EarlyResume;
  closeModal?: () => void;
}

interface EarlyResume {
  granted: () => Promise<unknown>;
  refusal?: string;
}

interface ThemeOffer {
  kind: "install" | "update";
  version: string;
}

type PendingThemeConfirmation = ThemeOffer | { kind: "return"; version: string } | { kind: "uninstall" } | { kind: "action"; action: ThemeAction };

interface ThemeActionFeedback {
  id: string;
  delivered: boolean;
}

const ACTION_FEEDBACK_MS = 2500;
// Focus stays on the same button, now "Deactivate": a second press while the theme is still painting
// (about 2 s) would switch it off again.
const ACTIVATION_HOLD_MS = 4000;
const RETURN_FOCUS_MS = 50;
const RETURN_FOCUS_TRIES = 20;

const gamepadNavigation = createThemeNavigationAccess();

const THEME_CONTROL_RESET = () => `
[data-pdc-theme-settings] { color: ${theme.color.textPrimary} !important; }
[data-pdc-theme-settings] [data-pdc-theme-muted] { color: ${theme.color.textMuted} !important; }
[data-pdc-theme-settings] [data-pdc-theme-cover-header] { color: rgba(255,255,255,0.99) !important; }
[data-pdc-theme-settings] [data-pdc-theme-cover-header] [data-pdc-theme-muted] { color: rgba(255,255,255,0.92) !important; }
[data-pdc-theme-settings] [data-pdc-theme-warning] { color: ${theme.color.warn} !important; }
[data-pdc-theme-settings] [data-pdc-theme-patch-control],
[data-pdc-theme-settings] [data-pdc-theme-status-surface] {
  background: ${theme.color.surfaceRaised} !important;
  box-shadow: inset 0 0 0 1px ${theme.color.hairline} !important;
  color: ${theme.color.textPrimary} !important;
}
[data-pdc-theme-settings] [data-pdc-theme-patch-control] > .Panel,
[data-pdc-theme-settings] [data-pdc-theme-patch-control] > div,
[data-pdc-theme-settings] [data-pdc-theme-action] > div {
  background: transparent !important;
  background-image: none !important;
  border: 0 !important;
  box-shadow: none !important;
  color: inherit !important;
}
[data-pdc-theme-settings] [data-pdc-theme-slider] :is(.gpfocus,.gpfocuswithin) {
  background: transparent !important;
  outline-color: ${theme.color.accent} !important;
}
`;

const STATUS_SURFACE: CSSProperties = themed(() => ({
  borderRadius: theme.shape.container,
  minWidth: 0,
  padding: theme.space.md,
  marginBottom: theme.space.section,
}));

const COVER_IMAGE_STYLE: CSSProperties = {
  position: "absolute",
  inset: -2,
  zIndex: -2,
  width: "calc(100% + 4px)",
  height: "calc(100% + 4px)",
  objectFit: "cover",
  objectPosition: "center",
};

const COVER_GRADIENT_STYLE: CSSProperties = {
  position: "absolute",
  inset: 0,
  zIndex: -1,
  background: "linear-gradient(0deg, rgba(0,0,0,1) 0, rgba(0,0,0,0.96) 4px, rgba(0,0,0,0) 14px), linear-gradient(90deg, rgba(0,0,0,0.88) 0%, rgba(0,0,0,0.66) 54%, rgba(0,0,0,0.38) 100%), linear-gradient(0deg, rgba(0,0,0,0.92) 0%, rgba(0,0,0,0.58) 58%, rgba(0,0,0,0.12) 100%)",
};

const CONFIRMATION_SURFACE_STYLE: CSSProperties = themed(() => ({
  ...theme.card,
  padding: theme.space.md,
  marginBottom: theme.space.section,
  background: `linear-gradient(135deg, rgba(${theme.color.accentRgb},0.15), rgba(${theme.color.accentRgb},0.035) 48%, ${theme.color.surfaceRaised})`,
  boxShadow: `inset 0 0 0 1px rgba(${theme.color.accentRgb},0.25), 0 14px 32px rgba(0,0,0,0.2)`,
}));

const CONFIRMATION_ICON_STYLE: CSSProperties = themed(() => ({
  width: 42,
  height: 42,
  borderRadius: theme.shape.inset,
  display: "flex",
  alignItems: "center",
  justifyContent: "center",
  color: theme.color.accent,
  background: `rgba(${theme.color.accentRgb},0.16)`,
  boxShadow: `inset 0 0 0 1px rgba(${theme.color.accentRgb},0.22)`,
}));

const VERSION_PILL_STYLE: CSSProperties = themed(() => ({
  alignSelf: "start",
  padding: "4px 9px",
  borderRadius: theme.shape.chip,
  color: theme.color.textPrimary,
  fontSize: theme.font.caption,
  whiteSpace: "nowrap",
  background: "rgba(255,255,255,0.055)",
  boxShadow: `inset 0 0 0 1px ${theme.color.hairline}`,
}));

const SECONDARY_CONFIRM_STYLE: CSSProperties = themed(() => ({
  minWidth: 120,
  borderRadius: theme.shape.control,
  background: "rgba(255,255,255,0.028)",
  color: theme.color.textMuted,
  boxShadow: `inset 0 0 0 1px ${theme.color.hairline}`,
}));

const PRIMARY_CONFIRM_STYLE: CSSProperties = themed(() => ({
  minWidth: 142,
  borderRadius: theme.shape.control,
  background: `linear-gradient(180deg, rgba(${theme.color.accentRgb},0.18), rgba(${theme.color.accentRgb},0.08))`,
  color: theme.color.textPrimary,
  fontWeight: 780,
  boxShadow: `inset 0 0 0 1px rgba(${theme.color.accentRgb},0.42), 0 7px 20px rgba(${theme.color.accentRgb},0.12)`,
}));

const DESTRUCTIVE_CONFIRMATION_SURFACE_STYLE: CSSProperties = themed(() => ({
  ...CONFIRMATION_SURFACE_STYLE,
  background: theme.color.surfaceRaised,
  boxShadow: `inset 0 0 0 1px ${theme.color.warn}, 0 14px 32px rgba(0,0,0,0.2)`,
}));

const DESTRUCTIVE_CONFIRM_STYLE: CSSProperties = themed(() => ({
  ...PRIMARY_CONFIRM_STYLE,
  background: theme.color.warn,
  color: theme.color.surface,
  boxShadow: `inset 0 0 0 1px ${theme.color.warn}`,
}));

const HEADER_ACTION_STYLE: CSSProperties = {
  position: "relative",
  flexShrink: 0,
  minWidth: 240,
  whiteSpace: "nowrap",
};

const DELETE_ACTION_STYLE: CSSProperties = themed(() => ({
  width: "100%",
  minWidth: 0,
  borderRadius: theme.shape.control,
  background: theme.color.surfaceRaised,
  color: theme.color.textMuted,
  boxShadow: `inset 0 0 0 1px ${theme.color.hairline}`,
}));

function formatVersion(value: string): string {
  return value.toLowerCase().startsWith("v") ? value : `v${value}`;
}

interface ThemeConfirmationProps {
  confirmation: PendingThemeConfirmation;
  displayName: string;
  actionsBlocked: boolean;
  onCancel: () => void;
  onConfirm: () => void;
}

interface ConfirmationCopy {
  destructive: boolean;
  icon: IconType;
  title: string;
  description: string | null;
  confirm: string;
  cancel?: string;
  version: string | null;
}

// A destructive action always asks first; when its theme gives no wording, Panel's own names the action.
function confirmationCopy(
  confirmation: PendingThemeConfirmation,
  displayName: string,
  lang: Lang,
  t: (key: string, params?: Record<string, string>) => string,
): ConfirmationCopy {
  switch (confirmation.kind) {
    case "uninstall":
      return {
        destructive: true,
        icon: LuTrash2,
        title: t("themes.delete.confirm.title", { name: displayName }),
        description: t("themes.delete.confirm.desc"),
        confirm: t("themes.delete.confirm.ok"),
        version: null,
      };
    case "action": {
      const { action } = confirmation;
      const label = themeActionText(action.label, lang);
      return {
        destructive: action.destructive,
        icon: LuZap,
        title: action.confirm ? themeActionText(action.confirm, lang) : t("themes.actions.confirm.title", { action: label }),
        description: action.description
          ? themeActionText(action.description, lang)
          : action.destructive ? t("themes.actions.confirm.desc") : null,
        confirm: label,
        version: null,
      };
    }
    case "return":
      return {
        destructive: false,
        icon: LuUndo2,
        title: t("themes.channel.return.title"),
        description: t("themes.channel.return.desc"),
        confirm: t("themes.channel.return.ok"),
        cancel: t("themes.channel.return.cancel"),
        version: confirmation.version,
      };
    case "update":
    case "install": {
      const prefix = confirmation.kind === "update" ? "themes.update.confirm" : "themes.install.confirm";
      return {
        destructive: false,
        icon: confirmation.kind === "update" ? LuRefreshCw : LuDownload,
        title: t(`${prefix}.title`, { name: displayName }),
        description: t(`${prefix}.desc`),
        confirm: t(`${prefix}.ok`),
        version: confirmation.version,
      };
    }
  }
}

function ThemeConfirmation({
  confirmation,
  displayName,
  actionsBlocked,
  onCancel,
  onConfirm,
}: ThemeConfirmationProps) {
  const { lang, t } = useI18n();
  const copy = confirmationCopy(confirmation, displayName, lang, t);
  const { destructive, icon: Icon } = copy;
  const columns = destructive ? "minmax(0, 1fr)" : copy.version ? "42px minmax(0, 1fr) auto" : "42px minmax(0, 1fr)";

  return (
    <div
      role="group"
      aria-labelledby="theme-confirmation-title"
      aria-describedby={copy.description ? "theme-confirmation-description" : undefined}
      style={destructive ? DESTRUCTIVE_CONFIRMATION_SURFACE_STYLE : CONFIRMATION_SURFACE_STYLE}
    >
      <div style={{ display: "grid", gridTemplateColumns: columns, alignItems: "center", gap: theme.space.md }}>
        {!destructive ? (
          <span aria-hidden style={CONFIRMATION_ICON_STYLE}>
            <Icon size={19} />
          </span>
        ) : null}
        <div style={{ minWidth: 0 }}>
          <div id="theme-confirmation-title" style={{ fontSize: 18, lineHeight: 1.15, fontWeight: 780 }}>
            {copy.title}
          </div>
          {copy.description ? (
            <div id="theme-confirmation-description" data-pdc-theme-muted style={{ marginTop: 5, lineHeight: 1.4 }}>
              {copy.description}
            </div>
          ) : null}
        </div>
        {copy.version ? (
          <span style={VERSION_PILL_STYLE}>
            {t("themes.remote.card.version", { version: copy.version })}
          </span>
        ) : null}
      </div>
      <Focusable flow-children="row" style={{ display: "flex", justifyContent: "flex-end", gap: theme.space.sm, marginTop: theme.space.md, marginLeft: destructive ? 0 : 54 }}>
        <DialogButton data-preferred-focus style={SECONDARY_CONFIRM_STYLE} onClick={onCancel}>
          {copy.cancel ?? t("themes.install.confirm.cancel")}
        </DialogButton>
        <DialogButton style={destructive ? DESTRUCTIVE_CONFIRM_STYLE : PRIMARY_CONFIRM_STYLE} disabled={actionsBlocked} onClick={onConfirm}>
          <span style={{ display: "inline-flex", alignItems: "center", justifyContent: "center", gap: 7 }}>
            <Icon size={15} aria-hidden />
            <span>{copy.confirm}</span>
          </span>
        </DialogButton>
      </Focusable>
    </div>
  );
}

export function ThemeDetailsModal({ themeId, resume, closeModal }: ThemeDetailsModalProps) {
  const { lang, t } = useI18n();
  const controller = useThemes();
  const [pendingConfirmation, setPendingConfirmation] = useState<PendingThemeConfirmation | null>(null);
  const [failedCover, setFailedCover] = useState<string>();
  const card = controller.cards.find((candidate) => candidate.id === themeId);
  const [viewConsent] = useState(analyticsConsent);
  useEffect(() => {
    if (card?.id) trackProductEvent("theme_viewed", card.id, viewConsent);
  }, [card?.id, viewConsent]);
  const pending = useRef(resume);
  const goOnRef = useRef<((left: EarlyResume) => void) | null>(null);
  useEffect(() => {
    const left = pending.current;
    if (!card?.id || !left) return;
    pending.current = undefined;
    goOnRef.current?.(left);
  }, [card?.id]);
  const patchLabels = useThemePatchLabels(themeId, card?.cssLoaderTheme?.name, card?.installedVersion);
  const themeActions = useThemeActions(themeId, card?.cssLoaderTheme?.name, card?.installedVersion);
  const actionsListening = useThemeActionsListening(themeId);
  const [actionFeedback, setActionFeedback] = useState<ThemeActionFeedback | null>(null);
  const [activationHold, setActivationHold] = useState(false);
  const [channelBusy, setChannelBusy] = useState(false);
  const [channelProblem, setChannelProblem] = useState<string | null>(null);
  const installOfferRef = useRef<HTMLDivElement>(null);
  const headingRef = useRef<HTMLHeadingElement>(null);
  const bodyRef = useRef<HTMLDivElement>(null);
  const previousInstalledRef = useRef<boolean | undefined>(undefined);
  const switchConfirmation = (next: PendingThemeConfirmation | null) => {
    const leavingReturn = pendingConfirmation?.kind === "return" && next === null;
    refocusWhenRemoved(bodyRef.current?.querySelector<HTMLElement>(".gpfocus") ?? null, leavingReturn);
    setPendingConfirmation(next);
  };

  // The channel selector stays on screen, so nothing is removed that would hand its focus to the question.
  const askingReturn = pendingConfirmation?.kind === "return";
  useEffect(() => {
    if (!askingReturn) return undefined;
    let tries = 0;
    const timer = setInterval(() => {
      const target = bodyRef.current?.querySelector<HTMLElement>(`[${PREFERRED_FOCUS}]`);
      tries += 1;
      if (target?.classList.contains("gpfocus") || tries > RETURN_FOCUS_TRIES) clearInterval(timer);
      else focusControl(target);
    }, RETURN_FOCUS_MS);
    return () => clearInterval(timer);
  }, [askingReturn]);

  useEffect(() => {
    const installed = card?.installed;
    if (previousInstalledRef.current === true && installed === false) {
      const installAction = installOfferRef.current?.querySelector<HTMLElement>("button,[role='button'],[tabindex]");
      const target = installAction ?? headingRef.current;
      if (target) gamepadNavigation.focus(target);
    }
    previousInstalledRef.current = installed;
  }, [card?.installed]);

  useEffect(() => {
    if (!activationHold) return undefined;
    const timer = setTimeout(() => setActivationHold(false), ACTIVATION_HOLD_MS);
    return () => clearTimeout(timer);
  }, [activationHold]);

  useEffect(() => {
    if (!actionFeedback) return undefined;
    const timer = setTimeout(() => setActionFeedback(null), ACTION_FEEDBACK_MS);
    return () => clearTimeout(timer);
  }, [actionFeedback]);

  if (controller.loading && !card) {
    return (
      <ModalRoot bAllowFullSize onCancel={closeModal} onEscKeypress={closeModal}>
        <FocusRoot><div role="status" aria-live="polite" style={{ padding: theme.space.lg }}>{t("themes.loading")}</div></FocusRoot>
      </ModalRoot>
    );
  }
  if (!card) {
    return (
      <ModalRoot bAllowFullSize onCancel={closeModal} onEscKeypress={closeModal}>
        <FocusRoot><div style={{ padding: theme.space.lg, color: theme.color.warn }}>{t("themes.details.unavailable")}</div></FocusRoot>
      </ModalRoot>
    );
  }

  const cssReady = controller.snapshot.status === "ready";
  const operationBusy = controller.operation !== null;
  const actionsBlocked = operationBusy || controller.recoveryBlocked || !cssReady;
  const activationBlocked = actionsBlocked || (!card.active && Boolean(card.channel?.hold))
    || (!card.active && card.release.compatibility !== "compatible");
  const installing = controller.operation?.kind === "installing" && controller.operation.themeId === card.id;
  const uninstalling = controller.operation?.kind === "uninstalling" && controller.operation.themeId === card.id;
  const activating = controller.operation?.kind === "activating" && controller.operation.themeId === card.id;
  const deactivating = controller.operation?.kind === "deactivating" && controller.operation.themeId === card.id;
  const justActivated = activationHold && card.active;
  const toggleActivation = () => {
    if (justActivated) {
      recordUiEvent("themes", "deactivate_held", { theme: card.id });
      return;
    }
    if (card.active) {
      void controller.deactivate(card.id);
      return;
    }
    void controller.activate(card.id).then((activated) => {
      if (activated) setActivationHold(true);
    });
  };
  const displayName = localizePublishedText(card.release.displayName, lang);
  const description = themeDescriptionFor(card.release, lang);
  const releaseNote = localizePublishedText(card.release.notes, lang);
  const groups = groupThemePatches(card.cssLoaderTheme?.patches ?? [], card.id, patchLabels);
  const fullSizeLayout = card.installed && groups.length > 0;
  const availableCover = themeCoverFor(card.release);
  const cover = availableCover === failedCover ? undefined : availableCover;
  const offer: ThemeOffer | null = cssReady
    && card.installable
    && card.targetVersion
    && (!card.installed || card.updateAvailable)
    ? { kind: card.installed ? "update" : "install", version: card.targetVersion }
    : null;
  const activeOfferConfirmation = offer
    && pendingConfirmation?.kind === offer.kind
    && pendingConfirmation.version === offer.version
    ? pendingConfirmation
    : null;
  const { channel } = card;
  const activeReturnConfirmation = pendingConfirmation?.kind === "return" && channel && card.installed && cssReady ? pendingConfirmation : null;
  const runChannel = async (step: () => Promise<unknown>) => {
    setChannelBusy(true);
    setChannelProblem(null);
    try {
      await step();
    } catch (error) {
      setChannelProblem(t(connectRefusalKey(error instanceof ConnectRefusal ? error.code : "unavailable")));
    } finally {
      setChannelBusy(false);
    }
  };
  const withEarly = (granted: () => Promise<unknown>, linked = channel?.linked === true) => withEarlyAccess(
    { id: card.id, linked, onStable: channel?.channel === "stable" },
    () => void runChannel(granted),
    () => void controller.refreshChannels(),
    { leave: () => closeModal?.(), back: (refusal) => openThemeDetailsModal(card.id, undefined, { granted, refusal }) },
  );
  goOnRef.current = ({ granted, refusal }) => {
    void controller.refreshChannels();
    void runChannel(async () => {
      if (refusal) throw new ConnectRefusal(refusal);
      await withEarly(granted, true);
    });
  };
  const pickChannel = (next: ChannelName) => {
    const stable = channel?.versions.stable;
    if (next === "early") void runChannel(() => withEarly(() => controller.chooseChannel(card.id, "early")));
    else if (stable && card.installedVersion && (compareVersions(card.installedVersion, stable) ?? 0) > 0) switchConfirmation({ kind: "return", version: stable });
    else void runChannel(() => controller.chooseChannel(card.id, "stable"));
  };
  const installOffer = (version: string) => {
    const install = () => controller.install(card.id, { version });
    if (channel?.source === "connect" && version !== channel.kept) void runChannel(() => withEarly(install));
    else void install();
  };
  const activeUninstallConfirmation = pendingConfirmation?.kind === "uninstall"
    && card.installed
    && cssReady
    ? pendingConfirmation
    : null;
  const actionsAvailable = card.installed && cssReady && themeActions.length > 0;
  const actionUnavailable = !card.active ? "inactive" : !actionsListening ? "notListening" : null;
  const activeActionConfirmation = pendingConfirmation?.kind === "action"
    && actionsAvailable
    && !actionUnavailable
    && themeActions.some((action) => action.id === pendingConfirmation.action.id)
    ? pendingConfirmation
    : null;
  const activeConfirmation = activeOfferConfirmation ?? activeReturnConfirmation ?? activeUninstallConfirmation ?? activeActionConfirmation;
  const fireAction = (action: ThemeAction) => {
    const delivered = themeActionsChannel.dispatch(card.id, action.id);
    recordUiEvent("themes", "theme_action", { catalogId: card.id, id: action.id, delivered }, delivered > 0);
    setActionFeedback({ id: action.id, delivered: delivered > 0 });
  };
  const cancelOrClose = activeConfirmation ? () => switchConfirmation(null) : closeModal;

  return (
    <ModalRoot bAllowFullSize={fullSizeLayout} onCancel={cancelOrClose} onEscKeypress={cancelOrClose}>
      <FocusRoot style={fullSizeLayout ? { minHeight: "100%" } : undefined}>
        <Focusable ref={bodyRef} style={fullSizeLayout ? { minHeight: "100%" } : undefined}>
          <div data-testid="theme-settings-content" data-pdc-theme-settings="true" style={{ maxWidth: fullSizeLayout ? 760 : 620, margin: "0 auto", padding: fullSizeLayout ? "8px 8px 54px" : "4px 8px 18px", color: theme.color.textPrimary }}>
            <style>{THEME_CONTROL_RESET()}</style>
            <header data-pdc-theme-cover-header={cover ? "true" : undefined} style={{
              ...theme.card,
              position: "relative",
              isolation: "isolate",
              overflow: "hidden",
              display: "flex",
              flexDirection: "column",
              gap: theme.space.sm,
              padding: fullSizeLayout ? theme.space.md : theme.space.lg,
              minHeight: cover ? (fullSizeLayout ? 126 : 138) : undefined,
              marginBottom: theme.space.md,
              background: `linear-gradient(135deg, rgba(${theme.color.accentRgb},0.11), ${theme.color.surfaceRaised} 58%)`,
              textShadow: cover ? "0 2px 10px rgba(0,0,0,0.9)" : undefined,
            }}>
              {cover ? (
                <>
                  <img
                    data-testid="theme-details-cover"
                    src={cover}
                    alt=""
                    aria-hidden
                    draggable={false}
                    width={960}
                    height={240}
                    onError={() => setFailedCover(cover)}
                    style={themePreviewFramingFor(card.release) === "fit-height"
                      ? { ...FIT_HEIGHT_COVER_STYLE, zIndex: -2 }
                      : COVER_IMAGE_STYLE}
                  />
                  <div
                    data-testid="theme-details-cover-gradient"
                    aria-hidden
                    style={COVER_GRADIENT_STYLE}
                  />
                </>
              ) : null}
              <div
                data-testid={cover ? "theme-details-cover-copy" : undefined}
                style={{ position: "relative", display: "flex", alignItems: "center", gap: theme.space.md, minWidth: 0 }}
              >
                <span aria-hidden style={{
                  width: 42,
                  height: 42,
                  borderRadius: theme.shape.inset,
                  display: "flex",
                  alignItems: "center",
                  justifyContent: "center",
                  flexShrink: 0,
                  color: cover ? "rgba(255,255,255,0.92)" : theme.color.accent,
                  background: cover ? "rgba(0,0,0,0.28)" : `rgba(${theme.color.accentRgb},0.14)`,
                  boxShadow: cover ? "inset 0 0 0 1px rgba(255,255,255,0.18)" : `inset 0 0 0 1px rgba(${theme.color.accentRgb},0.24)`,
                }}>
                  <LuPaintbrush size={20} />
                </span>
                <h2 ref={headingRef} tabIndex={-1} style={{ flex: 1, minWidth: 0, fontSize: fullSizeLayout ? 32 : 28, lineHeight: 1.05, margin: 0, letterSpacing: -0.8 }}>{displayName}</h2>
                {card.installed ? (
                  <div data-pdc-theme-action="true" style={HEADER_ACTION_STYLE}>
                    <ButtonItem
                      layout="below"
                      disabled={activationBlocked}
                      onClick={toggleActivation}
                    >
                      {justActivated ? <LuCheck size={14} aria-hidden /> : card.active ? <LuPower size={14} aria-hidden /> : <LuSparkles size={14} aria-hidden />}{" "}
                      {t(justActivated ? "themes.action.activated" : card.active
                        ? deactivating ? "themes.action.deactivating" : "themes.action.deactivate"
                        : activating ? "themes.action.activating" : "themes.action.activate")}
                    </ButtonItem>
                  </div>
                ) : offer && !activeOfferConfirmation ? (
                  <div ref={installOfferRef} data-pdc-theme-action="true" style={HEADER_ACTION_STYLE}>
                    <ButtonItem layout="below" disabled={actionsBlocked} onClick={() => switchConfirmation(offer)}>
                      <LuDownload size={14} aria-hidden /> {t(installing ? "themes.action.installing" : "themes.action.install")}
                    </ButtonItem>
                  </div>
                ) : null}
              </div>
              <div data-pdc-theme-muted style={{ position: "relative", fontSize: 14, lineHeight: 1.45 }}>{description}</div>
              <div data-pdc-theme-muted style={{ position: "relative", display: "flex", flexWrap: "wrap", gap: 7, fontSize: theme.font.caption }}>
                {card.installed && card.installedVersion ? <span>{t("themes.version.installed", { version: formatVersion(card.installedVersion) })}</span> : null}
                <span>{t(card.earlyOnly ? "themes.early.version" : "themes.version.published", { version: formatVersion(card.release.publishedVersion) })}</span>
              </div>
            </header>

            {card.early && !channel && cssReady ? (
              <section data-pdc-theme-early="true" data-pdc-theme-status-surface="true" style={STATUS_SURFACE}>
                <div style={{ display: "flex", alignItems: "center", gap: theme.space.sm, fontWeight: 700 }}>
                  <EarlyBadge /> {t("themes.early.title")}
                </div>
                <div data-pdc-theme-muted style={{ marginTop: theme.space.xs, fontSize: theme.font.caption }}>
                  {t("themes.early.version", { version: formatVersion(card.early.version) })}
                </div>
                {card.earlyUpdateAvailable ? (
                  <div role="status" data-pdc-theme-early-update="true" style={{ marginTop: theme.space.xs, fontSize: theme.font.caption, lineHeight: 1.45, fontWeight: 700, color: theme.color.accent }}>
                    {t("themes.early.update")}
                  </div>
                ) : null}
                <div data-pdc-theme-muted style={{ marginTop: theme.space.xs, fontSize: theme.font.caption, lineHeight: 1.45 }}>
                  {t(card.early.installable ? "themes.early.desc" : "themes.early.unavailable")}
                </div>
                <div data-pdc-theme-action="true" style={{ marginTop: theme.space.sm }}>
                  <ButtonItem layout="below" disabled={actionsBlocked || !card.early.installable} onClick={() => void controller.installEarly(card.id)}>
                    <LuFileArchive size={14} aria-hidden /> {t(installing ? "themes.action.installing" : "themes.early.install")}
                  </ButtonItem>
                </div>
              </section>
            ) : null}

            {!fullSizeLayout ? <div aria-hidden style={{ height: 1, margin: `0 ${theme.space.xs}px ${theme.space.md}px`, background: theme.color.hairline }} /> : null}

            {!cssReady ? (
              <div data-pdc-theme-status-surface="true" style={STATUS_SURFACE}>
                <div role="status" aria-live="polite">{t(`themes.cssLoader.${controller.snapshot.status}`)}</div>
                <div data-pdc-theme-action="true" style={{ display: "flex", flexDirection: "column", gap: theme.space.sm, marginTop: theme.space.md }}>
                  {controller.snapshot.status === "missing" ? (
                    <ButtonItem layout="below" onClick={() => Navigation.Navigate("/decky/store")}>{t("themes.cssLoader.openStore")}</ButtonItem>
                  ) : null}
                  <ButtonItem layout="below" disabled={controller.refreshing} onClick={() => void controller.refresh()}>
                    <LuRefreshCw size={14} aria-hidden /> {t(controller.refreshing ? "themes.loading" : "themes.retry")}
                  </ButtonItem>
                </div>
              </div>
            ) : null}

            {controller.publication.status === "cached" ? (
              <div data-pdc-theme-status-surface="true" style={STATUS_SURFACE}>
                <div role="status" data-pdc-theme-warning>{t("themes.remote.cached")}</div>
                <div data-pdc-theme-action="true" style={{ marginTop: theme.space.sm }}>
                  <ButtonItem layout="below" disabled={operationBusy} onClick={() => void controller.refreshPublication()}>{t("themes.remote.retry")}</ButtonItem>
                </div>
              </div>
            ) : null}

            {controller.sectionHandoff && !controller.error ? (
              <div data-pdc-theme-status-surface="true" role="status" style={STATUS_SURFACE}>
                <div data-pdc-theme-muted>{t("themes.operation.sectionHandoff", {
                  owner: controller.sectionHandoff.owner,
                  others: controller.sectionHandoff.others.join(", "),
                })}</div>
              </div>
            ) : null}

            {controller.error && (!controller.errorThemeId || controller.errorThemeId === card.id) ? (
              <div data-pdc-theme-status-surface="true" role="alert" style={STATUS_SURFACE}>
                <div data-pdc-theme-warning>{t(controller.recoveryBlocked
                  ? "themes.recovery.blocked"
                  : controller.errorCode === "unknown_archive" ? "themes.early.rejected"
                    : controller.errorCode === "no_access" ? "themes.connect.noAccess.title" : "themes.operation.failed")}</div>
                {controller.errorCode ? (
                  <div data-pdc-theme-muted style={{ marginTop: theme.space.xs, fontSize: theme.font.caption }}>
                    {t("themes.operation.code", { code: controller.errorCode })}
                  </div>
                ) : null}
              </div>
            ) : null}

            {card.release.compatibility !== "compatible" && !(channel?.action === "needs_panel" && cssReady) ? (
              <div data-pdc-theme-status-surface="true" style={STATUS_SURFACE}>
                <div data-pdc-theme-warning>{t(`themes.remote.${card.release.compatibility}`)}</div>
              </div>
            ) : null}

            {releaseNote ? (
              <div data-pdc-theme-status-surface="true" style={STATUS_SURFACE}>
                <div style={{ fontWeight: 750 }}>{t("themes.remote.notes")}</div>
                <div data-pdc-theme-muted style={{ marginTop: theme.space.xs, lineHeight: 1.45 }}>{releaseNote}</div>
              </div>
            ) : null}

            {offer && activeOfferConfirmation ? (
              <ThemeConfirmation
                confirmation={activeOfferConfirmation}
                displayName={displayName}
                actionsBlocked={actionsBlocked}
                onCancel={() => switchConfirmation(null)}
                onConfirm={() => {
                  switchConfirmation(null);
                  installOffer(activeOfferConfirmation.version);
                }}
              />
            ) : null}
            {offer && card.installed && !activeOfferConfirmation ? (
              <div
                role="group"
                aria-labelledby="theme-update-ready-label"
                style={{
                  ...STATUS_SURFACE,
                  ...theme.card,
                  background: theme.color.surfaceRaised,
                  boxShadow: `inset 0 0 0 1px rgba(${theme.color.accentRgb},0.16)`,
                }}
              >
                <div id="theme-update-ready-label" style={{ fontWeight: 750 }}>{t(channel?.channel === "early" ? "themes.channel.earlyUpdate" : "themes.update.ready")}</div>
                <div data-pdc-theme-action="true" style={{ marginTop: theme.space.md }}>
                  <ButtonItem layout="below" disabled={actionsBlocked} onClick={() => switchConfirmation(offer)}>
                    {t(installing ? "themes.action.updating" : "themes.action.update")}
                  </ButtonItem>
                </div>
              </div>
            ) : null}

            {activeReturnConfirmation ? (
              <ThemeConfirmation
                confirmation={activeReturnConfirmation}
                displayName={displayName}
                actionsBlocked={actionsBlocked || channelBusy}
                onCancel={() => switchConfirmation(null)}
                onConfirm={() => {
                  switchConfirmation(null);
                  void runChannel(async () => {
                    await controller.chooseChannel(card.id, "stable");
                    await controller.install(card.id, { version: activeReturnConfirmation.version });
                  });
                }}
              />
            ) : channel?.action === "return" && channel.version && cssReady ? (
              <div data-pdc-theme-status-surface="true" style={STATUS_SURFACE}>
                <div data-pdc-theme-muted>{t("themes.channel.return.ready")}</div>
                <div data-pdc-theme-action="true" style={{ marginTop: theme.space.md }}>
                  <ButtonItem layout="below" disabled={actionsBlocked || channelBusy} onClick={() => switchConfirmation({ kind: "return", version: channel.version! })}>
                    {t("themes.channel.return.ok")}
                  </ButtonItem>
                </div>
              </div>
            ) : null}
            {channel && cssReady ? (
              <ThemeHoldNotice
                channel={channel}
                installedVersion={card.installedVersion}
                targetVersion={card.targetVersion}
                surfaceStyle={STATUS_SURFACE}
                disabled={actionsBlocked || channelBusy}
                onLink={() => void runChannel(() => withEarly(() => controller.refreshChannels()))}
                onInstall={(version) => void controller.install(card.id, { version })}
              />
            ) : null}
            {channel && cssReady ? (
              <ThemeChannelSection
                channel={channel}
                surfaceStyle={STATUS_SURFACE}
                disabled={actionsBlocked || channelBusy}
                problem={channelProblem}
                onPick={pickChannel}
                onUnlink={() => void runChannel(controller.unlinkConnect)}
              />
            ) : null}

            {card.id === "hooandee-duo" && card.installed ? (
              <Focusable data-pdc-part="theme-editors" flow-children="row" style={{ display: "flex", gap: theme.space.md, marginBlock: theme.space.md }}>
                {card.active ? (
                  <div data-pdc-theme-action="true" style={{ flex: "1 1 0", minWidth: 0 }}>
                    <DuoDockEditorButton disabled={actionsBlocked} onOpen={closeModal} />
                  </div>
                ) : null}
                <div data-pdc-theme-action="true" style={{ flex: "1 1 0", minWidth: 0 }}>
                  <GameArtworkEditorButton disabled={actionsBlocked || !card.active} onOpen={closeModal} />
                </div>
              </Focusable>
            ) : null}
            {actionsAvailable ? (
              <section data-pdc-part="theme-actions" aria-labelledby="theme-actions-heading" style={{ minWidth: 0, marginBottom: theme.space.section }}>
                <h3 id="theme-actions-heading" data-pdc-theme-muted style={{ ...theme.sectionLabel, margin: `0 0 ${theme.space.sm}px` }}>{t("themes.actions.title")}</h3>
                {actionUnavailable ? (
                  <p role="status" data-pdc-theme-muted style={{ margin: `0 0 ${theme.space.sm}px`, lineHeight: 1.4 }}>
                    {t(`themes.actions.${actionUnavailable}`)}
                  </p>
                ) : null}
                {activeActionConfirmation ? (
                  <ThemeConfirmation
                    confirmation={activeActionConfirmation}
                    displayName={displayName}
                    actionsBlocked={actionsBlocked}
                    onCancel={() => switchConfirmation(null)}
                    onConfirm={() => {
                      switchConfirmation(null);
                      fireAction(activeActionConfirmation.action);
                    }}
                  />
                ) : (
                  <div role="list" style={{ display: "flex", flexDirection: "column", gap: theme.space.sm }}>
                    {themeActions.map((action) => (
                      <div key={action.id} role="listitem" data-pdc-theme-status-surface="true" style={{ ...STATUS_SURFACE, marginBottom: 0 }}>
                        {action.description ? (
                          <div data-pdc-theme-muted style={{ lineHeight: 1.4 }}>{themeActionText(action.description, lang)}</div>
                        ) : null}
                        <div data-pdc-theme-action="true" style={{ marginTop: action.description ? theme.space.md : 0 }}>
                          <ButtonItem
                            layout="below"
                            disabled={actionsBlocked || actionUnavailable !== null}
                            onClick={() => (action.confirm || action.destructive ? switchConfirmation({ kind: "action", action }) : fireAction(action))}
                          >
                            {themeActionText(action.label, lang)}
                          </ButtonItem>
                        </div>
                        {actionFeedback?.id === action.id ? (
                          <div role="status" style={{ display: "flex", alignItems: "center", gap: theme.space.xs, marginTop: theme.space.xs, fontSize: theme.font.caption, lineHeight: 1.4, color: actionFeedback.delivered ? theme.color.ok : theme.color.warn }}>
                            {actionFeedback.delivered ? <LuCheck size={14} aria-hidden /> : <LuTriangleAlert size={14} aria-hidden />}
                            {t(actionFeedback.delivered ? "themes.actions.sent" : "themes.actions.failed")}
                          </div>
                        ) : null}
                      </div>
                    ))}
                  </div>
                )}
              </section>
            ) : null}
            {card.installed && groups.length === 0 ? (
              <div data-pdc-theme-status-surface="true" style={STATUS_SURFACE}><span data-pdc-theme-muted>{t("themes.patches.empty")}</span></div>
            ) : null}
            {card.installed && groups.length > 0 ? (
              <div style={{ display: "flex", flexDirection: "column", gap: 22 }}>
                {groups.map((group) => {
                  const headingId = `theme-patch-group-${group.id}`;
                  return (
                    <section key={group.id} aria-labelledby={headingId} style={{ minWidth: 0 }}>
                      <h3 id={headingId} data-pdc-theme-muted style={{ ...theme.sectionLabel, margin: `0 0 ${theme.space.sm}px` }}>{t(`themes.group.${group.id}`)}</h3>
                      {group.id === "sections" || group.id === "extra" ? (
                        <p data-pdc-theme-muted style={{ margin: `0 0 ${theme.space.sm}px`, lineHeight: 1.4 }}>
                          {t(`themes.group.${group.id}Description`)}
                        </p>
                      ) : null}
                      <div role="list" style={{ display: "flex", flexDirection: "column", gap: theme.space.sm }}>
                        {group.patches.map((patch) => (
                          <div key={patch.name} role="listitem">
                            <ThemePatchControl patch={patch} labels={labelsForPatch(patchLabels, patch.name, lang)} disabled={actionsBlocked} onChange={(value) => void controller.setPatch(card.id, patch.name, value)} />
                          </div>
                        ))}
                      </div>
                    </section>
                  );
                })}
              </div>
            ) : null}
            {card.installed && cssReady ? (
              <div style={{ marginTop: theme.space.section, marginBottom: theme.space.sm }}>
                {activeUninstallConfirmation ? (
                  <ThemeConfirmation
                    confirmation={activeUninstallConfirmation}
                    displayName={displayName}
                    actionsBlocked={actionsBlocked}
                    onCancel={() => switchConfirmation(null)}
                    onConfirm={() => {
                      switchConfirmation(null);
                      void controller.uninstall(card.id);
                    }}
                  />
                ) : (
                  <DialogButton
                    style={DELETE_ACTION_STYLE}
                    disabled={actionsBlocked}
                    onClick={() => switchConfirmation({ kind: "uninstall" })}
                  >
                    <span style={{ display: "inline-flex", alignItems: "center", justifyContent: "center", gap: 7 }}>
                      <LuTrash2 size={15} aria-hidden />
                      <span>{t(uninstalling ? "themes.action.deleting" : "themes.action.delete")}</span>
                    </span>
                  </DialogButton>
                )}
              </div>
            ) : null}
          </div>
        </Focusable>
      </FocusRoot>
    </ModalRoot>
  );
}

export function openThemeDetailsModal(themeId: string, onClosed?: () => void, resume?: EarlyResume): void {
  showModal(<ThemeDetailsModal themeId={themeId} resume={resume} />, window, { fnOnClose: onClosed });
}
