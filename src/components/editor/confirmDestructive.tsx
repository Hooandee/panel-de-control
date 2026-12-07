import { DialogButton, Focusable, ModalRoot } from "@decky/ui";
import { FC } from "react";

import { showModal } from "../../navigation/showModal";
import { theme } from "../../theme";
import { FocusRoot } from "../FocusRoot";
import { Sheet, SheetActions, SheetButton } from "./Sheet";
import { useEditorMetrics } from "./metrics";

export interface DestructiveCopy {
  title: string;
  desc: string;
  confirmLabel: string;
  cancelLabel: string;
}

interface Props extends DestructiveCopy {
  onConfirm: () => void;
  closeModal?: () => void;
}

/** Destructive confirmation that opens with the safe choice focused. */
const SafeConfirm: FC<Props> = ({ title, desc, confirmLabel, cancelLabel, onConfirm, closeModal }) => (
  <ModalRoot onCancel={closeModal} onEscKeypress={closeModal}>
    <FocusRoot style={{ display: "flex", flexDirection: "column", gap: theme.space.md, boxSizing: "border-box", padding: theme.space.lg }}>
      <div style={{ fontSize: 20, fontWeight: 700 }}>{title}</div>
      <div style={{ fontSize: theme.font.body, color: theme.color.textPrimary, lineHeight: 1.4 }}>{desc}</div>
      <Focusable flow-children="row" style={{ display: "flex", gap: theme.space.sm }}>
        <DialogButton style={{ flex: 1, minWidth: 0 }} onClick={() => closeModal?.()}>{cancelLabel}</DialogButton>
        <DialogButton style={{ flex: 1, minWidth: 0, color: theme.color.danger }} onClick={() => { closeModal?.(); onConfirm(); }}>
          {confirmLabel}
        </DialogButton>
      </Focusable>
    </FocusRoot>
  </ModalRoot>
);

/** The same confirmation as a sheet inside a full-screen editor: centered, safe choice focused, B cancels. */
export const DestructiveSheet: FC<DestructiveCopy & { onConfirm: () => void; onCancel: () => void }> = ({ title, desc, confirmLabel, cancelLabel, onConfirm, onCancel }) => {
  const m = useEditorMetrics();
  return (
    <Sheet title={title} onClose={onCancel} width={420}>
      <div style={{ fontSize: m.body, lineHeight: 1.4, color: theme.color.textPrimary }}>{desc}</div>
      <SheetActions>
        <SheetButton label={cancelLabel} onPress={onCancel} />
        <SheetButton label={confirmLabel} onPress={onConfirm} tone="danger" />
      </SheetActions>
    </Sheet>
  );
};

/** `parent` is the window the caller lives in: a confirmation asked from an editor must open
 *  over that editor in Steam's main window, not in the quick access menu it closed. */
export function confirmDestructive(props: Omit<Props, "closeModal">, parent: Window = window, onDismiss?: () => void): { Close: () => void } {
  return showModal(<SafeConfirm {...props} />, parent, { fnOnClose: onDismiss });
}
