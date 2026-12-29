import { expect, it, vi } from "vitest";
import { sliderWrite } from "./sliderWrite";

function writes() {
  const written: number[] = [];
  let release = () => {};
  return {
    written, release: () => release(),
    slow: (watts: number) => () => { written.push(watts); return new Promise<void>((done) => { release = done; }); },
    quick: (watts: number) => async () => { written.push(watts); },
  };
}

it("replaces only a waiting edit of the same tab", async () => {
  vi.useFakeTimers();
  const slider = sliderWrite();
  const { written, slow, quick, release } = writes();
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

it("does not let an edit of a closed menu undo the one made after opening it again", async () => {
  vi.useFakeTimers();
  const { written, slow, quick, release } = writes();
  const closed = sliderWrite();
  closed.schedule("battery", "watts", slow(11), () => {});
  await vi.advanceTimersByTimeAsync(200);
  closed.schedule("charger", "watts", quick(22), () => {});
  closed.schedule("battery", "watts", quick(12), () => {});
  closed.send();
  const opened = sliderWrite();
  opened.cancel("charger");
  release();
  await vi.advanceTimersByTimeAsync(400);
  expect(written).toEqual([11, 12]);
});
