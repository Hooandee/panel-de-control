// A generative ink bonsai: the same seed always grows the same tree; hours of play add stages and
// the month sets the season. Shading goes on the art layer (dithered), the trunk outline on ink.

import type { Surface } from "./surface";

export const STAGE_HOURS = [0, 3, 15, 60, 200];

export function bonsaiStage(hours: number): number {
  let stage = 0;
  STAGE_HOURS.forEach((min, i) => { if (hours >= min) stage = i; });
  return stage;
}

/** mulberry32: small, fast and stable across engines, so a tree never changes between renders. */
export function rng(seed: number): () => number {
  let a = seed >>> 0;
  return () => {
    a = (a + 0x6d2b79f5) >>> 0;
    let t = a;
    t = Math.imul(t ^ (t >>> 15), t | 1);
    t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

type Season = "winter" | "spring" | "summer" | "autumn";

export function season(month: number): Season {
  if (month === 11 || month <= 1) return "winter";
  if (month <= 4) return "spring";
  if (month <= 7) return "summer";
  return "autumn";
}

interface Options { seed: number; stage: number; month: number; x: number; y: number; w: number; h: number }

export function drawBonsai(s: Surface, o: Options): void {
  const art = s.art;
  const ink = s.ink;
  const random = rng(o.seed);
  const when = season(o.month);
  const gauss = () => (random() + random() + random() - 1.5) / 1.5;
  const scale = Math.min(o.w / 410, o.h / 480);
  const cx = o.x + o.w / 2;
  const ground = o.y + o.h - 60 * scale;
  s.usesArt = true;

  // A pale moon behind the tree, shaded so the dithering gives it texture.
  const moonX = o.x + o.w * 0.72;
  const moonY = o.y + 90 * scale;
  const halo = art.createRadialGradient(moonX, moonY, 18 * scale, moonX, moonY, 90 * scale);
  halo.addColorStop(0, "rgb(225,225,225)");
  halo.addColorStop(1, "rgb(255,255,255)");
  art.fillStyle = halo;
  art.fillRect(o.x, o.y, o.w, o.h);
  art.fillStyle = "rgb(232,232,232)";
  art.beginPath();
  art.arc(moonX, moonY, 26 * scale, 0, Math.PI * 2);
  art.fill();

  // Pot: a dark glazed trough with a rim and a soft shadow under it.
  const potW = (120 + o.stage * 12) * scale;
  const potH = 30 * scale;
  art.fillStyle = "rgb(210,210,210)";
  art.beginPath();
  art.ellipse(cx, ground + potH + 4 * scale, potW * 0.62, 7 * scale, 0, 0, Math.PI * 2);
  art.fill();
  art.fillStyle = "rgb(70,70,70)";
  art.beginPath();
  art.moveTo(cx - potW / 2 - 8 * scale, ground);
  art.lineTo(cx + potW / 2 + 8 * scale, ground);
  art.lineTo(cx + potW / 2 - 6 * scale, ground + potH);
  art.lineTo(cx - potW / 2 + 6 * scale, ground + potH);
  art.closePath();
  art.fill();
  ink.fillRect(cx - potW / 2 - 12 * scale, ground - 7 * scale, potW + 24 * scale, 7 * scale);
  art.fillStyle = "rgb(120,120,120)";
  for (let i = 1; i < 4; i++) art.fillRect(cx - potW / 2 + 4 * scale, ground + i * 7 * scale, potW - 8 * scale, 1.5 * scale);

  // Trunk and branches: recursive, thick, bent; drawn on ink so they stay solid.
  const tips: [number, number][] = [];
  // Even a sprout gets a few branches and some leaves: a bare stick on day one reads as a dead plant.
  const depth = 3 + Math.ceil(o.stage * 0.75);
  const branch = (x: number, y: number, angle: number, length: number, width: number, level: number) => {
    if (level === 0 || length < 5 * scale) {
      tips.push([x, y]);
      return;
    }
    const bend = (random() - 0.5) * 0.7;
    let px = x;
    let py = y;
    for (let step = 1; step <= 8; step++) {
      const t = step / 8;
      const a = angle + bend * Math.sin(t * Math.PI);
      const nx = x + Math.cos(a) * length * t;
      const ny = y - Math.sin(a) * length * t;
      ink.lineWidth = Math.max(1.2, width * (1 - 0.35 * t));
      ink.lineCap = "round";
      ink.beginPath();
      ink.moveTo(px, py);
      ink.lineTo(nx, ny);
      ink.stroke();
      px = nx;
      py = ny;
    }
    const kids = level > 1 ? 2 : 3;
    for (let k = 0; k < kids; k++) {
      const spread = (0.35 + random() * 0.45) * (k % 2 === 0 ? 1 : -1);
      branch(px, py, angle + bend + spread, length * (0.66 + random() * 0.14), width * 0.66, level - 1);
    }
    if (level <= 2) tips.push([px, py]);
  };
  // Length per level shrinks by ~0.73, so the whole height is about 3.4x the trunk: sized to fill the box.
  const trunk = (40 + o.stage * 12) * scale;
  branch(cx, ground - 6 * scale, Math.PI / 2 + (random() - 0.5) * 0.4, trunk, (7 + o.stage * 4) * scale, depth);

  // Foliage clouds: gray discs in a few tones the dithering turns into texture.
  const tones = when === "autumn" ? [95, 125, 160] : when === "winter" ? [170, 200] : [60, 90, 120, 150];
  const clumps = when === "winter" ? 3 : 10 + o.stage * 2;
  const leafScale = (0.9 + o.stage * 0.15) * scale;
  for (const [lx, ly] of tips) {
    for (let i = 0; i < clumps; i++) {
      const r = (6 + random() * 8) * leafScale;
      const tone = tones[Math.floor(random() * tones.length)];
      art.fillStyle = `rgb(${tone},${tone},${tone})`;
      art.beginPath();
      art.arc(lx + gauss() * 11 * leafScale, ly + gauss() * 6 * leafScale, r, 0, Math.PI * 2);
      art.fill();
    }
    for (let i = 0; i < (when === "winter" ? 0 : 4); i++) {
      art.fillStyle = "rgb(205,205,205)";
      art.beginPath();
      art.arc(lx + gauss() * 7 * leafScale, ly - 4 * leafScale + gauss() * 3 * leafScale, (3 + random() * 3) * leafScale, 0, Math.PI * 2);
      art.fill();
    }
  }

  // Season marks on ink: blossoms, falling leaves or snow resting on branches and the rim.
  ink.lineWidth = 1.2;
  if (when === "spring") {
    for (const [lx, ly] of tips) {
      for (let i = 0; i < 3; i++) {
        const bx = lx + gauss() * 12 * leafScale;
        const by = ly + gauss() * 8 * leafScale;
        // White on the art layer clears the foliage under it; the ink only draws the outline.
        art.fillStyle = "rgb(255,255,255)";
        art.beginPath();
        art.arc(bx, by, 2.6 * scale, 0, Math.PI * 2);
        art.fill();
        ink.beginPath();
        ink.arc(bx, by, 2.6 * scale, 0, Math.PI * 2);
        ink.stroke();
      }
    }
  }
  if (when === "autumn" || when === "spring") {
    for (let i = 0; i < 10 + o.stage * 3; i++) {
      const px = o.x + 20 * scale + random() * (o.w - 40 * scale);
      const py = o.y + 120 * scale + random() * (ground - o.y - 140 * scale);
      ink.beginPath();
      ink.ellipse(px, py, 3 * scale, 1.5 * scale, random() * Math.PI, 0, Math.PI * 2);
      ink.fill();
    }
  }
  if (when === "winter") {
    for (const [lx, ly] of tips) {
      art.fillStyle = "rgb(255,255,255)";
      art.beginPath();
      art.ellipse(lx, ly - 3 * scale, 9 * leafScale, 3.5 * leafScale, 0, 0, Math.PI * 2);
      art.fill();
    }
    for (let i = 0; i < 40; i++) {
      const fx = o.x + random() * o.w;
      const fy = o.y + random() * (ground - o.y);
      ink.beginPath();
      ink.arc(fx, fy, 1.2 * scale, 0, Math.PI * 2);
      ink.fill();
    }
    ink.fillStyle = "#fff";
    ink.fillRect(cx - potW / 2 - 10 * scale, ground - 9 * scale, potW + 20 * scale, 3 * scale);
    ink.fillStyle = "#000";
  }
}
