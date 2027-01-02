import { ButtonItem, Navigation, PanelSectionRow } from "@decky/ui";
import { useState } from "react";
import { LuPaintbrush, LuRefreshCw } from "react-icons/lu";

import keyboardsPreview from "../assets/keyboards-preview.jpg";
import { ComingSoonCard } from "../components/ComingSoonCard";
import { SegmentedTabs } from "../components/SegmentedTabs";
import { ThemeCard } from "../components/ThemeCard";
import { ThemeHealthCard } from "../components/ThemeHealth";
import { openThemeDetailsModal } from "../components/ThemeDetailsModal";
import { useI18n } from "../i18n";
import { theme } from "../theme";
import { isKeyboardTheme, type ThemeCardModel } from "../themes/state";
import { useThemes, type ThemesController } from "../themes/useThemes";

export function TemasSection() {
  const { t } = useI18n();
  const controller = useThemes();
  const [tab, setTab] = useState<"system" | "keyboards">("system");
  return (
    <PanelSectionRow>
      <div style={{ display: "flex", flexDirection: "column", gap: theme.space.section, marginTop: theme.space.sm }}>
        <SegmentedTabs
          label={t("nav.themes")}
          tabs={[{ value: "system", label: t("themes.tab.system") }, { value: "keyboards", label: t("themes.tab.keyboards") }]}
          value={tab}
          onChange={setTab}
        />
        {tab === "system"
          ? <SystemThemes controller={controller} cards={controller.cards.filter((card) => !isKeyboardTheme(card.release))} />
          : <KeyboardThemes controller={controller} cards={controller.cards.filter((card) => isKeyboardTheme(card.release))} />}
      </div>
    </PanelSectionRow>
  );
}

function ThemeCards({ controller, cards }: { controller: ThemesController; cards: readonly ThemeCardModel[] }) {
  if (cards.length === 0) return null;
  const inUse = cards.filter((card) => card.active);
  const rest = cards.filter((card) => !card.active);
  const item = (card: ThemeCardModel) => (
    <ThemeCard
      key={card.id}
      card={card}
      operation={controller.operation}
      onOpen={() => openThemeDetailsModal(card.id, () => void controller.refresh())}
    />
  );
  // One flat keyed list: a card that changes group keeps its node, and with it the controller's focus.
  return (
    <div style={{ display: "flex", flexDirection: "column", gap: theme.space.sm }}>
      {[
        ...inUse.map(item),
        inUse.length > 0 && rest.length > 0
          ? <div key="divider" role="separator" style={{ height: 1, margin: `${theme.space.xs}px 0`, background: theme.color.hairline }} />
          : null,
        ...rest.map(item),
      ]}
    </div>
  );
}

function OperationError({ controller, cards }: { controller: ThemesController; cards: readonly ThemeCardModel[] }) {
  const { t } = useI18n();
  if (!controller.error) return null;
  const failed = (card: ThemeCardModel) => card.id === controller.errorThemeId;
  if (!controller.recoveryBlocked && controller.cards.some(failed) && !cards.some(failed)) return null;
  return (
    <div role="alert" style={{ ...theme.card, padding: theme.space.md, color: theme.color.warn }}>
      {t(controller.recoveryBlocked ? "themes.recovery.blocked" : "themes.operation.failed")}
      {controller.errorCode ? (
        <div style={{ marginTop: theme.space.xs, fontSize: theme.font.caption, color: theme.color.textMuted }}>
          {t("themes.operation.code", { code: controller.errorCode })}
        </div>
      ) : null}
    </div>
  );
}

// Keyboard themes come from the catalog like the rest; until one is published the tab keeps its preview.
function KeyboardThemes({ controller, cards }: { controller: ThemesController; cards: readonly ThemeCardModel[] }) {
  if (cards.length === 0) return <ComingSoonCard image={keyboardsPreview} keyPrefix="themes.keyboards" />;
  return (
    <>
      <OperationError controller={controller} cards={cards} />
      <ThemeCards controller={controller} cards={cards} />
    </>
  );
}

