"""Run the Route planner agent (Agent 3) on Hinjewadi -> Swargate, departing after 08:15 on the
next weekday, and print the candidates as a table: dep/arr door to door, "board" = when the bus
leaves the stop, "next departures" = the next buses on the same legs (next_departures).

    docker compose up -d otp
    python -m scripts.try_route_planner

Exit code 1 when OTP is down or nothing was found.
"""

from __future__ import annotations

import sys
from datetime import date, datetime, time, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.agents.route_planner import run  # noqa: E402
from app.agents.route_planner.dedupe import walk_m  # noqa: E402
from app.core.errors import UpstreamDownError  # noqa: E402
from app.schemas.common import DEFAULT_WEIGHTS, IST, TRANSIT_MODES, Place  # noqa: E402
from app.schemas.journey import Journey  # noqa: E402
from app.schemas.request import ParsedRequest  # noqa: E402

HINJEWADI = Place(name="Hinjewadi Phase 1", lat=18.5913, lon=73.7389)
SWARGATE = Place(name="Swargate", lat=18.5018, lon=73.8636)


def next_weekday(today: date) -> date:
    day = today
    while day.weekday() >= 5:
        day += timedelta(days=1)
    return day


def request(depart_after: datetime) -> ParsedRequest:
    return ParsedRequest(
        request_id="r_try_route_planner",
        language="en",
        origin=HINJEWADI,
        destination=SWARGATE,
        depart_after=depart_after,
        weights=DEFAULT_WEIGHTS,
        confidence=1.0,
    )


def row(journey: Journey) -> str:
    modes = ">".join(str(leg.mode) for leg in journey.legs)
    routes = ",".join(
        leg.route_short_name or leg.route_id or "?"
        for leg in journey.legs
        if str(leg.mode) in TRANSIT_MODES
    )
    board = next((leg for leg in journey.legs if str(leg.mode) in TRANSIT_MODES), None)
    buses = [board.depart] if board else []
    nexts = " ".join(f"{t:%H:%M}" for t in (nd.depart for nd in journey.next_departures))
    return (
        f"{journey.journey_id:6} {modes:16} {routes or '-':7} "
        f"{journey.depart:%H:%M}  {journey.arrive:%H:%M}  {journey.scheduled_total_min:6.1f}  "
        f"{walk_m(journey):6}  {journey.transfers:2}  "
        f"{' '.join(f'{t:%H:%M}' for t in buses) or '-':5}  {nexts or '-'}"
    )


def main() -> int:
    depart_after = datetime.combine(next_weekday(date.today()), time(8, 15), tzinfo=IST)
    print(f"Hinjewadi -> Swargate, depart after {depart_after.isoformat()} ({depart_after:%A})")
    try:
        journeys = run(request(depart_after))
    except UpstreamDownError as exc:
        print(f"error: {exc.message} (code {exc.code})")
        return 1
    print(
        f"{'id':6} {'modes':16} {'routes':7} {'dep':5}  {'arr':5}  {'min':>6}  {'walk_m':>6}  "
        f"tr  {'board':5}  next departures"
    )
    for journey in journeys:
        print(row(journey))
    print(f"{len(journeys)} candidate(s)")
    return 0 if journeys else 1


if __name__ == "__main__":
    raise SystemExit(main())
