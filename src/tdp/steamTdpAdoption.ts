const listeners = new Set<() => void>();

/** Panel's watts just changed because the user moved Steam's own slider. */
export function subscribeSteamTdpAdopted(listener: () => void): () => void {
  listeners.add(listener);
  return () => { listeners.delete(listener); };
}

export function notifySteamTdpAdopted(): void {
  for (const listener of listeners) listener();
}
