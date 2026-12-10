import { Navigation, QuickAccessTab } from "@decky/ui";

import { closeFullscreenEditor, discardCopyFor, openFullscreenEditor } from "../components/editor";
import { Block, ComposerBody } from "./ComposerEditor";
import { DrawBody, DrawingDraft } from "./DrawEditor";

type Session =
  | { kind: "draw"; draft: DrawingDraft; onSent: (id: string) => void }
  | { kind: "compose"; blocks: Block[]; onShow: (blocks: Block[]) => void };

const discardCopy = discardCopyFor("accessories.draw");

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

export const closeAccessoryEditor = closeFullscreenEditor;
