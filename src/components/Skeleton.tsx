import { FC } from "react";

import { ensureDocumentStyle } from "../system/documentStyle";
import { theme } from "../theme";

const STYLE_ID = "pdc-skeleton-style";
const CSS = `@keyframes pdc-skeleton { 0%, 100% { opacity: .35; } 50% { opacity: .7; } }
@media (prefers-reduced-motion: reduce) { [data-pdc-skeleton] { animation: none !important; } }`;

/** A placeholder that pulses where content is still on its way. */
export const Skeleton: FC<{ height: number | string; width?: number | string }> = ({ height, width = "100%" }) => (
  <div data-pdc-skeleton aria-hidden ref={(node) => { if (node) ensureDocumentStyle(node.ownerDocument, STYLE_ID, CSS); }}
    style={{ height, width, borderRadius: theme.radius.sm, background: theme.color.hairline, animation: "pdc-skeleton 1.2s ease-in-out infinite" }} />
);
