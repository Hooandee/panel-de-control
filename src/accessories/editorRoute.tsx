import { Navigation, QuickAccessTab } from "@decky/ui";

import type { EInkDesign, EInkPrefs } from "../api";
import { closeFullscreenEditor, discardCopyFor, openFullscreenEditor } from "../components/editor";
import { Block, ComposerBody } from "./ComposerEditor";
import { DrawBody, DrawingDraft } from "./DrawEditor";
import { DesignBody } from "./eink/DesignEditor";

type Session =
  | { kind: "draw"; draft: DrawingDraft; onSent: (id: string) => void }
  | { kind: "compose"; blocks: Block[]; onShow: (blocks: Block[]) => void }
  | { kind: "design"; design: EInkDesign; prefs: EInkPrefs; onSaved: (id: string) => void };

const discardCopy = discardCopyFor("accessories.draw");

function body(session: Session) {
  if (session.kind === "draw") return <DrawBody initial={session.draft} onSent={session.onSent} />;
  if (session.kind === "compose") return <ComposerBody initial={session.blocks} onShow={session.onShow} />;
  return <DesignBody initial={session.design} prefs={session.prefs} onSaved={session.onSaved} />;
}

/** Opens an editor over Steam and, once it closes, brings the quick access menu back where it was. */
export function openEditor(session: Session): void {
  openFullscreenEditor({
    content: body(session),
    discardCopy,
    onClosed: (unloading) => { if (!unloading) Navigation.OpenQuickAccessMenu(QuickAccessTab.Decky); },
  });
}

export const closeAccessoryEditor = closeFullscreenEditor;
