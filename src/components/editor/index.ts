// Editor kit: the chrome and inspector controls shared by the full-screen editors.
export { confirmDestructive, type DestructiveCopy } from "./confirmDestructive";
export { EditorContext, useEditorControls, type EditorControls } from "./EditorContext";
export { EditorShell } from "./EditorShell";
export { closeFullscreenEditor, openFullscreenEditor, type FullscreenEditorOptions } from "./fullscreenEditor";
export { Chip, ChipRow, Collapsible, IconButton, InspectorGroup, PadLegend, ToggleChip, type PadHint } from "./parts";
export { ColorPicker } from "./ColorPicker";
export { hexToHsv, hsvToHex, type Hsv } from "./colorMath";
export { Segmented, type SegmentedOption } from "./Segmented";
export { Stepper, stepValue } from "./Stepper";
export { Swatches, type SwatchOption } from "./Swatches";
export { useEditHistory, type EditHistory } from "./useEditHistory";
export { useFitPitch, type FitSpec } from "./useFitPitch";
export { useLive } from "./useLive";
