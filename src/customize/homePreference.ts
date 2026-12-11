import type { Layout } from "./layout";
import { saveLayout } from "./store";
import { setShellMode } from "../sections/shellMode";
import { recordUiEvent } from "../system/uiEvents";

export function updateShowHome(layout: Layout, showHome: boolean): void {
  saveLayout({ ...layout, showHome });
  setShellMode(showHome ? "home" : "tabs");
  // Without Home there is no way back from the tabs; reports need to show when it was switched off.
  if (showHome !== layout.showHome) recordUiEvent("customize", "main_view", { view: showHome ? "dashboard" : "tabs" });
}

export function resetHomeMode(): void {
  setShellMode("home");
}
