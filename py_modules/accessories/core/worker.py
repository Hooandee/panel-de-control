"""Background thread that ticks an accessory service and tells it when the machine woke up."""

import threading
import time
from collections.abc import Callable
from typing import Protocol

from .scrub import scrub

RESUME_JUMP_S = 30.0


class Ticked(Protocol):
    def tick(self) -> None: ...
    def resume(self) -> object: ...
    def stop(self) -> None: ...
    def log(self, level: str, message: str, **fields) -> None: ...


class Worker:
    def __init__(self, svc: Ticked, interval: float = 1.0, wall: Callable[[], float] = time.time,
                 monotonic: Callable[[], float] = time.monotonic, name: str = "jsaux-pixel"):
        self._svc, self._interval = svc, interval
        self._wall, self._monotonic = wall, monotonic
        self._last: tuple[float, float] | None = None
        self._stop = threading.Event()
        self._wake = threading.Event()
        self._thread = threading.Thread(target=self._run, name=name, daemon=True)

    def start(self) -> None:
        self._thread.start()

    def stop(self, timeout: float = 5.0) -> None:
        self._stop.set()
        self._wake.set()
        self._thread.join(timeout)
        self._svc.stop()

    def wake(self) -> None:
        """Run the next tick now instead of at the end of the interval."""
        self._wake.set()

    def is_alive(self) -> bool:
        return self._thread.is_alive()

    def step(self) -> None:
        wall, mono = self._wall(), self._monotonic()
        if self._last is not None and (wall - self._last[0]) - (mono - self._last[1]) > RESUME_JUMP_S:
            # The monotonic clock stops while the machine sleeps; the wall clock does not.
            self._svc.resume()
        self._last = (wall, mono)
        self._svc.tick()

    def _run(self) -> None:
        while not self._stop.is_set():
            # Cleared before the tick, so a wake-up that arrives during it runs the next one at once.
            self._wake.clear()
            try:
                self.step()
            except Exception as error:  # a scene or link bug must not kill the worker
                self._svc.log("ERROR", "tick_failed", error=scrub(repr(error)))
            self._wake.wait(self._interval)
