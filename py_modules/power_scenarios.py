"""Which power scenario rules now, and what each setting is worth in it.

Settings are stored sparsely: ``{scenario: {setting: value}}`` for every game and again for one game. The game's own
value wins; the low battery scenario then falls back to the battery one, so it only holds what it changes.
"""

BATTERY = "battery"
CHARGER = "charger"
LOW_BATTERY = "low_battery"
SCENARIOS = (BATTERY, CHARGER, LOW_BATTERY)

RECOVERY_PERCENT = 3
MIN_THRESHOLD = 5
MAX_THRESHOLD = 90


def clean_event(raw):
    """The low battery trigger, or None when nothing usable is stored."""
    if not isinstance(raw, dict):
        return None
    threshold = raw.get("threshold")
    if isinstance(threshold, bool) or not isinstance(threshold, int):
        return None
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
        if event is None or not event["enabled"]:
            self._low.pop(key, None)
            return BATTERY
        # An unreadable battery says nothing: what was already ruling stays.
        if percent is not None:
            if percent <= event["threshold"]:
                self._low[key] = True
            elif percent >= event["threshold"] + RECOVERY_PERCENT:
                self._low.pop(key, None)
        return LOW_BATTERY if self._low.get(key) else BATTERY


def _stored(settings, scenario, name):
    return ((settings or {}).get(scenario) or {}).get(name)


def _found(value, own, inherited=False):
    return {"value": value, "own": own, "inherited": inherited}


def _lower_fps(first, second):
    """0 is no limit, so it never is the lower one."""
    return min(first, second) if first and second else first or second


def _capped(name, value, battery):
    """Low battery never gives more than the battery scenario does."""
    if battery is None:
        return value
    if name == "fps":
        return _lower_fps(value, battery)
    if name == "power" and not battery.get("auto"):
        ceiling = battery["watts"]
        return {**value, "watts": min(value["watts"], ceiling), "ceiling": ceiling}
    return value


def resolve(name, scenario, every_game, game=None):
    """``value``, whether it is the game's ``own``, and whether low battery ``inherited`` it from the battery scenario.

    ``power`` is one value (watts, auto, boost): watts set for low battery never keep the battery's Auto-TDP."""
    if scenario not in SCENARIOS:
        raise ValueError(f"unknown scenario: {scenario}")
    own = _stored(game, scenario, name)
    value = own if own is not None else _stored(every_game, scenario, name)
    if scenario != LOW_BATTERY:
        return _found(value, own is not None)
    battery = resolve(name, BATTERY, every_game, game)
    if value is None:
        return _found(battery["value"], battery["own"], inherited=True)
    return _found(_capped(name, value, battery["value"]), own is not None)
