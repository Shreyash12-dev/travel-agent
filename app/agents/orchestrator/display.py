"""Display fields for the app (open item O3): stop_name, lat, lon, route_short_name, polyline.

Display only: no contract field changes, and nothing here affects ranking.

- stop_name from the stops table in the user's language (name_hi / name_mr, else name);
- lat / lon of a stop endpoint from stops.geom when the planner did not give them;
- route_short_name from routes.short_name when the planner did not give it;
- Journey.polyline: Google encoded polyline (precision 5) through every leg endpoint in travel
  order. The planner does not ask OTP for leg geometry yet, so this is the straight-line outline
  through origin, boarding and alighting stops and destination; good enough to draw the trip.

The table read is one query per table for the whole response (lookup_display). Without a database
the planner's own names stay and the polyline is still drawn from the coordinates it has.
"""

from __future__ import annotations

from collections.abc import Awaitable, Callable, Iterable, Sequence
from dataclasses import dataclass, field

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.data.models import Route, Stop
from app.schemas.common import Language
from app.schemas.journey import Journey, LegEndpoint


@dataclass(frozen=True)
class StopInfo:
    name: str
    lat: float
    lon: float
    name_hi: str | None = None
    name_mr: str | None = None

    def name_in(self, lang: Language | str) -> str:
        localised = {"hi": self.name_hi, "mr": self.name_mr}.get(str(lang))
        return localised or self.name


@dataclass
class DisplayData:
    stops: dict[str, StopInfo] = field(default_factory=dict)
    routes: dict[str, str] = field(default_factory=dict)  # route_id -> short_name


DisplayLookup = Callable[[set[str], set[str]], Awaitable[DisplayData]]


def ids_in(journeys: Iterable[Journey]) -> tuple[set[str], set[str]]:
    """(stop_ids, route_ids) used by the journeys."""
    stops: set[str] = set()
    routes: set[str] = set()
    for journey in journeys:
        for leg in journey.legs:
            stops.update(s for s in (leg.from_.stop_id, leg.to.stop_id) if s)
            if leg.route_id:
                routes.add(leg.route_id)
    return stops, routes


def db_lookup(sessions: async_sessionmaker[AsyncSession]) -> DisplayLookup:
    async def lookup(stop_ids: set[str], route_ids: set[str]) -> DisplayData:
        data = DisplayData()
        async with sessions() as session:
            if stop_ids:
                rows = await session.execute(
                    select(
                        Stop.stop_id,
                        Stop.name,
                        func.ST_Y(Stop.geom),
                        func.ST_X(Stop.geom),
                        Stop.name_hi,
                        Stop.name_mr,
                    ).where(Stop.stop_id.in_(stop_ids))
                )
                for stop_id, name, lat, lon, name_hi, name_mr in rows:
                    data.stops[stop_id] = StopInfo(name, float(lat), float(lon), name_hi, name_mr)
            if route_ids:
                rows = await session.execute(
                    select(Route.route_id, Route.short_name).where(Route.route_id.in_(route_ids))
                )
                data.routes = {route_id: short for route_id, short in rows}
        return data

    return lookup


# --------------------------------------------------------------------------- polyline


def _encode_value(value: int) -> str:
    value = ~(value << 1) if value < 0 else value << 1
    chunks = []
    while value >= 0x20:
        chunks.append(chr((0x20 | (value & 0x1F)) + 63))
        value >>= 5
    chunks.append(chr(value + 63))
    return "".join(chunks)


def encode_polyline(points: Sequence[tuple[float, float]]) -> str:
    """Google encoded polyline algorithm, precision 1e-5, (lat, lon) pairs."""
    out: list[str] = []
    prev_lat = prev_lon = 0
    for lat, lon in points:
        ilat, ilon = round(lat * 1e5), round(lon * 1e5)
        out.append(_encode_value(ilat - prev_lat))
        out.append(_encode_value(ilon - prev_lon))
        prev_lat, prev_lon = ilat, ilon
    return "".join(out)


def _point(end: LegEndpoint) -> tuple[float, float] | None:
    return None if end.lat is None or end.lon is None else (end.lat, end.lon)


def journey_points(journey: Journey) -> list[tuple[float, float]]:
    """Every known leg endpoint in travel order, consecutive repeats dropped."""
    points: list[tuple[float, float]] = []
    for leg in journey.legs:
        for p in (_point(leg.from_), _point(leg.to)):
            if p is not None and (not points or points[-1] != p):
                points.append(p)
    return points


# --------------------------------------------------------------------------- enrichment


def _endpoint(end: LegEndpoint, data: DisplayData, lang: Language | str) -> LegEndpoint:
    info = data.stops.get(end.stop_id) if end.stop_id else None
    if info is None:
        return end
    update: dict[str, object] = {"stop_name": info.name_in(lang)}
    if end.lat is None:
        update.update(lat=info.lat, lon=info.lon)
    return end.model_copy(update=update)


def enrich(journey: Journey, data: DisplayData, lang: Language | str) -> Journey:
    legs = []
    for leg in journey.legs:
        update: dict[str, object] = {
            "from_": _endpoint(leg.from_, data, lang),
            "to": _endpoint(leg.to, data, lang),
        }
        if leg.route_short_name is None and leg.route_id in data.routes:
            update["route_short_name"] = data.routes[leg.route_id]
        legs.append(leg.model_copy(update=update))
    enriched = journey.model_copy(update={"legs": legs})
    points = journey_points(enriched)
    if journey.polyline is None and len(points) >= 2:
        enriched = enriched.model_copy(update={"polyline": encode_polyline(points)})
    return enriched


def enrich_all(
    journeys: Sequence[Journey], data: DisplayData, lang: Language | str
) -> list[Journey]:
    return [enrich(j, data, lang) for j in journeys]
