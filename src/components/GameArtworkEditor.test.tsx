// @vitest-environment happy-dom
import { expect, it, vi } from "vitest";
import { openGameArtworkEditor } from "./GameArtworkEditor";
import { artworkAccess, configureArtworkHost } from "../themes/artworkClient";

const mocks = vi.hoisted(() => ({ modal: vi.fn(), log: vi.fn(), closeMenus: vi.fn() }));
vi.mock("@decky/ui", () => ({
  findSP: () => ({ document }), Navigation: { CloseSideMenus: mocks.closeMenus },
}));
vi.mock("../navigation/showModal", () => ({ showModal: mocks.modal }));
vi.mock("../launch/steamApi", () => ({}));
vi.mock("../i18n", () => ({}));
vi.mock("../system/uiEvents", () => ({ recordUiEvent: mocks.log }));

it("discards a pending editor request across a theme remount", async () => {
  const reset = configureArtworkHost({ read: async () => ({}), write: async () => ({ ok: true }) });
  const detach = artworkAccess.attach!();
  expect(openGameArtworkEditor()).toBe(true);
  detach();
  const stop = artworkAccess.attach!();
  await new Promise(resolve => setTimeout(resolve, 0));
  expect(mocks.modal).not.toHaveBeenCalled();
  stop();
  reset();
});

it("allows reopening after Steam loses the modal during Duo teardown", async () => {
  mocks.modal.mockImplementation(() => {
    throw new TypeError("Cannot read properties of undefined (reading 'closeModal')");
  });
  expect(openGameArtworkEditor()).toBe(true);
  await vi.waitFor(() => expect(mocks.log).toHaveBeenCalledWith(
    "themes", "artwork_editor_failed", expect.any(Object), false,
  ));
  expect(mocks.modal).toHaveBeenCalledOnce();
  document.addEventListener("pdc-duo-artwork-open", event => {
    event.preventDefault();
    (event as CustomEvent).detail.onClose();
  }, { once: true });
  expect(openGameArtworkEditor()).toBe(true);
  await vi.waitFor(() => expect(mocks.closeMenus).toHaveBeenCalledOnce());
  expect(mocks.modal).toHaveBeenCalledOnce();
});
