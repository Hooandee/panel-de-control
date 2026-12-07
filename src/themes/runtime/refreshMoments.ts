import { subscribeQamSurface, type QamSurface } from "../../platform/qamSurface";
import { subscribeVirtualKeyboard } from "../../platform/virtualKeyboard";

interface RefreshMomentSources {
  qam(listener: (surface: QamSurface | null) => void): () => void;
  keyboard(listener: (showing: boolean) => void): () => void;
}

const STEAM_SOURCES: RefreshMomentSources = { qam: subscribeQamSurface, keyboard: subscribeVirtualKeyboard };

/**
 * Where a theme option has likely just changed in CSS Loader: the QAM closing (options are edited there) and
 * Steam's on-screen keyboard opening (where keyboard themes show them). Only transitions count, not the
 * first state each source reports.
 */
export function subscribeThemeRefreshMoments(
  listener: () => void,
  sources: RefreshMomentSources = STEAM_SOURCES,
): () => void {
  let qamVisible: boolean | null = null;
  let keyboardShowing: boolean | null = null;
  const stopQam = sources.qam((surface) => {
    const visible = !!surface?.visible;
    const closed = qamVisible === true && !visible;
    qamVisible = visible;
    if (closed) listener();
  });
  const stopKeyboard = sources.keyboard((showing) => {
    const opened = keyboardShowing === false && showing;
    keyboardShowing = showing;
    if (opened) listener();
  });
  return () => {
    stopQam();
    stopKeyboard();
  };
}
