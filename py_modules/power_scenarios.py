"""Which power scenario rules now, and which one is being looked at.

A scenario is what the user edits as a tab: on battery, on the charger, or below a battery level of their choice.
"""
import contextlib
from contextvars import ContextVar

BATTERY = "battery"
CHARGER = "charger"
LOW_BATTERY = "low_battery"
SCENARIOS = (BATTERY, CHARGER, LOW_BATTERY)

RECOVERY_PERCENT = 3
MIN_THRESHOLD = 5
MAX_THRESHOLD = 90
DEFAULT_THRESHOLD = 50

_viewed = ContextVar("power_scenario_viewed", default=None)
_everyone = ContextVar("profile_everyone_viewed", default=False)


@contextlib.contextmanager
def viewing(scenario):
    """Stores read and write this scenario instead of the ruling one. Never await inside: tasks started there would
    keep looking at it, and hardware must only ever get the ruling one."""
    if scenario not in SCENARIOS:
        raise ValueError(f"unknown scenario: {scenario}")
    token = _viewed.set(scenario)
    try:
        yield
    finally:
        _viewed.reset(token)


@contextlib.contextmanager
def viewing_everyone(active=True):
    """Stores answer with what every game uses, also for one that has its own. Same rule: never await inside."""
    token = _everyone.set(bool(active))
    try:
        yield
    finally:
        _everyone.reset(token)


def everyone_viewed():
    return _everyone.get()


def clean_event(raw):
    """The low battery trigger, off while nothing usable is stored."""
    raw = raw if isinstance(raw, dict) else {}
    threshold = raw.get("threshold")
    if isinstance(threshold, bool) or not isinstance(threshold, int):
        return {"enabled": False, "threshold": DEFAULT_THRESHOLD}
    return {"enabled": raw.get("enabled") is True, "threshold": max(MIN_THRESHOLD, min(threshold, MAX_THRESHOLD))}


class ScenarioTracker:
    """Keeps the low battery scenario on until the battery has really recovered.

    Each trigger is followed under its own key: a game with its own threshold must not inherit that another one was
    already reached."""

    def __init__(self):
        self._low = {}

    def update(self, key, event, percent, on_charger):
        if on_charger:
            self._low.clear()
            return CHARGER
        if not event["enabled"]:
            self._low.pop(key, None)
            return BATTERY
        # An unreadable battery says nothing: what was already ruling stays.
        if percent is not None:
            if percent <= event["threshold"]:
                self._low[key] = True
            elif percent >= event["threshold"] + RECOVERY_PERCENT:
                self._low.pop(key, None)
        return LOW_BATTERY if self._low.get(key) else BATTERY


class RulingScenario:
    """The scenario every store resolves with unless someone is looking at another one."""

    def __init__(self):
        self.current = BATTERY
        self._tracker = ScenarioTracker()

    def update(self, key, event, percent, on_charger, has_battery=True):
        """Returns whether another scenario rules now. A machine without a battery only has the first one."""
        before = self.current
        self.current = self._tracker.update(key, event, percent, on_charger) if has_battery else BATTERY
        return self.current != before

    def viewed(self):
        return _viewed.get() or self.current


def lower_fps(first, second):
    """0 is no limit and None is nothing chosen: neither is ever the lower one."""
    return min(first, second) if first and second else first or second or first
