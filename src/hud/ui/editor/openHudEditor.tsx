import { toaster } from "@decky/api";
import { Navigation, QuickAccessTab } from "@decky/ui";

import { closeFullscreenEditor, discardCopyFor, openFullscreenEditor } from "../../../components/editor";
import { getCurrentLanguage, translateForLang } from "../../../i18n";
import { withDraft, withoutCreated } from "../../core/draft";
import type { HudLayout } from "../../core/types";
import type { HudRuntime } from "../../steam/runtime";
import { HudEditor, type EditorSession } from "./HudEditor";

const discardCopy = discardCopyFor("hud2.editor");

/** What stays saved once the editor is gone, by how it went away. */
export function finishSession(session: EditorSession, unloading: boolean): void {
  const { runtime } = session;
  const settings = runtime.snapshot().state?.settings;
  if (!settings) return;
  const id = session.original.layout.id;
  if (!session.created && !settings.layouts[id]) return;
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
export function openHudEditor(runtime: HudRuntime, { layout, created, start = false, onClosed }: { layout: HudLayout; created: boolean; start?: boolean; onClosed?: (used: boolean) => void }): boolean {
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
      if (unloading) return;
      Navigation.OpenQuickAccessMenu(QuickAccessTab.Decky);
      onClosed?.(session.used);
    },
  });
}

export const closeHudEditor = closeFullscreenEditor;
