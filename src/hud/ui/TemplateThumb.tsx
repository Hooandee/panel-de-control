import { FC, useLayoutEffect, useMemo, useRef, useState } from "react";

import { theme } from "../../theme";
import { groupsOf } from "../core/groups";
import { sampleSnapshot } from "../core/sample";
import type { Capabilities, HudLayout } from "../core/types";
import { ensureFonts } from "./fonts";
import { GroupView, type LiveSource } from "./pieces";

/** Height (px) the design is laid out at before it is scaled: large enough that text and rings stay crisp when zoomed. */
const REFERENCE_HEIGHT = 480;
const REFERENCE_ASPECT = 16 / 10;
/** How many times narrower than the thumbnail's own proportion a design must be for `boost` to zoom into it. */
const TALL_RATIO = 0.4;
/** How many times wider than the thumbnail's own proportion a design must be for `boost` to zoom into it. */
const WIDE_RATIO = 2.2;

/** Which edges of the thumbnail cut through the design (each fades out). */
export interface Crop { scale: number; x: number; y: number; cut?: { top?: boolean; bottom?: boolean; left?: boolean; right?: boolean } }

export interface CropOptions { width: number; height: number; padding: number; maxScale: number; boost: number; align: "start" | "center" | "end" }

/**
 * Zoom for the box the pieces occupy. A design much taller or wider than the thumbnail would come out tiny when fitted
 * whole: with `boost` above 1 it zooms that much further and is cut, kept at its top (tall) or at the side it is anchored to (wide).
 */
export function cropFor(box: { left: number; top: number; right: number; bottom: number }, { width, height, padding, maxScale, boost, align }: CropOptions): Crop {
  const w = box.right - box.left;
  const h = box.bottom - box.top;
  const fitWidth = (width - padding * 2) / w;
  const fitHeight = (height - padding * 2) / h;
  const aspect = w / h;
  const room = (width - padding * 2) / (height - padding * 2);
  const tall = boost > 1 && aspect < room * TALL_RATIO;
  const wide = boost > 1 && aspect > room * WIDE_RATIO;
  const scale = Math.min(wide ? fitWidth * boost : fitWidth, tall ? fitHeight * boost : fitHeight, maxScale);
  const cutY = scale > fitHeight + 0.001;
  const cutX = scale > fitWidth + 0.001;
  const centeredX = (width - w * scale) / 2 - box.left * scale;
  const x = !cutX ? centeredX : align === "start" ? padding - box.left * scale : align === "end" ? width - padding - box.right * scale : centeredX;
  const y = cutY ? padding - box.top * scale : (height - h * scale) / 2 - box.top * scale;
  const cut = cutX || cutY ? { ...(cutY ? { bottom: true } : {}), ...(cutX ? { left: align !== "start", right: align !== "end" } : {}) } : undefined;
  return { scale, x, y, ...(cut ? { cut } : {}) };
}

const ALIGN: Record<HudLayout["pieces"][number]["anchor"], CropOptions["align"]> = { tl: "start", bl: "start", tr: "end", br: "end", tc: "center", bc: "center" };

function fadeOf(cut: Crop["cut"], padding: number): string | undefined {
  if (!cut) return undefined;
  const edge = `${padding * 2}px`;
  const masks: string[] = [];
  if (cut.bottom) masks.push(`linear-gradient(to bottom, #000 calc(100% - ${edge}), transparent)`);
  if (cut.left || cut.right) masks.push(`linear-gradient(to right, ${cut.left ? `transparent, #000 ${edge}` : "#000"}, ${cut.right ? `#000 calc(100% - ${edge}), transparent` : "#000"})`);
  return masks.join(", ");
}

/** A dim night scene behind the thumbnails: dark enough that light figures read as they do in a game, light enough that dark plates keep their edge. */
export const THUMB_SCENE = [
  "radial-gradient(120% 70% at 72% 112%, #18241f 0 40%, transparent 41%)",
  "radial-gradient(90% 60% at 18% 106%, #121c18 0 45%, transparent 46%)",
  "radial-gradient(circle at 64% 30%, #c9d6ff38 0 4%, #8fa3d622 9%, transparent 18%)",
  "linear-gradient(180deg, #2b3552 0%, #34395a 38%, #2d3047 62%, #161b26 100%)",
].join(", ");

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
   * Designs far taller or wider than the thumbnail end up tiny when fitted whole: with a factor above 1 they zoom
   * that much further, kept at their top or at the side they are anchored to, and fade out where they are cut.
   */
  boost?: number;
}> = ({ layout, width, height, capabilities, locale, scene = THUMB_SCENE, source, padding = theme.space.md, maxScale = 2.2, boost = 1 }) => {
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
      const next = cropFor({ left, top, right, bottom }, { width, height, padding, maxScale, boost, align: ALIGN[layout.pieces[0]?.anchor ?? "tl"] });
      setCrop((previous) => (previous && Math.abs(previous.scale - next.scale) < 0.001 && Math.abs(previous.x - next.x) < 0.5 && Math.abs(previous.y - next.y) < 0.5 ? previous : next));
    };
    measure();
    // Text changes width once its font arrives.
    void node.ownerDocument.fonts?.ready.then(measure);
    return () => { alive = false; };
  }, [groups, width, height, padding, maxScale, boost, screenWidth, capabilities, layout]);

  return (
    <div aria-hidden style={{ position: "relative", width, height, overflow: "hidden", background: scene, borderRadius: theme.radius.sm, pointerEvents: "none", flex: "0 0 auto",
      ...(crop?.cut ? { maskImage: fadeOf(crop.cut, padding), WebkitMaskImage: fadeOf(crop.cut, padding), maskComposite: "intersect", WebkitMaskComposite: "source-in" } : {}) }}>
      <div ref={screen}
        style={{ position: "absolute", left: 0, top: 0, width: screenWidth, height: REFERENCE_HEIGHT, transformOrigin: "0 0", visibility: crop ? "visible" : "hidden",
          transform: crop ? `translate(${crop.x}px, ${crop.y}px) scale(${crop.scale})` : undefined, ["--pdc-hud-u" as string]: `${REFERENCE_HEIGHT / 100}px` }}>
        {groups.map((group) => <GroupView key={group.key} group={group} source={source ?? sample} locale={locale} />)}
      </div>
    </div>
  );
};
