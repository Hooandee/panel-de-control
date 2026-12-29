import { expect, it, vi } from "vitest";
import { sliderWrite } from "./sliderWrite";

it("replaces only a waiting edit of the same tab", async () => {
  vi.useFakeTimers();
  const slider = sliderWrite();
  const written: number[] = [];
  let release = () => {};
  const slow = (watts: number) => () => { written.push(watts); return new Promise<void>((done) => { release = done; }); };
  const quick = (watts: number) => async () => { written.push(watts); };
  slider.schedule("battery", "watts", slow(11), () => {});
  await vi.advanceTimersByTimeAsync(200);
  slider.schedule("battery", "watts", quick(12), () => {});
  slider.send();
  slider.schedule("charger", "watts", quick(22), () => {});
  slider.send();
  slider.schedule("battery", "watts", quick(13), () => {});
  slider.send();
  slider.schedule("charger", "watts", quick(23), () => {});
  slider.cancel("charger");
  release();
  await vi.advanceTimersByTimeAsync(400);
  expect(written).toEqual([11, 13]);
  vi.useRealTimers();
});
