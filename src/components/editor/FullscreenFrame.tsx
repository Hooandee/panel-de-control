import { Focusable } from "@decky/ui";
import { FC, ReactNode, RefObject, useLayoutEffect, useRef, useState } from "react";

import { theme } from "../../theme";
import { useEditorControls } from "./EditorContext";
import { HintBar, type PadHint } from "./parts";
import { EditorMetricsContext, editorMetrics, scaleStyle } from "./metrics";
import { Toast } from "./Toast";
import { useElementSize } from "./useElementSize";
import { useFitBox } from "./useFitBox";

interface Props {
  /** Aspect (width over height) of the stage: it takes the largest box of this shape that fits. */
  aspect: number;
  /** The header's only content: the design's name. Leaving, undo and saving live in the footer, as the gamepad has them. */
  title: ReactNode;
  /** Controls at the header's right end: the view of the stage (zoom, the inspector beside it). */
  titleTrailing?: ReactNode;
  stage: (box: { width: number; height: number }) => ReactNode;
  /** One fixed-height strip under the stage: what is selected, nothing to press. */
  stageFooter?: ReactNode;
  /** Pinned above the inspector's scrolling body (the tabs). */
  inspectorHeader?: ReactNode;
  inspector: ReactNode;
  /** The stage takes the whole width, as when editing with the fingers alone. */
  inspectorHidden?: boolean;
  /** The footer: gamepad buttons with what they do; the ones with `onPress` are also pressed by touch or mouse. */
  hints: PadHint[];
  /** Left end of the footer (sample or live data). */
  status?: ReactNode;
  toast?: string | null;
  /** Sheets: drawn over everything, while what is behind goes out of the focus order. */
  children?: ReactNode;
  onFocusZone?: (zone: "stage" | "inspector" | "top") => void;
}

/** The buttons Steam's own footer names from the focused control's action descriptions. */
const STEAM_FOOTER_GLYPHS = new Set(["A", "B", "X", "Y", "≡"]);

/**
 * Without a theme Steam keeps its header and footer around a full-screen modal, so the editor stops short of the
 * window's bottom. Then Steam's footer is the legend, and only what it cannot name (the triggers) stays in the frame.
 */
function useSteamFooter(root: RefObject<HTMLDivElement | null>, height: number): boolean {
  const [shown, setShown] = useState(false);
  useLayoutEffect(() => {
    const element = root.current;
    const win = element?.ownerDocument.defaultView;
    if (!element || !win || !height) return;
    setShown(win.innerHeight - element.getBoundingClientRect().bottom > 8);
  }, [root, height]);
  return shown;
}

/**
 * The frame of a truly full-screen editor: a header with the name, the stage taking all the room left with the
 * inspector beside it, and a footer of gamepad actions. Every bar has a fixed height, so nothing moves when the
 * content or the hints change; margins and heights come from the theme (`theme.ev.frame`).
 */
