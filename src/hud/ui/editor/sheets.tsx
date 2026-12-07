import { DialogButton, Focusable, TextField } from "@decky/ui";
import { FC, useMemo, useState } from "react";

import { iconChipStyle } from "../../../components/chipStyle";
import { Chip, ChipRow } from "../../../components/editor";
import { useI18n } from "../../../i18n";
import { theme } from "../../../theme";
import { GALLERY, GALLERY_IDS, type GalleryId } from "../../core/gallery";
import { SCENES } from "../../core/palettes";
import { decodeLayout } from "../../core/share";
import type { Capabilities, HudLayout } from "../../core/types";
import { HudPreview } from "../HudPreview";

const Panel: FC<{ width: number; height: number; title: string; children: React.ReactNode }> = ({ width, height, title, children }) => (
  <div style={{ ...theme.card, boxSizing: "border-box", width, height, padding: theme.space.md, display: "flex", flexDirection: "column", gap: theme.space.md, overflow: "hidden" }}>
    <div style={{ fontSize: 16, fontWeight: 800, color: theme.color.textPrimary }}>{title}</div>
    {children}
  </div>
);

/** Shown over the stage when a design starts or starts over: the six templates, live, and a blank one. */
export const StartSheet: FC<{ width: number; height: number; aspect: number; capabilities: Capabilities; onPick: (id: GalleryId | null) => void }> = ({ width, height, aspect, capabilities, onPick }) => {
  const { t, lang } = useI18n();
  const columns = 4;
  const gap = theme.space.sm;
  const tile = Math.floor((width - theme.space.md * 2 - gap * (columns - 1)) / columns);
  const previewHeight = Math.floor((tile - 2) / aspect);
  return (
    <Panel width={width} height={height} title={t("hud2.editor.start.title")}>
      <Focusable flow-children="column" style={{ display: "flex", flexDirection: "column", justifyContent: "center", gap, flex: 1, minHeight: 0 }}>
        {[GALLERY_IDS.slice(0, columns), [...GALLERY_IDS.slice(columns), null] as (GalleryId | null)[]].map((row, r) => (
          <ChipRow key={r}>
            {row.map((id) => (
              <DialogButton key={id ?? "blank"} onClick={() => onPick(id)} aria-label={id ? t(`hud2.design.${id}`) : t("hud2.editor.start.blank")}
                style={{ ...iconChipStyle(false), width: tile, minWidth: 0, height: "auto", padding: 0, overflow: "hidden", gap: 0, alignItems: "stretch", flex: "0 0 auto" }}>
                {id ? (
                  <HudPreview layout={GALLERY[id]} capabilities={capabilities} locale={lang} height={previewHeight} />
                ) : (
                  <div style={{ height: previewHeight, background: SCENES.dark, display: "flex", alignItems: "center", justifyContent: "center", color: theme.color.textMuted, fontSize: 24 }}>+</div>
                )}
                <span style={{ padding: `${theme.space.xs}px 0`, fontSize: theme.font.body, fontWeight: 700 }}>{id ? t(`hud2.design.${id}`) : t("hud2.editor.start.blank")}</span>
              </DialogButton>
            ))}
          </ChipRow>
        ))}
      </Focusable>
      <span style={{ fontSize: theme.font.caption, color: theme.color.textMuted }}>{t("hud2.editor.start.hint")}</span>
    </Panel>
  );
};

/** Shown over the stage to import a pasted code: a preview of what it holds, or the reason it cannot be read. */
export const ImportSheet: FC<{ width: number; height: number; aspect: number; capabilities: Capabilities; onApply: (layout: HudLayout) => void; onBack: () => void }> = ({ width, height, aspect, capabilities, onApply, onBack }) => {
  const { t, lang } = useI18n();
  const [text, setText] = useState("");
  const result = useMemo(() => (text.trim() ? decodeLayout(text, "import") : null), [text]);
  const previewHeight = Math.min(Math.floor(height * 0.5), 220);
  const previewWidth = Math.floor(previewHeight * aspect);
  return (
    <Panel width={width} height={height} title={t("hud2.editor.share.paste")}>
      <div style={{ display: "flex", flexDirection: "column", gap: theme.space.sm }}>
        <span style={{ fontSize: theme.font.caption, color: theme.color.textMuted }}>{t("hud2.editor.share.pasteHint")}</span>
        <TextField value={text} aria-label={t("hud2.editor.share.field")} onChange={(event) => setText(event.target.value)} />
        {result && !result.ok && <span role="alert" style={{ fontSize: theme.font.body, color: theme.color.warn }}>{t(`hud2.editor.share.error.${result.reason}`)}</span>}
      </div>
      {result?.ok && (
        <div style={{ display: "flex", flexDirection: "column", gap: theme.space.xs }}>
          <span style={theme.sectionLabel}>{t("hud2.editor.share.preview")}</span>
          <div style={{ width: previewWidth }}><HudPreview layout={result.layout} capabilities={capabilities} locale={lang} height={previewHeight} /></div>
          <span style={{ fontSize: theme.font.caption, color: theme.color.textMuted }}>{t("hud2.editor.share.applyDesc")}</span>
        </div>
      )}
      <ChipRow>
        <Chip active={false} label={t("hud2.editor.share.back")} onPick={onBack} />
        <Chip active={!!result?.ok} label={t("hud2.editor.share.apply")} onPick={() => { if (result?.ok) onApply(result.layout); }} />
      </ChipRow>
    </Panel>
  );
};
