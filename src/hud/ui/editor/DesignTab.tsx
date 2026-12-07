import { TextField } from "@decky/ui";
import { FC, useState } from "react";
import { LuClipboardPaste, LuCopy, LuLayoutTemplate } from "react-icons/lu";

import { Chip, ChipRow, InspectorGroup, Segmented, Stepper } from "../../../components/editor";
import { useI18n } from "../../../i18n";
import { theme } from "../../../theme";
import { GALLERY_IDS } from "../../core/gallery";
import { TEMPLATE_PALETTES, type SceneId } from "../../core/palettes";
import { encodeLayout } from "../../core/share";
import type { HudLayout } from "../../core/types";
import { Dots, Tile, TileGrid } from "./tiles";

export type SceneChoice = SceneId | "game";

export const DesignTab: FC<{
  layout: HudLayout;
  rateHz: number;
  scene: SceneChoice;
  gameArt: boolean;
  onName: (name: string) => void;
  onMode: (mode: HudLayout["mode"]) => void;
  onTemplate: (id: (typeof GALLERY_IDS)[number]) => void;
  onScale: (factor: number) => void;
  onRate: (rateHz: number) => void;
  onScene: (scene: SceneChoice) => void;
  onRestart: () => void;
  onImport: () => void;
}> = ({ layout, rateHz, scene, gameArt, onName, onMode, onTemplate, onScale, onRate, onScene, onRestart, onImport }) => {
  const { t } = useI18n();
  const [code, setCode] = useState<string | null>(null);
  const [copied, setCopied] = useState(false);

  const copy = async () => {
    const text = encodeLayout(layout);
    try {
      if (!navigator.clipboard?.writeText) throw new Error("no clipboard");
      await navigator.clipboard.writeText(text);
      setCopied(true);
      setCode(null);
    } catch {
      // Steam's browser may refuse the clipboard: the code is shown to be selected by hand.
      setCopied(false);
      setCode(text);
    }
  };

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: theme.space.lg }}>
      <InspectorGroup label={t("hud2.editor.design.name")}>
        <TextField value={layout.name} onChange={(event) => onName(event.target.value.slice(0, 40))} />
      </InspectorGroup>

      <InspectorGroup label={t("hud2.editor.design.mode")}>
        <Segmented value={layout.mode} onChange={onMode} options={[{ value: "stack", label: t("hud2.editor.mode.stack") }, { value: "free", label: t("hud2.editor.mode.free") }]} />
        <span style={{ fontSize: theme.font.caption, color: theme.color.textMuted }}>{t(`hud2.editor.mode.${layout.mode}Hint`)}</span>
      </InspectorGroup>

      <InspectorGroup label={t("hud2.editor.design.restyle")}>
        <span style={{ fontSize: theme.font.caption, color: theme.color.textMuted, lineHeight: 1.35 }}>{t("hud2.editor.design.restyleDesc")}</span>
        <TileGrid columns={2}>
          {GALLERY_IDS.map((id) => (
            <Tile key={id} label={t(`hud2.design.${id}`)} onPick={() => onTemplate(id)}><Dots colors={TEMPLATE_PALETTES[id]} /></Tile>
          ))}
        </TileGrid>
        <Chip active={false} label={t("hud2.editor.design.restart")} icon={<LuLayoutTemplate />} onPick={onRestart} />
      </InspectorGroup>

      <InspectorGroup label={t("hud2.editor.design.scale")}>
        <ChipRow>
          <Chip active={false} label={t("hud2.editor.design.scaleLess")} onPick={() => onScale(1 / 1.1)} />
          <Chip active={false} label={t("hud2.editor.design.scaleMore")} onPick={() => onScale(1.1)} />
        </ChipRow>
      </InspectorGroup>

      <InspectorGroup label={t("hud2.editor.design.rate")}>
        <Stepper value={rateHz} min={1} max={4} step={1} label={t("hud2.editor.design.rate")} format={(value) => t("hud2.editor.design.rateValue", { n: value })}
          decrementLabel={`${t("hud2.editor.design.rate")}: ${t("hud2.editor.piece.less")}`} incrementLabel={`${t("hud2.editor.design.rate")}: ${t("hud2.editor.piece.more")}`} onChange={onRate} />
      </InspectorGroup>

      <InspectorGroup label={t("hud2.editor.scene.label")}>
        <Segmented<SceneChoice> value={scene} onChange={onScene}
          options={[
            { value: "bright", label: t("hud2.editor.scene.bright") }, { value: "dark", label: t("hud2.editor.scene.dark") },
            ...(gameArt ? [{ value: "game" as const, label: t("hud2.editor.scene.game") }] : []),
          ]} />
      </InspectorGroup>

      <InspectorGroup label={t("hud2.editor.share.title")}>
        <ChipRow>
          <Chip active={false} label={t("hud2.editor.share.copy")} icon={<LuCopy />} onPick={() => void copy()} />
          <Chip active={false} label={t("hud2.editor.share.paste")} icon={<LuClipboardPaste />} onPick={onImport} />
        </ChipRow>
        {copied && <span role="status" style={{ fontSize: theme.font.caption, color: theme.color.ok }}>{t("hud2.editor.share.copied")}</span>}
        {code && (
          <>
            <span style={{ fontSize: theme.font.caption, color: theme.color.textMuted }}>{t("hud2.editor.share.manual")}</span>
            <TextField value={code} aria-label={t("hud2.editor.share.field")} onChange={() => undefined} onFocus={(event) => (event.target as HTMLInputElement).select?.()} />
          </>
        )}
      </InspectorGroup>
    </div>
  );
};
