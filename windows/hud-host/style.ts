import { theme } from "../../src/theme";

export function installStyle() {
  const { space, ev } = theme;
  const style = document.head.appendChild(document.createElement("style"));
  style.textContent = `
:root {
  color-scheme: dark;
  --hud-surface: ${ev.surface};
  --hud-raised: ${ev.surfaceRaised};
  --hud-text: ${ev.text};
  --hud-muted: ${ev.textMuted};
  --hud-focus: ${ev.focusFill};
  --hud-scrim: ${theme.editor.scrim};
  --hud-outline: ${theme.color.outline};
  --hud-radius: ${ev.radiusSm};
  --hud-small: ${space.sm}px;
  --hud-medium: ${space.md}px;
  --hud-large: ${space.lg}px;
  font: ${ev.fontBody} "Segoe UI", sans-serif;
  color: var(--hud-text);
}
.hud-editor-home { height: 100vh; display: flex; flex-direction: column; background: var(--hud-surface); }
.hud-toolbar {
  display: flex; justify-content: space-between; align-items: center;
  gap: var(--hud-medium); padding: var(--hud-medium) var(--hud-large); border-bottom: 1px solid var(--hud-outline);
}
.hud-toolbar h1, .hud-dialog-header { margin: 0; font-size: ${ev.fontTitle}; font-weight: 650; }
.hud-editor-settings { min-height: 0; overflow: auto; padding: var(--hud-medium) max(var(--hud-large), calc((100% - 58rem) / 2)); }
.hud-options { display: flex; align-items: center; gap: var(--hud-medium); padding-bottom: var(--hud-medium); }
.DialogButton, .DialogInput, .hud-dialog textarea {
  font: inherit; color: inherit; box-sizing: border-box;
  background: var(--hud-raised); border: 1px solid var(--hud-outline); border-radius: var(--hud-radius);
  padding: var(--hud-small) var(--hud-medium);
}
.DialogButton { cursor: pointer; }
.DialogButton:disabled, .DialogButton[aria-disabled=true] { cursor: default; }
:is(button, input, textarea, [tabindex]):focus-visible:not([data-hud-no-ring]) { outline: 2px solid var(--hud-focus); outline-offset: -2px; }
.hud-modal-layer { position: fixed; inset: 0; z-index: 2147483100; display: grid; place-items: center; background: var(--hud-scrim); }
.hud-fullscreen { position: absolute; inset: 0; }
.hud-dialog { background: var(--hud-raised); border-radius: var(--hud-radius); padding: var(--hud-large); width: min(32rem, 90vw); max-height: 88vh; overflow: auto; box-sizing: border-box; }
.hud-dialog-body { display: grid; gap: var(--hud-small); margin-top: var(--hud-medium); }
.hud-dialog footer button { flex: 1; }
.hud-menu-item { text-align: start; }
.hud-menu-item[aria-pressed=true] { border-color: var(--hud-focus); }
`;
}
