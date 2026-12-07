import { FC, useLayoutEffect, useMemo, useRef, useState } from "react";

import { theme } from "../../theme";
import { groupsOf } from "../core/groups";
import { sampleSnapshot } from "../core/sample";
import type { Capabilities, HudLayout } from "../core/types";
import { ensureFonts } from "./fonts";
import { SCENE } from "./HudPreview";
import { GroupView, type LiveSource } from "./pieces";

/** Height (px) the design is laid out at before it is scaled: large enough that text and rings stay crisp when zoomed. */
const REFERENCE_HEIGHT = 480;
const REFERENCE_ASPECT = 16 / 10;
/** Width over height of the design's box under which `tallBoost` applies. */
const TALL_ASPECT = 0.4;

interface Crop { scale: number; x: number; y: number; cut?: boolean }

/**
 * A design drawn by the overlay's own renderers, zoomed to the box its pieces occupy so it fills the
 * thumbnail instead of sitting small in a corner of a game scene. Sample data unless `source` is given.
 */
export const TemplateThumb: FC<{
  layout: HudLayout;
  width: number;
  height: number;
  capabilities: Capabilities;
  locale: string;
  /** Any CSS background drawn behind the design (defaults to a stand-in game scene). */
  scene?: string;
  /** Live data in place of the sample. */
  source?: LiveSource;
  /** Free space kept around the design, in px. */
  padding?: number;
  /** Zoom limit, so a single small piece is not blown up. */
  maxScale?: number;
  /**
   * Tall, narrow designs are height-limited and end up tiny in a wide thumbnail: with a factor above 1 they
   * zoom that much past the height limit, anchored at the top, and fade out at the bottom edge.
   */
  tallBoost?: number;
}> = ({ layout, width, height, capabilities, locale, scene = SCENE, source, padding = theme.space.md, maxScale = 2.2, tallBoost = 1 }) => {
  const screen = useRef<HTMLDivElement>(null);
  const [crop, setCrop] = useState<Crop | null>(null);
  const sample = useMemo<LiveSource>(() => {
    const snapshot = sampleSnapshot(capabilities);
    return { latest: () => snapshot, subscribe: () => () => undefined };
  }, [capabilities]);
  const groups = useMemo(() => groupsOf(layout, capabilities), [layout, capabilities]);
  const screenWidth = REFERENCE_HEIGHT * REFERENCE_ASPECT;

  useLayoutEffect(() => {
    const node = screen.current;
    if (!node) return undefined;
    ensureFonts(node.ownerDocument);
    let alive = true;
    const measure = () => {
      if (!alive) return;
      const frame = node.getBoundingClientRect();
      const live = frame.width / screenWidth || 1;
      let left = Infinity;
      let top = Infinity;
      let right = -Infinity;
      let bottom = -Infinity;
      node.querySelectorAll<HTMLElement>("[data-piece]").forEach((piece) => {
        const box = piece.getBoundingClientRect();
        if (!box.width || !box.height) return;
        left = Math.min(left, (box.left - frame.left) / live);
        top = Math.min(top, (box.top - frame.top) / live);
        right = Math.max(right, (box.right - frame.left) / live);
        bottom = Math.max(bottom, (box.bottom - frame.top) / live);
      });
      if (!Number.isFinite(left) || right <= left || bottom <= top) {
        const whole = Math.min(width / screenWidth, height / REFERENCE_HEIGHT);
        setCrop({ scale: whole, x: (width - screenWidth * whole) / 2, y: (height - REFERENCE_HEIGHT * whole) / 2 });
        return;
      }
      const fitWidth = (width - padding * 2) / (right - left);
      const fitHeight = (height - padding * 2) / (bottom - top);
      const tall = tallBoost > 1 && (right - left) / (bottom - top) < TALL_ASPECT;
      const scale = Math.min(fitWidth, tall ? fitHeight * tallBoost : fitHeight, maxScale);
      const cut = scale > fitHeight + 0.001;
      const next = { scale, cut, x: (width - (right - left) * scale) / 2 - left * scale, y: cut ? padding - top * scale : (height - (bottom - top) * scale) / 2 - top * scale };
      setCrop((previous) => (previous && Math.abs(previous.scale - next.scale) < 0.001 && Math.abs(previous.x - next.x) < 0.5 && Math.abs(previous.y - next.y) < 0.5 ? previous : next));
    };
    measure();
    // Text changes width once its font arrives.
    void node.ownerDocument.fonts?.ready.then(measure);
    return () => { alive = false; };
  }, [groups, width, height, padding, maxScale, tallBoost, screenWidth, capabilities]);

  return (
    <div aria-hidden style={{ position: "relative", width, height, overflow: "hidden", background: scene, borderRadius: theme.radius.sm, pointerEvents: "none", flex: "0 0 auto",
      ...(crop?.cut ? { maskImage: `linear-gradient(to bottom, #000 calc(100% - ${padding * 2}px), transparent)` } : {}) }}>
      <div ref={screen}
        style={{ position: "absolute", left: 0, top: 0, width: screenWidth, height: REFERENCE_HEIGHT, transformOrigin: "0 0", visibility: crop ? "visible" : "hidden",
          transform: crop ? `translate(${crop.x}px, ${crop.y}px) scale(${crop.scale})` : undefined, ["--pdc-hud-u" as string]: `${REFERENCE_HEIGHT / 100}px` }}>
        {groups.map((group) => <GroupView key={group.key} group={group} source={source ?? sample} locale={locale} />)}
      </div>
    </div>
  );
};
