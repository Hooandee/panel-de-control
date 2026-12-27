// @vitest-environment happy-dom
import { act, cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, expect, it, vi } from "vitest";

const mocks = vi.hoisted(() => ({ remove: vi.fn(async () => ({})), restore: vi.fn(async () => ({})), confirm: vi.fn() }));
vi.mock("../api", () => ({ removeExternalUpscalerMod: mocks.remove, restoreExternalUpscalerMod: mocks.restore }));
vi.mock("../components/editor/confirmDestructive", () => ({ confirmDestructive: mocks.confirm }));
vi.mock("../system/uiEvents", () => ({ recordUiEvent: vi.fn() }));
vi.mock("../i18n", () => ({ useI18n: () => ({ t: (key: string) => key }) }));
vi.mock("./parts", () => {
  const Box = ({ children }: any) => <div>{children}</div>;
  return { Label: Box, ListCard: Box, Note: Box,
    ListRow: ({ label, caption, detail, onPress, disabled }: any) => <button data-readonly={!onPress} disabled={disabled} onClick={onPress}>{[label, caption, detail].filter(Boolean).join("|")}</button> };
});

import { ExternalMods } from "./ExternalMods";
import { showGame, takeHeldPage } from "./pageMemory";

const luma = { id: "luma", name: "Luma", removable: true };
const unknown = { id: "file:winmm.dll", name: "winmm.dll", removable: false };
const show = (mods: object, extra: object = {}) => {
  const onChanged = vi.fn(async () => {});
  render(<ExternalMods appid="1462040" mods={{ found: [], saved: [], locked: false, ...mods }} errorText={(code) => `error ${code}`} onChanged={onChanged} {...extra} />);
  return onChanged;
};
beforeEach(() => { vi.useFakeTimers({ toFake: ["Date"] }); });
afterEach(() => { cleanup(); vi.clearAllMocks(); vi.advanceTimersByTime(10_000); });

it("removes only after confirming, and refreshes", async () => {
  const onChanged = show({ found: [unknown, luma] });
  fireEvent.click(screen.getByText("Luma|up.external.remove"));
  expect(mocks.remove).not.toHaveBeenCalled();
  await act(async () => { mocks.confirm.mock.calls[0][0].onConfirm(); });
  expect(mocks.remove).toHaveBeenCalledWith("1462040", "luma");
  expect(onChanged).toHaveBeenCalledOnce();
});

it("follows a removal confirmed while the panel remounted", async () => {
  let finish: (value: object) => void = () => {};
  mocks.remove.mockImplementationOnce(() => new Promise((resolve) => { finish = resolve; }));
  showGame(1462040);
  const before = show({ found: [luma] });
  fireEvent.click(screen.getByText("Luma|up.external.remove"));
  expect(takeHeldPage()?.appid).toBe(1462040);
  cleanup();
  mocks.confirm.mock.calls[0][0].onConfirm();
  const after = show({ found: [luma] });
  expect(after).not.toHaveBeenCalled();
  await act(async () => { finish({}); });
  expect(after).toHaveBeenCalledOnce();
  expect(before).not.toHaveBeenCalled();
});

it("shows an unidentified file without an action", () => {
  show({ found: [unknown] });
  expect(screen.getByText("winmm.dll|up.external.unknown").dataset.readonly).toBe("true");
});

it("says a mod it knows has to go by hand when the game folder is a link", () => {
  show({ found: [{ ...luma, removable: false }] });
  expect(screen.getByText("Luma|up.external.linked").dataset.readonly).toBe("true");
});

it("keeps a saved copy without an action when the game folder is a link", () => {
  show({ saved: [{ id: "luma", copy: "luma-1", name: "Luma", at: 1, restorable: false }] });
  expect(screen.getByText("Luma|up.external.savedLinked").dataset.readonly).toBe("true");
});

it("puts a removed mod back from its own row", async () => {
  show({ saved: [{ id: "luma", copy: "luma-1", name: "Luma", at: 1, restorable: true }] });
  await act(async () => { fireEvent.click(screen.getByText("Luma|up.external.saved|up.external.restore")); });
  expect(mocks.confirm).not.toHaveBeenCalled();
  expect(mocks.restore).toHaveBeenCalledWith("1462040", "luma-1");
});

it("still offers a saved copy while another one is in the game", async () => {
  show({ found: [luma], saved: [{ id: "luma", copy: "luma-1", name: "Luma", at: 1, restorable: true }] });
  expect(screen.getByText("Luma|up.external.remove")).toBeTruthy();
  expect(screen.getByText("Luma|up.external.saved|up.external.restore")).toBeTruthy();
});

it("offers nothing while Panel's injector may be loading them", () => {
  show({ found: [luma], locked: true });
  expect(screen.getByText("Luma").dataset.readonly).toBe("true");
  expect(screen.getByText("up.external.locked")).toBeTruthy();
});

it("says why a removal failed and stays empty without mods", async () => {
  mocks.remove.mockRejectedValueOnce(new Error("external_failed"));
  show({ found: [luma] });
  fireEvent.click(screen.getByText("Luma|up.external.remove"));
  await act(async () => { mocks.confirm.mock.calls[0][0].onConfirm(); });
  expect(screen.getByText(/^error /)).toBeTruthy();
  cleanup();
  show({});
  expect(document.body.textContent).toBe("");
});
