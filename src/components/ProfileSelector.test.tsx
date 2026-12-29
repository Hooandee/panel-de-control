// @vitest-environment happy-dom
import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";

vi.mock("@decky/ui", () => ({
  Focusable: ({ children, onActivate, ...props }: { children: React.ReactNode; onActivate: () => void; "aria-label": string }) => (
    <div role="button" aria-label={props["aria-label"]} onClick={onActivate}>{children}</div>
  ),
}));
vi.mock("../i18n", () => ({ useI18n: () => ({ t: (key: string) => key }) }));

import { ProfileSelector } from "./ProfileSelector";

afterEach(cleanup);

it("offers the other side of the one in use, and nothing without a game", () => {
  const onScope = vi.fn();
  const strip = (scope: "global" | "game", gameName: string | null) => (
    <ProfileSelector scope={scope} gameName={gameName} hasGameProfile inheritHint="" onScope={onScope} />
  );
  const { rerender } = render(strip("global", "Sekiro"));
  fireEvent.click(screen.getByRole("button"));
  rerender(strip("global", null));
  expect(screen.queryByRole("button")).toBeNull();
  rerender(strip("game", "Sekiro"));
  fireEvent.click(screen.getByRole("button"));
  expect(onScope.mock.calls).toEqual([["game"], ["global"]]);
});
