import inter from "@fontsource/inter/files/inter-latin-700-normal.woff2";
import mono from "@fontsource/jetbrains-mono/files/jetbrains-mono-latin-700-normal.woff2";
import orbitron from "@fontsource/orbitron/files/orbitron-latin-700-normal.woff2";
import pixel from "@fontsource/press-start-2p/files/press-start-2p-latin-400-normal.woff2";
import space from "@fontsource/space-grotesk/files/space-grotesk-latin-700-normal.woff2";

import type { FontId } from "../core/types";

const SOURCES: Record<FontId, string> = { inter, space, orbitron, pixel, mono };

export const FONT_FAMILY: Record<FontId, string> = {
  inter: "'PdcHud Inter', 'Motiva Sans', sans-serif",
  space: "'PdcHud Space', 'Motiva Sans', sans-serif",
  orbitron: "'PdcHud Orbitron', 'Motiva Sans', sans-serif",
  pixel: "'PdcHud Pixel', monospace",
  mono: "'PdcHud Mono', monospace",
};

const STYLE_ID = "pdc-hud-v2-fonts";

export function ensureFonts(doc: Document): void {
  if (doc.getElementById(STYLE_ID)) return;
  const style = doc.createElement("style");
  style.id = STYLE_ID;
  style.textContent = (Object.keys(SOURCES) as FontId[])
    .map((id) => `@font-face{font-family:'${FONT_FAMILY[id].split("'")[1]}';src:url(${SOURCES[id]}) format('woff2');font-display:block;}`)
    .join("");
  doc.head.appendChild(style);
}
