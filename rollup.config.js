import deckyPlugin from "@decky/rollup";

import inlineWoff2 from "./scripts/inline-woff2.mjs";

export default deckyPlugin({ plugins: [inlineWoff2()] });
