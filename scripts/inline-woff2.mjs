import { readFileSync } from "node:fs";

const isFontsource = (id) => id.startsWith("@fontsource/") || id.includes("/@fontsource/");

/** Fonts ship inside the bundle, so the overlay never fetches anything while a game runs. */
export default function inlineWoff2() {
  return {
    name: "inline-woff2",
    // Rollup treats an unresolvable bare import as external and only warns; the frontend then fails to load on device.
    async resolveId(source, importer, options) {
      if (!isFontsource(source) || !source.endsWith(".woff2")) return null;
      const resolved = await this.resolve(source, importer, { ...options, skipSelf: true });
      if (!resolved || resolved.external) {
        this.error(`inline-woff2: cannot resolve ${source} (is the @fontsource package installed? run pnpm install)`);
      }
      return resolved;
    },
    load(id) {
      if (!id.endsWith(".woff2")) return null;
      return `export default "data:font/woff2;base64,${readFileSync(id).toString("base64")}";`;
    },
    generateBundle(_options, bundle) {
      for (const chunk of Object.values(bundle)) {
        if (chunk.type === "chunk" && /@fontsource\//.test(chunk.code)) {
          this.error(`inline-woff2: ${chunk.fileName} still references an external @fontsource specifier`);
        }
      }
    },
  };
}
