import { addEventListener, removeEventListener } from "@decky/api";
import { adoptSteamTdp, getSteamSliderLoans, getSteamTdpSync, keepSteamSliderLoans, leaveSteamGameProfile, prepareSteamTdpRelease, restoreTdpAfterSteamSync } from "../api";
import { readRunningGame } from "../tdp/runningGame";
import { notifySteamTdpAdopted } from "../tdp/steamTdpAdoption";
import { asPanelWrite, panelIsWriting, runSteamPerformanceTransaction, type PowerSettingsStore } from "./performanceOwnership";
import { createPerformanceSettingsDeps, subscribeSteamOsState } from "./performanceSettingsRuntime";
import { recordSteamPerformanceDiagnostic } from "./performanceDiagnostics";
import { readSteamPerformanceProfile } from "./performanceRuntime";

const CHOICE_EVENT = "pdc_tdp_choice";
const VALUE = "steamos_tdp_limit";
const ENABLED = "steamos_tdp_limit_enabled";
/** Field numbers of those two settings in the message Steam's interface sends for each edit. */
const ENABLED_FIELD = 22001;
const VALUE_FIELD = 22002;
const EDIT_SETTLE_MS = 600;
/** Steam loads a game's own settings in several notifications. */
const STEAM_SETTLE_MS = 1500;
const CHOICE_SETTLE_MS = 50;
/** A game that has just opened, or Panel itself, can come before Steam says whose settings apply. */
const OPENING_MS = 5000;
const UNKNOWN_OWNER_MS = 10_000;
/** Steam moves its slider to another profile's values without a notification. */
const WATCH_MS = 2000;
/** SteamOS flattens the rails about 0.4 s after its setting changes. */
const RAILS_SETTLE_MS = 1000;
/** A busy machine can take longer, and with no limit left nobody else corrects it. */
const LATE_RAILS_MS = 2500;
/** Doubles up to the last: some systems never answer. */
const RETRY_MS = 5000;
const RETRY_MAX_MS = 60000;
const EDIT_RETRY_MS = 500;
const MAX_EDIT_RETRIES = 5;
const MAX_PUSHES = 3;
// Someone rewriting the slider without a pause is left alone; a value that held this long was no fight.
const PUSHES_WINDOW_MS = 5 * 60_000;

/** Edits Panel has not taken yet: Steam or the plugin can stop at any moment. */
const EDITS = "pdc-steam-tdp-edits";
const GLOBAL = "global";
/** The slider moved, by the user or by Panel, before Steam said whose it was. */
const UNKNOWN = "unknown";

interface Slider { enabled: boolean; value: number }
/** What the user moved, in one set of Steam settings. `shown` completes it with what the slider had. */
interface Edit { appid: string | null; owner: string | null; retries: number; at: number; moved: Partial<Slider>; shown: Slider }
/** `from`: what the slider still shows if Panel stops halfway through moving it. `steam`: when that Steam started. */
interface Loan { before: Slider; shown: Slider; from?: Slider; steam?: number }
type Loans = Record<string, Loan>;
interface SettingsClient { SetSetting?: (payload: unknown, ...rest: unknown[]) => unknown }
interface Limits { is_tdp_limit_available?: boolean; tdp_limit_min?: number; tdp_limit_max?: number }

const hasRange = (limits: Limits | null): limits is Required<Limits> =>
  typeof limits?.tdp_limit_min === "number" && typeof limits.tdp_limit_max === "number";

