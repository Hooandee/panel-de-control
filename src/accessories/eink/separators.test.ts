import { describe, expect, it } from "vitest";

// A dot or a dash standing between two things is a typographic shortcut: the pieces go side by
// side, or on their own line, and a value that is not there shows nothing at all.
const SEPARATORS = ["·", "—", "–"];

// Every source of the faceplate, read as it is written. The bundler hands them over; nothing here
// touches the file system, which the plugin's own build has no types for.
const SOURCES = (import.meta as unknown as {
  glob: (pattern: string, options: Record<string, unknown>) => Record<string, string>;
}).glob("./**/*.{ts,tsx}", { query: "?raw", import: "default", eager: true });

const sources = (): [string, string][] =>
  Object.entries(SOURCES).filter(([path]) => !/\.test\.tsx?$/.test(path));

/** Every string and template literal of a source, with its line, and no comments. */
function literals(source: string): { line: number; text: string }[] {
  const found: { line: number; text: string }[] = [];
  let line = 1;
  for (let i = 0; i < source.length; i++) {
    const ch = source[i];
    if (ch === "\n") line += 1;
    if (ch === "/" && source[i + 1] === "/") {
      while (i < source.length && source[i] !== "\n") i += 1;
      line += 1;
      continue;
    }
    if (ch === "/" && source[i + 1] === "*") {
      i += 2;
      while (i < source.length && !(source[i] === "*" && source[i + 1] === "/")) {
        if (source[i] === "\n") line += 1;
        i += 1;
      }
      i += 1;
      continue;
    }
    if (ch !== '"' && ch !== "'" && ch !== "`") continue;
    const quote = ch;
    const at = line;
    let text = "";
    i += 1;
    for (; i < source.length && source[i] !== quote; i++) {
      if (source[i] === "\\") {
        text += source[i + 1] ?? "";
        i += 1;
        continue;
      }
      if (source[i] === "\n") line += 1;
      text += source[i];
    }
    found.push({ line: at, text });
  }
  return found;
}

describe("the words the faceplate prints and the menu shows", () => {
  it("never joins two things with a dot or a dash", () => {
    const guilty: string[] = [];
    for (const [path, source] of sources()) {
      for (const { line, text } of literals(source)) {
        if (SEPARATORS.some((mark) => text.includes(mark))) guilty.push(`${path}:${line}: ${text}`);
      }
    }
    expect(guilty).toEqual([]);
  });

  it("reads the real sources, the six catalogues among them", () => {
    const paths = sources().map(([path]) => path);
    expect(paths).toContain("./strings.ts");
    expect(paths.filter((path) => path.startsWith("./styles/")).length).toBeGreaterThan(6);
    const strings = SOURCES["./strings.ts"];
    for (const lang of ["es", "en", "fr", "it", "de", "ptBR"]) expect(strings).toContain(`const ${lang}: Strings`);
  });
});
