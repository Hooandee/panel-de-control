import { FC, useEffect, useMemo, useState } from "react";

import type { AccessorySceneMeta } from "../api";
import { useI18n } from "../i18n";
import type { Block } from "./ComposerEditor";
import { MyCreations } from "./MyCreations";
import { DecodedFrames } from "./pixelFrames";
import { PixelPreview } from "./PixelPreview";
import { loadPreview, setGalleryCategory, useSceneDraft } from "./useAccessories";
import { AccessoryGallery, AccessoryTile, TileRows } from "./tiles";

const TILE_PITCH = 1.75;

const SceneTile: FC<{ scene: AccessorySceneMeta; selected: boolean; onPanel: boolean; onPick: () => void }> = ({ scene, selected, onPanel, onPick }) => {
  const { t } = useI18n();
  const [decoded, setDecoded] = useState<DecodedFrames | null>(null);
  useEffect(() => {
    let live = true;
    void loadPreview(scene.id).then((value) => { if (live) setDecoded(value); });
    return () => { live = false; };
  }, [scene.id]);
  return (
    <AccessoryTile label={t(scene.labelKey)} okLabel={t("accessories.action.preview")} selected={selected} onPanel={onPanel} onChoose={onPick}>
      {(focused) => <PixelPreview decoded={decoded} pitch={TILE_PITCH} animate={focused} label={t(scene.labelKey)} />}
    </AccessoryTile>
  );
};

export const SceneGallery: FC<{
  catalog: AccessorySceneMeta[];
  selectedScene: string;
  panelScene: string;
  selectedDrawing: string | null;
  panelDrawing: string | null;
  layout: Block[];
  onPick: (sceneId: string, options?: Record<string, unknown>) => void;
  onSend: (sceneId: string, options: Record<string, unknown>) => void;
  children?: React.ReactNode;
}> = ({ catalog, selectedScene, panelScene, selectedDrawing, panelDrawing, layout, onPick, onSend, children }) => {
  const { t } = useI18n();
  const categories = useMemo(() => Array.from(new Set(catalog.map((scene) => scene.category))), [catalog]);
  const remembered = useSceneDraft().category;
  const category = remembered ?? catalog.find((scene) => scene.id === selectedScene)?.category ?? categories[0];
  const setCategory = setGalleryCategory;
  const active = categories.includes(category) ? category : categories[0];
  const shown = catalog.filter((scene) => scene.category === active);
  return (
    <AccessoryGallery categories={categories.map((id) => ({ id, label: t(`accessories.category.${id}`) }))}
      active={active} onPick={setCategory}>
      {active === "custom" ? (
        <MyCreations selectedDrawing={selectedDrawing} panelDrawing={panelDrawing} composing={selectedScene === "composed"}
          composedOnPanel={panelScene === "composed"} layout={layout}
          onPick={(id) => onPick("custom", { drawing: id })}
          onSend={onSend} />
      ) : (
        <TileRows>
          {shown.map((scene) => (
            <SceneTile key={scene.id} scene={scene} selected={scene.id === selectedScene} onPanel={scene.id === panelScene}
              onPick={() => onPick(scene.id)} />
          ))}
        </TileRows>
      )}
      {children}
    </AccessoryGallery>
  );
};
