import { describe, expect, it, vi } from "vitest";

import type { QamSurface } from "../../platform/qamSurface";
import { subscribeThemeRefreshMoments } from "./refreshMoments";

vi.mock("../../platform/qamSurface", () => ({ subscribeQamSurface: () => () => undefined }));
vi.mock("../../platform/virtualKeyboard", () => ({ subscribeVirtualKeyboard: () => () => undefined }));

function sources() {
  let qam!: (surface: QamSurface | null) => void;
  let keyboard!: (showing: boolean) => void;
  const stopQam = vi.fn();
  const stopKeyboard = vi.fn();
  return {
    emitQam: (visible: boolean | null) => qam(visible === null ? null : { document: {} as Document, visible }),
    emitKeyboard: (showing: boolean) => keyboard(showing),
    stopQam,
    stopKeyboard,
    sources: {
      qam: (listener: typeof qam) => { qam = listener; return stopQam; },
      keyboard: (listener: typeof keyboard) => { keyboard = listener; return stopKeyboard; },
    },
  };
}

describe("subscribeThemeRefreshMoments", () => {
  it("fires when the QAM closes and when the on-screen keyboard opens, never on the first report", () => {
    const fake = sources();
    const listener = vi.fn();
    const stop = subscribeThemeRefreshMoments(listener, fake.sources);

    fake.emitQam(false);
    fake.emitKeyboard(true);
    expect(listener).not.toHaveBeenCalled();

    fake.emitQam(true);
    fake.emitQam(true);
    expect(listener).not.toHaveBeenCalled();
    fake.emitQam(false);
    expect(listener).toHaveBeenCalledTimes(1);
    fake.emitQam(false);
    expect(listener).toHaveBeenCalledTimes(1);

    fake.emitKeyboard(false);
    fake.emitKeyboard(true);
    expect(listener).toHaveBeenCalledTimes(2);

    fake.emitQam(true);
    fake.emitQam(null);
    expect(listener).toHaveBeenCalledTimes(3);

    stop();
    expect(fake.stopQam).toHaveBeenCalledOnce();
    expect(fake.stopKeyboard).toHaveBeenCalledOnce();
  });
});
