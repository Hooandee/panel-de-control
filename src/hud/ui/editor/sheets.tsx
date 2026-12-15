import { DialogButton, Focusable, NavEntryPositionPreferences } from "@decky/ui";
import { FC, useRef } from "react";
import { LuFilePlus2 } from "react-icons/lu";

import { StepAction, StepFrame, useElementSize, type PadHint } from "../../../components/editor";
import { useI18n } from "../../../i18n";
import { theme } from "../../../theme";
import { GALLERY, GALLERY_IDS, type GalleryId } from "../../core/gallery";
import type { Capabilities } from "../../core/types";
import { TemplateThumb } from "../TemplateThumb";

const COLUMNS = 4;

const Card: FC<{ id: GalleryId; capabilities: Capabilities; locale: string; slot: React.RefObject<HTMLDivElement | null>; size: { width: number; height: number }; onPick: () => void }> = ({ id, capabilities, locale, slot, size, onPick }) => {
  const { t } = useI18n();
  return (
    <DialogButton onClick={onPick} aria-label={t(`hud2.design.${id}`)}
      style={{ flex: "1 1 0", minWidth: 0, width: "auto", height: "auto", minHeight: 0, padding: theme.space.sm, boxSizing: "border-box", display: "flex", flexDirection: "column", alignItems: "stretch",
        gap: theme.space.sm, textAlign: "left", borderRadius: theme.ev.radiusMd, background: theme.ev.surfaceRaised }}>
      <div ref={slot} style={{ flex: "1 1 0", minHeight: 0, minWidth: 0, display: "flex", alignItems: "center", justifyContent: "center" }}>
        {size.width > 0 && size.height > 0 && <TemplateThumb layout={GALLERY[id]} width={size.width} height={size.height} capabilities={capabilities} locale={locale} padding={theme.space.xs} maxScale={4} boost={4} />}
      </div>
      <div style={{ display: "flex", flexDirection: "column", gap: 2, flex: "0 0 auto", padding: `0 ${theme.space.xs}px ${theme.space.xs}px` }}>
        <span style={{ fontSize: theme.ev.plus(theme.ev.fontBody, 2), fontWeight: 800, lineHeight: 1.2 }}>{t(`hud2.design.${id}`)}</span>
        <span style={{ fontSize: theme.ev.fontCaption, color: theme.ev.textMuted, lineHeight: 1.3, height: `calc(${theme.ev.fontCaption} * 2.6)`, overflow: "hidden", display: "-webkit-box", WebkitLineClamp: 2, WebkitBoxOrient: "vertical", fontWeight: 400 }}>{t(`hud2.editor.start.desc.${id}`)}</span>
      </div>
    </DialogButton>
  );
};

/** The first step of a design, a whole screen of its own: the templates drawn as they look, zoomed to the pieces, and a blank start. */
export const StartStep: FC<{ capabilities: Capabilities; onPick: (id: GalleryId | null) => void; onBack?: () => void }> = ({ capabilities, onPick, onBack }) => {
  const { t, lang } = useI18n();
  const slot = useRef<HTMLDivElement>(null);
  const size = useElementSize(slot);
  const hints: PadHint[] = [{ glyph: "A", label: t("hud2.editor.legend.pick") }, { glyph: "B", label: t("hud2.editor.legend.back") }];
  const rows = Array.from({ length: Math.ceil(GALLERY_IDS.length / COLUMNS) }, (_, row) => GALLERY_IDS.slice(row * COLUMNS, (row + 1) * COLUMNS));
  return (
    <StepFrame title={t("hud2.editor.start.title")} subtitle={t("hud2.editor.start.hint")} hints={hints} onBack={onBack}
      footer={<StepAction label={t("hud2.editor.start.blank")} icon={<LuFilePlus2 />} onPress={() => onPick(null)} />}>
      <Focusable flow-children="column" navEntryPreferPosition={NavEntryPositionPreferences.FIRST} style={{ display: "flex", flexDirection: "column", gap: theme.space.md, flex: "1 1 0", minHeight: 0 }}>
        {rows.map((row, r) => (
          <Focusable key={r} flow-children="row" navEntryPreferPosition={NavEntryPositionPreferences.MAINTAIN_X} style={{ display: "flex", gap: theme.space.md, flex: "1 1 0", minHeight: 0 }}>
            {row.map((id, c) => <Card key={id} id={id} capabilities={capabilities} locale={lang} slot={r === 0 && c === 0 ? slot : { current: null }} size={size} onPick={() => onPick(id)} />)}
          </Focusable>
        ))}
      </Focusable>
    </StepFrame>
  );
};

