import { CSSProperties, FC, useEffect, useRef } from "react";

import { theme } from "../../theme";
import { EINK_HEIGHT, EINK_WIDTH } from "./frame";

/** The exact 1-bit picture the panel will show, on paper-coloured pixels. */
export const InkPreview: FC<{ bits: Uint8Array | null; label: string; style?: CSSProperties; width?: number; height?: number }> = ({
  bits, label, style, width = EINK_WIDTH, height = EINK_HEIGHT,
}) => {
  const canvas = useRef<HTMLCanvasElement>(null);
  useEffect(() => {
    const ctx = canvas.current?.getContext("2d");
    if (!ctx) return;
    const [pr, pg, pb] = theme.eink.paper;
    const [ir, ig, ib] = theme.eink.ink;
    const image = ctx.createImageData(width, height);
    for (let i = 0, p = 0; i < width * height; i++, p += 4) {
      const white = !bits || bits[i] === 1;
      image.data[p] = white ? pr : ir;
      image.data[p + 1] = white ? pg : ig;
      image.data[p + 2] = white ? pb : ib;
      image.data[p + 3] = 255;
    }
    ctx.putImageData(image, 0, 0);
  }, [bits, width, height]);
  return (
    <div role="img" aria-label={label} style={{ padding: 6, borderRadius: theme.radius.sm, background: theme.eink.bezel,
      boxShadow: theme.eink.shadow, width: "100%", boxSizing: "border-box", ...style }}>
      <canvas ref={canvas} width={width} height={height}
        style={{ display: "block", width: "100%", aspectRatio: `${EINK_WIDTH} / ${EINK_HEIGHT}`, opacity: bits ? 1 : 0.35,
          transition: "opacity 200ms ease" }} />
    </div>
  );
};
