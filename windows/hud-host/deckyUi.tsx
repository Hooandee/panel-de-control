import { cloneElement, useLayoutEffect, useRef } from "react";
import type { ButtonHTMLAttributes, HTMLAttributes, InputHTMLAttributes, ReactElement, ReactNode, Ref } from "react";
import { createRoot } from "react-dom/client";

export const GamepadButton = {
  OK: 1, CANCEL: 2, SECONDARY: 3, OPTIONS: 4, BUMPER_LEFT: 5, BUMPER_RIGHT: 6,
  TRIGGER_LEFT: 7, TRIGGER_RIGHT: 8, DIR_UP: 9, DIR_DOWN: 10, DIR_LEFT: 11,
  DIR_RIGHT: 12, SELECT: 13, START: 14, LSTICK_CLICK: 15, RSTICK_CLICK: 16,
};
export const NavEntryPositionPreferences = { FIRST: 0, MAINTAIN_X: 2, PREFERRED_CHILD: 4 };
export const Navigation = { CloseSideMenus() {}, OpenQuickAccessMenu() {} };
export const QuickAccessTab = { Decky: 0 };
export const findSP = () => window;
export const findModuleExport = () => undefined;
export const findModuleChild = () => undefined;
export const findVar = () => undefined;
export const Router = {};

type PadEvent = { detail: { button: number }; preventDefault(): void; stopPropagation(): void };
type Handler = (event: PadEvent) => unknown;
const controls = new WeakMap<HTMLElement, {
  onActivate?: Handler; onCancelButton?: Handler; onGamepadDirection?: Handler;
  onButtonDown?: Handler; onSecondaryButton?: Handler; onOptionsButton?: Handler; onMenuButton?: Handler;
}>();
type FocusableProps = HTMLAttributes<HTMLDivElement> & {
  ref?: Ref<HTMLDivElement>; noFocusRing?: boolean; preferredFocus?: boolean;
  onGamepadFocus?: () => void; onGamepadBlur?: () => void;
  navEntryPreferPosition?: number; navEntryPreferPositionChildren?: boolean;
  onOKActionDescription?: string; onCancelActionDescription?: string; onSecondaryActionDescription?: string;
  onOptionsActionDescription?: string; onMenuActionDescription?: string;
} & NonNullable<ReturnType<typeof controls.get>>;

export function Focusable({
  ref, className = "", onFocus, onBlur, onActivate, onClick, onCancelButton, onGamepadDirection, onButtonDown,
  onSecondaryButton, onOptionsButton, onMenuButton, onGamepadFocus, onGamepadBlur,
  noFocusRing, preferredFocus, navEntryPreferPosition: _nav, navEntryPreferPositionChildren: _navChildren,
  onOKActionDescription, onCancelActionDescription: _cancel, onSecondaryActionDescription: _secondary,
  onOptionsActionDescription: _options, onMenuActionDescription: _menu, ...props
}: FocusableProps) {
  const local = useRef<HTMLDivElement>(null);
  useLayoutEffect(() => {
    if (local.current) controls.set(local.current, {
      onActivate, onCancelButton, onGamepadDirection, onButtonDown, onSecondaryButton, onOptionsButton, onMenuButton,
    });
  });
  const actionable = !!(onActivate || onClick);
  return (
    <div {...props} className={`Focusable ${className}`} aria-label={props["aria-label"] ?? onOKActionDescription}
      data-preferred-focus={preferredFocus || undefined} data-hud-no-ring={noFocusRing || undefined}
      tabIndex={props.tabIndex ?? (actionable ? 0 : undefined)}
      ref={(element) => { local.current = element; if (typeof ref === "function") ref(element); else if (ref) ref.current = element; }}
      onClick={onClick}
      onFocus={(event) => {
        if (event.target === event.currentTarget) { event.currentTarget.classList.add("gpfocus"); onGamepadFocus?.(); }
        onFocus?.(event);
      }}
      onBlur={(event) => {
        if (event.target === event.currentTarget) { event.currentTarget.classList.remove("gpfocus"); onGamepadBlur?.(); }
        onBlur?.(event);
      }}
    />
  );
}

type DialogButtonProps = ButtonHTMLAttributes<HTMLButtonElement> & {
  ref?: Ref<HTMLButtonElement>; noFocusRing?: boolean; preferredFocus?: boolean;
  onOKActionDescription?: string; onSecondaryActionDescription?: string; onOptionsActionDescription?: string;
  onSecondaryButton?: Handler; onOptionsButton?: Handler;
};
export function DialogButton({ ref, className = "", onFocus, onBlur, noFocusRing, preferredFocus, onSecondaryButton, onOptionsButton,
  onOKActionDescription, onSecondaryActionDescription: _secondary, onOptionsActionDescription: _options, ...props }: DialogButtonProps) {
  const local = useRef<HTMLButtonElement>(null);
  useLayoutEffect(() => {
    if (local.current) controls.set(local.current, { onSecondaryButton, onOptionsButton });
  });
  return <button type="button" {...props} aria-label={props["aria-label"] ?? onOKActionDescription}
    ref={(element) => { local.current = element; if (typeof ref === "function") ref(element); else if (ref) ref.current = element; }}
    className={`DialogButton Focusable ${className}`}
    data-hud-no-ring={noFocusRing || undefined} data-preferred-focus={preferredFocus || undefined}
    onFocus={(event) => { event.currentTarget.classList.add("gpfocus"); onFocus?.(event); }}
    onBlur={(event) => { event.currentTarget.classList.remove("gpfocus"); onBlur?.(event); }} />;
}
export const DialogButtonPrimary = (props: DialogButtonProps) => <DialogButton {...props} className="Primary" />;
export const DialogButtonSecondary = (props: DialogButtonProps) => <DialogButton {...props} className="Secondary" />;

