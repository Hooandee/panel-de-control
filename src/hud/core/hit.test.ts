import { describe, expect, it } from "vitest";

import { pieceAt } from "./hit";

const boxes = {
  tape: { left: 0.05, top: 0.05, width: 0.06, height: 0.3 },
  pill: { left: 0.06, top: 0.2, width: 0.03, height: 0.015 },
  far: { left: 0.5, top: 0.5, width: 0.03, height: 0.015 },
};
const reach = { x: 0.02, y: 0.03 };

describe("pieceAt", () => {
  it("picks the smallest piece under the press", () => {
    expect(pieceAt(boxes, 0.07, 0.205, reach)).toBe("pill");
    expect(pieceAt(boxes, 0.07, 0.1, reach)).toBe("tape");
  });

  it("reaches a small piece a finger only nearly touches, never one out of reach", () => {
    expect(pieceAt(boxes, 0.515, 0.53, reach)).toBe("far");
    expect(pieceAt(boxes, 0.515, 0.6, reach)).toBeNull();
  });
});
