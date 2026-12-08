import { Focusable, GamepadButton } from "@decky/ui";
import { FC, useCallback, useLayoutEffect, useMemo, useRef, useState, type PointerEvent as ReactPointerEvent } from "react";
import { LuChevronDown, LuChevronLeft, LuChevronRight, LuChevronUp } from "react-icons/lu";

import { rowChipStyle } from "../../../components/chipStyle";
import { useLive } from "../../../components/editor";
import type { Direction } from "../../../platform/directional";
import { theme } from "../../../theme";
import { movePiece } from "../../core/editor";
import { groupsOf } from "../../core/groups";
import { resizeSize, setSize } from "../../core/resize";
import { snapBox, type Box } from "../../core/snap";
import type { Anchor, Capabilities, HudLayout } from "../../core/types";
import { GroupView, type LiveSource } from "../pieces";
import type { ControlEvent } from "./canvasControl";

const DRAG_THRESHOLD_PX = 4;
const HANDLE_PX = 18;
const CHIP_PX = 22;
const BAR_PX = 28;

export interface Measured { boxes: Record<string, Box>; groups: Record<string, Box> }

export interface PadEvent { detail: { button: number }; preventDefault: () => void; stopPropagation: () => void }

function directionOf(button: number): Direction | undefined {
  switch (button) {
    case GamepadButton.DIR_UP: return "up";
    case GamepadButton.DIR_DOWN: return "down";
    case GamepadButton.DIR_LEFT: return "left";
    case GamepadButton.DIR_RIGHT: return "right";
    default: return undefined;
  }
}

function anchorPoint(box: Box, anchor: Anchor): { x: number; y: number } {
  const x = anchor === "tl" || anchor === "bl" ? box.left : anchor === "tr" || anchor === "br" ? box.left + box.width : box.left + box.width / 2;
  const y = anchor === "tl" || anchor === "tr" || anchor === "tc" ? box.top : box.top + box.height;
  return { x, y };
}

/** Each piece's on-screen anchor point, which free mode keeps when a stacked design is unstacked. */
export function measuredAnchors(layout: HudLayout, measured: Measured): Record<string, { x: number; y: number }> {
  return Object.fromEntries(layout.pieces.filter((piece) => measured.boxes[piece.id]).map((piece) => [piece.id, anchorPoint(measured.boxes[piece.id], piece.anchor)]));
}

function measure(root: HTMLElement): Measured {
  const frame = root.getBoundingClientRect();
  const normalize = (rect: DOMRect): Box => ({
    left: (rect.left - frame.left) / frame.width, top: (rect.top - frame.top) / frame.height,
    width: rect.width / frame.width, height: rect.height / frame.height,
  });
  const boxes: Record<string, Box> = {};
  root.querySelectorAll<HTMLElement>("[data-piece]").forEach((node) => { boxes[node.dataset.piece!] = normalize(node.getBoundingClientRect()); });
  const groups: Record<string, Box> = {};
  root.querySelectorAll<HTMLElement>("[data-group]").forEach((node) => { groups[node.dataset.group!] = normalize(node.getBoundingClientRect()); });
  return { boxes, groups };
}

type Drag =
  | { kind: "move"; pointer: number; startX: number; startY: number; id: string; base: HudLayout; moving: Box; others: Box[]; moved: boolean }
  | { kind: "resize"; pointer: number; startX: number; startY: number; id: string; base: HudLayout; size: number; box: { width: number; height: number }; moved: boolean };

export interface StageProps {
  layout: HudLayout;
  /** The design as drawn: hidden pieces appear faded so they can still be picked. */
  shown: HudLayout;
  selected: string | null;
  mode: "idle" | "pick" | "grab";
  source: LiveSource;
  /** Pieces whose metric the machine does not have are not drawn. */
  capabilities?: Capabilities;
  locale: string;
  width: number;
  height: number;
  background: string;
  /** The selected piece's name, shown on a chip beside it. */
  selectedName: string;
  emptyText: string;
  labels: { resize: string; before: string; after: string; order: string; ok: string; cancel: string };
  /** A whole drag or grab is one step of history. */
  tx: { begin: () => void; replace: (next: HudLayout) => void; commit: () => void };
  onSelect: (id: string | null) => void;
  onPad: (event: ControlEvent, pad?: PadEvent) => boolean;
  onPadBlur: () => void;
  onReorder: (delta: -1 | 1) => void;
  onMeasured: (measured: Measured) => void;
}