export const FullscreenFrame: FC<Props> = ({ aspect, title, titleTrailing, stage, stageFooter, inspectorHeader, inspector, inspectorHidden, hints, status, toast, children, onFocusZone }) => {
  const root = useRef<HTMLDivElement>(null);
  const area = useRef<HTMLDivElement>(null);
  const { width, height } = useElementSize(root);
  const steamFooter = useSteamFooter(root, height);
  const m = editorMetrics(width);
  const f = theme.ev.frame(m);
  const { sheetOpen } = useEditorControls();
  const box = useFitBox(area, aspect);
  const zone = (name: "stage" | "inspector" | "top") => () => onFocusZone?.(name);
  // Folding the side panel: it slides out over the stage while the stage grows from its old box to its new one. Only
  // transforms move, so the HUD is laid out once, not on every frame of the slide.
  const panel = useRef<HTMLDivElement>(null);
  const stageWrap = useRef<HTMLDivElement>(null);
  const lastStage = useRef<{ left: number; top: number; width: number } | null>(null);
  const foldedAt = useRef(-Infinity);
  const [leaving, setLeaving] = useState(false);
  const firstFold = useRef(true);
  useLayoutEffect(() => {
    if (firstFold.current) { firstFold.current = false; return undefined; }
    foldedAt.current = performance.now();
    const node = panel.current;
    if (!inspectorHidden) {
      node?.animate?.([{ transform: "translateX(24px)", opacity: 0 }, { transform: "none", opacity: 1 }], { duration: theme.editor.fold.ms, easing: theme.editor.fold.ease });
      return undefined;
    }
    setLeaving(true);
    const win = root.current?.ownerDocument.defaultView ?? window;
    const timer = win.setTimeout(() => setLeaving(false), theme.editor.fold.ms);
    return () => win.clearTimeout(timer);
  }, [inspectorHidden]);
  useLayoutEffect(() => {
    if (leaving) panel.current?.animate?.([{ transform: "none", opacity: 1 }, { transform: "translateX(24px)", opacity: 0 }], { duration: theme.editor.fold.ms, easing: theme.editor.fold.ease, fill: "forwards" });
  }, [leaving]);
  useLayoutEffect(() => {
    const node = stageWrap.current;
    if (!node) return;
    // Measure layout independently of the transform from a fold already in progress.
    const now = { left: node.offsetLeft, top: node.offsetTop, width: node.offsetWidth };
    const was = lastStage.current;
    lastStage.current = now;
    if (!was?.width || !now.width || performance.now() - foldedAt.current > 600 || (was.width === now.width && was.left === now.left)) return;
    node.animate?.([
      { transformOrigin: "0 0", transform: `translate(${was.left - now.left}px, ${was.top - now.top}px) scale(${was.width / now.width})` },
      { transformOrigin: "0 0", transform: "none" },
    ], { duration: theme.editor.fold.ms, easing: theme.editor.fold.ease });
  });
  // Steam scrolls only as far as the focused control, so a title or label above the first one stays hidden: when
  // everything from the top to the focus fits, the body shows it all from the top.
  const revealTop = (event: { currentTarget: EventTarget; target: EventTarget }) => {
    const body = event.currentTarget as HTMLElement;
    const target = event.target as HTMLElement;
    if (target === body) return;
    const reach = target.getBoundingClientRect().bottom - body.getBoundingClientRect().top + body.scrollTop;
    if (reach > body.clientHeight) return;
    const view = body.ownerDocument.defaultView ?? window;
    view.requestAnimationFrame(() => { body.scrollTop = 0; });
  };
  // Header and footer lines stop at the margins, as the theme's own pages draw them.
  const rule = (edge: "top" | "bottom") => <div aria-hidden style={{ position: "absolute", left: f.gutter, right: f.gutter, [edge]: 0, height: 1, background: theme.ev.hairline }} />;
  return (
    <EditorMetricsContext.Provider value={m}>
      <div ref={root} style={{ ...scaleStyle(m), position: "absolute", inset: 0, display: "flex", flexDirection: "column", background: theme.ev.surface, color: theme.ev.text, overflow: "hidden" }}>
        <div {...(sheetOpen ? { inert: true } : {})} style={{ display: "flex", flexDirection: "column", flex: "1 1 0", minHeight: 0 }}>
          <Focusable flow-children="row" onFocus={zone("top")}
            style={{ position: "relative", display: "flex", alignItems: "center", height: f.topBar, flex: "0 0 auto", boxSizing: "border-box", padding: `0 ${f.gutter}` }}>
            <div style={{ flex: "1 1 0", minWidth: 0, display: "flex", alignItems: "center" }}>{title}</div>
            {titleTrailing && <div style={{ flex: "0 0 auto", display: "flex", alignItems: "center", gap: theme.space.sm }}>{titleTrailing}</div>}
            {rule("bottom")}
          </Focusable>

          <Focusable flow-children="row" style={{ position: "relative", display: "flex", flex: "1 1 0", minHeight: 0, padding: `${theme.space.md}px ${f.gutter}`, gap: f.gutter, boxSizing: "border-box" }}>
            <Focusable flow-children="column" onFocus={zone("stage")} style={{ display: "flex", flexDirection: "column", gap: theme.space.sm, flex: "1 1 0", minWidth: 0, minHeight: 0 }}>
              <div ref={area} style={{ flex: "1 1 0", minHeight: 0, minWidth: 0, display: "flex", alignItems: "center", justifyContent: "center" }}>
                <div ref={stageWrap} style={{ display: "flex" }}>{stage(box)}</div>
              </div>
              {steamFooter ? (
                <HintBar items={hints.filter((hint) => !STEAM_FOOTER_GLYPHS.has(hint.glyph))} height={m.stageFooter} gutter={0}
                  status={<>{stageFooter}{status && <span style={{ marginLeft: theme.space.lg }}>{status}</span>}</>} />
              ) : stageFooter && <div style={{ flex: "0 0 auto", height: m.stageFooter }}>{stageFooter}</div>}
            </Focusable>
            {(!inspectorHidden || leaving) && <Focusable ref={panel} flow-children="column" onFocus={zone("inspector")} {...(inspectorHidden ? { inert: true, "aria-hidden": true } : {})}
              style={{ display: "flex", flexDirection: "column", gap: theme.space.md, width: f.inspector, maxWidth: "45%", flex: "0 0 auto", minHeight: 0,
                ...(inspectorHidden ? { position: "absolute", right: f.gutter, top: theme.space.md, bottom: theme.space.md, pointerEvents: "none" } : {}) }}>
              {inspectorHeader}
              <Focusable flow-children="column" data-inspector-body onFocus={revealTop}
                style={{ display: "flex", flexDirection: "column", gap: theme.space.md, flex: "1 1 0", minHeight: 0, overflowY: "auto", overflowX: "hidden",
                  boxSizing: "border-box", padding: `${f.focusRoom} ${f.focusRoom} ${theme.space.md}px`, scrollPaddingBlock: theme.space.md }}>
                {inspector}
              </Focusable>
            </Focusable>}
          </Focusable>
          {!steamFooter && (
            <div style={{ position: "relative", flex: "0 0 auto" }}>
              {rule("top")}
              <HintBar items={hints} status={status} height={f.hintBar} gutter={f.gutter} />
            </div>
          )}
        </div>
        <Toast text={toast ?? null} />
        {children}
      </div>
    </EditorMetricsContext.Provider>
  );
};
