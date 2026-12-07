import { Navigation, QuickAccessTab } from "@decky/ui";

import { openFullscreenEditor, closeFullscreenEditor } from "../components/editor";
import { getCurrentLanguage, translateForLang } from "../i18n";
import { Block, ComposerBody } from "./ComposerEditor";
import { DrawBody, DrawingDraft } from "./DrawEditor";

type Session =
  | { kind: "draw"; draft: DrawingDraft; onSent: (id: string) => void }
  | { kind: "compose"; blocks: Block[]; onShow: (blocks: Block[]) => void };

const discardCopy = () => {
  const t = (key: string) => translateForLang(getCurrentLanguage(), key);
  return {
    title: t("accessories.draw.discardTitle"), desc: t("accessories.draw.discardDesc"),
    confirmLabel: t("accessories.draw.discard"), cancelLabel: t("accessories.draw.keepEditing"),
  };
};

/** Opens an editor over Steam and, once it closes, brings the quick access menu back where it was. */
export function openEditor(session: Session): void {
  openFullscreenEditor({
    content: session.kind === "draw"
      ? <DrawBody initial={session.draft} onSent={session.onSent} />
      : <ComposerBody initial={session.blocks} onShow={session.onShow} />,
    discardCopy,
    onClosed: (unloading) => { if (!unloading) Navigation.OpenQuickAccessMenu(QuickAccessTab.Decky); },
  });
}

/** On unload: an editor left open outlives the plugin, dead, and keeps the gamepad focus. */
export const closeAccessoryEditor = closeFullscreenEditor;
