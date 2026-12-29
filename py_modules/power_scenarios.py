"""Which power scenario rules now, and which one is being looked at.

A scenario is what the user edits as a tab: on battery, on the charger, or below a battery level of their choice.
"""
import contextlib
import functools
import math
import time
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
_edited = ContextVar("power_tab_edited", default=None)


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


@contextlib.contextmanager
def editing(scenario):
    """The user is changing this tab and no other. Unlike the ones above it may last through an await."""
    token = _edited.set(scenario)
    try:
        yield
    finally:
        _edited.reset(token)


def edited_tab():
    return _edited.get()


def stays_in_tab(setter):
    """An edit made in a tab is stored there, also when another one rules by the time it gets to the store."""
    @functools.wraps(setter)
    def store(self, *args, **kwargs):
        tab = _edited.get()
        if tab is None or tab == self.view():
            return setter(self, *args, **kwargs)
        with viewing(tab):
            return setter(self, *args, **kwargs)
    return store


class TabMovedError(Exception):
    """The tab being edited stopped ruling before the edit got its turn on the hardware."""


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
        self.changes = 0
        self._history = []
        self._tracker = ScenarioTracker()

    def update(self, key, event, percent, on_charger, has_battery=True):
        """Returns whether another scenario rules now. A machine without a battery only has the first one."""
        before = self.current
        self.current = self._tracker.update(key, event, percent, on_charger) if has_battery else BATTERY
        if not self._history:
            self._history = [(-math.inf, self.current)]
        elif self.current != before:
            self.changes += 1
            self._history = [*self._history[-15:], (time.monotonic(), self.current)]
        return self.current != before

    def at(self, moment):
        """The one that ruled then, for something done just before a change."""
        return next((ruled for since, ruled in reversed(self._history) if moment >= since),
                    self._history[0][1] if self._history else self.current)

    def viewed(self):
        return _viewed.get() or self.current


def lower_fps(first, second):
    """0 is no limit and None is nothing chosen: neither is ever the lower one."""
    return min(first, second) if first and second else first or second or first
