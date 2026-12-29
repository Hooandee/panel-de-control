import { FC } from "react";
import { ModalRoot, Focusable, DialogButton } from "@decky/ui";
import { showModal } from "../navigation/showModal";
import { LuZap } from "react-icons/lu";

import { useI18n } from "../i18n";
import { theme } from "../theme";
import { FocusRoot } from "./FocusRoot";

interface Props {
  onTakeAll: () => void;
  onLeave: () => void;
  closeModal?: () => void;
}

// One manager only: Panel (disabling every rival) or the others (Panel lets go).
// Closing it decides nothing; the persistent card carries on while the conflict lasts.
const TdpConflictBody: FC<Props> = ({ onTakeAll, onLeave, closeModal }) => {
  const { t } = useI18n();
  return (
    <div
      style={{
        display: "flex",
        flexDirection: "column",
        alignItems: "center",
        textAlign: "center",
        gap: theme.space.md,
        maxWidth: 420,
        margin: "0 auto",
        padding: theme.space.lg,
      }}
    >
      <div
        style={{
          width: 56,
          height: 56,
          borderRadius: theme.shape.inset,
          background: theme.color.warn,
          display: "grid",
          placeItems: "center",
        }}
      >
        <LuZap size={28} color={theme.color.onAccent} />
      </div>
      <div style={{ fontSize: theme.font.value, fontWeight: 700, color: theme.color.textPrimary }}>
        {t("tdp.conflict.take.title")}
      </div>
      <div style={{ fontSize: theme.font.body, color: theme.color.textMuted, lineHeight: 1.45 }}>
        {t("tdp.conflict.take.body")}
      </div>
      <Focusable style={{ display: "flex", flexDirection: "column", gap: theme.space.sm, width: "100%", maxWidth: 300 }}>
        <DialogButton
          onClick={() => {
            onTakeAll();
            closeModal?.();
          }}
        >
          {t("tdp.control.panel")}
        </DialogButton>
        <DialogButton
          onClick={() => {
            onLeave();
            closeModal?.();
          }}
        >
          {t("tdp.conflict.leave")}
        </DialogButton>
      </Focusable>
      <div style={{ fontSize: theme.font.caption, color: theme.color.textMuted }}>
        {t("tdp.conflict.take.fine")}
      </div>
    </div>
  );
};

const TdpConflictModal: FC<Props> = ({ onTakeAll, onLeave, closeModal }) => (
  <ModalRoot closeModal={closeModal} bAllowFullSize>
    <FocusRoot>
      <TdpConflictBody onTakeAll={onTakeAll} onLeave={onLeave} closeModal={closeModal} />
    </FocusRoot>
  </ModalRoot>
);

export function openTdpConflictModal(onTakeAll: () => void, onLeave: () => void): void {
  showModal(<TdpConflictModal onTakeAll={onTakeAll} onLeave={onLeave} />, window);
}
