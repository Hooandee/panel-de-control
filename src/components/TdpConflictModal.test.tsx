// @vitest-environment happy-dom
import { ReactElement, ReactNode } from "react";
import { afterEach, expect, it, vi } from "vitest";
import { cleanup, fireEvent, render, screen } from "@testing-library/react";

const shown = vi.hoisted(() => ({ modal: null as ReactElement | null }));
vi.mock("@decky/ui", () => ({
  ModalRoot: ({ children }: { children?: ReactNode }) => <div>{children}</div>,
  Focusable: ({ children }: { children?: ReactNode }) => <div>{children}</div>,
  DialogButton: ({ children, onClick }: { children?: ReactNode; onClick?: () => void }) => (
    <button onClick={onClick}>{children}</button>
  ),
}));
vi.mock("../navigation/showModal", () => ({ showModal: (modal: ReactElement) => { shown.modal = modal; } }));
vi.mock("./FocusRoot", () => ({ FocusRoot: ({ children }: { children?: ReactNode }) => <>{children}</> }));
vi.mock("../i18n", () => ({ useI18n: () => ({ t: (key: string) => key }) }));

import { openTdpConflictModal } from "./TdpConflictModal";

afterEach(cleanup);

it.each([
  ["tdp.control.panel", 1, 0],
  ["tdp.conflict.leave", 0, 1],
])("%s leaves exactly one manager in charge", (label, takes, leaves) => {
  const take = vi.fn();
  const leave = vi.fn();
  openTdpConflictModal(take, leave);
  render(shown.modal!);
  fireEvent.click(screen.getByText(label));
  expect(take).toHaveBeenCalledTimes(takes);
  expect(leave).toHaveBeenCalledTimes(leaves);
});
