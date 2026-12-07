import { ModalRoot, Navigation } from "@decky/ui";
import { FC, ReactNode, useCallback, useMemo, useRef } from "react";

import { showModal } from "../../navigation/showModal";
import { FocusRoot } from "../FocusRoot";
import { confirmDestructive, DestructiveCopy } from "./confirmDestructive";
import { EditorContext, EditorControls } from "./EditorContext";

// Steam pins every dialog in its main window to 660 px, even a full-size one, which cut the
// editors off. The class lifts that cap for these dialogs only; the shell sizes itself.
const MODAL_CLASS = "pdc-fullscreen-editor";
const STYLE_ID = "pdc-fullscreen-editor-style";
function ensureModalStyle(doc: Document) {
  const style = doc.getElementById(STYLE_ID) ?? doc.head.appendChild(doc.createElement("style"));
  style.id = STYLE_ID;
  style.textContent = `.${MODAL_CLASS} > .DialogContent { width: auto !important; max-width: 96vw; }`;
}

export interface FullscreenEditorOptions {
  /** The editor body. It reads `useEditorControls()` to close, leave and mark itself dirty. */
  content: ReactNode;
  /** Copy of the "discard changes?" confirmation, read when it is asked (so it follows the language). */
  discardCopy: () => DestructiveCopy;
  /** Runs once the editor is gone; `unloading` is true when the plugin closed it on unload. */
  onClosed?: (unloading: boolean) => void;
}

let openEditorHandle: { Close: () => void } | null = null;
let openConfirmHandle: { Close: () => void } | null = null;
let unloading = false;

const EditorModal: FC<{ content: ReactNode; discardCopy: () => DestructiveCopy; closeModal?: () => void }> = ({ content, discardCopy, closeModal }) => {
  const dirty = useRef(false);
  const closed = useRef(false);
  const asking = useRef(false);
  const root = useRef<HTMLDivElement | null>(null);
  const copy = useRef(discardCopy);
  copy.current = discardCopy;

  const close = useCallback(() => {
    if (closed.current) return;
    closed.current = true;
    closeModal?.();
  }, [closeModal]);

  // ModalRoot is the only B handler: a second one on the content ran this twice and stacked
  // two confirmations, or closed the editor under the one it had just opened.
  const leave = useCallback(() => {
    if (closed.current || asking.current) return;
    if (!dirty.current) return close();
    asking.current = true;
    openConfirmHandle = confirmDestructive(
      { ...copy.current(), onConfirm: close },
      root.current?.ownerDocument.defaultView ?? window,
      () => { asking.current = false; openConfirmHandle = null; },
    );
  }, [close]);

  const controls = useMemo<EditorControls>(() => ({ close, leave, markDirty: () => { dirty.current = true; } }), [close, leave]);
  const attach = useCallback((element: HTMLDivElement | null) => {
    root.current = element;
    if (element) ensureModalStyle(element.ownerDocument);
  }, []);

  return (
    <ModalRoot closeModal={leave} bAllowFullSize modalClassName={MODAL_CLASS}>
      <FocusRoot>
        <div ref={attach}>
          <EditorContext.Provider value={controls}>{content}</EditorContext.Provider>
        </div>
      </FocusRoot>
    </ModalRoot>
  );
};

interface SteamWindows {
  SteamUIStore?: { WindowStore?: { SteamUIWindows?: { m_BrowserWindow?: Window }[] } };
}

/** Steam's main window: the quick access menu's own window is too narrow for a canvas. */
function mainWindow(): Window {
  return (window as unknown as SteamWindows).SteamUIStore?.WindowStore?.SteamUIWindows?.[0]?.m_BrowserWindow ?? window;
}

/** Opens a full-size editor over Steam, one at a time. Returns false when one is already open
 *  (a double press on an entry would otherwise open two). */
export function openFullscreenEditor({ content, discardCopy, onClosed }: FullscreenEditorOptions): boolean {
  if (openEditorHandle) return false;
  unloading = false;
  Navigation.CloseSideMenus();
  const handle = showModal(<EditorModal content={content} discardCopy={discardCopy} />, mainWindow(), {
    fnOnClose: () => {
      if (openEditorHandle === handle) openEditorHandle = null;
      onClosed?.(unloading);
    },
  });
  openEditorHandle = handle;
  return true;
}

/** On unload: an editor left open outlives the plugin, dead, and keeps the gamepad focus. */
export function closeFullscreenEditor(): void {
  if (!openEditorHandle) return;
  unloading = true;
  for (const handle of [openConfirmHandle, openEditorHandle]) {
    try {
      handle?.Close();
    } catch {
      /* Steam already dropped the dialog */
    }
  }
  openConfirmHandle = null;
  openEditorHandle = null;
}
