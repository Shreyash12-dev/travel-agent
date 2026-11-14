"""Weather for the model inputs: {"rain_mm": ..., "temp_c": ...} per city and hour, or None.

STUB for now: no weather API is wired up (WEATHER_API_KEY), so every lookup returns None, which
the model contracts allow ("weather unknown"); the rule-based stubs then assume no rain. The
real client will call the provider once per city and hour and cache the answer in Redis under
weather:{city}:{hour} for 1 h (Backend Guide section 5). Callers already ask once per distinct
(city, hour), so switching to the real API changes nothing for them.
"""

from __future__ import annotations

from datetime import datetime
from typing import TypedDict

from app.core.config import Settings, get_settings
from app.schemas.common import City


class Weather(TypedDict):
    rain_mm: float
    temp_c: float


class WeatherClient:
    def __init__(self, *, settings: Settings | None = None) -> None:
        self.settings = settings or get_settings()
        self.is_stub = True  # becomes False when the provider call below exists

    def at(self, city: City | str, when: datetime) -> Weather | None:
        """Weather in `city` around `when`; None = unknown (the stub always says so)."""
        return None
