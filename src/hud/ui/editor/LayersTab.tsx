import { Focusable } from "@decky/ui";
import { FC, useEffect, useLayoutEffect, useRef } from "react";
import { LuArrowDown, LuArrowUp, LuEye, LuEyeOff, LuTrash2, LuType } from "react-icons/lu";

import { ActionButton, IconButton, ListRow, RowList } from "../../../components/editor";
import { useI18n } from "../../../i18n";
import { focusControl } from "../../../navigation/refocusWhenRemoved";
import { theme } from "../../../theme";
import { effectivePiece } from "../../core/groups";
import { canMoveLayer } from "../../core/layers";
import { METRICS, type Capabilities, type HudLayout, type HudPiece } from "../../core/types";
import { METRIC_ICON } from "./metricIcons";

export const pieceName = (piece: HudPiece, t: (key: string) => string): string =>
  piece.kind === "text" ? piece.text || t("hud2.editor.add.textPiece") : piece.metric && METRICS.includes(piece.metric) ? t(`hud2.metric.${piece.metric}`) : piece.id;

const pieceIcon = (piece: HudPiece) => (piece.kind === "text" ? <LuType /> : piece.metric && METRICS.includes(piece.metric) ? METRIC_ICON[piece.metric] : null);

/**
 * Every piece as a flat row in drawing order: its icon, its name and whether it shows. A picks it (on the stage
 * too), X shows or hides it, Y removes it, and the chosen one opens its order actions beneath.
 */
export const LayersTab: FC<{
  layout: HudLayout;
  capabilities?: Capabilities;
  selected: string | null;
  onSelect: (id: string) => void;
  onHide: (id: string, hidden: boolean) => void;
  onMove: (id: string, delta: -1 | 1) => void;
  onRemove: (id: string) => void;
}> = ({ layout, capabilities, selected, onSelect, onHide, onMove, onRemove }) => {
  const { t } = useI18n();
  const chosen = useRef<HTMLDivElement | null>(null);
  // Opened with a piece chosen, the list shows that piece instead of its top.
  useEffect(() => { chosen.current?.scrollIntoView?.({ block: "nearest" }); }, []);
  // A removed row takes the focus with it: it goes to the piece chosen in its place.
  const removed = useRef(false);
  useLayoutEffect(() => {
    if (!removed.current) return;
    removed.current = false;
    focusControl(chosen.current?.querySelector<HTMLElement>(".DialogButton") ?? undefined);
  }, [layout.pieces.length]);
  if (!layout.pieces.length) return <div style={{ fontSize: theme.ev.fontBody, color: theme.ev.textMuted }}>{t("hud2.editor.layers.empty")}</div>;
  return (
    <RowList gap={theme.space.xs}>
      {layout.pieces.map((piece) => {
        const shown = effectivePiece(piece, capabilities);
        const name = pieceName(shown ?? piece, t);
        const active = piece.id === selected;
        const toggle = () => onHide(piece.id, !piece.hidden);
        const toggleLabel = t(piece.hidden ? "hud2.editor.layers.show" : "hud2.editor.layers.hide");
        const remove = () => { removed.current = true; onRemove(piece.id); };
        const removeLabel = t("hud2.editor.remove");
        const note = !shown ? t("hud2.editor.layers.unavailable") : piece.hidden ? t("hud2.editor.layers.hidden") : undefined;
        return (
          <div key={piece.id} ref={active ? chosen : undefined} style={{ display: "flex", flexDirection: "column", gap: theme.space.xs, opacity: piece.hidden || !shown ? 0.6 : 1 }}>
            <ListRow
              label={name} note={note} active={active} leading={pieceIcon(shown ?? piece)}
              trailing={<span aria-hidden style={{ display: "flex", fontSize: theme.ev.px(18), color: theme.ev.textMuted }}>{piece.hidden ? <LuEyeOff /> : <LuEye />}</span>}
              ariaLabel={`${name}${note ? `, ${note}` : ""}`}
              onPick={() => onSelect(piece.id)} onTrailing={toggle}
              pad={{ ok: t("hud2.editor.legend.pick"), secondary: { label: toggleLabel, onPress: toggle }, options: { label: removeLabel, onPress: remove } }}
            />
            {active && (
              <Focusable flow-children="row" onSecondaryButton={toggle} onSecondaryActionDescription={toggleLabel}
                onOptionsButton={remove} onOptionsActionDescription={removeLabel} style={{ display: "flex", gap: theme.space.sm, paddingLeft: theme.space.lg }}>
                <ActionButton grow label={t("hud2.editor.layers.up")} icon={<LuArrowUp />} disabled={!canMoveLayer(layout, piece.id, -1)} onPress={() => onMove(piece.id, -1)} />
                <ActionButton grow label={t("hud2.editor.layers.down")} icon={<LuArrowDown />} disabled={!canMoveLayer(layout, piece.id, 1)} onPress={() => onMove(piece.id, 1)} />
                <IconButton label={removeLabel} onPress={remove}><LuTrash2 /></IconButton>
              </Focusable>
            )}
          </div>
        );
      })}
    </RowList>
  );
};
