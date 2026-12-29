import { expect, it, vi } from "vitest";
import { sliderWrite } from "./sliderWrite";

it("keeps an edit sent from another tab while an earlier write is still running", async () => {
  vi.useFakeTimers();
  const slider = sliderWrite();
  const written: number[] = [];
  let release = () => {};
  const slow = (watts: number) => () => { written.push(watts); return new Promise<void>((done) => { release = done; }); };
  const quick = (watts: number) => async () => { written.push(watts); };
  slider.schedule("global", "watts", slow(11), () => {});
  await vi.advanceTimersByTimeAsync(200);
  slider.schedule("global", "watts", quick(12), () => {});
  slider.send();
  slider.schedule("global", "watts", quick(22), () => {});
  release();
  await vi.advanceTimersByTimeAsync(400);
  expect(written).toEqual([11, 12, 22]);
  vi.useRealTimers();
});
