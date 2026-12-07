import { createContext, useContext } from "react";

import { theme } from "../../theme";

export type EditorMetrics = typeof theme.editor.compact | typeof theme.editor.wide;

/** Sizes of the frame the controls sit in: the compact ones outside a full-screen frame, so the modal editors keep their look. */
export const EditorMetricsContext = createContext<EditorMetrics>(theme.editor.compact);
export const useEditorMetrics = () => useContext(EditorMetricsContext);
