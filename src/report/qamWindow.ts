import { qamPanelWidth } from "../platform/qamSurface";

/** Size and scale of the quick access window, to tell a broken layout from a broken drawing. */
export function qamWindowReport(doc: Document | null | undefined): Record<string, number> {
  try {
    const view = doc?.defaultView;
    if (!doc || !view) return {};
    const panel = qamPanelWidth(doc);
    const title = doc.querySelector("[data-pdc-title]");
    return {
      width: view.innerWidth,
      height: view.innerHeight,
      scale: view.devicePixelRatio,
      ...(panel === null ? {} : { panel_width: Math.round(panel) }),
      // Steam's own class pads the title: 0 means Decky did not find Steam's styles.
      ...(title ? { title_padding: parseFloat(view.getComputedStyle(title).paddingLeft) || 0 } : {}),
    };
  } catch {
    return {};
  }
}
