import { describe, expect, it } from "vitest";

import { nextPoint, type MapPoint } from "./directional";

const ES: MapPoint = { code: "ES", x: 480, y: 150 };
const FR: MapPoint = { code: "FR", x: 490, y: 130 };
const PT: MapPoint = { code: "PT", x: 470, y: 152 };
const IT: MapPoint = { code: "IT", x: 515, y: 150 };
const MA: MapPoint = { code: "MA", x: 478, y: 180 };
const US: MapPoint = { code: "US", x: 220, y: 140 };
const ALL = [ES, FR, PT, IT, MA, US];

describe("directional navigation", () => {
  it("moves to the neighbour that way", () => {
    expect(nextPoint(ES, ALL, "up")).toBe("FR");
    expect(nextPoint(ES, ALL, "left")).toBe("PT");
    expect(nextPoint(ES, ALL, "right")).toBe("IT");
    expect(nextPoint(ES, ALL, "down")).toBe("MA");
  });

  it("jumps oceans when nothing is closer", () => {
    expect(nextPoint(PT, [PT, US, IT], "left")).toBe("US");
  });

  it("returns null at the edge so focus can leave the map", () => {
    expect(nextPoint(US, [US, ES], "left")).toBeNull();
    expect(nextPoint(MA, [MA, FR], "down")).toBeNull();
  });

  it("ignores points far off the axis", () => {
    expect(nextPoint({ code: "A", x: 0, y: 0 }, [{ code: "B", x: 10, y: 100 }], "right")).toBeNull();
  });
});
