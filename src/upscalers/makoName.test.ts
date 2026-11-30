import { expect, it } from "vitest";
import { makoName } from "./makoName";

it("shows major.minor only when the version belongs to the engine line", () => {
  expect(makoName(5, "5.5.0")).toBe("Mako 5.5");
  expect(makoName(4, "4.6.0")).toBe("Mako 4.6");
  expect(makoName(5, null)).toBe("Mako 5");
  expect(makoName(5, "4.6.0")).toBe("Mako 5");
  expect(makoName(4, "garbage")).toBe("Mako 4");
});
