// @vitest-environment happy-dom
import { expect, it, vi } from "vitest";

import { validShortcut } from "../src/platform/inputShortcut";
import { setMacroButtons, shortcutPad, startInput } from "../windows/hud-host/input";

it("reaches and activates the editor footer by keyboard without leaving the dialog", () => {
  document.body.innerHTML = `<main id="hud">
    <button>Outside</button>
    <div role="dialog">
      <button>Canvas</button>
      <div role="toolbar">
        <span role="button" tabindex="-1" aria-disabled="true">Undo</span>
        <span role="button" tabindex="-1">Use design</span>
      </div>
    </div>
  </main>`;
  vi.spyOn(HTMLElement.prototype, "getClientRects").mockReturnValue([new DOMRect(0, 0, 80, 32)] as unknown as DOMRectList);
  vi.spyOn(window, "requestAnimationFrame").mockReturnValue(0);
  const canvas = document.querySelector<HTMLElement>("[role=dialog] button")!;
  const apply = document.querySelector<HTMLElement>("[role=toolbar] :last-child")!;
  const save = vi.fn();
  apply.addEventListener("click", save);
  startInput(vi.fn());
  const press = (key: string, shiftKey = false) => document.activeElement!.dispatchEvent(
    new KeyboardEvent("keydown", { key, shiftKey, bubbles: true, cancelable: true }),
  );
  canvas.focus();
  press("Tab");
  expect(document.activeElement).toBe(apply);
  press("Enter");
  expect(save).toHaveBeenCalledOnce();
  press("Tab");
  expect(document.activeElement).toBe(canvas);
  press("Tab", true);
  expect(document.activeElement).toBe(apply);
});

it("records the Ally macro buttons, which the gamepad never reports", async () => {
  const frames: FrameRequestCallback[] = [];
  vi.spyOn(window, "requestAnimationFrame").mockImplementation((frame) => frames.push(frame));
  const pad = { mapping: "standard", buttons: Array.from({ length: 16 }, () => ({ pressed: false })) };
  vi.stubGlobal("navigator", { getGamepads: () => [pad] });
  const recorded = shortcutPad.recordPad("start");
  const tick = () => frames.shift()!(0);
  tick();
  setMacroButtons(true);
  tick();
  setMacroButtons(false);
  tick();
  await expect(recorded).resolves.toBe("Pad:M1/M2");
  expect(validShortcut("Pad:M1/M2")).toBe(true);
  vi.unstubAllGlobals();
});
