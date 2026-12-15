import { describe, expect, it } from "vitest";

import { theme } from "../../theme";
import { editorMetrics } from "./metrics";

describe("editorMetrics", () => {
  it("draws the Steam Deck and Steam Machine frames with their own sizes", () => {
    expect(editorMetrics(854)).toMatchObject({ ...theme.editor.compact, scale: 1 });
    expect(editorMetrics(1498)).toMatchObject({ ...theme.editor.wide });
  });

  it("never shrinks a control as the frame grows", () => {
    let last = editorMetrics(600);
    for (let width = 650; width <= 2600; width += 50) {
      const next = editorMetrics(width);
      expect(next.row).toBeGreaterThanOrEqual(last.row);
      expect(next.scale).toBeGreaterThanOrEqual(last.scale);
      last = next;
    }
    expect(editorMetrics(2560).row).toBeGreaterThan(theme.editor.wide.row);
  });
});
