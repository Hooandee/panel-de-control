import { ModalRoot, Navigation } from "@decky/ui";
import { FC, ReactNode, useCallback, useMemo, useRef, useState } from "react";

import { getCurrentLanguage, translateForLang } from "../../i18n";
import { showModal } from "../../navigation/showModal";
import { FocusRoot } from "../FocusRoot";
import { theme } from "../../theme";
import { confirmDestructive, DestructiveCopy, DestructiveSheet } from "./confirmDestructive";
import { EditorContext, EditorControls } from "./EditorContext";
import { EditorStyle } from "./EditorStyle";

// Steam pins every dialog in its main window to 660 px, even a full-size one, which cut the
// editors off. The class lifts that cap for these dialogs only; the shell sizes itself.
const MODAL_CLASS = "pdc-fullscreen-editor";
const FULL_CLASS = "pdc-fullscreen-editor-full";
const STYLE_ID = "pdc-fullscreen-editor-style";
function ensureModalStyle(doc: Document) {
  const style = doc.getElementById(STYLE_ID) ?? doc.head.appendChild(doc.createElement("style"));
  style.id = STYLE_ID;
  // Themes cap `.GenericDialogBase.DialogContent` (max-height, translate) with `!important` and
  // attribute selectors (specificity up to 0,4,1), so the repeated class lifts ours above them.
  // Steam sometimes puts a wrapper between the modal root and the content, hence both depths.
  const modal = `.${MODAL_CLASS}`.repeat(4);
  const full = `.${FULL_CLASS}`.repeat(5);
  const content = (root: string) => `${root} > .DialogContent, ${root} > * > .DialogContent`;
  // The full-screen variant also strips the dialog's own frame: width, height, padding and surface.
  // Steam places dialogs between its header and footer, and the content's identity transform would
  // trap the editor's fixed root inside that box: the full-screen variant takes the whole window.
  // Some themes also pin every dialog's content below their own header (fixed, with an inset).
  // The windowed one stays inside the viewport and scrolls inside itself, so no button is cut off.
  style.textContent = `.${MODAL_CLASS} > .DialogContent { width: auto !important; max-width: 96vw; }
${content(modal)} { max-height: calc(100vh - 32px) !important; translate: none !important; overflow: auto !important; }
${full} { width: 100vw !important; max-width: none !important; left: 0 !important; top: 0 !important; bottom: 0 !important; height: auto !important; max-height: none !important; margin: 0 !important; padding: 0 !important; background: transparent !important; }
${content(full)} { position: relative !important; inset: auto !important; transform: none !important; width: 100% !important; max-width: none !important; height: 100% !important; max-height: none !important; translate: none !important;
  margin: 0 !important; padding: 0 !important; border-radius: 0 !important; box-shadow: none !important; background: transparent !important; }
[${BEHIND}]:not([data-pdc-editor] *) { display: none !important; }`;
}

// Themes raise Steam's header and footer (z-index in the thousands) over the modal layer, which
// would paint them over a full-screen editor. The editor's own layer goes above them while it is open.
const LIFTED_Z = "2147482000";
function liftOverTheme(element: HTMLElement): () => void {
  const layer = element.closest<HTMLElement>(".FullModalOverlay");
  if (!layer) return () => {};
  const previous = layer.style.zIndex;
  layer.style.zIndex = LIFTED_Z;
  return () => { if (layer.style.zIndex === LIFTED_Z) layer.style.zIndex = previous; };
}

/**
 * The full-screen editor is opaque, yet Steam kept the whole page under it in its style and layer trees: with Steam's
 * `:has()` rules every d-pad press restyled it two or three times (~10 ms each on the Deck) and re-layered it (~20 ms).
 * What it covers leaves the layout while it is open. Menus and toasts opened later are new nodes and stay visible; a
 * theme's node that moves into the editor shows again.
 */
const BEHIND = "data-pdc-behind-editor";
function hideBehind(element: HTMLElement): () => void {
  const hidden: Element[] = [];
  const win = element.ownerDocument.defaultView;
  const screen = win ? (win.innerWidth * win.innerHeight) / 4 : 0;
  for (let node: HTMLElement | null = element; node?.parentElement && node !== node.ownerDocument.body; node = node.parentElement) {
    for (const sibling of node.parentElement.children) {
      // Steam's window is another realm: `instanceof HTMLElement` is false there.
      if (sibling === node || sibling.hasAttribute(BEHIND) || sibling.tagName === "STYLE" || sibling.tagName === "SCRIPT") continue;
      // Only the page's large layers: small floating nodes cost nothing and a theme may move them (Duo's focus ring
      // goes into whatever is focused, a menu included), carrying the mark with them.
      const box = sibling.getBoundingClientRect();
      if (box.width * box.height < screen) continue;
      sibling.setAttribute(BEHIND, "");
      hidden.push(sibling);
    }
  }
  return () => hidden.forEach((sibling) => sibling.removeAttribute(BEHIND));
}

