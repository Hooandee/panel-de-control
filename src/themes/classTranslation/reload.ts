export interface ClassMapReloadHost {
  pending(): Promise<unknown>;
  acknowledge(): Promise<unknown>;
}

export interface ClassMapReload {
  /** Panel themes the backend re-translated for a new class map and CSS Loader has not reloaded yet. */
  pending(): Promise<readonly string[]>;
  acknowledge(): Promise<void>;
}

let configuredHost: ClassMapReloadHost | undefined;
let configuredLease: symbol | null = null;

export function configureClassMapReloadHost(host: ClassMapReloadHost): () => void {
  const lease = Symbol("class-map-reload-host");
  configuredHost = host;
  configuredLease = lease;
  return () => {
    if (configuredLease !== lease) return;
    configuredHost = undefined;
    configuredLease = null;
  };
}

export function createClassMapReload(): ClassMapReload {
  return {
    async pending() {
      if (!configuredHost) return [];
      const result = await configuredHost.pending();
      const themes = (result as { ok?: unknown; themes?: unknown } | null)?.themes;
      if (!Array.isArray(themes)) return [];
      return themes.filter((name): name is string => typeof name === "string" && name.length > 0);
    },
    async acknowledge() {
      await configuredHost?.acknowledge();
    },
  };
}
