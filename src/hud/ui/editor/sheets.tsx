import { DialogButton, Focusable, NavEntryPositionPreferences, TextField } from "@decky/ui";
import { FC, useMemo, useRef, useState } from "react";
import { LuFilePlus2, LuReplace, LuX } from "react-icons/lu";

import { ActionButton, SheetActions, Sheet, StepAction, StepFrame, useElementSize, type PadHint } from "../../../components/editor";
import { useI18n } from "../../../i18n";
import { theme } from "../../../theme";
import { GALLERY, GALLERY_IDS, type GalleryId } from "../../core/gallery";
import { decodeLayout } from "../../core/share";
import type { Capabilities, HudLayout } from "../../core/types";
import { TemplateThumb } from "../TemplateThumb";

const COLUMNS = 4;

const Card: FC<{ id: GalleryId; capabilities: Capabilities; locale: string; slot: React.RefObject<HTMLDivElement | null>; size: { width: number; height: number }; onPick: () => void }> = ({ id, capabilities, locale, slot, size, onPick }) => {
  const { t } = useI18n();
  return (
    <DialogButton onClick={onPick} aria-label={t(`hud2.design.${id}`)}
      style={{ flex: "1 1 0", minWidth: 0, width: "auto", height: "auto", minHeight: 0, padding: theme.space.sm, boxSizing: "border-box", display: "flex", flexDirection: "column", alignItems: "stretch",
        gap: theme.space.sm, textAlign: "left", borderRadius: theme.ev.radiusMd, background: theme.ev.surfaceRaised }}>
      <div ref={slot} style={{ flex: "1 1 0", minHeight: 0, minWidth: 0, display: "flex", alignItems: "center", justifyContent: "center" }}>
        {size.width > 0 && size.height > 0 && <TemplateThumb layout={GALLERY[id]} width={size.width} height={size.height} capabilities={capabilities} locale={locale} padding={theme.space.sm} maxScale={2} boost={4} boostWide={false} />}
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

/** Opens over the editor to import a pasted code: a preview of what it holds, or the reason it cannot be read. Focus lands on the field; B closes only this. */
export const ImportSheet: FC<{ capabilities: Capabilities; onApply: (layout: HudLayout) => void; onBack: () => void }> = ({ capabilities, onApply, onBack }) => {
  const { t, lang } = useI18n();
  const [text, setText] = useState("");
  const result = useMemo(() => (text.trim() ? decodeLayout(text, "import") : null), [text]);
  return (
    <Sheet title={t("hud2.editor.share.paste")} onClose={onBack} width={460}>
      <span style={{ fontSize: theme.ev.fontCaption, color: theme.ev.textMuted }}>{t("hud2.editor.share.pasteHint")}</span>
      <div style={{ borderRadius: theme.ev.radiusMd, background: theme.ev.surfaceRaised, border: `1px solid ${theme.ev.hairline}`, overflow: "hidden", fontSize: theme.ev.fontBody }}>
        <TextField value={text} placeholder="PDCHUD1:" aria-label={t("hud2.editor.share.field")} onChange={(event) => setText(event.target.value)} />
      </div>
      {result && !result.ok && <span role="alert" style={{ fontSize: theme.ev.fontBody, color: theme.color.warn, lineHeight: 1.35 }}>{t(`hud2.editor.share.error.${result.reason}`)}</span>}
      {result?.ok && (
        <div style={{ display: "flex", flexDirection: "column", gap: theme.space.xs }}>
          <span className="pdc-ed-label" style={theme.ev.sectionLabel}>{t("hud2.editor.share.preview")}</span>
          <TemplateThumb layout={result.layout} width={Math.min(420, 460 - theme.space.lg * 2)} height={120} capabilities={capabilities} locale={lang} />
          <span style={{ fontSize: theme.ev.fontCaption, color: theme.ev.textMuted }}>{t("hud2.editor.share.applyDesc")}</span>
        </div>
      )}
      <SheetActions>
        <ActionButton label={t("hud2.editor.cancel")} icon={<LuX />} grow onPress={onBack} />
        <ActionButton label={t("hud2.editor.share.apply")} icon={<LuReplace />} tone="danger" grow disabled={!result?.ok} onPress={() => { if (result?.ok) onApply(result.layout); }} />
      </SheetActions>
    </Sheet>
  );
};
