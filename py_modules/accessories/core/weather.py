"""Weather from Open-Meteo for a city the user picks (no IP geolocation unless asked)."""

import http.client
import json
import threading
import time
import urllib.parse
import urllib.request
from collections.abc import Callable

from http_util import ssl_context

_TTL_S = 30 * 60
# Older than this a reading is shown as unknown: yesterday's temperature or a sun at night would lie.
_STALE_S = 3 * 3600
_RETRY_S = 5 * 60
_RETRY_MAX_S = 30 * 60
_TIMEOUT_S = 6
_GEOCODE = "https://geocoding-api.open-meteo.com/v1/search?"
_FORECAST = "https://api.open-meteo.com/v1/forecast?"

def _http_json(url: str) -> dict:
    request = urllib.request.Request(url, headers={"User-Agent": "PanelDeControl"})
    with urllib.request.urlopen(request, timeout=_TIMEOUT_S, context=ssl_context()) as response:
        return json.loads(response.read().decode("utf-8"))


def search_cities(query: str, language: str = "es", fetch: Callable[[str], dict] = _http_json) -> list[dict]:
    params = urllib.parse.urlencode({"name": query.strip(), "count": 6, "language": language, "format": "json"})
    try:
        results = fetch(_GEOCODE + params).get("results") or []
    except (OSError, ValueError, http.client.HTTPException):
        return []
    cities = []
    for item in results:
        try:
            detail = ", ".join(part for part in (item.get("admin1"), item.get("country")) if part)
            cities.append({"name": str(item["name"]), "detail": detail,
                           "lat": float(item["latitude"]), "lon": float(item["longitude"])})
        except (KeyError, TypeError, ValueError):
            continue
    return cities


def group_for(code: int) -> str:
    if code in (0, 1):
        return "clear"
    if code in (2, 3):
        return "cloud"
    if code in (45, 48):
        return "fog"
    if 71 <= code <= 77 or code in (85, 86):
        return "snow"
    if code >= 95:
        return "storm"
    return "rain"


def _spawn(fn: Callable[[], None]) -> None:
    threading.Thread(target=fn, name="pdc-weather", daemon=True).start()


class WeatherSource:
    """Cached forecasts. Callers never wait on the network: a stale entry triggers a background
    refresh, and failures back off from 5 to 30 minutes."""

    def __init__(self, fetch: Callable[[str], dict] = _http_json, clock: Callable[[], float] = time.time,
                 spawn: Callable[[Callable[[], None]], None] = _spawn):
        self._fetch, self._clock, self._spawn = fetch, clock, spawn
        self._cache: dict[tuple, tuple[float, dict]] = {}
        self._next_try: dict[tuple, float] = {}
        self._failures: dict[tuple, int] = {}
        self._busy: set[tuple] = set()
        self._lock = threading.Lock()

    def current(self, city: dict) -> dict | None:
        key = (round(float(city["lat"]), 2), round(float(city["lon"]), 2))
        now = self._clock()
        with self._lock:
            cached = self._cache.get(key)
            fresh = cached is not None and now - cached[0] < _TTL_S
            due = now >= self._next_try.get(key, 0.0) and key not in self._busy
            if not fresh and due:
                self._busy.add(key)
                start = True
            else:
                start = False
        if start:
            self._spawn(lambda: self._refresh(key))
            with self._lock:
                cached = self._cache.get(key)
        return cached[1] if cached and now - cached[0] < _STALE_S else None

    def pending(self, city: dict) -> bool:
        key = (round(float(city["lat"]), 2), round(float(city["lon"]), 2))
        with self._lock:
            # A refresh under way also covers a reading gone stale (a long sleep): wait for it
            # rather than write "--" and the new reading a second later.
            if key in self._busy:
                return True
            if key not in self._cache:
                return key not in self._next_try
            # A stale reading after a long sleep: the first fetch often runs before the network is
            # back, so give it one retry before writing "--".
            return self._clock() - self._cache[key][0] >= _STALE_S and self._failures.get(key, 0) < 2

    def _refresh(self, key: tuple) -> None:
        params = urllib.parse.urlencode({
            "latitude": key[0], "longitude": key[1], "timezone": "auto", "forecast_days": 1,
            "current": "temperature_2m,weather_code,is_day",
            "daily": "temperature_2m_max,temperature_2m_min",
        })
        try:
            data = self._fetch(_FORECAST + params)
            current, daily = data["current"], data["daily"]
            reading = {
                "temp": float(current["temperature_2m"]),
                "code": int(current["weather_code"]),
                "day": bool(current["is_day"]),
                "high": float(daily["temperature_2m_max"][0]),
                "low": float(daily["temperature_2m_min"][0]),
            }
        except Exception:  # noqa: BLE001 - http.client errors are not OSError; a dead thread would pin _busy
            with self._lock:
                failures = self._failures.get(key, 0)
                self._failures[key] = failures + 1
                self._next_try[key] = self._clock() + min(_RETRY_MAX_S, _RETRY_S * 2 ** failures)
                self._busy.discard(key)
            return
        with self._lock:
            self._cache[key] = (self._clock(), reading)
            self._failures.pop(key, None)
            self._next_try.pop(key, None)
            self._busy.discard(key)


_IP_LOOKUP = "https://ipwho.is/?fields=success,city,region,country,latitude,longitude"


def locate(fetch: Callable[[str], dict] = _http_json, zone: str | None = None) -> dict | None:
    """Approximate city: by IP (only when the user asks), else the city of the time zone."""
    try:
        data = fetch(_IP_LOOKUP)
        if data.get("success") and data.get("city"):
            detail = ", ".join(part for part in (data.get("region"), data.get("country")) if part)
            return {"name": str(data["city"]), "detail": detail, "lat": float(data["latitude"]), "lon": float(data["longitude"])}
    except (OSError, ValueError, KeyError, TypeError, http.client.HTTPException):
        pass
    if zone and "/" in zone:
        found = search_cities(zone.rsplit("/", 1)[-1].replace("_", " "), fetch=fetch)
        if found:
            return found[0]
    return None
