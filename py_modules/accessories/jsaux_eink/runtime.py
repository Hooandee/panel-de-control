"""Glue between Panel de Control and the JSAUX E-INK service."""

import functools
import time
from collections.abc import Callable
from pathlib import Path

from ..core.official import OfficialApp, run as _run, uid_of as _uid_of
from ..core.weather import WeatherSource
from ..core.sleep_delay import SleepDelay
from ..core.worker import Worker
from .designs import Designs
from .prefs import Prefs
from .service import EInkService, Radio, decode_frame, vendor_lease

SUPPORTED_DEVICES = frozenset({"steam_machine"})
OFFICIAL_UNIT = "jsaux-eink-daemon.service"
# logind gives delay inhibitors 5 s on SteamOS; leave room to release ours.
SLEEP_WAIT_S = 4.0


class Runtime:
    def __init__(self, *, settings_dir: Path, device_key: str | None, log: Callable[..., None],
                 radio: Radio | None = None, user: str = "deck", uid: int | None = None,
                 run: Callable[[list[str], dict], int] | None = None,
                 monotonic: Callable[[], float] = time.monotonic,
                 sleep_delay: Callable[..., SleepDelay] | None = SleepDelay,
                 weather: WeatherSource | None = None):
        self.supported = device_key in SUPPORTED_DEVICES
        self._log = log
        self.prefs = Prefs(Path(settings_dir) / "accessories" / "jsaux_eink_prefs.json", plant=self.supported)
        self.designs = Designs(Path(settings_dir) / "accessories" / "jsaux_eink_designs.json")
        self._weather = weather or WeatherSource()
        uid = uid if uid is not None else _uid_of(user)
        self._official = OfficialApp(OFFICIAL_UNIT, user=user, uid=uid, run=run or _run, monotonic=monotonic)
        if radio is None and self.supported:
            from .bluez import BlueZ
            radio = BlueZ()
        self.service = EInkService(
            store_path=Path(settings_dir) / "accessories" / "jsaux_eink.json",
            radio=radio,
            log=log,
            enabled=self.supported,
            official_active=self._official.active,
            lease=functools.partial(vendor_lease, owners=frozenset({0, uid})),
            monotonic=monotonic,
        )
        self._sleep_delay_factory = sleep_delay
        self._sleep_delay: SleepDelay | None = None
        self.worker: Worker | None = None

    def start(self) -> None:
        if not self.supported or self.worker is not None:
            return
        self.service.start()
        self.worker = Worker(self.service, name="jsaux-eink")
        self.service.bind_wake(self.worker.wake)
        self.worker.start()
        if self._sleep_delay_factory is not None:
            self._sleep_delay = self._sleep_delay_factory(
                "Panel de Control", "Leave a picture on the E-Ink faceplate",
                before_sleep=lambda: self.service.suspend(SLEEP_WAIT_S) if self.prefs.get()["enabled"] else "off",
                after_wake=self.service.resume, log=self._log)
            self._sleep_delay.start()

    def stop(self) -> None:
        if self._sleep_delay is not None:
            self._sleep_delay.stop()
            self._sleep_delay = None
        if self.worker is not None:
            self.worker.stop()
            self.worker = None

    def state(self) -> dict:
        state = self.service.state()
        state["official_active"] = self.supported and self._official.active()
        state["prefs"] = self.prefs.get()
        return state

    def set_prefs(self, changes: dict) -> dict:
        self._only_here()
        self.prefs.update(changes)
        return self.state()

    def list_designs(self) -> dict:
        return {"designs": self.designs.list()}

    def save_design(self, design: dict) -> dict:
        self._only_here()
        return {"id": self.designs.save(design)}

    def delete_design(self, design_id: str) -> dict:
        self._only_here()
        removed = self.designs.delete(design_id)
        try:
            self._settle_design()
        except ValueError as error:
            # The design is gone, whatever happened to the settings that pointed at it: saying the
            # delete failed would leave the menu showing a design that is no longer there.
            self._log("WARNING", "eink_settle_failed", error=str(error)[:160])
        return {"removed": removed}

    def _only_here(self) -> None:
        """Nothing is written for a faceplate this machine cannot have."""
        if not self.supported:
            raise ValueError("the e-ink faceplate is not supported on this device")

    def _settle_design(self) -> None:
        """A design the user threw away must not stay chosen, and the faceplate must never be left
        pinned to a page with nothing to draw."""
        prefs = self.prefs.get()
        left = {item["id"] for item in self.designs.list()}
        changes: dict = {}
        if prefs["design"] is not None and prefs["design"] not in left:
            changes["design"] = None
        chosen = changes.get("design", prefs["design"])
        if prefs["mode"] == "composer" and (chosen is None or not left):
            changes["mode"] = "auto"
        if changes:
            self.prefs.update(changes)

    def weather(self) -> dict:
        city = self.prefs.get()["city"]
        if not self.supported or city is None:
            return {"reading": None, "pending": False}
        return {"reading": self._weather.current(city), "pending": self._weather.pending(city)}

    def push(self, frame: object, kind: str, scene: str | None) -> dict:
        if not self.supported:
            return {"outcome": "unsupported"}
        pending = self.service.push(decode_frame(frame), kind, scene)
        return {"outcome": pending.outcome}

    def search(self) -> dict:
        if self.supported:
            self.service.search()
        return self.state()

    def forget(self) -> dict:
        if self.supported:
            self.service.forget()
        return self.state()

    def set_sleep_frame(self, frame: object | None) -> dict:
        if self.supported:
            self.service.set_sleep_frame(None if frame is None else decode_frame(frame))
        return self.state()

    def suspend(self) -> dict:
        """Steam's suspend notice comes before logind's: start the transfer now, without waiting."""
        if self.supported and self.prefs.get()["enabled"]:
            self.service.suspend(0.0)
        return {}

    def resume(self) -> dict:
        self.service.resume()
        return {}

    def pause_official_app(self) -> dict:
        if not self.supported:
            return {"ok": False}
        code = self._official.pause()
        self._log("INFO" if code == 0 else "WARNING", "eink_official_app_paused", code=code)
        return {"ok": code == 0}
