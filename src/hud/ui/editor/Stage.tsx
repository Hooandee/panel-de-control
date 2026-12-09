import { Focusable, GamepadButton } from "@decky/ui";
import { FC, useCallback, useLayoutEffect, useMemo, useRef, useState, type PointerEvent as ReactPointerEvent } from "react";

import { useLive } from "../../../components/editor";
import type { Direction } from "../../../platform/directional";
import { theme } from "../../../theme";
import { movePiece } from "../../core/editor";
import { groupsOf } from "../../core/groups";
import { pieceAt } from "../../core/hit";
import { resizeSize, setSize } from "../../core/resize";
import { snapBox, type Box } from "../../core/snap";
import type { Anchor, Capabilities, HudLayout } from "../../core/types";
import { GroupView, type LiveSource } from "../pieces";
import type { ControlEvent } from "./canvasControl";

const DRAG_THRESHOLD_PX = 4;
const SNAP_PX = 3;
export const MIN_ZOOM = 1;
export const MAX_ZOOM = 4;
const clampZoom = (zoom: number) => Math.min(MAX_ZOOM, Math.max(MIN_ZOOM, zoom));
const HANDLE_PX = 18;
/** A finger covers about this much of the Deck's screen: touches that near a piece or the corner handle still reach it. */
const TOUCH_PX = 14;
const GRIP_PX = 22;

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
  | { kind: "resize"; pointer: number; startX: number; startY: number; id: string; base: HudLayout; size: number; box: { width: number; height: number }; moved: boolean }
  | { kind: "pan"; pointer: number; startX: number; startY: number; left: number; top: number; moved: boolean };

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
  /** How many times larger than the box the design is drawn; above 1 the stage scrolls, by finger or after the piece chosen. */
  zoom: number;
  onZoom: (zoom: number) => void;
  background: string;
  emptyText: string;
  labels: { resize: string; ok: string; cancel: string };
  /** The editor's X, Y and Menu actions: Steam's footer names only the focused control's descriptions once it has any. */
  footer?: { secondary?: string; options?: string; menu?: string };
  /** A whole drag or grab is one step of history. */
  tx: { begin: () => void; replace: (next: HudLayout) => void; commit: () => void };
  onSelect: (id: string | null) => void;
  onPad: (event: ControlEvent, pad?: PadEvent) => boolean;
  onPadBlur: () => void;
  onMeasured: (measured: Measured) => void;
}

