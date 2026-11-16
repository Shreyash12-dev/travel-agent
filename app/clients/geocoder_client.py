"""Geocoder: the outside fallback for place search when the gazetteer finds nothing.

OFF by default (GEOCODER_ENABLED=false). Speaks the Nominatim /search API (OpenStreetMap), limited
to the city's bounding box. Nominatim's usage policy asks for an identifying User-Agent, at most
one request per second and caching of results; the route caches every answer in Redis for 24 h
(geocode:{normalised_query}). A self-hosted Nominatim only needs GEOCODER_URL.

Failure policy (CLAUDE.md rule 4): any error returns an empty list and logs a warning, so a
geocoder outage can never break place search.

search_cached() is what callers use (GET /v1/places/suggest and the Conversation agent): Redis
first under geocode:{city}:{lang}:{normalised query} for GEOCODE_CACHE_TTL_S, then the geocoder.
"""

from __future__ import annotations

import json
import logging
from dataclasses import asdict, dataclass
from typing import Any

import httpx
import redis.asyncio as redis

from app.core.config import Settings, get_settings
from app.data.gazetteer import normalise
from app.schemas.common import City, Language
from app.utils.geo import CITIES, city_for_point

log = logging.getLogger(__name__)

USER_AGENT = "travel-agent-backend/0.1 (place search fallback)"


@dataclass(frozen=True)
class GeocodeResult:
    name: str
    lat: float
    lon: float
    kind: str
    city: str

    def as_dict(self) -> dict[str, Any]:
        return asdict(self)


class GeocoderClient:
    def __init__(
        self,
        *,
        settings: Settings | None = None,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        cfg = settings or get_settings()
        self._http = httpx.AsyncClient(
            base_url=cfg.geocoder_url.rstrip("/"),
            timeout=httpx.Timeout(cfg.geocoder_timeout_ms / 1000.0),
            headers={"User-Agent": USER_AGENT},
            transport=transport,
        )

    async def aclose(self) -> None:
        await self._http.aclose()

    async def search(
        self, query: str, *, city: City | None, lang: str = "en", limit: int = 5
    ) -> list[GeocodeResult]:
        """Places for `query` inside `city` (or any supported city); [] on any failure."""
        params: dict[str, Any] = {
            "q": query,
            "format": "jsonv2",
            "limit": limit,
            "accept-language": lang,
            "countrycodes": "in",
        }
        if city is not None:
            box = CITIES[city].bbox
            params.update(viewbox=f"{box.min_lon},{box.max_lat},{box.max_lon},{box.min_lat}",
                          bounded=1)  # fmt: skip
        try:
            response = await self._http.get("/search", params=params)
            response.raise_for_status()
            rows = response.json()
        except (httpx.HTTPError, ValueError) as exc:
            log.warning("geocoder failed: %s", exc)
            return []
        results: list[GeocodeResult] = []
        for row in rows if isinstance(rows, list) else []:
            try:
                lat, lon = float(row["lat"]), float(row["lon"])
            except (KeyError, TypeError, ValueError):
                continue
            found_city = city_for_point(lat, lon)
            if found_city is None or (city is not None and found_city != city):
                continue  # outside the cities we route in
            name = str(row.get("name") or row.get("display_name") or "").split(",")[0].strip()
            if name:
                kind = str(row.get("type") or row.get("category") or "place")
                results.append(GeocodeResult(name, lat, lon, kind, found_city.value))
        return results


def cache_key(query: str, city: City | None, lang: Language) -> str:
    """City, language and the normalised text: all three change the geocoder's answer."""
    return f"geocode:{city.value if city else 'any'}:{lang.value}:{normalise(query)}"


async def search_cached(
    cache: redis.Redis,
    geocoder: GeocoderClient,
    query: str,
    city: City | None,
    lang: Language,
    ttl_s: int,
) -> list[GeocodeResult]:
    """Redis first, then the geocoder; Redis problems only cost the cache (fail open)."""
    key = cache_key(query, city, lang)
    try:
        cached = await cache.get(key)
    except Exception as exc:  # noqa: BLE001 - cache outage must not break search
        log.warning("geocode cache read failed: %s", exc)
        cached = None
    if cached is not None:
        return [GeocodeResult(**row) for row in json.loads(cached)]

    results = await geocoder.search(query, city=city, lang=lang.value)
    try:  # empty answers are cached too, so a nonsense query is not sent again for 24 h
        await cache.set(key, json.dumps([r.as_dict() for r in results]), ex=ttl_s)
    except Exception as exc:  # noqa: BLE001
        log.warning("geocode cache write failed: %s", exc)
    return results
