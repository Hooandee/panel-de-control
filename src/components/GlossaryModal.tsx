import { FC } from "react";
import { ModalRoot, Focusable } from "@decky/ui";
import { showModal } from "../navigation/showModal";

import { useI18n } from "../i18n";
import { theme } from "../theme";
import { CATEGORIES, pick, pickTerm } from "../glossary/data";
import { FocusRoot } from "./FocusRoot";

// showModal uses its own React root, so useI18n preserves the active language outside the provider.
const GlossaryBody: FC = () => {
  const { t, lang } = useI18n();
  return (
    <div style={{ display: "flex", flexDirection: "column", gap: theme.space.lg, padding: theme.space.sm, maxWidth: 720, width: "100%", margin: "0 auto" }}>
      <div style={{ display: "flex", flexDirection: "column", gap: theme.space.xs }}>
        <div style={{ fontSize: `var(--pdc-modal-title, ${theme.font.value}px)`, color: theme.color.textPrimary }}>{t("glossary.title")}</div>
        <div style={{ fontSize: `var(--pdc-modal-body, ${theme.font.body}px)`, color: theme.color.textMuted }}>{t("glossary.intro")}</div>
      </div>

      {CATEGORIES.map((cat) => (
        <div key={cat.id} style={{ display: "flex", flexDirection: "column", gap: theme.space.sm }}>
          <div style={theme.sectionLabel}>
            {pick(cat, lang)}
          </div>
          {cat.terms.map((term) => (
            // onActivate makes each card a focus target so the d-pad scrolls the list;
            // noFocusRing drops Steam's default ring, leaving only ours.
            <Focusable
              key={term.id}
              onActivate={() => {}}
              noFocusRing
              style={{ ...theme.card, padding: theme.space.md, display: "flex", flexDirection: "column", gap: theme.space.xs }}
            >
              <div style={{ fontSize: `var(--pdc-modal-body, ${theme.font.body}px)`, fontWeight: 600, color: theme.color.accent }}>{pickTerm(term, lang)}</div>
              <div style={{ fontSize: `var(--pdc-modal-body, ${theme.font.body}px)`, color: theme.color.textPrimary, lineHeight: 1.45 }}>{pick(term, lang)}</div>
            </Focusable>
          ))}
        </div>
      ))}
    </div>
  );
};

const GlossaryModal: FC<{ closeModal?: () => void }> = ({ closeModal }) => (
  <ModalRoot closeModal={closeModal} bAllowFullSize>
    <FocusRoot settingsModal="glossary">
      <GlossaryBody />
    </FocusRoot>
  </ModalRoot>
);

/** Open the full-screen glossary. Read-only content, so no onClose plumbing. */
export function openGlossaryModal(): void {
  showModal(<GlossaryModal />, window, undefined, "glossary");
}
