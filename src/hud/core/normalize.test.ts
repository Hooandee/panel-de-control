import { describe, expect, it } from "vitest";

import cases from "../../../shared/contracts/hud/fixtures/normalization-cases.json";
import { normalizeLayout, normalizeSettings } from "./normalize";

const DEFAULTS = { version: 1, enabled: false, mode: "classic", active: "gallery:nitido", rateHz: 2, layouts: {} };

describe("normalization twin", () => {
  it.each(cases.map((c) => [c.name, c] as const))("matches the shared fixture: %s", (_name, fixture) => {
    const expected = fixture.expect === "defaults" ? DEFAULTS : fixture.expect;
    expect(normalizeSettings(fixture.input)).toEqual(expected);
  });

  it("keeps the hidden flag only when true", () => {
    const piece = { id: "a", kind: "text", text: "x", shape: "text", x: 0.5, y: 0.5 };
    const layout = normalizeLayout("l", { name: "L", mode: "free", pieces: [{ ...piece, hidden: true }, { ...piece, id: "b", hidden: "yes" }] });
    expect(layout?.pieces.map((p) => p.hidden)).toEqual([true, undefined]);
  });
});
