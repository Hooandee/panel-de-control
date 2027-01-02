import { vi } from "vitest";

// Decky's package only loads inside Decky. A test that needs an answer mocks it itself.
vi.mock("@decky/api", () => ({
  callable: () => () => Promise.reject(new Error("no backend")),
  addEventListener: () => {},
  removeEventListener: () => {},
  toaster: { toast: () => {} },
}));
