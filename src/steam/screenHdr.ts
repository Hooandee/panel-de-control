interface Screen { is_primary?: boolean; is_enabled?: boolean; is_hdr_capable?: boolean }

interface SteamDisplays {
  SystemDisplayManagerStore?: { GetState?: () => Promise<{ displays?: Screen[] }> };
  SteamClient?: { System?: { DisplayManager?: { RegisterForStateChanges?: (changed: () => void) => { unregister?: () => void } | undefined } } };
}

// Steam reports a screen being connected several times in a row, and the backend keeps its own reading for 5 seconds.
const SETTLE_MS = 6000;
const TRIES = 5;

async function screenSupportsHdr(): Promise<boolean | null> {
  const displays = (await (window as unknown as SteamDisplays).SystemDisplayManagerStore?.GetState?.())?.displays;
  const screen = displays?.find((item) => item.is_primary && item.is_enabled) ?? displays?.find((item) => item.is_enabled);
  return screen ? !!screen.is_hdr_capable : null;
}

/** Calls back each time the screen in use changes between one that can show HDR and one that can't. */
export function watchScreenHdr(signal: AbortSignal, changed: () => void): void {
  // null: a read failed before any worked, so what changed meanwhile is unknown.
  let known: boolean | null | undefined;
  let timer: ReturnType<typeof setTimeout> | undefined;
  const schedule = (tries: number) => {
    clearTimeout(timer);
    if (!signal.aborted && tries > 0) timer = setTimeout(() => void check(tries), SETTLE_MS);
  };
  const check = async (tries: number) => {
    const hdr = await screenSupportsHdr().catch(() => null);
    if (signal.aborted) return;
    if (hdr === null) {
      known ??= null;
      return schedule(tries - 1);
    }
    if (hdr === known) return;
    const first = known === undefined;
    known = hdr;
    if (!first) changed();
  };
  let registration: { unregister?: () => void } | undefined;
  try {
    registration = (window as unknown as SteamDisplays).SteamClient?.System?.DisplayManager?.RegisterForStateChanges?.(() => schedule(TRIES));
  } catch {
    return;
  }
  if (!registration) return;
  void check(TRIES);
  signal.addEventListener("abort", () => { clearTimeout(timer); registration?.unregister?.(); }, { once: true });
}
