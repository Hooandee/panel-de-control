import { DialogButton, Focusable } from "@decky/ui";
import { FC } from "react";
import { LuArrowDown, LuArrowUp, LuEye, LuEyeOff } from "react-icons/lu";

import { ActionButton, IconButton, rowClass, useEditorMetrics } from "../../../components/editor";
import { useI18n } from "../../../i18n";
import { theme } from "../../../theme";
import { effectivePiece } from "../../core/groups";
import { canMoveLayer } from "../../core/layers";
import { METRICS, type Capabilities, type HudLayout, type HudPiece } from "../../core/types";

export const pieceName = (piece: HudPiece, t: (key: string) => string): string =>
  piece.kind === "text" ? piece.text || t("hud2.editor.add.textPiece") : piece.metric && METRICS.includes(piece.metric) ? t(`hud2.metric.${piece.metric}`) : piece.id;

/** Every piece in list order: the name in full and an eye to hide it; the chosen one opens its order buttons beneath. */
export const LayersTab: FC<{
  layout: HudLayout;
  capabilities?: Capabilities;
  selected: string | null;
  onSelect: (id: string) => void;
  onHide: (id: string, hidden: boolean) => void;
  onMove: (id: string, delta: -1 | 1) => void;
}> = ({ layout, capabilities, selected, onSelect, onHide, onMove }) => {
  const { t } = useI18n();
  const m = useEditorMetrics();
  if (!layout.pieces.length) return <div style={{ fontSize: theme.ev.fontBody, color: theme.ev.textMuted }}>{t("hud2.editor.layers.empty")}</div>;
  return (
    <Focusable flow-children="column" style={{ display: "flex", flexDirection: "column" }}>
      {layout.pieces.map((piece) => {
        const shown = effectivePiece(piece, capabilities);
        const name = pieceName(shown ?? piece, t);
        const active = piece.id === selected;
        const missing = !shown;
        return (
          <div key={piece.id} style={{ display: "flex", flexDirection: "column", opacity: piece.hidden || missing ? 0.65 : 1 }}>
            <Focusable flow-children="row" style={{ display: "flex", alignItems: "stretch" }}>
              <DialogButton className={rowClass(active)} onClick={() => onSelect(piece.id)} aria-label={name} aria-pressed={active}
                style={{ display: "flex", alignItems: "center", flex: "1 1 0", minWidth: 0, width: "auto", height: "auto", minHeight: m.iconH, boxSizing: "border-box", padding: `${theme.space.xs + 2}px ${theme.space.md}px`,
                  textAlign: "left", justifyContent: "flex-start", fontSize: theme.ev.fontBody, lineHeight: 1.2 }}>
                <span style={{ display: "flex", flexDirection: "column", gap: 2, minWidth: 0 }}>
                  <span style={{ overflowWrap: "anywhere", fontWeight: 500, textDecoration: piece.hidden ? "line-through" : "none" }}>{name}</span>
                  {missing && <span style={{ fontSize: theme.ev.fontCaption, fontWeight: 400, color: theme.ev.textMuted }}>{t("hud2.editor.layers.unavailable")}</span>}
                </span>
              </DialogButton>
              <IconButton label={`${t(piece.hidden ? "hud2.editor.layers.show" : "hud2.editor.layers.hide")}: ${name}`} onPress={() => onHide(piece.id, !piece.hidden)}>
                {piece.hidden ? <LuEyeOff /> : <LuEye />}
              </IconButton>
            </Focusable>
            {active && (
              <Focusable flow-children="row" style={{ display: "flex", gap: theme.space.xs, padding: `${theme.space.xs}px 0` }}>
                <ActionButton grow label={t("hud2.editor.layers.up")} icon={<LuArrowUp />} disabled={!canMoveLayer(layout, piece.id, -1)} onPress={() => onMove(piece.id, -1)} />
                <ActionButton grow label={t("hud2.editor.layers.down")} icon={<LuArrowDown />} disabled={!canMoveLayer(layout, piece.id, 1)} onPress={() => onMove(piece.id, 1)} />
              </Focusable>
            )}
          </div>
        );
      })}
    </Focusable>
  );
};
