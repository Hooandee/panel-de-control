import { findModuleExport } from "@decky/ui";
import type { PerformanceSettingsDeps } from "./performanceSettings";

type GamescopeState = NonNullable<ReturnType<PerformanceSettingsDeps["gamescope"]>>;

interface Reader {
  nextField: () => boolean;
  isEndGroup: () => boolean;
  getFieldNumber: () => number;
  isDelimited: () => boolean;
  skipField: () => void;
  readBool: () => boolean;
  readInt32: () => number;
  readPackedInt32: () => number[];
  readMessage: <T>(target: T, read: (target: T, reader: Reader) => void) => void;
}
type SendMsg = (name: string, request: unknown, response: unknown, options: unknown) => Promise<unknown>;
interface Transport { SendMsg: SendMsg; MakeReady: unknown }
interface EmptyRequestService { GetAppsWithBackgroundVideo: (request: object, transport: { SendMsg: SendMsg }) => unknown }
interface Reply { BSuccess: () => boolean; Body: () => { state: GamescopeState | null } }

const REFRESH_MS = 15_000;
const RETRY_MS = 60_000;
const ANSWER_MS = 10_000;
/** A screen nobody could ask about for this long is unknown again. */
const STALE_MS = 150_000;

function eachField(reader: Reader, read: (field: number) => boolean): void {
  while (reader.nextField() && !reader.isEndGroup()) if (!read(reader.getFieldNumber())) reader.skipField();
}

// Field numbers of Steam's CGamescope_GetState_Response; only what the frame limiter needs.
class GamescopeReply {
  state: GamescopeState | null = null;
  static deserializeBinaryFromReader(reply: GamescopeReply, reader: Reader): GamescopeReply {
    eachField(reader, (field) => {
      if (field !== 1) return false;
      const state: Record<string, unknown> = {};
      reader.readMessage(state, readState);
      reply.state = state as GamescopeState;
      return true;
    });
    return reply;
  }
}

function readState(state: Record<string, unknown>, reader: Reader): void {
  eachField(reader, (field) => {
    if (field === 4) state.is_app_refresh_rate_supported = reader.readBool();
    else if (field === 8) state.is_refresh_rate_switching_restricted = reader.readBool();
    else if (field === 5) {
      const display: Record<string, number[]> = {};
      reader.readMessage(display, (target, inner) => eachField(inner, (item) => {
        const key = item === 4 ? "supported_refresh_rates" : item === 5 ? "supported_frame_rates" : null;
        if (!key) return false;
        target[key] = [...(target[key] ?? []), ...(inner.isDelimited() ? inner.readPackedInt32() : [inner.readInt32()])];
        return true;
      }));
      state.active_display_info = display;
    } else return false;
    return true;
  });
  // What Steam leaves out is false.
  state.is_app_refresh_rate_supported ??= false;
  state.is_refresh_rate_switching_restricted ??= false;
}

const hasMethod = (value: unknown, name: string) => !!value && typeof value === "object"
  && typeof (value as Record<string, unknown>)[name] === "function";

async function ask(): Promise<GamescopeState | null> {
  const transport = findModuleExport((value) => hasMethod(value, "SendMsg") && hasMethod(value, "MakeReady")) as Transport | undefined;
  const service = findModuleExport((value) => hasMethod(value, "GetAppsWithBackgroundVideo")) as EmptyRequestService | undefined;
  if (!transport || !service) return null;
  // Steam does not export its request type; this one carries no fields either, so it is borrowed without being sent.
  let borrowed: [request: unknown, options: unknown] | null = null;
  await service.GetAppsWithBackgroundVideo({}, {
    SendMsg: (_name, request, _response, options) => { borrowed = [request, options]; return Promise.resolve(); },
  });
  if (!borrowed) return null;
  const reply = await transport.SendMsg("Gamescope.GetState#1", borrowed[0], GamescopeReply, borrowed[1]) as Reply;
  return reply.BSuccess() === true ? reply.Body().state : null;
}

let last: { state: GamescopeState; at: number } | null = null;
let nextAsk = 0;
let current = 0;
let shownOn = "";

/**
 * What the screen can do, for current Steam clients: they only keep it while their own performance page is open.
 * Read only. Null until the first answer; later calls refresh it in the background. `screen` tells one screen from
 * another: what one can do says nothing of the next.
 */
export function gamescopeState(screen = ""): GamescopeState | null {
  if (screen !== shownOn) {
    shownOn = screen;
    last = null;
    nextAsk = 0;
  }
  if (Date.now() >= nextAsk) {
    const request = ++current;
    nextAsk = Date.now() + RETRY_MS;
    const asked = Date.now();
    void ask().then((state) => {
      if (!state || request !== current || Date.now() - asked > ANSWER_MS) return;
      last = { state, at: Date.now() };
      nextAsk = Date.now() + REFRESH_MS;
    }).catch(() => {});
  }
  return last && Date.now() - last.at < STALE_MS ? last.state : null;
}
