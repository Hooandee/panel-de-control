import { routerHook } from "@decky/api";
import { Navigation } from "@decky/ui";
import { FC, useEffect } from "react";

import { useHudRuntime, useHudView } from "../useHudRuntime";
import { HudEditor } from "./HudEditor";

/** A page of its own, not a modal: Steam keeps modals small on some machines (see the JSAUX composer). */
export const HUD_EDITOR_ROUTE = "/panel-de-control/hud-editor";

let pendingLayout: string | null = null;

const EditorPage: FC = () => {
  const runtime = useHudRuntime();
  const settings = useHudView(runtime).state?.settings;
  const ownActive = settings && settings.layouts[settings.active] ? settings.active : null;
  // A plugin reload while the page is open forgets which design it held: fall back to the active own one.
  const layoutId = pendingLayout && settings?.layouts[pendingLayout] ? pendingLayout : ownActive;
  const lost = !!settings && !layoutId;
  useEffect(() => {
    if (lost) Navigation.NavigateBack();
  }, [lost]);
  if (!runtime || !layoutId) return null;
  return <HudEditor key={layoutId} runtime={runtime} layoutId={layoutId} onClose={() => Navigation.NavigateBack()} />;
};

export function openHudEditor(layoutId: string): void {
  pendingLayout = layoutId;
  Navigation.CloseSideMenus();
  Navigation.Navigate(HUD_EDITOR_ROUTE);
}

export function registerHudEditorRoute(): () => void {
  try {
    routerHook.addRoute(HUD_EDITOR_ROUTE, EditorPage);
  } catch {
    return () => undefined;
  }
  return () => {
    try {
      routerHook.removeRoute(HUD_EDITOR_ROUTE);
    } catch {
      /* router already gone */
    }
  };
}