function SystemThemes({ controller, cards }: { controller: ThemesController; cards: readonly ThemeCardModel[] }) {
  const { t } = useI18n();
  const publication = controller.publication;
  const catalogLoading = publication.status === "unchecked" || publication.status === "checking";
  const catalogUnavailable = publication.status === "disabled"
    || publication.status === "temporarily-unavailable"
    || publication.status === "recoverable-failure";
  const validEmptyCatalog = publication.status === "published" && cards.length === 0;
  const cssChecking = controller.loading || controller.refreshing || controller.operation?.kind === "recovering";

  return (
    <>
    <div style={{ ...theme.card, padding: theme.space.md }}>
      <div style={{ color: theme.color.textPrimary, fontSize: theme.font.body, fontWeight: 750, display: "flex", alignItems: "center", gap: 7 }}>
        <LuPaintbrush size={17} color={theme.color.accent} aria-hidden /> {t("themes.title")}
      </div>
      <div style={{ color: theme.color.textMuted, fontSize: theme.font.caption, lineHeight: 1.45, marginTop: theme.space.xs }}>{t("themes.engine")}</div>
    </div>

    {controller.loading ? (
      <div role="status" aria-live="polite" style={{ ...theme.card, padding: theme.space.md, color: theme.color.textMuted }}>{t("themes.loading")}</div>
    ) : controller.snapshot.status !== "ready" ? (
      <div style={{ ...theme.card, padding: theme.space.md }}>
        <div role="status" aria-live="polite" style={{ color: controller.snapshot.status === "error" ? theme.color.warn : theme.color.textPrimary, fontWeight: 700 }}>
          {t(`themes.cssLoader.${controller.snapshot.status}`)}
        </div>
        <div style={{ display: "flex", flexDirection: "column", gap: theme.space.sm, marginTop: theme.space.md }}>
          {controller.snapshot.status === "missing" ? (
            <ButtonItem layout="below" onClick={() => Navigation.Navigate("/decky/store")}>{t("themes.cssLoader.openStore")}</ButtonItem>
          ) : null}
          <ButtonItem layout="below" disabled={cssChecking} onClick={() => void controller.refresh()}>
            <LuRefreshCw size={14} aria-hidden /> {t(cssChecking ? "themes.loading" : "themes.retry")}
          </ButtonItem>
        </div>
      </div>
    ) : null}

    {publication.status === "cached" ? (
      <div style={{ ...theme.card, padding: theme.space.md, color: theme.color.warn }}>
        <div role="status">{t("themes.remote.cached")}</div>
        <div style={{ marginTop: theme.space.sm }}>
          <ButtonItem layout="below" disabled={controller.operation !== null} onClick={() => void controller.refreshPublication()}>{t("themes.remote.retry")}</ButtonItem>
        </div>
      </div>
    ) : null}

    {catalogLoading && cards.length === 0 ? (
      <div role="status" aria-live="polite" style={{ ...theme.card, padding: theme.space.md, color: theme.color.textMuted }}>{t("themes.remote.checking")}</div>
    ) : null}
    {catalogUnavailable && cards.length === 0 ? (
      <div style={{ ...theme.card, padding: theme.space.md }}>
        <div style={{ color: theme.color.warn }}>{t("themes.catalog.unavailable")}</div>
        <div style={{ marginTop: theme.space.sm }}>
          <ButtonItem layout="below" disabled={publication.status !== "disabled" && !publication.retryable} onClick={() => void controller.refreshPublication()}>
            <LuRefreshCw size={14} aria-hidden /> {t("themes.remote.retry")}
          </ButtonItem>
        </div>
      </div>
    ) : null}
    {validEmptyCatalog ? (
      <div style={{ ...theme.card, padding: theme.space.md, color: theme.color.textMuted }}>{t("themes.catalog.empty")}</div>
    ) : null}

    {controller.recoveryKeptCurrent && !controller.error ? (
      <div role="status" style={{ ...theme.card, padding: theme.space.md, color: theme.color.warn }}>
        {t("themes.recovery.keptCurrent")}
      </div>
    ) : null}

    {controller.sectionHandoff && !controller.error ? (
      <div role="status" style={{ ...theme.card, padding: theme.space.md, color: theme.color.textMuted }}>
        {t("themes.operation.sectionHandoff", {
          owner: controller.sectionHandoff.owner,
          others: controller.sectionHandoff.others.join(", "),
        })}
      </div>
    ) : null}

    <OperationError controller={controller} cards={cards} />

    <ThemeCards controller={controller} cards={cards} />

    <ThemeHealthCard controller={controller} />
    </>
  );
}