type TextFieldProps = InputHTMLAttributes<HTMLInputElement> & { label?: ReactNode; description?: ReactNode };
export function TextField({ label, description, className, ...props }: TextFieldProps) {
  return <div>{label}{description}<input {...props} className={`DialogInput ${className ?? ""}`} /></div>;
}

export const PanelSectionRow = (props: HTMLAttributes<HTMLDivElement>) => <div {...props} />;
export const DialogHeader = (props: HTMLAttributes<HTMLElement>) => <header {...props} className="hud-dialog-header" />;
export const DialogBody = (props: HTMLAttributes<HTMLDivElement>) => <div {...props} className="hud-dialog-body" />;
export const DialogBodyText = (props: HTMLAttributes<HTMLDivElement>) => <p {...props} />;
export const DialogFooter = (props: HTMLAttributes<HTMLDivElement>) => <footer {...props} />;

export function ModalRoot({ children, modalClassName, closeModal, onCancel, onEscKeypress }: {
  children: ReactNode; modalClassName?: string; closeModal?: () => void; onCancel?: () => void; onEscKeypress?: () => void;
}) {
  const full = modalClassName?.includes("pdc-fullscreen-editor-full");
  const leave = onCancel ?? onEscKeypress ?? closeModal;
  return <Focusable role="dialog" aria-modal="true" className={full ? "hud-fullscreen" : "hud-dialog"}
    onCancelButton={leave && (() => { leave(); return true; })}>
    {children}
  </Focusable>;
}

const layers: HTMLElement[] = [];
function mountLayer(content: ReactElement<{ closeModal?: () => void }>, afterClose?: () => void) {
  const parent = layers.at(-1) ?? document.getElementById("hud")!;
  const opener = document.activeElement as HTMLElement | null;
  const layer = document.createElement("div");
  layer.className = "hud-modal-layer";
  parent.inert = true;
  document.body.append(layer);
  layers.push(layer);
  const root = createRoot(layer);
  const close = () => {
    const index = layers.indexOf(layer);
    if (index < 0) return;
    layers.splice(index, 1);
    root.unmount();
    layer.remove();
    parent.inert = false;
    opener?.focus();
    afterClose?.();
  };
  root.render(cloneElement(content, { closeModal: close }));
  requestAnimationFrame(() => {
    if (layer.contains(document.activeElement)) return;
    (layer.querySelector<HTMLElement>("[data-preferred-focus], button, input, [tabindex='0']") ?? layer).focus();
  });
  layer.tabIndex = -1;
  return close;
}

export function showModal(content: ReactElement<{ closeModal?: () => void }>, _parent?: Window, options?: { fnOnClose?: () => void }) {
  return { Close: mountLayer(content, options?.fnOnClose) };
}

export function Menu({ children, label, onCancel }: { children: ReactNode; label: string; onCancel: () => void }) {
  return <ModalRoot onCancel={onCancel}><DialogHeader>{label}</DialogHeader><DialogBody>{children}</DialogBody></ModalRoot>;
}

export function MenuItem({ children, onSelected, selected, disabled }: { children: ReactNode; onSelected: () => void; selected?: boolean; disabled?: boolean }) {
  return <DialogButton aria-pressed={selected} disabled={disabled} onClick={onSelected} className="hud-menu-item">{children}</DialogButton>;
}

export function showContextMenu(content: ReactElement<{ closeModal?: () => void }>) {
  return { Hide: mountLayer(content) };
}

export function activeSurface(): HTMLElement {
  const layer = layers.at(-1) ?? document.getElementById("hud")!;
  const dialogs = layer.querySelectorAll<HTMLElement>("[role=dialog]");
  return dialogs.length ? dialogs[dialogs.length - 1] : layer;
}

export function sendButton(target: HTMLElement, button: number): boolean {
  const handlers: Partial<Record<number, keyof NonNullable<ReturnType<typeof controls.get>>>> = {
    [GamepadButton.OK]: "onActivate", [GamepadButton.CANCEL]: "onCancelButton",
    [GamepadButton.SECONDARY]: "onSecondaryButton", [GamepadButton.OPTIONS]: "onOptionsButton",
    [GamepadButton.START]: "onMenuButton",
    [GamepadButton.DIR_UP]: "onGamepadDirection", [GamepadButton.DIR_DOWN]: "onGamepadDirection",
    [GamepadButton.DIR_LEFT]: "onGamepadDirection", [GamepadButton.DIR_RIGHT]: "onGamepadDirection",
  };
  let consumed = false;
  const consume = () => { consumed = true; };
  const event = { detail: { button }, preventDefault: consume, stopPropagation: consume };
  for (let element: HTMLElement | null = target; element; element = element.parentElement) {
    const control = controls.get(element);
    if (control?.onButtonDown?.(event) || consumed) return true;
    const name = handlers[button];
    const handler = name ? control?.[name] : undefined;
    if (handler) {
      const handled = handler(event);
      if (handled || consumed || (handled === undefined && button !== GamepadButton.CANCEL && name !== "onGamepadDirection")) return true;
    }
  }
  return false;
}