/** The setting a one-field edit changes and its new value, or null when the message is anything else. */
export function editedSetting(payload: unknown): { field: number; value: number } | null {
  if (typeof payload !== "string" || payload.length > 64) return null;
  try {
    const bytes = atob(payload);
    let at = 0;
    const varint = () => {
      let result = 0;
      for (let shift = 0; at < bytes.length && shift < 28; shift += 7) {
        const byte = bytes.charCodeAt(at);
        at += 1;
        result |= (byte & 127) << shift;
        if (!(byte & 128)) return result;
      }
      return null;
    };
    const tag = varint();
    const value = tag !== null && (tag & 7) === 0 ? varint() : null;
    if (tag === null || value === null || at !== bytes.length) return null;
    return tag >> 3 === ENABLED_FIELD && value > 1 ? null : { field: tag >> 3, value };
  } catch { /* Not a settings edit. */ }
  return null;
}

const sameScope = (a: Pick<Edit, "appid" | "owner">, b: Pick<Edit, "appid" | "owner">) => a.appid === b.appid && a.owner === b.owner;
const same = (a: Slider, b: Slider) => a.enabled === b.enabled && a.value === b.value;

const isSlider = (slider: Slider | undefined): slider is Slider =>
  typeof slider?.enabled === "boolean" && Number.isFinite(slider.value);

function readEdits(): Edit[] {
  try {
    const stored = JSON.parse(localStorage.getItem(EDITS) ?? "[]");
    return stored && typeof stored === "object" ? Object.values(stored) : [];
  } catch { return []; }
}

/** Steam's slider as it was before Panel moved it, and as Panel left it, for each set of Steam settings: the global one
 *  and those of games with their own. Panel's backend keeps it: Steam writes its own storage seconds later, and loses
 *  it when it restarts before. */
let loans: Loans = {};
/** Those kept by an earlier Panel in this same Steam, until their slider is seen: the user may have moved it meanwhile. */
let unseen = new Set<string>();

async function recallLoans(): Promise<void> {
  const kept = Object.entries((await getSteamSliderLoans()) as Loans);
  loans = Object.fromEntries(kept.filter(([, loan]) => isSlider(loan?.before) && isSlider(loan.shown)));
  // A Steam that has restarted since may just have lost Panel's last value.
  unseen = new Set(Object.keys(loans).filter((owner) => loans[owner].steam === performance.timeOrigin));
}

/** False: it could not be kept. */
function keepLoans(next: Loans): Promise<boolean> {
  loans = next;
  return keepSteamSliderLoans(next).catch(() => false);
}

function saveLoan(owner: string, before: Slider, shown: Slider, from?: Slider): Promise<boolean> {
  return keepLoans({ ...loans, [owner]: { before: loans[owner]?.before ?? before, shown, from, steam: performance.timeOrigin } });
}

function leftByPanel({ before, shown, from }: Loan, now: Slider): boolean {
  const halfReturned = { enabled: before.enabled, value: shown.value };
  return [shown, from, halfReturned].some((left) => isSlider(left) && same(left, now));
}

/** What to put back, unless someone moved the slider after Panel. A damaged record never asks for what Steam does not offer. */
function owedLoan(owner: string, now: Slider, min: number, max: number): Slider | null {
  const loan = loans[owner];
  if (!loan || same(loan.before, now) || (loan.before.enabled && (loan.before.value < min || loan.before.value > max))) return null;
  return leftByPanel(loan, now) ? { ...loan.before, value: Math.max(min, Math.min(loan.before.value, max)) } : null;
}

function dropLoan(owner: string): void {
  const { [owner]: settled, ...others } = loans;
  if (settled) void keepLoans(others);
}

/** It was this one's if its slider shows what was left there. */
function settleUnknownLoan(owner: string, now: Slider): void {
  const { [UNKNOWN]: moved, ...known } = loans;
  if (!moved) return;
  if (same(moved.shown, now)) {
    const chosen = same(moved.before, moved.shown);
    known[owner] = { before: (chosen ? null : known[owner]?.before) ?? moved.before, shown: moved.shown };
  }
  void keepLoans(known);
}

const pause = (ms: number) => new Promise((resolve) => setTimeout(resolve, ms));

function runningAppid(): string | null {
  return readRunningGame()?.appid ?? null;
}