/** The screen the HUD is built on: the same renderers as the overlay, drag and resize with a pointer, pick, grab and move with the pad. */
export const Stage: FC<StageProps> = ({
  layout, shown, selected, mode, source, capabilities, locale, width, height, zoom, onZoom, background, emptyText, labels, footer, tx, onSelect, onPad, onPadBlur, onMeasured,
}) => {
  const frame = useRef<HTMLDivElement>(null);
  const viewport = useRef<HTMLDivElement>(null);
  const pointers = useRef(new Map<number, { x: number; y: number }>());
  const pinch = useRef<{ distance: number; zoom: number } | null>(null);
  const W = width * zoom, H = height * zoom;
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
  }, [shown, width, height, zoom]);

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

  const spread = () => {
    const [a, b] = [...pointers.current.values()];
    return Math.hypot(a.x - b.x, a.y - b.y);
  };
  const onPointerDown = (event: ReactPointerEvent<HTMLDivElement>) => {
    pointers.current.set(event.pointerId, { x: event.clientX, y: event.clientY });
    // A second finger turns whatever the first one began into a pinch.
    if (pointers.current.size === 2) {
      if (drag.current?.moved && drag.current.kind !== "pan") tx.commit();
      drag.current = null;
      setGuides({ x: [], y: [] });
      pinch.current = { distance: spread() || 1, zoom };
      return;
    }
    if (pointers.current.size > 2) return;
    const target = event.target as HTMLElement;
    const stage = frame.current?.getBoundingClientRect();
    const x = stage ? (event.clientX - stage.left) / stage.width : 0;
    const y = stage ? (event.clientY - stage.top) / stage.height : 0;
    // The handle sits at the selection's corner; a finger anywhere near it resizes.
    const corner = selectedBox && stage ? Math.hypot((selectedBox.left + selectedBox.width) * stage.width + 4 - (event.clientX - stage.left), (selectedBox.top + selectedBox.height) * stage.height + 4 - (event.clientY - stage.top)) : Infinity;
    const grip = !!target.closest("[data-handle]") || corner <= GRIP_PX;
    const id = grip ? selected : (target.closest<HTMLElement>("[data-piece]")?.dataset.piece
      ?? (stage ? pieceAt(measured.boxes, x, y, { x: TOUCH_PX / stage.width, y: TOUCH_PX / stage.height }) : null));
    onSelect(id);
    const view = viewport.current;
    if (!id) {
      if (zoom > MIN_ZOOM && view) drag.current = { kind: "pan", pointer: event.pointerId, startX: event.clientX, startY: event.clientY, left: view.scrollLeft, top: view.scrollTop, moved: false };
      return;
    }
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
    if (pointers.current.has(event.pointerId)) pointers.current.set(event.pointerId, { x: event.clientX, y: event.clientY });
    if (pinch.current && pointers.current.size === 2) {
      onZoom(clampZoom(pinch.current.zoom * spread() / pinch.current.distance));
      return;
    }
    const d = drag.current;
    const node = frame.current;
    if (!d || !node || d.pointer !== event.pointerId) return;
    const px = event.clientX - d.startX;
    const py = event.clientY - d.startY;
    if (!d.moved && Math.hypot(px, py) < DRAG_THRESHOLD_PX) return;
    if (d.kind === "pan") {
      d.moved = true;
      if (viewport.current) { viewport.current.scrollLeft = d.left - px; viewport.current.scrollTop = d.top - py; }
      return;
    }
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
    // A few pixels of pull on the stage as drawn: closer zoom, finer placement.
    const snap = snapBox({ ...d.moving, left: d.moving.left + dx, top: d.moving.top + dy }, d.others, { x: SNAP_PX / node.clientWidth, y: SNAP_PX / node.clientHeight });
    setGuides(snap.guides);
    tx.replace(movePiece(d.base, d.id, dx + snap.dx, dy + snap.dy));
  };

  const endDrag = (event?: ReactPointerEvent<HTMLDivElement>) => {
    if (event) pointers.current.delete(event.pointerId);
    if (pinch.current) {
      if (pointers.current.size < 2) pinch.current = null;
      return;
    }
    if (drag.current?.moved && drag.current.kind !== "pan") tx.commit();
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
  const active = mode !== "idle";

  // Zoomed in, the view keeps the chosen piece on screen as the pad picks and moves it; zooming keeps its center.
  const center = useRef({ x: 0.5, y: 0.5 });
  const remember = () => {
    const view = viewport.current;
    if (view) center.current = { x: (view.scrollLeft + view.clientWidth / 2) / (view.scrollWidth || 1), y: (view.scrollTop + view.clientHeight / 2) / (view.scrollHeight || 1) };
  };
  useLayoutEffect(() => {
    const view = viewport.current;
    if (!view) return;
    view.scrollLeft = center.current.x * W - width / 2;
    view.scrollTop = center.current.y * H - height / 2;
  }, [zoom]);
  useLayoutEffect(() => {
    const view = viewport.current;
    if (!view || !selectedBox || zoom <= MIN_ZOOM || drag.current) return;
    const left = selectedBox.left * W, top = selectedBox.top * H, right = left + selectedBox.width * W, bottom = top + selectedBox.height * H;
    const margin = theme.space.lg;
    if (left < view.scrollLeft + margin || right > view.scrollLeft + width - margin) view.scrollLeft = (left + right) / 2 - width / 2;
    if (top < view.scrollTop + margin || bottom > view.scrollTop + height - margin) view.scrollTop = (top + bottom) / 2 - height / 2;
  }, [selectedBox?.left, selectedBox?.top, selectedBox?.width, selectedBox?.height, zoom]);

  return (
    <Focusable
      onActivate={pad.activate}
      onCancelButton={active ? pad.cancel as never : undefined}
      onGamepadDirection={active ? pad.direction as never : undefined}
      onGamepadBlur={pad.blur as never}
      onOKActionDescription={labels.ok}
      onCancelActionDescription={active ? labels.cancel : undefined}
      onSecondaryActionDescription={footer?.secondary}
      onOptionsActionDescription={footer?.options}
      onMenuActionDescription={footer?.menu}
      noFocusRing
      data-pdc-editor-canvas
      data-pdc-has-selection={selectedBox ? "" : undefined}
      style={{ position: "relative", width, height, flex: "0 0 auto", borderRadius: theme.ev.radiusMd, boxShadow: theme.editor.stageShadow }}
    >
      <div ref={viewport} onScroll={remember} style={{ position: "absolute", inset: 0, overflow: "hidden", borderRadius: theme.ev.radiusMd }}>
      <div
        ref={mount}
        data-hud-stage
        data-pdc-own-font
        onPointerDown={onPointerDown}
        onPointerMove={onPointerMove}
        onPointerUp={endDrag}
        onPointerCancel={endDrag}
        style={{
          position: "relative", width: W, height: H, overflow: "hidden", borderRadius: zoom > MIN_ZOOM ? 0 : theme.ev.radiusMd, background,
          touchAction: "none", userSelect: "none", ["--pdc-hud-u" as string]: `${H / 100}px`,
        }}
      >
        {groups.map((group) => <GroupView key={group.key} group={group} source={source} locale={locale} />)}
        {guides.x.map((x) => <div key={`x${x}`} style={{ position: "absolute", top: 0, bottom: 0, left: `${x * 100}%`, width: 1, background: theme.pixel.guide, pointerEvents: "none" }} />)}
        {guides.y.map((y) => <div key={`y${y}`} style={{ position: "absolute", left: 0, right: 0, top: `${y * 100}%`, height: 1, background: theme.pixel.guide, pointerEvents: "none" }} />)}
        {selectedBox && (
          <div className="pdc-ed-selection" style={{
            position: "absolute", pointerEvents: "none", borderRadius: theme.ev.radiusSm, boxSizing: "border-box",
            left: `calc(${selectedBox.left * 100}% - 4px)`, top: `calc(${selectedBox.top * 100}% - 4px)`,
            width: `calc(${selectedBox.width * 100}% + 8px)`, height: `calc(${selectedBox.height * 100}% + 8px)`,
            border: `2px solid ${theme.ev.accent}`,
          }} />
        )}
        {selectedBox && (
          <div data-handle role="slider" aria-label={labels.resize} aria-valuenow={layout.pieces.find((piece) => piece.id === selected)?.style.size}
            style={{
              position: "absolute", width: HANDLE_PX, height: HANDLE_PX, boxSizing: "border-box", borderRadius: HANDLE_PX / 2, cursor: "nwse-resize",
              left: `calc(${(selectedBox.left + selectedBox.width) * 100}% + 4px - ${HANDLE_PX / 2}px)`,
              top: `calc(${(selectedBox.top + selectedBox.height) * 100}% + 4px - ${HANDLE_PX / 2}px)`,
              background: theme.ev.text, boxShadow: `inset 0 0 0 4px ${theme.ev.accent}, 0 1px 4px ${theme.ev.surface}`,
            }} />
        )}
        {layout.pieces.length === 0 && (
          <div style={{ position: "absolute", inset: 0, display: "flex", alignItems: "center", justifyContent: "center", pointerEvents: "none" }}>
            <div style={{ background: theme.ev.surfaceRaised, borderRadius: theme.ev.radiusMd, padding: `${theme.space.md}px ${theme.space.lg}px`, maxWidth: "70%", textAlign: "center", fontSize: theme.ev.fontBody, color: theme.ev.text }}>{emptyText}</div>
          </div>
        )}
      </div>
      </div>
    </Focusable>
  );
};
