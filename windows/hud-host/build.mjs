import { build } from "esbuild";
import { mkdir, writeFile } from "node:fs/promises";
import { fileURLToPath } from "node:url";

const local = (path) => fileURLToPath(new URL(path, import.meta.url));
const { outputFiles } = await build({
  entryPoints: [local("entry.tsx")],
  alias: {
    "@decky/api": local("deckyApi.ts"),
    "@decky/ui": local("deckyUi.tsx"),
  },
  bundle: true,
  minify: true,
  format: "iife",
  target: "chrome100",
  jsx: "automatic",
  loader: { ".woff2": "dataurl" },
  define: { "process.env.NODE_ENV": '"production"' },
  write: false,
});

const script = outputFiles[0].text.replace(/<\/script/gi, "<\\/script");
await mkdir(local("../../dist/windows"), { recursive: true });
await writeFile(local("../../dist/windows/hud.html"), `<!doctype html>
<html>
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; font-src data:; img-src data: blob:">
<title>Panel de Control</title>
<style>
html, body, #hud { width: 100%; height: 100%; margin: 0; overflow: hidden; background: transparent; }
</style>
</head>
<body>
<div id="hud"></div>
<script>${script}</script>
</body>
</html>
`);
