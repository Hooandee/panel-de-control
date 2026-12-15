import { FC } from "react";

import { theme } from "../../theme";

const S = "[data-pdc-editor]";
const REST = ":not(.gpfocus):not(:hover)";

/**
 * The few rules a full-screen editor cannot put inline: a rest state that leaves the focused and hovered
 * look to Steam and the active theme (an inline background would beat both).
 */
export const editorCss = (): string => {
  const e = theme.ev;
  return `
${S} .pdc-ed-row.DialogButton { border-radius: 0 !important; border: 0 !important; }
${S} .pdc-ed-row.DialogButton${REST} { background: transparent !important; color: ${e.text}; box-shadow: inset 0 -1px 0 ${e.hairline} !important; }
${S} .pdc-ed-row.DialogButton.pdc-ed-on${REST} { color: ${e.accent} !important; }
${S} .DialogButton.pdc-ed-on${REST} { color: ${e.accent}; }
${S} .pdc-ed-focusable { border-radius: ${e.radiusSm}; }
${S} .pdc-ed-focusable.gpfocus:not([data-pdc-editor-canvas]) { background: ${e.focusFill}; color: ${e.focusText}; }
${S} .pdc-ed-tab.gpfocus { color: ${e.focusText} !important; }
${S} [data-pdc-editor-canvas].gpfocus:not([data-pdc-has-selection]) { outline: 2px solid ${e.stageFocus}; outline-offset: 2px; }
/* With a piece chosen, its frame is the canvas's focus: solid while the pad is on the canvas, dashed and quiet once it leaves. */
${S} [data-pdc-editor-canvas]:not(.gpfocus) .pdc-ed-selection { border-style: dashed !important; opacity: 0.55; }
${S} .pdc-ed-swatch.gpfocus { transform: scale(1.12); position: relative; z-index: 1; }
`;
};

export const EditorStyle: FC = () => <style>{editorCss()}</style>;
