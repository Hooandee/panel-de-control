import { DialogButton, Focusable } from "@decky/ui";
import { FC } from "react";
import { LuArrowDown, LuArrowUp, LuEye, LuEyeOff, LuTrash2 } from "react-icons/lu";

import { rowChipStyle } from "../../../components/chipStyle";
import { IconButton } from "../../../components/editor";
import { useI18n } from "../../../i18n";
import { theme } from "../../../theme";
import { canMoveLayer } from "../../core/layers";
import { METRICS, type HudLayout, type HudPiece } from "../../core/types";

export const pieceName = (piece: HudPiece, t: (key: string) => string): string =>
  piece.kind === "text" ? piece.text || t("hud2.editor.add.textPiece") : piece.metric && METRICS.includes(piece.metric) ? t(`hud2.metric.${piece.metric}`) : piece.id;

/** Every piece in list order: pick it, show or hide it, move it up or down, remove it. */
export const LayersTab: FC<{
  layout: HudLayout;
  selected: string | null;
  onSelect: (id: string) => void;
  onHide: (id: string, hidden: boolean) => void;
  onMove: (id: string, delta: -1 | 1) => void;
  onRemove: (id: string) => void;
}> = ({ layout, selected, onSelect, onHide, onMove, onRemove }) => {
  const { t } = useI18n();
  if (!layout.pieces.length) return <div style={{ fontSize: theme.font.body, color: theme.color.textMuted }}>{t("hud2.editor.layers.empty")}</div>;
  return (
    <Focusable flow-children="column" style={{ display: "flex", flexDirection: "column", gap: theme.space.xs }}>
      {layout.pieces.map((piece) => {
        const name = pieceName(piece, t);
        const active = piece.id === selected;
        return (
          <Focusable key={piece.id} flow-children="row" style={{ display: "flex", alignItems: "center", gap: 2, opacity: piece.hidden ? 0.6 : 1 }}>
            <DialogButton onClick={() => onSelect(piece.id)} aria-label={name} aria-pressed={active}
              style={{ ...rowChipStyle(active), flex: "1 1 0", minWidth: 0, width: "auto", height: 34, padding: `0 ${theme.space.sm}px`, textAlign: "left", justifyContent: "flex-start" }}>
              <span style={{ overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap", fontSize: theme.font.body, textDecoration: piece.hidden ? "line-through" : "none" }}>{name}</span>
            </DialogButton>
            <IconButton label={`${t(piece.hidden ? "hud2.editor.layers.show" : "hud2.editor.layers.hide")}: ${name}`} onPress={() => onHide(piece.id, !piece.hidden)}>
              {piece.hidden ? <LuEyeOff /> : <LuEye />}
            </IconButton>
            <IconButton label={`${t("hud2.editor.layers.up")}: ${name}`} disabled={!canMoveLayer(layout, piece.id, -1)} onPress={() => onMove(piece.id, -1)}><LuArrowUp /></IconButton>
            <IconButton label={`${t("hud2.editor.layers.down")}: ${name}`} disabled={!canMoveLayer(layout, piece.id, 1)} onPress={() => onMove(piece.id, 1)}><LuArrowDown /></IconButton>
            <IconButton label={`${t("hud2.editor.remove")}: ${name}`} onPress={() => onRemove(piece.id)}><LuTrash2 /></IconButton>
          </Focusable>
        );
      })}
    </Focusable>
  );
};
