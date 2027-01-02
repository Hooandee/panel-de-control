"""The frame rate limit chosen for each power scenario, and the battery level that starts the low battery one."""
from power_scenarios import BATTERY, LOW_BATTERY, clean_event, lower_fps, viewing
from scoped_store import ScenarioProfileStore, ScopedProfileStore

MIN_FPS = 10
MAX_FPS = 500


def clean_fps(value):
    """None: nothing chosen, Steam's limit stays as it is. 0: no limit."""
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        return None
    return 0 if value == 0 else max(MIN_FPS, min(value, MAX_FPS))


class FpsProfileStore(ScenarioProfileStore):
    def _clean_global(self, raw):
        return {"fps": clean_fps(raw.get("fps")) if isinstance(raw, dict) else None}

    def limit(self, appid):
        value = self._effective_prof(appid)["fps"]
        if self.view() != LOW_BATTERY or self._own_low(appid) is None:
            return value
        with viewing(BATTERY):
            return lower_fps(value, self.limit(appid))

    def set_limit(self, scope, fps, appid=None):
        self._set_profile(scope, appid, {"fps": clean_fps(fps)})

    def chosen(self):
        """Whether anyone picked a limit anywhere: until then Steam's is never touched."""
        return any(profile["fps"] is not None for profile in self._every_profile())


class PowerEventStore(ScopedProfileStore):
    """When the low battery scenario starts, for everyone or for one game."""

    def _clean_global(self, raw):
        return clean_event(raw)

    def event(self, appid):
        prof = self._effective_prof(appid)
        return {"enabled": prof["enabled"], "threshold": prof["threshold"]}

    def set_event(self, scope, enabled, threshold, appid=None):
        self._set_profile(scope, appid, clean_event({"enabled": bool(enabled), "threshold": int(threshold)}))
