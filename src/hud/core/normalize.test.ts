import { describe, expect, it } from "vitest";

import cases from "../../../shared/contracts/hud/fixtures/normalization-cases.json";
import { normalizeSettings } from "./normalize";

const DEFAULTS = { version: 1, enabled: false, mode: "classic", active: "gallery:nitido", rateHz: 2, layouts: {} };

describe("normalization twin", () => {
  it.each(cases.map((c) => [c.name, c] as const))("matches the shared fixture: %s", (_name, fixture) => {
    const expected = fixture.expect === "defaults" ? DEFAULTS : fixture.expect;
    expect(normalizeSettings(fixture.input)).toEqual(expected);
  });
});
