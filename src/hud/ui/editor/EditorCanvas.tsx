import { Focusable, GamepadButton } from "@decky/ui";
import { FC, useCallback, useLayoutEffect, useMemo, useRef, useState, type PointerEvent as ReactPointerEvent } from "react";

import type { Direction } from "../../../platform/directional";
import { theme } from "../../../theme";
import { movePiece, placePiece } from "../../core/editor";
import { groupsOf } from "../../core/groups";
import { snapBox, type Box } from "../../core/snap";
import type { Anchor, HudLayout } from "../../core/types";
import { SCENE } from "../HudPreview";
import { GroupView, type LiveSource } from "../pieces";
import { IDLE, controlStep, type ControlEvent, type ControlState } from "./canvasControl";

const DRAG_THRESHOLD_PX = 4;

interface Measured { boxes: Record<string, Box>; groups: Record<string, Box> }

interface PadEvent { detail: { button: number }; preventDefault: () => void; stopPropagation: () => void }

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

interface Drag { pointer: number; startX: number; startY: number; id: string; base: HudLayout; moving: Box; others: Box[]; moved: boolean }

export const EditorCanvas: FC<{
  layout: HudLayout;
  selected: string | null;
  source: LiveSource;
  locale: string;
  hint: (mode: ControlState["mode"]) => string;
  onSelect: (id: string | null) => void;
  onChange: (layout: HudLayout) => void;
  onMeasured?: (measured: Measured) => void;
}> = ({ layout, selected, source, locale, hint, onSelect, onChange, onMeasured }) => {
  const frame = useRef<HTMLDivElement>(null);
  const [height, setHeight] = useState(0);
  const [measured, setMeasured] = useState<Measured>({ boxes: {}, groups: {} });
  const [guides, setGuides] = useState<{ x: number[]; y: number[] }>({ x: [], y: [] });
  const [control, setControl] = useState<ControlState>(IDLE);
  const drag = useRef<Drag | null>(null);
  const grabbedFrom = useRef<HudLayout | null>(null);
  const groups = useMemo(() => groupsOf(layout), [layout]);

  useLayoutEffect(() => {
    const node = frame.current;
    if (!node) return;
    const update = () => setHeight(node.clientHeight);
    update();
    const Observer = node.ownerDocument.defaultView?.ResizeObserver ?? ResizeObserver;
    const observer = new Observer(update);
    observer.observe(node);
    return () => observer.disconnect();
  }, []);

  const reportMeasured = useRef(onMeasured);
  reportMeasured.current = onMeasured;
  useLayoutEffect(() => {
    if (!frame.current || !height) return;
    const next = measure(frame.current);
    setMeasured(next);
    reportMeasured.current?.(next);
  }, [layout, height]);

  const groupOf = useCallback((id: string) => groups.find((group) => group.pieces.some((piece) => piece.id === id)), [groups]);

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
    const target = (event.target as HTMLElement).closest<HTMLElement>("[data-piece]");
    const id = target?.dataset.piece ?? null;
    onSelect(id);
    const moving = id ? movingBox(id) : undefined;
    if (!id || !moving) return;
    drag.current = { pointer: event.pointerId, startX: event.clientX, startY: event.clientY, id, base: layout, moving, others: otherBoxes(id), moved: false };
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
      try {
        node.setPointerCapture?.(event.pointerId);
      } catch {
        /* the pointer already left; the drag still follows the moves that reach the canvas */
      }
    }
    const dx = px / node.clientWidth;
    const dy = py / node.clientHeight;
    const snap = snapBox({ ...d.moving, left: d.moving.left + dx, top: d.moving.top + dy }, d.others);
    setGuides(snap.guides);
    onChange(movePiece(d.base, d.id, dx + snap.dx, dy + snap.dy));
  };

  const endDrag = () => {
    drag.current = null;
    setGuides({ x: [], y: [] });
  };

  const points = useMemo(
    () => layout.pieces.filter((piece) => measured.boxes[piece.id]).map((piece) => {
      const box = measured.boxes[piece.id];
      return { code: piece.id, x: box.left + box.width / 2, y: box.top + box.height / 2 };
    }),
    [layout, measured],
  );

  const handle = (event: ControlEvent, pad?: PadEvent): boolean => {
    const step = controlStep(control, event, points);
    setControl(step.state);
    const action = step.action;
    if (action?.type === "select") onSelect(action.id);
    if (action?.type === "grab") grabbedFrom.current = layout;
    if (action?.type === "move") onChange(movePiece(layout, action.id, action.dx, action.dy));
    if (action?.type === "revert" && grabbedFrom.current) {
      const piece = grabbedFrom.current.pieces.find((candidate) => candidate.id === action.id);
      if (piece) onChange(placePiece(layout, action.id, piece.x, piece.y));
    }
    if (step.consumed && pad) {
      pad.preventDefault();
      pad.stopPropagation();
    }
    return step.consumed;
  };

  const selectedBox = selected ? (layout.mode === "free" ? measured.boxes[selected] : (() => {
    const group = groupOf(selected);
    return group ? measured.boxes[selected] ?? measured.groups[group.key] : undefined;
  })()) : undefined;

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 6, minWidth: 0, flex: 1 }}>
      <Focusable
        onActivate={() => handle({ type: "activate" })}
        onCancelButton={control.mode === "idle" ? undefined : ((event: PadEvent) => handle({ type: "cancel" }, event)) as never}
        onGamepadDirection={control.mode === "idle" ? undefined : ((event: PadEvent) => {
          const direction = directionOf(event.detail.button);
          return direction ? handle({ type: "direction", direction }, event) : false;
        }) as never}
        onButtonDown={control.mode === "grab" ? ((event: PadEvent) => {
          const button = event.detail.button;
          if (button !== GamepadButton.BUMPER_LEFT && button !== GamepadButton.BUMPER_RIGHT) return;
          handle({ type: "shoulder", direction: button === GamepadButton.BUMPER_LEFT ? "left" : "right" }, event);
        }) as never : undefined}
        onBlur={() => setControl(IDLE)}
        style={{ borderRadius: 10, outline: control.mode === "idle" ? undefined : `2px solid ${theme.color.accent}` }}
      >
        <div
          ref={frame}
          onPointerDown={onPointerDown}
          onPointerMove={onPointerMove}
          onPointerUp={endDrag}
          onPointerCancel={endDrag}
          style={{
            position: "relative", width: "100%", aspectRatio: "16 / 10", overflow: "hidden", borderRadius: 10,
            background: SCENE, touchAction: "none", userSelect: "none",
            ["--pdc-hud-u" as string]: `${height / 100}px`,
          }}
        >
          {groups.map((group) => <GroupView key={group.key} group={group} source={source} locale={locale} />)}
          {guides.x.map((x) => <div key={`x${x}`} style={{ position: "absolute", top: 0, bottom: 0, left: `${x * 100}%`, width: 1, background: "#ff4fd8", pointerEvents: "none" }} />)}
          {guides.y.map((y) => <div key={`y${y}`} style={{ position: "absolute", left: 0, right: 0, top: `${y * 100}%`, height: 1, background: "#ff4fd8", pointerEvents: "none" }} />)}
          {selectedBox && (
            <div
              style={{
                position: "absolute", pointerEvents: "none", borderRadius: 6,
                left: `calc(${selectedBox.left * 100}% - 4px)`, top: `calc(${selectedBox.top * 100}% - 4px)`,
                width: `calc(${selectedBox.width * 100}% + 8px)`, height: `calc(${selectedBox.height * 100}% + 8px)`,
                outline: `2px ${control.mode === "grab" ? "solid" : "dashed"} ${theme.color.accent}`,
              }}
            />
          )}
        </div>
      </Focusable>
      <div style={{ fontSize: theme.font.caption, color: theme.color.textMuted, textAlign: "center" }}>{hint(control.mode)}</div>
    </div>
  );
};
