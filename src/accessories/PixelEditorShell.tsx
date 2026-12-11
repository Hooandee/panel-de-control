import { ComponentProps, FC } from "react";

import { EditorShell } from "../components/editor";
import { useI18n } from "../i18n";
import { PANEL_H, PANEL_W } from "./pixelFrames";

const FIT = { width: PANEL_W, height: PANEL_H, min: 3, max: 14 };

/** The shared editor shell set up for the JSAUX Pixel matrix: its 64×54 stage, caption and Back label. */
export const PixelEditorShell: FC<Omit<ComponentProps<typeof EditorShell>, "fit" | "subtitle" | "backLabel">> = (props) => {
  const { t } = useI18n();
  return <EditorShell {...props} fit={FIT} subtitle="JSAUX PIXEL" backLabel={t("accessories.editor.back")} />;
};
