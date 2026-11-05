import { readFileSync } from "node:fs";

/** Fonts ship inside the bundle, so the overlay never fetches anything while a game runs. */
export default function inlineWoff2() {
  return {
    name: "inline-woff2",
    load(id) {
      if (!id.endsWith(".woff2")) return null;
      return `export default "data:font/woff2;base64,${readFileSync(id).toString("base64")}";`;
    },
  };
}
