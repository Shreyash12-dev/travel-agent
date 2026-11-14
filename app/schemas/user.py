"""/v1/config and /v1/me/preferences shapes (Backend Guide section 6, open item O7)."""

from __future__ import annotations

from typing import Literal

from pydantic import Field

from app.schemas.common import City, Language, StrictModel, Weights

NightMode = Literal["auto", "on", "off"]


class BBoxOut(StrictModel):
    min_lat: float
    min_lon: float
    max_lat: float
    max_lon: float


class CityOut(StrictModel):
    id: City
    name: str
    id_prefix: str = Field(description="PUN, MUM or NSK: prefix of every GTFS id in this city")
    bbox: BBoxOut
    center: dict[str, float]


class ConfigOut(StrictModel):
    """GET /v1/config: flags, app defaults and supported cities. Public, no token needed."""

    show_p_on_time: bool = Field(description="CALIBRATED_P_ON_TIME; hide on-time % until true")
    voice_enabled: bool
    demo_mode: bool
    default_weights: Weights
    night_weights: Weights
    default_max_walk_m: int
    languages: list[Language]
    cities: list[CityOut]
    max_extra_wait_min: int
    plan_rate_limit_per_min: int


class PreferencesOut(StrictModel):
    """GET and PUT /v1/me/preferences response."""

    weights: Weights
    max_walk_m: int
    language: Language
    night_mode: NightMode
    voice_replies: bool


class PreferencesIn(StrictModel):
    """PUT /v1/me/preferences body. Partial: only the fields sent change. Weights use the shared
    schema (exactly six keys summing to 1; normalised within 1e-6, otherwise rejected)."""

    weights: Weights | None = None
    max_walk_m: int | None = Field(default=None, ge=0, le=5000)
    language: Language | None = None
    night_mode: NightMode | None = None
    voice_replies: bool | None = None
