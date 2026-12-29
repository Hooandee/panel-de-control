import {
  cpSync,
  existsSync,
  lstatSync,
  mkdirSync,
  rmSync,
} from "node:fs";
import { basename, extname, join, relative, resolve, sep } from "node:path";
import { pathToFileURL } from "node:url";

const PAYLOAD_ENTRIES = [
  "dist",
  "main.py",
  "plugin.json",
  "package.json",
  "README.md",
  "README.en.md",
  "LICENSE",
  "py_modules",
  "game-recipes",
  "shared/upscalers",
  "shared/contracts/analytics/v1.json",
  "data/steam-classes",
  "assets",
  "bin",
];
const DATA_DIRECTORIES = ["game-recipes", join("shared", "upscalers"), join("data", "steam-classes")];
const FORBIDDEN_DIRECTORIES = new Set([
  ".theme-private",
  "theme-packages",
  "themes",
]);
const FORBIDDEN_SUFFIXES = new Set([
  ".css",
  ".otf",
  ".ttf",
  ".woff",
  ".woff2",
  ".zip",
]);

// Public, OFL-licensed font the bottom screen draws with (its license sits next to it).
const ALLOWED_PAYLOAD_FILES = new Set(["dist/kiosk/inter.ttf"]);

function fail(message) {
  throw new Error(message);
}

function includePayloadPath(sourceRoot, sourcePath) {
  const path = relative(sourceRoot, sourcePath);
  if (lstatSync(sourcePath).isSymbolicLink()) {
    fail(`plugin payload symlink is not allowed: ${path}`);
  }
  const segments = path.split(sep);
  if (segments[0] === "dist" && segments[1] === "windows") return false;
  if (segments.includes("__pycache__")) return false;
  if (DATA_DIRECTORIES.some((directory) => path === directory || path.startsWith(`${directory}${sep}`))
    && segments.some((segment) => segment.startsWith("."))) return false;
  if (segments.some((segment) => FORBIDDEN_DIRECTORIES.has(segment))) return false;
  if (ALLOWED_PAYLOAD_FILES.has(segments.join("/"))) return true;
  const suffix = extname(path).toLowerCase();
  if (FORBIDDEN_SUFFIXES.has(suffix) || basename(path) === "panel-extension.js") return false;
  if (/\.(?:pyc|pyo|map)$/.test(basename(path))) return false;
  return true;
}

export function copyPluginPayload(sourceDirectory, outputDirectory) {
  const source = resolve(sourceDirectory);
  const output = resolve(outputDirectory);
  if (output === source || output.startsWith(`${source}${sep}`)) {
    fail("plugin payload output must be outside the source tree");
  }
  if (existsSync(output)) fail("plugin payload output already exists");

  mkdirSync(output, { recursive: true });
  try {
    for (const entry of PAYLOAD_ENTRIES) {
      const entrySource = resolve(source, entry);
      if (!existsSync(entrySource)) fail(`plugin payload source is missing: ${entry}`);
      cpSync(entrySource, resolve(output, entry), {
        recursive: true,
        filter: (path) => includePayloadPath(source, path),
      });
    }
  } catch (error) {
    rmSync(output, { recursive: true, force: true });
    throw error;
  }
}

function main() {
  const [sourceDirectory, outputDirectory] = process.argv.slice(2);
  if (!sourceDirectory || !outputDirectory) {
    fail("usage: copy-plugin-payload.mjs <source-directory> <output-directory>");
  }
  copyPluginPayload(sourceDirectory, outputDirectory);
}

if (process.argv[1] && import.meta.url === pathToFileURL(resolve(process.argv[1])).href) {
  try {
    main();
  } catch (error) {
    console.error(error instanceof Error ? error.message : String(error));
    process.exitCode = 1;
  }
}
