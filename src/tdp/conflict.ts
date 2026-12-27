// Pure conflict logic (no window/@decky reaches) so it's unit-testable; the hook
// feeds it the RPC results.

export interface ConflictInput {
  plugins: string[];
  hhdManaging: boolean;
  powerstationActive: boolean;
  steamOsManagerActive?: boolean;
  // Only a conflict when we actually manage TDP (supported + master switch on).
  weControl: boolean;
  tdpSupported: boolean;
}

export interface ConflictResult {
  conflict: boolean;
  rivals: { plugins: string[]; hhd: boolean; powerstation: boolean; steamOsManager?: boolean };
  takeoverAvailable: boolean;
}

export function tdpConflict(i: ConflictInput): ConflictResult {
  const rivals = {
    plugins: i.plugins,
    hhd: i.hhdManaging,
    powerstation: i.powerstationActive,
    ...(i.steamOsManagerActive ? { steamOsManager: true } : {}),
  };
  const conflict =
    i.weControl &&
    i.tdpSupported &&
    (i.plugins.length > 0 || i.hhdManaging || i.powerstationActive || i.steamOsManagerActive === true);
  // SteamOS Manager only writes when the user moves Steam's own slider, so it does not
  // stop Panel from offering to turn off a plugin that rewrites on its own.
  const takeoverAvailable = conflict && !i.powerstationActive
    && (i.plugins.length > 0 || !i.steamOsManagerActive);
  return { conflict, rivals, takeoverAvailable };
}

/** SteamOS Manager is the only manager flagged: the card it triggers can be closed for good. */
export function steamOnlyConflict(rivals: ConflictResult["rivals"]): boolean {
  return rivals.steamOsManager === true && rivals.plugins.length === 0 && !rivals.hhd && !rivals.powerstation;
}

export function conflictCardVisible(result: ConflictResult, hidden: boolean): boolean {
  return result.conflict && !(hidden && steamOnlyConflict(result.rivals));
}

/** Monitor-only when the hardware can't do TDP or the master switch is off. */
export function monitorOnly(tdpSupported: boolean, weControl: boolean): boolean {
  return !tdpSupported || !weControl;
}
