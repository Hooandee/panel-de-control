import { routerHook } from "@decky/api";
import { Navigation } from "@decky/ui";
import { FC } from "react";

import { useHudRuntime } from "../useHudRuntime";
import { HudEditor } from "./HudEditor";

/** A page of its own, not a modal: Steam keeps modals small on some machines (see the JSAUX composer). */
export const HUD_EDITOR_ROUTE = "/panel-de-control/hud-editor";

let pendingLayout: string | null = null;

const EditorPage: FC = () => {
  const runtime = useHudRuntime();
  if (!runtime || !pendingLayout) return null;
  return <HudEditor runtime={runtime} layoutId={pendingLayout} onClose={() => Navigation.NavigateBack()} />;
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