/** The running game, when Steam applies its global settings to it. */
function gameOnGlobal(): string | null {
  const game = readRunningGame();
  return game && readSteamPerformanceProfile(game.liveAppid) === "global" ? game.appid : null;
}

/** Whose settings Steam's slider shows now, or null while Steam does not say. */
function settingsOwner(): string | null {
  const game = readRunningGame();
  if (!game) return GLOBAL;
  const profile = readSteamPerformanceProfile(game.liveAppid);
  return profile === "unknown" ? null : profile === "game" ? game.appid : GLOBAL;
}

/**
 * One TDP value for Panel and Steam's own slider. An edit made in Steam's interface becomes Panel's setpoint; anything
 * else that moves the slider (a game's stored settings, Panel choosing another value) brings it back to Panel's.
 */
export function startSteamTdpSync(): () => void {
  const deps = createPerformanceSettingsDeps();
  let alive = true;
  let timer: ReturnType<typeof setTimeout> | undefined;
  let lateRails: ReturnType<typeof setTimeout> | undefined;
  let dueAt = Infinity;
  /** Oldest first, one for each set of settings in a row: moving another profile's slider does not undo this one's. */
  const edits: Edit[] = [];
  let taking: Edit | undefined;
  const recovered = readEdits().filter((edit) => isSlider(edit?.shown) && isSlider({ ...edit.shown, ...edit.moved }) && Number.isFinite(edit.at))
    .map((edit) => ({ ...edit, retries: 0, at: performance.now() - (Date.now() - edit.at) }));
  const keepEdits = () => {
    const pending = [...(taking ? [taking] : []), ...edits, ...recovered];
    try {
      localStorage.setItem(EDITS, JSON.stringify(pending.map((edit) => ({ ...edit, at: Date.now() - (performance.now() - edit.at) }))));
    } catch { /* They are still taken, unless Steam stops first. */ }
  };
  let choice = true;
  let leaving: { appid: string; since: number } | null = null;
  let unknown: { appid: string | null; since: number } | null = null;
  /** The game's profile in Panel the last time Steam's own was on, or when it was first found off. */
  let inSteams: { appid: string; profile: string } | null = null;
  let managed = false;
  let seen: (Slider & { owner: string | null }) | null = null;
  let pushes = { target: -1, owner: null as string | null, count: 0, at: 0 };
  let retryDelay = RETRY_MS;
  let limitsKnown = false;
  let recalled = false;
  let range: { min: number; max: number } | null = null;
  let unwatchLimits: (() => void) | null = null;

  const schedule = (delay: number, restart = false) => {
    if (!alive || (!restart && dueAt <= Date.now() + delay)) return;
    clearTimeout(timer);
    dueAt = Date.now() + delay;
    timer = setTimeout(() => {
      dueAt = Infinity;
      void runSteamPerformanceTransaction(settle).catch(() => {
        if (!alive) return;
        recordSteamPerformanceDiagnostic("control", { status: "tdp_sync_failed" });
        choice = true;
        retry();
      });
    }, delay);
  };
  const retry = () => {
    schedule(retryDelay);
    retryDelay = Math.min(RETRY_MAX_MS, retryDelay * 2);
  };

  const readSlider = () => {
    const store = (window as unknown as { settingsStore?: PowerSettingsStore }).settingsStore;
    if (typeof store?.GetClientSetting !== "function") return null;
    const [enabled, setEnabled] = store.GetClientSetting(ENABLED);
    const [value, setValue] = store.GetClientSetting(VALUE);
    return typeof enabled === "boolean" && typeof value === "number" ? { enabled, value, setEnabled, setValue } : null;
  };

  const readSliderOrNull = () => { try { return readSlider(); } catch { return null; } };

  /** Puts back what Steam's slider had. False: it is still owed, and goes on from where it stopped. */
  async function putBack(owner: string, shownOwner: string | null, before: Slider): Promise<boolean> {
    const theirs = () => !edits.length && settingsOwner() === shownOwner;
    // The switch goes first: SteamOS applies a value set while it is on, and may then refuse to lift it.
    for (const field of ["enabled", "value"] as const) {
      const now = readSlider();
      if (!now || !theirs()) return false;
      void saveLoan(owner, before, { enabled: now.enabled, value: now.value });
      try {
        const sent = asPanelWrite(() => field === "enabled" ? now.setEnabled(before.enabled) : now.setValue(before.value));
        if (alive) await sent;
      } catch { /* What the slider shows next is what counts. */ }
      const done = () => readSlider()?.[field] === before[field];
      for (let waited = 0; !done() && waited < RAILS_SETTLE_MS; waited += CHOICE_SETTLE_MS) await pause(CHOICE_SETTLE_MS);
      if (!theirs() || !done()) return false;
    }
    dropLoan(owner);
    return true;
  }

  async function settle(): Promise<void> {
    if (!alive) return;
    if (!recalled) await recallLoans();
    recalled = true;
    if (!alive) return;
    const limits = deps.steamOs() as Limits | null;
    unwatchLimits ??= subscribeSteamOsState(() => { if (!limitsKnown) schedule(STEAM_SETTLE_MS); });
    const offered = limits?.is_tdp_limit_available === true;
    limitsKnown = offered && hasRange(limits);
    const slider = readSlider();
    if (!limits || (offered && !(slider && limitsKnown))) {
      if (edits.length) schedule(EDIT_RETRY_MS);
      else retry();
      return;
    }
    if (!slider || !hasRange(limits) || !limitsKnown) return;  // offered again, it goes on with what is pending
    const { tdp_limit_min: min, tdp_limit_max: max } = limits;
    range = { min, max };
    const { enabled, value, setEnabled, setValue } = slider;

    const shownOwner = settingsOwner();
    if (shownOwner !== null) unknown = null;
    else if (unknown?.appid !== runningAppid()) unknown = { appid: runningAppid(), since: Date.now() };
    if (!edits.length && unknown && Date.now() - unknown.since < UNKNOWN_OWNER_MS) {
      leaving = null;
      choice = true;
      schedule(STEAM_SETTLE_MS);
      return;
    }
    const owner = shownOwner ?? GLOBAL;
    if (shownOwner) settleUnknownLoan(owner, slider);
    if (shownOwner && !edits.length && !recovered.length && unseen.delete(owner) && loans[owner] && !leftByPanel(loans[owner], slider)) dropLoan(owner);
    // On the profile on screen, a slider that shows something else has been moved since.
    edits.unshift(...recovered.splice(0).filter((edit) => edit.owner !== shownOwner || edit.appid !== runningAppid() || same(edit.shown, slider)));
    taking = edits.shift();
    keepEdits();
    const edited = taking;
    let kept = false;
    // Once another profile is on screen, the value read is no longer the one the user moved.
    const onScreen = edited && (edited.owner === shownOwner || (edited.appid === runningAppid() && (edited.owner ?? GLOBAL) === owner));
    // What the user moved counts even if Steam shows something else by now.
    const moved = edited && !onScreen ? edited.shown : { enabled, value, ...edited?.moved };
    const previous = seen;
    if (!edited && !choice && previous?.owner === shownOwner && same(previous, slider)) return;
    const onGlobal = edited ? null : gameOnGlobal();
    const profile = onGlobal && await getSteamTdpSync().then((state) => state.appid === onGlobal ? state.steams_profile : null);
    if (!alive || (!edited && edits.length)) return;
    if (onGlobal && gameOnGlobal() !== onGlobal) {
      choice = true;
      schedule(STEAM_SETTLE_MS);
      return;
    }
    if (onGlobal && profile) {
      // A game that is closing or opening can look the same for a moment.
      if (leaving?.appid !== onGlobal) leaving = { appid: onGlobal, since: Date.now() };
      if (inSteams?.appid !== onGlobal) inSteams = { appid: onGlobal, profile: JSON.stringify(profile) };
      const wait = leaving.since + (previous?.owner === onGlobal ? STEAM_SETTLE_MS : OPENING_MS) - Date.now();
      if (wait > 0) {
        choice = true;
        schedule(wait);
        return;
      }
      // Changed in Panel since: that is the user's latest choice.
      await leaveSteamGameProfile(onGlobal, inSteams.profile !== JSON.stringify(profile), profile);
      notifySteamTdpAdopted();
    }
    leaving = null;
    choice = false;
    seen = { enabled, value, owner: shownOwner };
    if (edited) {
      const editOwner = onScreen ? shownOwner : edited.owner;
      const closed = edited.appid !== runningAppid();
      const result: Awaited<ReturnType<typeof adoptSteamTdp>> = await adoptSteamTdp(moved.enabled ? moved.value : null, edited.appid,
        editOwner === null ? null : editOwner !== GLOBAL, (performance.now() - edited.at) / 1000, closed)
        .catch(() => ({ ok: false, detail: "unreachable" }));
      taking = undefined;
      // The backend may not know yet about the game that just opened.
      const retries = edited.retries < MAX_EDIT_RETRIES;
      const unheard = result.detail === "stale-context" && !closed;
      if (!result.ok && (result.detail === "unreachable" || unheard)) {
        if (!edits.some((later) => sameScope(later, edited))) edits.unshift({ ...edited, retries: edited.retries + 1 });
        keepEdits();
        seen = previous;
        if (retries) schedule(EDIT_RETRY_MS);
        else retry();
        return;
      }
      keepEdits();
      recordSteamPerformanceDiagnostic("control", { status: result.ok ? "tdp_adopted_from_steam" : "tdp_edit_ignored" });
      // With a scope the choice is kept, even when the chip could not take it yet.
      kept = Boolean(result.scope);
      if (kept) notifySteamTdpAdopted();
      // Chosen for one game, it must not outlive Panel's control as the whole machine's limit.
      if (result.scope && !onScreen) {
        const left = edited.owner ?? UNKNOWN;
        const found = loans[left]?.before ?? (previous?.owner === edited.owner ? previous : null);
        if (result.scope === "game" && edited.owner === GLOBAL && found) void saveLoan(left, found, edited.shown);
        else dropLoan(left);
      } else if (result.scope === "game" && owner === GLOBAL) {
        const found = previous && (previous.owner ?? GLOBAL) === owner ? previous : seen;
        void saveLoan(shownOwner ?? UNKNOWN, loans[GLOBAL]?.before ?? found, seen);
      } else if (result.scope) {
        dropLoan(shownOwner ?? UNKNOWN);
        if (!shownOwner) void saveLoan(UNKNOWN, seen, seen);
      } else if (result.detail === "inactive" && onScreen) {
        dropLoan(shownOwner ?? UNKNOWN);  // the user's now, even where it matches what Panel left
      }
      // Whatever Steam says next, this is later than its profile.
      if (result.scope === "game" && !shownOwner && edited.appid) inSteams = { appid: edited.appid, profile: "" };
    }

    if (edits.length) {
      schedule(CHOICE_SETTLE_MS);
      return;
    }

    const panel = await getSteamTdpSync();
    const now = readSlider();
    if (alive && !edits.length && (settingsOwner() !== shownOwner || !now || !same(now, slider))) {
      // Steam moved on to other settings meanwhile: this answer is not about them.
      choice = true;
      schedule(STEAM_SETTLE_MS);
      return;
    }
    if (kept && !onScreen && edited?.owner && edited.owner === panel.appid) inSteams = { appid: edited.owner, profile: JSON.stringify(panel.steams_profile) };
    if (alive && !edits.length && (panel.appid !== runningAppid() || (panel.steams_profile && gameOnGlobal() === panel.appid))) {
      // Panel had not heard yet about the game that opened or closed.
      choice = true;
      retry();
      return;
    }
    if (owner === panel.appid) inSteams = { appid: owner, profile: JSON.stringify(panel.steams_profile) };
    if (alive && !edits.length && panel.release) {
      // Panel has just put the machine's power back: Steam writes its limit again so the chip matches its slider.
      settleUnknownLoan(owner, seen);
      const before = owedLoan(owner, seen, min, max) ?? (managed && enabled ? seen : null);
      if (!before) {
        managed = false;
        retryDelay = RETRY_MS;
        dropLoan(owner);
        return;
      }
      pushes.count = 0;
      void saveLoan(owner, before, { enabled, value });
      await prepareSteamTdpRelease(max, value);
      if (!alive) return;
      if (!await putBack(owner, shownOwner, before)) {
        if (!alive) return;
        choice = true;
        if (edits.length || settingsOwner() !== shownOwner) schedule(STEAM_SETTLE_MS);
        else retry();
        return;
      }
      managed = false;
      retryDelay = RETRY_MS;
      seen = { enabled: before.enabled, value: before.value, owner: shownOwner };
      recordSteamPerformanceDiagnostic("control", { status: "tdp_returned_to_steam" });
      await pause(RAILS_SETTLE_MS);
      await restoreTdpAfterSteamSync(before.enabled, max).catch(() => undefined);
      if (before.enabled) return;
      clearTimeout(lateRails);
      lateRails = setTimeout(() => {
        if (!edits.length && readSlider()?.enabled === false) void restoreTdpAfterSteamSync(false, max).catch(() => undefined);
      }, LATE_RAILS_MS);
      return;
    }
    if (!alive || edits.length) return;
    if (!panel.active) {
      choice = true;
      retry();
      return;
    }
    retryDelay = RETRY_MS;
    managed = true;
    if (panel.watts === null || panel.max === null) return;
    const target = Math.min(max, Math.max(min, panel.watts));
    const matches = enabled ? value === target : target >= Math.min(max, panel.max);
    if (matches || pushes.target !== target || pushes.owner !== shownOwner || Date.now() - pushes.at > PUSHES_WINDOW_MS) {
      pushes = { target, owner: shownOwner, count: 0, at: 0 };
    }
    if (matches || pushes.count >= MAX_PUSHES) return;
    const found = { enabled, value };
    const lentTo = shownOwner ?? UNKNOWN;
    const known = loans;
    if (!await saveLoan(lentTo, found, { enabled: true, value: target }, { enabled: true, value })) {
      // What it had would be lost: it stays as it is until it can be kept.
      loans = known;
      choice = true;
      retry();
      return;
    }
    const still = readSlider();
    if (!alive || edits.length || settingsOwner() !== shownOwner || !still || !same(still, found)) {
      choice = true;
      schedule(STEAM_SETTLE_MS);
      return;
    }
    pushes = { ...pushes, count: pushes.count + 1, at: Date.now() };
    if (!enabled) {
      // While the limit is off Steam answers a new value with the machine's maximum: switch it on and let that land.
      await asPanelWrite(() => setEnabled(true));
      await pause(RAILS_SETTLE_MS);
      const { active, watts } = await getSteamTdpSync();
      // Steam keeps a value per profile: this one belongs to the one it was read for.
      if (!alive || edits.length || panel.appid !== runningAppid() || settingsOwner() !== shownOwner) return;
      if (!active || watts !== panel.watts) {
        choice = true;
        schedule(CHOICE_SETTLE_MS);
        return;
      }
    }
    if (value !== target) await asPanelWrite(() => setValue(target));
    seen = { enabled: true, value: target, owner: shownOwner };
    recordSteamPerformanceDiagnostic("control", { status: "tdp_shown_in_steam" });
    await pause(RAILS_SETTLE_MS);
    if (alive) await restoreTdpAfterSteamSync();
  }

  const settings = (globalThis as { SteamClient?: { Settings?: SettingsClient } }).SteamClient?.Settings;
  const original = settings?.SetSetting;
  const patched = typeof original !== "function" ? null : function (this: unknown, payload: unknown, ...rest: unknown[]) {
    const change = panelIsWriting() ? null : editedSetting(payload);
    if (alive && (change?.field === ENABLED_FIELD || change?.field === VALUE_FIELD)) {
      const [appid, owner] = [runningAppid(), settingsOwner()];
      const last = edits[edits.length - 1];
      const pending = last && sameScope(last, { appid, owner }) ? last : null;
      const known = pending?.shown ?? readSliderOrNull() ?? (seen?.owner === owner ? seen : null);
      // Unread, a value moved says enough: Steam only shows it with the limit on.
      const shown = known ?? (change.field === VALUE_FIELD || !change.value ? { enabled: true, value: change.value } : null);
      if (shown) {
        const { enabled, value } = shown;
        const gesture = change.field === VALUE_FIELD ? { value: change.value } : { enabled: change.value !== 0 };
        if (pending) edits.pop();
        edits.push({
          appid, owner, retries: 0, at: performance.now(),
          moved: { ...pending?.moved, ...gesture }, shown: { enabled, value, ...gesture },
        });
        keepEdits();
        schedule(EDIT_SETTLE_MS, true);
      }
    }
    return original.call(this, payload, ...rest);
  };
  if (settings && patched) settings.SetSetting = patched;

  const onChoice = () => { choice = true; schedule(CHOICE_SETTLE_MS); };
  addEventListener(CHOICE_EVENT, onChoice);
  let subscription: { unregister?: () => void } | undefined;
  try {
    const system = SteamClient.System as unknown as { RegisterForSettingsChanges(cb: () => void): typeof subscription };
    subscription = system.RegisterForSettingsChanges(() => schedule(STEAM_SETTLE_MS));
  } catch { /* Older clients: Panel's own choices still reach the slider. */ }
  const watch = setInterval(() => {
    const slider = seen && !edits.length && readSlider();
    if (seen && slider && !(seen.owner === settingsOwner() && same(seen, slider))) schedule(STEAM_SETTLE_MS);
  }, WATCH_MS);
  const loaded = readSlider();
  if (loaded) seen = { enabled: loaded.enabled, value: loaded.value, owner: settingsOwner() };
  schedule(STEAM_SETTLE_MS);

  return () => {
    alive = false;
    clearTimeout(timer);
    clearTimeout(lateRails);
    clearInterval(watch);
    removeEventListener(CHOICE_EVENT, onChoice);
    subscription?.unregister?.();
    unwatchLimits?.();
    const slider = readSlider();
    const shownOwner = settingsOwner();
    const last = shownOwner ?? GLOBAL;
    // With an edit still to be taken the slider is the user's. Without Steam's range, or while a game opens, it stays owed.
    if (slider && range && !taking && !edits.length && (shownOwner || UNKNOWN in loans)) {
      const { min, max } = range;
      settleUnknownLoan(last, slider);
      const before = owedLoan(last, slider, min, max) ?? (managed && slider.enabled ? { enabled: slider.enabled, value: slider.value } : null);
      if (before) {
        void prepareSteamTdpRelease(max, slider.value).catch(() => undefined);
        void putBack(last, shownOwner, before).then(async (done) => {
          if (!done) return;
          await pause(RAILS_SETTLE_MS);
          await restoreTdpAfterSteamSync(before.enabled, max);
        }).catch(() => undefined);
      } else dropLoan(last);
    }
    // Another plugin may have wrapped it since: leave its wrapper, ours only passes through.
    if (settings && patched && settings.SetSetting === patched) settings.SetSetting = original;
  };
}