/** The screen the HUD is built on: the same renderers as the overlay, drag and resize with a pointer, pick, grab and move with the pad. */
export const Stage: FC<StageProps> = ({
  layout, shown, selected, mode, source, capabilities, locale, width, height, background, selectedName, emptyText, labels, tx, onSelect, onPad, onPadBlur, onReorder, onMeasured,
}) => {
  const frame = useRef<HTMLDivElement>(null);
  const [measured, setMeasured] = useState<Measured>({ boxes: {}, groups: {} });
  const [guides, setGuides] = useState<{ x: number[]; y: number[] }>({ x: [], y: [] });
  const drag = useRef<Drag | null>(null);
  const groups = useMemo(() => groupsOf(shown, capabilities), [shown, capabilities]);
  const report = useRef(onMeasured);
  report.current = onMeasured;

  useLayoutEffect(() => {
    if (!frame.current || !height) return;
    const next = measure(frame.current);
    setMeasured(next);
    report.current(next);
  }, [shown, width, height]);

  const groupOf = (id: string) => groups.find((group) => group.pieces.some((piece) => piece.id === id));
  const movingBox = (id: string): Box | undefined => {
    if (layout.mode === "free") return measured.boxes[id];
    const group = groupOf(id);
    return group ? measured.groups[group.key] : undefined;
  };
  const otherBoxes = (id: string): Box[] => {
    if (layout.mode === "free") return layout.pieces.filter((piece) => piece.id !== id).map((piece) => measured.boxes[piece.id]).filter(Boolean);
    const own = groupOf(id)?.key;
    return groups.filter((group) => group.key !== own).map((group) => measured.groups[group.key]).filter(Boolean);
  };

  const onPointerDown = (event: ReactPointerEvent<HTMLDivElement>) => {
    const target = event.target as HTMLElement;
    const grip = target.closest<HTMLElement>("[data-handle]");
    const piece = target.closest<HTMLElement>("[data-piece]");
    const id = grip ? selected : piece?.dataset.piece ?? null;
    onSelect(id);
    if (!id) return;
    const common = { pointer: event.pointerId, startX: event.clientX, startY: event.clientY, id, base: layout, moved: false };
    const own = layout.pieces.find((candidate) => candidate.id === id);
    const box = measured.boxes[id];
    if (grip && own && box) {
      drag.current = { ...common, kind: "resize", size: own.style.size, box: { width: box.width * width, height: box.height * height } };
      return;
    }
    const moving = movingBox(id);
    if (moving) drag.current = { ...common, kind: "move", moving, others: otherBoxes(id) };
  };

  const onPointerMove = (event: ReactPointerEvent<HTMLDivElement>) => {
    const d = drag.current;
    const node = frame.current;
    if (!d || !node || d.pointer !== event.pointerId) return;
    const px = event.clientX - d.startX;
    const py = event.clientY - d.startY;
    if (!d.moved && Math.hypot(px, py) < DRAG_THRESHOLD_PX) return;
    if (!d.moved) {
      d.moved = true;
      tx.begin();
      try {
        node.setPointerCapture?.(event.pointerId);
      } catch {
        /* the pointer already left; the drag still follows the moves that reach the canvas */
      }
    }
    if (d.kind === "resize") {
      tx.replace(setSize(d.base, d.id, resizeSize(d.size, d.box, { dx: px, dy: py })));
      return;
    }
    const dx = px / node.clientWidth;
    const dy = py / node.clientHeight;
    const snap = snapBox({ ...d.moving, left: d.moving.left + dx, top: d.moving.top + dy }, d.others);
    setGuides(snap.guides);
    tx.replace(movePiece(d.base, d.id, dx + snap.dx, dy + snap.dy));
  };

  const endDrag = () => {
    if (drag.current?.moved) tx.commit();
    drag.current = null;
    setGuides({ x: [], y: [] });
  };

  const pad = {
    activate: useLive(() => onPad({ type: "activate" })),
    cancel: useLive((event: PadEvent) => onPad({ type: "cancel" }, event)),
    direction: useLive((event: PadEvent) => {
      const direction = directionOf(event.detail.button);
      return direction ? onPad({ type: "direction", direction }, event) : false;
    }),
    blur: useLive(onPadBlur),
  };
  const mount = useCallback((node: HTMLDivElement | null) => { frame.current = node; }, []);

  const selectedBox = selected ? measured.boxes[selected] ?? (() => {
    const group = groupOf(selected);
    return group ? measured.groups[group.key] : undefined;
  })() : undefined;
  const crowded = layout.mode === "stack" && selected !== null && (groupOf(selected)?.pieces.length ?? 0) > 1;
  const column = (layout.flow ?? "row") === "column";
  // The name chip and the reorder buttons sit beside the piece, on the side with more room, so they never cover its neighbours in a stack.
  const beside: "left" | "right" = selectedBox && selectedBox.left + selectedBox.width / 2 > 0.5 ? "left" : "right";
  const active = mode !== "idle";

  return (
    <Focusable
      onActivate={pad.activate}
      onCancelButton={active ? pad.cancel as never : undefined}
      onGamepadDirection={active ? pad.direction as never : undefined}
      onGamepadBlur={pad.blur as never}
      onOKActionDescription={labels.ok}
      onCancelActionDescription={active ? labels.cancel : undefined}
      style={{ position: "relative", width, height, flex: "0 0 auto", borderRadius: theme.radius.md, transition: "box-shadow 160ms ease",
        boxShadow: active ? `0 0 0 2px ${theme.color.accent}, ${theme.editor.stageShadow}` : theme.editor.stageShadow }}
    >
      <div
        ref={mount}
        data-hud-stage
        onPointerDown={onPointerDown}
        onPointerMove={onPointerMove}
        onPointerUp={endDrag}
        onPointerCancel={endDrag}
        style={{
          position: "absolute", inset: 0, overflow: "hidden", borderRadius: theme.radius.md, background,
          touchAction: "none", userSelect: "none", ["--pdc-hud-u" as string]: `${height / 100}px`,
        }}
      >
        {groups.map((group) => <GroupView key={group.key} group={group} source={source} locale={locale} />)}
        {guides.x.map((x) => <div key={`x${x}`} style={{ position: "absolute", top: 0, bottom: 0, left: `${x * 100}%`, width: 1, background: theme.pixel.guide, pointerEvents: "none" }} />)}
        {guides.y.map((y) => <div key={`y${y}`} style={{ position: "absolute", left: 0, right: 0, top: `${y * 100}%`, height: 1, background: theme.pixel.guide, pointerEvents: "none" }} />)}
        {selectedBox && (
          <div style={{
            position: "absolute", pointerEvents: "none", borderRadius: theme.radius.sm, boxSizing: "border-box",
            left: `calc(${selectedBox.left * 100}% - 4px)`, top: `calc(${selectedBox.top * 100}% - 4px)`,
            width: `calc(${selectedBox.width * 100}% + 8px)`, height: `calc(${selectedBox.height * 100}% + 8px)`,
            border: `${theme.stroke}px solid ${theme.color.accent}`, transition: "box-shadow 160ms ease",
            boxShadow: mode === "grab" ? `0 0 14px rgba(${theme.color.accentRgb},0.6)` : "none",
          }} />
        )}
        {selectedBox && (
          <div data-handle role="slider" aria-label={labels.resize} aria-valuenow={layout.pieces.find((piece) => piece.id === selected)?.style.size}
            style={{
              position: "absolute", width: HANDLE_PX, height: HANDLE_PX, boxSizing: "border-box", borderRadius: HANDLE_PX / 2, cursor: "nwse-resize",
              left: `calc(${(selectedBox.left + selectedBox.width) * 100}% + 4px - ${HANDLE_PX / 2}px)`,
              top: `calc(${(selectedBox.top + selectedBox.height) * 100}% + 4px - ${HANDLE_PX / 2}px)`,
              background: theme.color.textPrimary, boxShadow: `inset 0 0 0 4px ${theme.color.accent}, 0 1px 4px ${theme.color.surface}`,
            }} />
        )}
        {selectedBox && (
          <div onPointerDown={(event) => event.stopPropagation()} style={{
            position: "absolute", display: "flex", flexDirection: "column", gap: 4, top: `calc(${selectedBox.top * 100}% - 4px)`, maxWidth: "60%",
            alignItems: beside === "right" ? "flex-start" : "flex-end",
            ...(beside === "right" ? { left: `calc(${(selectedBox.left + selectedBox.width) * 100}% + ${HANDLE_PX + 8}px)` } : { right: `calc(${(1 - selectedBox.left) * 100}% + 12px)` }),
          }}>
            <span style={{
              pointerEvents: "none", display: "flex", alignItems: "center", height: CHIP_PX, boxSizing: "border-box", padding: "0 8px", whiteSpace: "nowrap",
              borderRadius: theme.radius.sm, background: theme.color.surfaceRaised, color: theme.color.textPrimary, boxShadow: `inset 0 0 0 1px ${theme.color.accent}`,
              fontSize: theme.font.caption, fontWeight: 700,
            }}>{selectedName}</span>
            {crowded && (
              <div role="group" aria-label={labels.order} title={labels.order}
                style={{ display: "flex", alignItems: "center", gap: 2, height: BAR_PX - 6, padding: "0 2px", borderRadius: theme.radius.sm, background: theme.color.surfaceRaised, boxShadow: `inset 0 0 0 1px ${theme.color.outline}` }}>
                {([-1, 1] as const).map((delta) => (
                  <div key={delta} role="button" aria-label={delta < 0 ? labels.before : labels.after} title={delta < 0 ? labels.before : labels.after} onClick={() => onReorder(delta)}
                    style={{ ...rowChipStyle(false), padding: "0 6px", color: theme.color.textPrimary, background: "transparent", boxShadow: "none", height: "100%" }}>
                    {column ? (delta < 0 ? <LuChevronUp /> : <LuChevronDown />) : (delta < 0 ? <LuChevronLeft /> : <LuChevronRight />)}
                  </div>
                ))}
              </div>
            )}
          </div>
        )}
        {layout.pieces.length === 0 && (
          <div style={{ position: "absolute", inset: 0, display: "flex", alignItems: "center", justifyContent: "center", pointerEvents: "none" }}>
            <div style={{ ...theme.card, padding: `${theme.space.md}px ${theme.space.lg}px`, maxWidth: "70%", textAlign: "center", fontSize: theme.font.body, color: theme.color.textPrimary }}>{emptyText}</div>
          </div>
        )}
      </div>
    </Focusable>
  );
};
