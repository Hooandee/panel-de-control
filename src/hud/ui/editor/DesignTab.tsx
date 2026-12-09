import { TextField } from "@decky/ui";
import { FC, useState } from "react";
import { LuClipboardPaste, LuCopy, LuLayoutTemplate, LuMinus, LuPlus } from "react-icons/lu";

import { ChoiceRows, InspectorGroup, ListRow, MenuRow, RowList, Stepper } from "../../../components/editor";
import { useI18n } from "../../../i18n";
import { theme } from "../../../theme";
import { GALLERY_IDS } from "../../core/gallery";
import { DEFAULT_GAP } from "../../core/limits";
import { encodeLayout } from "../../core/share";
import type { Capabilities, HudLayout } from "../../core/types";
import { BgThumb, bgName } from "./BackgroundSheet";
import type { Resolved } from "./previewBackground";
import { Lead } from "./tiles";

export const DesignTab: FC<{
  layout: HudLayout;
  capabilities: Capabilities;
  rateHz: number;
  background: Resolved;
  onMode: (mode: HudLayout["mode"]) => void;
  onTemplate: (id: (typeof GALLERY_IDS)[number]) => void;
  onScale: (factor: number) => void;
  onGap: (gap: number) => void;
  onRate: (rateHz: number) => void;
  onPickBackground: () => void;
  onRestart: () => void;
  onImport: () => void;
  onCopied: () => void;
}> = ({ layout, rateHz, background, onMode, onTemplate, onScale, onGap, onRate, onPickBackground, onRestart, onImport, onCopied }) => {
  const { t, lang } = useI18n();
  const [code, setCode] = useState<string | null>(null);

  const copy = async () => {
    const text = encodeLayout(layout);
    try {
      if (!navigator.clipboard?.writeText) throw new Error("no clipboard");
      await navigator.clipboard.writeText(text);
      setCode(null);
      onCopied();
    } catch {
      // Steam's browser may refuse the clipboard: the code is shown to be selected by hand.
      setCode(text);
    }
  };
  const hint = (text: string) => <span style={{ fontSize: theme.ev.fontCaption, color: theme.ev.textMuted, lineHeight: 1.35 }}>{text}</span>;

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: theme.space.lg }}>
      <InspectorGroup label={t("hud2.editor.design.mode")}>
        <ChoiceRows<HudLayout["mode"]> value={layout.mode} onChange={onMode} options={[{ value: "stack", label: t("hud2.editor.mode.stack") }, { value: "free", label: t("hud2.editor.mode.free") }]} />
      </InspectorGroup>

      <RowList>
        <MenuRow label={t("hud2.editor.design.restyle")} onPick={onTemplate} options={GALLERY_IDS.map((id) => ({ value: id, label: t(`hud2.design.${id}`) }))} />
        <ListRow label={t("hud2.editor.design.restart")} leading={<Lead><LuLayoutTemplate /></Lead>} onPick={onRestart} />
      </RowList>

      <InspectorGroup label={t("hud2.editor.design.scale")}>
        <RowList>
          <ListRow label={t("hud2.editor.design.scaleLess")} leading={<LuMinus />} onPick={() => onScale(1 / 1.1)} />
          <ListRow label={t("hud2.editor.design.scaleMore")} leading={<LuPlus />} onPick={() => onScale(1.1)} />
        </RowList>
      </InspectorGroup>

      {layout.mode === "stack" && (
        <InspectorGroup label={t("hud2.editor.design.gap")}>
          <Stepper value={layout.gap ?? DEFAULT_GAP} min={0} max={4} step={0.2} label={t("hud2.editor.design.gap")}
            format={(value) => (value === 0 ? t("hud2.editor.design.gapNone") : value.toLocaleString(lang, { minimumFractionDigits: 1, maximumFractionDigits: 1 }))}
            decrementLabel={`${t("hud2.editor.design.gap")}: ${t("hud2.editor.piece.less")}`} incrementLabel={`${t("hud2.editor.design.gap")}: ${t("hud2.editor.piece.more")}`} onChange={onGap} />
        </InspectorGroup>
      )}

      <InspectorGroup label={t("hud2.editor.design.rate")}>
        <Stepper value={rateHz} min={1} max={4} step={1} label={t("hud2.editor.design.rate")} format={(value) => t("hud2.editor.design.rateValue", { n: value })}
          decrementLabel={`${t("hud2.editor.design.rate")}: ${t("hud2.editor.piece.less")}`} incrementLabel={`${t("hud2.editor.design.rate")}: ${t("hud2.editor.piece.more")}`} onChange={onRate} />
      </InspectorGroup>

      <InspectorGroup label={t("hud2.editor.scene.label")}>
        <RowList>
          <ListRow label={bgName(background, t)} note={t("hud2.editor.bg.pick")} leading={<BgThumb source={background} width={44} height={26} />} onPick={onPickBackground} />
        </RowList>
      </InspectorGroup>

      <InspectorGroup label={t("hud2.editor.share.title")}>
        <RowList>
          <ListRow label={t("hud2.editor.share.copy")} leading={<LuCopy />} onPick={() => void copy()} />
          <ListRow label={t("hud2.editor.share.paste")} leading={<LuClipboardPaste />} onPick={onImport} />
        </RowList>
        {code && (
          <>
            {hint(t("hud2.editor.share.manual"))}
            <TextField value={code} aria-label={t("hud2.editor.share.field")} onChange={() => undefined} onFocus={(event) => (event.target as HTMLInputElement).select?.()} />
          </>
        )}
      </InspectorGroup>
    </div>
  );
};
