import { afterEach, beforeEach, expect, it, vi } from "vitest";
import { applyAnalyticsPreference, startProductAnalytics, type ProductEvent } from "../../system/productAnalytics";
import { createThemeUsage } from "./themeUsage";

let stop = () => {};
const sent: ProductEvent[] = [];
const names = () => sent.map(([event, value]) => `${event} ${value}`);
async function start(enabled = true) {
  stop = startProductAnalytics(async () => enabled, async events => { sent.push(...events); return "queued"; });
  await vi.advanceTimersByTimeAsync(0);
}
beforeEach(() => {
  const saved = new Map<string, string>();
  vi.stubGlobal("localStorage", { getItem: (key: string) => saved.get(key) ?? null, setItem: (key: string, value: string) => { saved.set(key, value); } });
  vi.useFakeTimers(); sent.length = 0;
});
afterEach(() => { stop(); vi.useRealTimers(); vi.unstubAllGlobals(); });

it("counts a part once a day however often it is opened or Steam restarts, and again the next day", async () => {
  let day = "Mon";
  await start();
  const duo = createThemeUsage(() => day).forTheme("hooandee-duo");
  for (let i = 0; i < 500; i++) duo.record("library");
  duo.record("dock_editor");
  await vi.advanceTimersByTimeAsync(15_000);
  expect(names()).toEqual(["theme_area_used duo:library", "theme_area_used duo:dock_editor"]);
  createThemeUsage(() => day).forTheme("hooandee-duo").record("library");
  await vi.advanceTimersByTimeAsync(15_000);
  expect(sent).toHaveLength(2);
  day = "Tue"; duo.record("library");
  await vi.advanceTimersByTimeAsync(15_000);
  expect(sent).toHaveLength(3);
});

it("sends only names in the contract", async () => {
  await start();
  const usage = createThemeUsage();
  usage.forTheme("hooandee-duo").record("Persona 5 Royal");
  usage.forTheme("hooandee-cromo").record("library");
  await vi.advanceTimersByTimeAsync(15_000);
  expect(sent).toEqual([]);
});

it("records nothing with analytics off and starts counting once they are on", async () => {
  await start(false);
  const duo = createThemeUsage(() => "Mon").forTheme("hooandee-duo");
  duo.record("library");
  applyAnalyticsPreference(true);
  await vi.advanceTimersByTimeAsync(15_000);
  expect(sent).toEqual([]);
  duo.record("library");
  await vi.advanceTimersByTimeAsync(15_000);
  expect(names()).toEqual(["theme_area_used duo:library"]);
});
