import type { InstalledGame } from "../../src/ambient/steam/librarySources";
import type { HudShot } from "../../src/hud/steam/screenshots";
import { setHudBackgroundSource, THUMB_WIDTH } from "../../src/hud/backgroundSource";

type Catalog = { shots: HudShot[]; games: InstalledGame[] };
type CatalogRequest = { type: "backgroundCatalog"; requestId: number };
type ImageRequest = { type: "backgroundImage"; requestId: number; kind: "shot" | "art"; id: string; width: number };
export type BackgroundRequest = CatalogRequest | ImageRequest;
export type BackgroundResponse = (CatalogRequest & Catalog) | (Pick<ImageRequest, "type" | "requestId"> & { url: string | null });

type Pending = { request: BackgroundRequest; resolve(response?: BackgroundResponse): void };
const queue: Pending[] = [];
const names = new Map<number, string>();
let current: Pending | undefined;
let timer = 0;
let nextId = 0;
let post: ((request: BackgroundRequest) => void) | undefined;

function pump() {
  if (!post || current || !queue.length) return;
  const item = queue.shift()!;
  current = item;
  timer = window.setTimeout(() => settle(), 7000);
  post(item.request);
}

function settle(response?: BackgroundResponse) {
  window.clearTimeout(timer);
  current?.resolve(response);
  current = undefined;
  pump();
}

function request(message: BackgroundRequest): Promise<BackgroundResponse | undefined> {
  return new Promise((resolve) => {
    const item = { request: message, resolve };
    if (message.type === "backgroundImage" && message.width > THUMB_WIDTH) queue.unshift(item);
    else queue.push(item);
    pump();
  });
}

export function acceptBackgroundResponse(message: BackgroundResponse) {
  if (current?.request.type === message.type && current.request.requestId === message.requestId) settle(message);
}

export function installBackgroundSource(transport: (request: BackgroundRequest) => void) {
  let catalog: Promise<Catalog> | undefined;
  post = transport;
  const loadCatalog = () => (catalog ??= request({ type: "backgroundCatalog", requestId: ++nextId }).then((response) => {
    if (response?.type !== "backgroundCatalog" || !Array.isArray(response.shots) || !Array.isArray(response.games)) {
      catalog = undefined;
      return { shots: [], games: [] };
    }
    for (const shot of response.shots) {
      if (shot.name) names.set(shot.appid, shot.name);
    }
    for (const game of response.games) names.set(game.appid, game.name);
    return response;
  }));
  setHudBackgroundSource({
    catalog: loadCatalog,
    image: async (kind, id, width) => {
      await loadCatalog();
      const result = await request({ type: "backgroundImage", requestId: ++nextId, kind, id, width });
      return result?.type === "backgroundImage" && result.url && result.url.length <= 350_000 && /^data:image\/(?:jpeg|png);base64,[A-Za-z0-9+/]+={0,2}$/.test(result.url) ? result.url : null;
    },
    gameName: (appid) => names.get(appid) ?? "",
  });
}
