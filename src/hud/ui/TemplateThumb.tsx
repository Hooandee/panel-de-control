import { FC, useLayoutEffect, useMemo, useRef, useState } from "react";

import { theme } from "../../theme";
import { groupsOf } from "../core/groups";
import { sampleSnapshot } from "../core/sample";
import type { Capabilities, HudLayout } from "../core/types";
import { THUMB_SCENE } from "../core/palettes";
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

export interface CropOptions { width: number; height: number; padding: number; maxScale: number; boost: number; align: "start" | "center" | "end"; boostWide?: boolean }

/**
 * Zoom for the box the pieces occupy. A design much taller or wider than the thumbnail would come out tiny when fitted
 * whole: with `boost` above 1 it zooms that much further and is cut, kept at its top (tall) or at the side it is anchored to (wide).
 */
export function cropFor(box: { left: number; top: number; right: number; bottom: number }, { width, height, padding, maxScale, boost, align, boostWide = true }: CropOptions): Crop {
  const w = box.right - box.left;
  const h = box.bottom - box.top;
  const fitWidth = (width - padding * 2) / w;
  const fitHeight = (height - padding * 2) / h;
  const aspect = w / h;
  const room = (width - padding * 2) / (height - padding * 2);
  const tall = boost > 1 && aspect < room * TALL_RATIO;
  const wide = boost > 1 && boostWide && aspect > room * WIDE_RATIO;
  const scale = Math.min(wide ? fitWidth * boost : fitWidth, tall ? fitHeight * boost : fitHeight, maxScale);
  const cutY = scale > fitHeight + 0.001;
  const cutX = scale > fitWidth + 0.001;
  const centeredX = (width - w * scale) / 2 - box.left * scale;
  const x = !cutX ? centeredX : align === "start" ? padding - box.left * scale : align === "end" ? width - padding - box.right * scale : centeredX;
  const y = cutY ? padding - box.top * scale : (height - h * scale) / 2 - box.top * scale;
  const cut = cutX || cutY ? { ...(cutY ? { bottom: true } : {}), ...(cutX ? { left: align !== "start", right: align !== "end" } : {}) } : undefined;
  return { scale, x, y, ...(cut ? { cut } : {}) };
}

// The zoom found for a design at a size, kept so the menu opened again draws it at once, without a hidden first pass.
// Keyed by content: the design in use arrives as a fresh object on every render of the menu.
const crops = new Map<string, Crop>();
const CROPS_KEPT = 200;

const ALIGN: Record<HudLayout["pieces"][number]["anchor"], CropOptions["align"]> = { tl: "start", bl: "start", tr: "end", br: "end", tc: "center", bc: "center" };

function fadeOf(cut: Crop["cut"], padding: number): string | undefined {
  if (!cut) return undefined;
  const edge = `${padding * 2}px`;
  const masks: string[] = [];
  if (cut.bottom) masks.push(`linear-gradient(to bottom, #000 calc(100% - ${edge}), transparent)`);
  if (cut.left || cut.right) masks.push(`linear-gradient(to right, ${cut.left ? `transparent, #000 ${edge}` : "#000"}, ${cut.right ? `#000 calc(100% - ${edge}), transparent` : "#000"})`);
  return masks.join(", ");
}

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
  /** Any CSS background drawn behind the design (defaults to the shared test scene). */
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
  /** With `false`, `boost` zooms only into tall designs and wide ones always show whole. */
  boostWide?: boolean;
}> = ({ layout, width, height, capabilities, locale, scene, source, padding = theme.space.md, maxScale = 2.2, boost = 1, boostWide = true }) => {
  const screen = useRef<HTMLDivElement>(null);
  const cropKey = useMemo(() => `${width}x${height}:${padding}:${maxScale}:${boost}:${boostWide}:${locale}:${Object.keys(capabilities).filter((metric) => capabilities[metric as keyof Capabilities] === false).join()}:${JSON.stringify(layout)}`,
    [width, height, padding, maxScale, boost, boostWide, locale, capabilities, layout]);
  // A measure stands only for the key it was taken for: another design or size shows its own, cached or not yet taken.
  const [measured, setMeasured] = useState<{ key: string; crop: Crop } | null>(null);
  const crop = measured?.key === cropKey ? measured.crop : crops.get(cropKey) ?? null;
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
    // Already measured with its fonts in: measuring again would force a layout for the same answer.
    if (crops.has(cropKey)) return undefined;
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
        setMeasured({ key: cropKey, crop: { scale: whole, x: (width - screenWidth * whole) / 2, y: (height - REFERENCE_HEIGHT * whole) / 2 } });
        return;
      }
      const next = cropFor({ left, top, right, bottom }, { width, height, padding, maxScale, boost, boostWide, align: ALIGN[layout.pieces[0]?.anchor ?? "tl"] });
      // Kept only once its fonts are in: a measure taken with fallback fonts would be reused at the wrong size.
      if (node.ownerDocument.fonts?.status === "loaded") {
        crops.delete(cropKey);
        crops.set(cropKey, next);
        if (crops.size > CROPS_KEPT) crops.delete(crops.keys().next().value!);
      }
      setMeasured((previous) => (previous?.key === cropKey && Math.abs(previous.crop.scale - next.scale) < 0.001 && Math.abs(previous.crop.x - next.x) < 0.5 && Math.abs(previous.crop.y - next.y) < 0.5 ? previous : { key: cropKey, crop: next }));
    };
    measure();
    // Text changes width once its font arrives.
    void node.ownerDocument.fonts?.ready.then(measure);
    return () => { alive = false; };
  }, [groups, width, height, padding, maxScale, boost, boostWide, screenWidth, capabilities, layout, cropKey]);

  return (
    <div aria-hidden data-pdc-own-font style={{ position: "relative", width, height, overflow: "hidden", background: scene ?? THUMB_SCENE, borderRadius: theme.radius.sm, pointerEvents: "none", flex: "0 0 auto" }}>
      {/* Only the design fades where it is cut: the scene and the corners stay the same on every thumbnail. */}
      <div style={{ position: "absolute", inset: 0,
        ...(crop?.cut ? { maskImage: fadeOf(crop.cut, padding), WebkitMaskImage: fadeOf(crop.cut, padding), maskComposite: "intersect", WebkitMaskComposite: "source-in" } : {}) }}>
      <div ref={screen}
        style={{ position: "absolute", left: 0, top: 0, width: screenWidth, height: REFERENCE_HEIGHT, transformOrigin: "0 0", visibility: crop ? "visible" : "hidden",
          transform: crop ? `translate(${crop.x}px, ${crop.y}px) scale(${crop.scale})` : undefined, ["--pdc-hud-u" as string]: `${REFERENCE_HEIGHT / 100}px` }}>
        {groups.map((group) => <GroupView key={group.key} group={group} source={source ?? sample} locale={locale} />)}
      </div>
      </div>
    </div>
  );
};