/** `modal` is a large dialog with Steam still around it; `fullscreen` covers Steam's whole main window with an opaque surface. */
export type EditorPresentation = "modal" | "fullscreen";

export interface FullscreenEditorOptions {
  /** The editor body. It reads `useEditorControls()` to close, leave and mark itself dirty. */
  content: ReactNode;
  /** Copy of the "discard changes?" confirmation, read when it is asked (so it follows the language). */
  discardCopy: () => DestructiveCopy;
  presentation?: EditorPresentation;
  /** Runs once the editor is gone; `unloading` is true when the plugin closed it on unload. */
  onClosed?: (unloading: boolean) => void;
}

/** The "discard changes?" copy from `<prefix>.discardTitle|discardDesc|discard|keepEditing`, translated when asked. */
export const discardCopyFor = (prefix: string) => (): DestructiveCopy => {
  const t = (key: string) => translateForLang(getCurrentLanguage(), `${prefix}.${key}`);
  return { title: t("discardTitle"), desc: t("discardDesc"), confirmLabel: t("discard"), cancelLabel: t("keepEditing") };
};

let openEditorHandle: { Close: () => void } | null = null;
let openConfirmHandle: { Close: () => void } | null = null;
let unloading = false;

const EditorModal: FC<{ content: ReactNode; discardCopy: () => DestructiveCopy; presentation: EditorPresentation; closeModal?: () => void }> = ({ content, discardCopy, presentation, closeModal }) => {
  const dirty = useRef(false);
  const closed = useRef(false);
  const asking = useRef(false);
  const root = useRef<HTMLDivElement | null>(null);
  const copy = useRef(discardCopy);
  copy.current = discardCopy;
  const full = presentation === "fullscreen";
  const [confirming, setConfirming] = useState(false);
  const guards = useRef<(() => void)[]>([]);
  const [sheets, setSheets] = useState(0);

  const close = useCallback(() => {
    if (closed.current) return;
    closed.current = true;
    closeModal?.();
  }, [closeModal]);

  // ModalRoot is the only B handler: a second one on the content ran this twice and stacked
  // two confirmations, or closed the editor under the one it had just opened.
  const leave = useCallback(() => {
    const guard = guards.current[guards.current.length - 1];
    if (guard) return guard();
    if (closed.current || asking.current) return;
    if (!dirty.current) return close();
    asking.current = true;
    if (full) return setConfirming(true);
    openConfirmHandle = confirmDestructive(
      { ...copy.current(), onConfirm: close },
      root.current?.ownerDocument.defaultView ?? window,
      () => { asking.current = false; openConfirmHandle = null; },
    );
  }, [close, full]);

  const pushBackGuard = useCallback((guard: () => void) => {
    guards.current.push(guard);
    setSheets((n) => n + 1);
    return () => {
      guards.current = guards.current.filter((candidate) => candidate !== guard);
      setSheets((n) => n - 1);
    };
  }, []);
  const cancelDiscard = useCallback(() => { asking.current = false; setConfirming(false); }, []);

  const controls = useMemo<EditorControls>(() => ({ close, leave, markDirty: (value = true) => { dirty.current = value; }, pushBackGuard, sheetOpen: sheets > 0 }), [close, leave, pushBackGuard, sheets]);
  const lifted = useRef<(() => void) | null>(null);
  const attach = useCallback((element: HTMLDivElement | null) => {
    root.current = element;
    lifted.current?.();
    lifted.current = null;
    if (!element) return;
    ensureModalStyle(element.ownerDocument);
    if (full) {
      const lower = liftOverTheme(element);
      const show = hideBehind(element);
      lifted.current = () => { lower(); show(); };
    }
  }, [full]);

  return (
    <ModalRoot closeModal={leave} bAllowFullSize modalClassName={full ? `${MODAL_CLASS} ${FULL_CLASS}` : MODAL_CLASS}>
      <FocusRoot native={full}>
        <div ref={attach} data-pdc-editor style={full ? { position: "fixed", inset: 0, zIndex: 2147483000, background: theme.ev.surface } : undefined}>
          <EditorStyle />
          <EditorContext.Provider value={controls}>
            {content}
            {confirming && <DestructiveSheet {...copy.current()} onCancel={cancelDiscard} onConfirm={() => { cancelDiscard(); close(); }} />}
          </EditorContext.Provider>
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
export function openFullscreenEditor({ content, discardCopy, presentation = "modal", onClosed }: FullscreenEditorOptions): boolean {
  if (openEditorHandle) return false;
  unloading = false;
  Navigation.CloseSideMenus();
  const handle = showModal(<EditorModal content={content} discardCopy={discardCopy} presentation={presentation} />, mainWindow(), {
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
