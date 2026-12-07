import { toaster } from "@decky/api";
import { Navigation, QuickAccessTab } from "@decky/ui";

import { closeFullscreenEditor, openFullscreenEditor } from "../../../components/editor";
import { getCurrentLanguage, translateForLang } from "../../../i18n";
import { withDraft, withoutCreated } from "../../core/draft";
import type { HudLayout } from "../../core/types";
import type { HudRuntime } from "../../steam/runtime";
import { HudEditor, type EditorSession } from "./HudEditor";

const discardCopy = () => {
  const t = (key: string) => translateForLang(getCurrentLanguage(), key);
  return {
    title: t("hud2.editor.discardTitle"), desc: t("hud2.editor.discardDesc"),
    confirmLabel: t("hud2.editor.discard"), cancelLabel: t("hud2.editor.keepEditing"),
  };
};

/** What stays saved once the editor is gone, by how it went away. */
export function finishSession(session: EditorSession, unloading: boolean): void {
  const { runtime } = session;
  const settings = runtime.snapshot().state?.settings;
  if (!settings) return;
  const id = session.original.layout.id;
  if (session.used) void runtime.save(withDraft(settings, session.latest, true));
  // A plugin reload must not lose what was built.
  else if (unloading) void runtime.save(withDraft(settings, session.latest, false));
  else if (session.created) void runtime.save(withoutCreated(settings, id, session.previousActive));
  else void runtime.save(withDraft(settings, session.original, false));
}

/**
 * Opens the HUD editor over Steam. `created` marks a design that only exists because the editor was opened
 * (a copy of a template, a new one): it is saved while editing but goes away unless it is used.
 */
export function openHudEditor(runtime: HudRuntime, { layout, created, start = false }: { layout: HudLayout; created: boolean; start?: boolean }): boolean {
  const settings = runtime.snapshot().state?.settings;
  if (!settings) return false;
  const original = { layout, rateHz: settings.rateHz };
  const session: EditorSession = { runtime, original, latest: original, created, previousActive: settings.active, used: false };
  return openFullscreenEditor({
    content: <HudEditor session={session} start={start} />,
    discardCopy,
    presentation: "fullscreen",
    onClosed: (unloading) => {
      finishSession(session, unloading);
      if (!unloading && session.used) toaster.toast({ title: translateForLang(getCurrentLanguage(), "hud2.editor.title"), body: translateForLang(getCurrentLanguage(), "hud2.editor.toast.saved") });
      if (!unloading) Navigation.OpenQuickAccessMenu(QuickAccessTab.Decky);
    },
  });
}

/** On unload: an editor left open outlives the plugin, dead, and keeps the gamepad focus. */
export const closeHudEditor = closeFullscreenEditor;
