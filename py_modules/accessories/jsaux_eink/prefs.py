"""What the user chose for the e-ink faceplate. The UI renders; these only steer it."""

import json
import math
import random
import re
import threading
import time
from pathlib import Path

from json_store import atomic_json_save

SCREENS = ("newspaper", "bonsai", "clock", "weather", "calendar", "dashboard", "game", "achievements",
           "photos", "notebook", "steam", "forgotten", "composer")
ROTATABLE = ("newspaper", "bonsai", "clock", "weather", "calendar", "dashboard", "photos", "steam",
             "forgotten", "composer")
SLEEP = ("off", "bonsai", "newspaper", "game")
# How a page is dressed. "surprise" lets the panel change the look as often as it changes the page.
STYLES = ("standby", "negative", "swiss", "poster", "retro", "playful", "editorial")
STANDBY_FACES = ("round", "condensed", "serif", "segments")
_DESIGN_ID = re.compile(r"^[a-f0-9]{8}$")
DEFAULTS = {
    "enabled": True,
    "mode": "auto",
    "rotation": ["newspaper", "bonsai", "weather", "calendar", "forgotten"],
    "rotate_minutes": 45,
    "follow_game": True,
    "notebook": True,
    "sleep": "bonsai",
    "city": None,
    "design": None,
    "style": "surprise",
    "styles": {},
    "standby_face": "round",
}


def _number(value) -> float | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        return None
    return float(value)


def _city(value) -> dict | None:
    if not isinstance(value, dict):
        return None
    lat, lon = _number(value.get("lat")), _number(value.get("lon"))
    if lat is None or lon is None or not (-90 <= lat <= 90 and -180 <= lon <= 180):
        return None
    return {"name": str(value.get("name") or "")[:60], "detail": str(value.get("detail") or "")[:80], "lat": lat, "lon": lon}


def _clean(value: dict) -> dict:
    out = dict(DEFAULTS)
    if isinstance(value.get("enabled"), bool):
        out["enabled"] = value["enabled"]
    if value.get("mode") == "auto" or value.get("mode") in SCREENS:
        out["mode"] = value["mode"]
    rotation = value.get("rotation")
    if isinstance(rotation, list):
        picked = [screen for screen in ROTATABLE if screen in rotation]
        out["rotation"] = picked or list(DEFAULTS["rotation"])
    minutes = value.get("rotate_minutes")
    if isinstance(minutes, int) and not isinstance(minutes, bool):
        out["rotate_minutes"] = max(5, min(240, minutes))
    for key in ("follow_game", "notebook"):
        if isinstance(value.get(key), bool):
            out[key] = value[key]
    if value.get("sleep") in SLEEP:
        out["sleep"] = value["sleep"]
    out["city"] = _city(value.get("city"))
    design = value.get("design")
    out["design"] = design if isinstance(design, str) and _DESIGN_ID.match(design) else None
    if value.get("style") == "surprise" or value.get("style") in STYLES:
        out["style"] = value["style"]
    styles = value.get("styles") if isinstance(value.get("styles"), dict) else {}
    # A look fixed for one page only; anything else named here is not a page this Panel draws.
    out["styles"] = {screen: styles[screen] for screen in SCREENS if styles.get(screen) in STYLES}
    if value.get("standby_face") in STANDBY_FACES:
        out["standby_face"] = value["standby_face"]
    bonsai = value.get("bonsai") if isinstance(value.get("bonsai"), dict) else {}
    seed, planted, base = bonsai.get("seed"), bonsai.get("planted_at"), bonsai.get("base_minutes")
    planted, base = _number(planted), _number(base)
    out["bonsai"] = {
        "seed": seed if isinstance(seed, int) and not isinstance(seed, bool) and 0 <= seed < 2**32 else None,
        "planted_at": planted if planted is not None and planted > 0 else None,
        "base_minutes": int(base) if base is not None and base >= 0 else None,
    }
    return out


class Prefs:
    def __init__(self, path: Path, clock=time.time, seed=lambda: random.getrandbits(32), plant: bool = True):
        self._path, self._clock, self._seed = Path(path), clock, seed
        self._lock = threading.Lock()
        try:
            stored = json.loads(self._path.read_text())
        except (OSError, ValueError):
            stored = {}
        self._plant = plant
        self._value = _clean(stored if isinstance(stored, dict) else {})
        # Every machine grows its own tree, planted the first time the faceplate is set up. A machine
        # that cannot have one is left alone: no tree, and no file written on it.
        planted = self._planted(self._value)
        if planted is not None:
            try:
                self._write(planted)
            except ValueError:
                # A read-only moment at startup must not stop the plugin: the tree is planted with
                # the next change that does reach the disk.
                return
            self._value = planted

    def _planted(self, value: dict) -> dict | None:
        """The same settings with a tree in them, or None when there is one already (or must not be)."""
        bonsai = value["bonsai"]
        if not self._plant or (bonsai["seed"] is not None and bonsai["planted_at"] is not None):
            return None
        return {**value,
                "bonsai": {**bonsai, "seed": bonsai["seed"] if bonsai["seed"] is not None else self._seed(),
                           "planted_at": bonsai["planted_at"] or self._clock()}}

    def _write(self, value: dict) -> None:
        try:
            self._path.parent.mkdir(parents=True, exist_ok=True)
            atomic_json_save(str(self._path), value)
        except OSError as error:
            # A choice that did not reach the disk comes back at the next start: say so instead of
            # letting the menu show a setting the faceplate will not keep.
            raise ValueError("the faceplate settings could not be written to disk") from error

    def get(self) -> dict:
        with self._lock:
            return json.loads(json.dumps(self._value))

    def update(self, changes: dict) -> dict:
        if not isinstance(changes, dict):
            raise ValueError("prefs must be an object")
        with self._lock:
            merged = {**self._value, **{key: value for key, value in changes.items() if key != "bonsai"}}
            # A look chosen for one page is a change to that page, not to the whole map: two of them
            # in a row must not lose the first. An empty map is what lets go of every page.
            given = changes.get("styles")
            if isinstance(given, dict) and given:
                merged["styles"] = {**self._value["styles"], **given}
            bonsai = changes.get("bonsai")
            # The UI may only record how many minutes the library had when the tree was planted, once.
            if isinstance(bonsai, dict) and self._value["bonsai"]["base_minutes"] is None:
                merged["bonsai"] = {**self._value["bonsai"], "base_minutes": bonsai.get("base_minutes")}
            else:
                merged["bonsai"] = self._value["bonsai"]
            candidate = _clean(merged)
            # A tree that could not be planted at startup is planted now, with this write.
            candidate = self._planted(candidate) or candidate
            value = json.loads(json.dumps(candidate))
            # On disk first, under the lock: what was not written is not a change, and two updates
            # racing must not leave the older one on disk.
            self._write(value)
            self._value = candidate
        return value
