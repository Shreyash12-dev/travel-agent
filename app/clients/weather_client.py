"""Weather for the model inputs: {"rain_mm": ..., "temp_c": ...} per city and hour, or None.

STUB for now: no weather API is wired up (WEATHER_API_KEY), so every lookup returns None, which
the model contracts allow ("weather unknown"); the rule-based stubs then assume no rain.

The cache around the provider is already in place (Backend Guide section 5): at() reads
weather:{city}:{hour} in Redis first (hour = the IST calendar hour, e.g. 2026-11-24T08), calls
the provider only on a miss and stores its answer for 1 h. "Unknown" (None) is never stored, so
a provider outage is not remembered for an hour. The stub skips Redis altogether (nothing to
fetch, nothing to save). The real client only has to implement _fetch() and set is_stub False;
callers already ask once per distinct (city, hour), so nothing changes for them.
A cache failure is a miss (ModelCache never raises).
"""

from __future__ import annotations

from datetime import datetime
from typing import TypedDict

from app.core.config import Settings, get_settings
from app.data.model_cache import WEATHER_TTL_S, ModelCache, weather_key
from app.schemas.common import City


class Weather(TypedDict):
    rain_mm: float
    temp_c: float


class WeatherClient:
    def __init__(
        self, *, settings: Settings | None = None, cache: ModelCache | None = None
    ) -> None:
        self.settings = settings or get_settings()
        self.cache = cache
        self.is_stub = True  # becomes False when _fetch() calls a real provider

    def at(self, city: City | str, when: datetime) -> Weather | None:
        """Weather in `city` around `when`; None = unknown (the stub always says so)."""
        if self.is_stub:
            return None
        name = City(city).value
        key = weather_key(name, when)
        cached = self.cache.get(key) if self.cache is not None else None
        if cached is not None and _is_weather(cached):
            return Weather(rain_mm=float(cached["rain_mm"]), temp_c=float(cached["temp_c"]))
        found = self._fetch(name, when)
        if found is not None and self.cache is not None:
            self.cache.set(key, found, WEATHER_TTL_S)
        return found

    def _fetch(self, city: str, when: datetime) -> Weather | None:
        """The provider call (not wired up yet: unknown)."""
        return None


def _is_weather(value: dict[str, object]) -> bool:
    return isinstance(value.get("rain_mm"), int | float) and isinstance(
        value.get("temp_c"), int | float
    )
