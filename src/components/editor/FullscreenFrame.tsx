import { DialogButton, Focusable } from "@decky/ui";
import { FC, ReactNode, useRef } from "react";
import { LuChevronLeft } from "react-icons/lu";

import { theme } from "../../theme";
import { useEditorControls } from "./EditorContext";
import { IconButton, HintBar, type PadHint } from "./parts";
import { QuietRowsContext } from "./ListRow";
import { EditorMetricsContext } from "./metrics";
import { Toast } from "./Toast";
import { useElementSize } from "./useElementSize";
import { useFitBox } from "./useFitBox";

interface Props {
  /** Aspect (width over height) of the stage: it takes the largest box of this shape that fits. */
  aspect: number;
  backLabel: string;
  onBack: () => void;
  /** Between the back button and the actions: the design's name. */
  title: ReactNode;
  /** Icon buttons at the right of the top bar (undo, redo). */
  actions?: ReactNode;
  primary: { label: string; icon: ReactNode; onPress: () => void; busy?: boolean };
  stage: (box: { width: number; height: number }) => ReactNode;
  /** One fixed-height strip under the stage. */
  stageFooter?: ReactNode;
  /** Pinned above the inspector's scrolling body (the tabs). */
  inspectorHeader?: ReactNode;
  inspector: ReactNode;
  hints: PadHint[];
  toast?: string | null;
  /** Sheets: drawn over everything, while what is behind goes out of the focus order. */
  children?: ReactNode;
  onFocusZone?: (zone: "stage" | "inspector" | "top") => void;
}

/**
 * The frame of a truly full-screen editor: a top bar (back, name, actions, the one primary action),
 * the stage taking all the room left with the inspector beside it, and a one-line hint bar.
 * Every bar has a fixed height, so nothing moves when the content or the hints change.
 */
export const FullscreenFrame: FC<Props> = ({ aspect, backLabel, onBack, title, actions, primary, stage, stageFooter, inspectorHeader, inspector, hints, toast, children, onFocusZone }) => {
  const root = useRef<HTMLDivElement>(null);
  const area = useRef<HTMLDivElement>(null);
  const { width } = useElementSize(root);
  const m = width >= theme.editor.wideFrom ? theme.editor.wide : theme.editor.compact;
  const { sheetOpen } = useEditorControls();
  const box = useFitBox(area, aspect);
  const zone = (name: "stage" | "inspector" | "top") => () => onFocusZone?.(name);
  return (
    <EditorMetricsContext.Provider value={m}>
      <div ref={root} style={{ position: "absolute", inset: 0, display: "flex", flexDirection: "column", background: theme.color.surface, color: theme.color.textPrimary, overflow: "hidden" }}>
        <div {...(sheetOpen ? { inert: true } : {})} style={{ display: "flex", flexDirection: "column", flex: "1 1 0", minHeight: 0 }}>
          <Focusable flow-children="row" onFocus={zone("top")}
            style={{ display: "flex", alignItems: "center", gap: theme.space.sm, height: m.topBar, flex: "0 0 auto", boxSizing: "border-box", padding: `0 ${theme.space.md}px`,
              background: theme.color.surfaceRaised, boxShadow: `inset 0 -1px 0 ${theme.color.hairline}` }}>
            <IconButton quiet label={backLabel} onPress={onBack}><LuChevronLeft /></IconButton>
            <div style={{ flex: "1 1 0", minWidth: 0, display: "flex", alignItems: "center" }}>{title}</div>
            {actions}
            <DialogButton onClick={() => { if (!primary.busy) primary.onPress(); }} aria-disabled={primary.busy}
              style={{ width: "auto", minWidth: 0, flex: "0 0 auto", height: m.iconH, padding: `0 ${theme.space.lg}px`, display: "flex", alignItems: "center", gap: theme.space.sm,
                fontSize: m.body, fontWeight: 800, whiteSpace: "nowrap", background: theme.color.accent, color: theme.color.onAccent, opacity: primary.busy ? 0.6 : 1 }}>
              <span style={{ display: "flex" }}>{primary.icon}</span>
              {primary.label}
            </DialogButton>
          </Focusable>

          <Focusable flow-children="row" style={{ display: "flex", gap: theme.space.md, flex: "1 1 0", minHeight: 0, padding: theme.space.md, boxSizing: "border-box" }}>
            <Focusable flow-children="column" onFocus={zone("stage")} style={{ display: "flex", flexDirection: "column", gap: theme.space.sm, flex: "1 1 0", minWidth: 0, minHeight: 0 }}>
              <div ref={area} style={{ flex: "1 1 0", minHeight: 0, minWidth: 0, display: "flex", alignItems: "center", justifyContent: "center" }}>
                {stage(box)}
              </div>
              {stageFooter && <div style={{ flex: "0 0 auto", height: m.stageFooter }}>{stageFooter}</div>}
            </Focusable>
            <Focusable flow-children="column" onFocus={zone("inspector")}
              style={{ display: "flex", flexDirection: "column", gap: theme.space.md, width: m.inspector, flex: "0 0 auto", minHeight: 0 }}>
              {inspectorHeader}
              <Focusable flow-children="column" data-inspector-body
                style={{ display: "flex", flexDirection: "column", gap: theme.space.md, flex: "1 1 0", minHeight: 0, overflowY: "auto", overflowX: "hidden",
                  boxSizing: "border-box", padding: `0 ${theme.space.xs}px ${theme.space.xs}px 0`, scrollPaddingBlock: theme.space.md }}>
                <QuietRowsContext.Provider value>{inspector}</QuietRowsContext.Provider>
              </Focusable>
            </Focusable>
          </Focusable>
          <HintBar items={hints} />
        </div>
        <Toast text={toast ?? null} />
        {children}
      </div>
    </EditorMetricsContext.Provider>
  );
};
