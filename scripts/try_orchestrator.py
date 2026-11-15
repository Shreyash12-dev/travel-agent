"""Run the full LangGraph orchestrator (Agent 1) in form mode on real OTP and print the response.

    docker compose up -d otp postgres
    python scripts/try_orchestrator.py                 # Hinjewadi -> Swargate, Rs 100, by 10:30
    python scripts/try_orchestrator.py --lang mr       # same trip, Marathi explanation and stops
    python scripts/try_orchestrator.py --verbose       # also the app log (model calls, fallbacks)

The request is what the app sends from the form screen (open item O1): Hinjewadi Phase 1 ->
Swargate, departing after 08:15 on the next weekday, max_cost_inr 100, arrive_by 10:30 that day,
no slider weights (the app's default profile). Clients and budgets come from .env: real OTP,
models as USE_STUB_* says, the section 12 node timeouts and the 1.8 s deadline. Postgres is used
for headways, holidays, accessibility tags and stop names when it answers; without it the graph
runs anyway.

Printed: status (and the error or clarification), the ranked recommendations (rank, modes,
routes, p50 minutes, cost, score, reason codes), removed journeys with their reason, the
explanation, the warning codes, and each node's time in ms plus latency_ms.

To see the one fatal case, stop OTP and run again: status error with a retry message.
    docker compose stop otp && python scripts/try_orchestrator.py; docker compose start otp

Exit code 0 when status is ok, 1 otherwise.
"""

from __future__ import annotations

import argparse
import asyncio
import sys
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import date, datetime, time, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker  # noqa: E402

from app.agents.orchestrator import open_deps, run  # noqa: E402
from app.core.config import get_settings  # noqa: E402
from app.core.logging import setup_logging  # noqa: E402
from app.data import db  # noqa: E402
from app.schemas.common import IST, TRANSIT_MODES, Place  # noqa: E402
from app.schemas.request import PlanRequest  # noqa: E402
from app.schemas.response import FinalResponse  # noqa: E402

HINJEWADI = Place(name="Hinjewadi Phase 1", lat=18.5913, lon=73.7389)
SWARGATE = Place(name="Swargate", lat=18.5018, lon=73.8636)
BUDGET_INR = 100
ARRIVE_BY = time(10, 30)
DEPART_AFTER = time(8, 15)
# graph order, for printing the timings
NODE_ORDER = ("parse_form", "conversation", "route_planner", "last_mile", "transit_scoring",
              "finish_scoring", "next_bus_what_if", "decision", "display")  # fmt: skip


def next_weekday(today: date) -> date:
    day = today
    while day.weekday() >= 5:
        day += timedelta(days=1)
    return day


def form_request(day: date, lang: str) -> PlanRequest:
    depart = datetime.combine(day, DEPART_AFTER, tzinfo=IST)
    return PlanRequest.model_validate(
        {
            "request_id": "r_try_orchestrator",
            "input_type": "form",
            "language_hint": lang,
            "now": depart,
            "form": {
                "origin": HINJEWADI.model_dump(),
                "destination": SWARGATE.model_dump(),
                "depart_after": depart,
                "constraints": {
                    "max_cost_inr": BUDGET_INR,
                    "arrive_by": datetime.combine(day, ARRIVE_BY, tzinfo=IST),
                },
            },
        }
    )


@asynccontextmanager
async def database() -> AsyncIterator[async_sessionmaker[AsyncSession] | None]:
    """A sessionmaker when Postgres answers, else None (the graph runs without it)."""
    engine = db.make_engine(get_settings().database_url)  # pooled, as in the app
    try:
        check = await db.check_postgres(engine)
        if not check.ok:
            print(f"(database not reachable, running without it: {check.error})")
            yield None
        else:
            yield db.make_sessionmaker(engine)
    finally:
        await engine.dispose()


# --------------------------------------------------------------------------- printing


def print_response(response: FinalResponse, timings: dict[str, int]) -> None:
    print(f"status: {response.status}")
    if response.error is not None:
        print(f"error:  {response.error.code}: {response.error.message}")
    if response.clarification_question:
        print(f"clarification_question: {response.clarification_question}")

    if response.recommendations:
        print("\nrecommendations:")
        head = f"{'rank':4} {'modes':22} {'routes':8} {'min':>5} {'cost':>7} {'score':>6}"
        print(f"  {head}  reasons")
        for rec in response.recommendations:
            legs = rec.journey.legs
            modes = ">".join(str(leg.mode) for leg in legs)
            routes = ",".join(
                leg.route_short_name or (leg.route_id or "?").split(":")[-1]
                for leg in legs
                if str(leg.mode) in TRANSIT_MODES
            )
            m = rec.metrics
            cost = f"Rs {m.total_cost_inr:g}{'*' if m.cost_is_estimate else ''}"
            print(
                f"  {rec.rank:<4} {modes:22} {routes or '-':8} {m.time_min_p50:5.0f} {cost:>7} "
                f"{rec.score:6.3f}  {', '.join(rec.reasons) or '-'}"
            )
        print("  * = cost is an estimate")

    print("\nremoved:")
    for gone in response.removed:
        print(f"  {gone.journey_id:18} {gone.reason}")
    if not response.removed:
        print("  (none)")

    print(f"\nexplanation_text: {response.explanation_text}")
    print(f"warnings: {', '.join(response.warnings) or '(none)'}")

    print("\ntimings (ms):")
    ran = [n for n in NODE_ORDER if n in timings] + sorted(set(timings) - set(NODE_ORDER))
    for node in ran:
        print(f"  {node:18} {timings[node]:5}")
    print(f"  {'latency_ms':18} {response.latency_ms:5}  (whole request, end to end)")


async def main_async(lang: str) -> int:
    day = next_weekday(date.today())
    request = form_request(day, lang)
    print(
        f"=== orchestrator, form mode: {HINJEWADI.name} -> {SWARGATE.name}, depart after "
        f"{day:%a %Y-%m-%d} {DEPART_AFTER:%H:%M}, budget Rs {BUDGET_INR}, arrive by "
        f"{ARRIVE_BY:%H:%M}, default weights, language {lang}\n"
    )
    timings: dict[str, int] = {}
    async with database() as sessions:
        with open_deps(sessions=sessions) as deps:
            response = await run(request, deps=deps, timings=timings)
    print_response(response, timings)
    return 0 if response.status == "ok" else 1


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run the orchestrator graph on real OTP.")
    parser.add_argument("--lang", choices=("en", "hi", "mr"), default="en")
    parser.add_argument("--verbose", action="store_true", help="print the INFO log too")
    args = parser.parse_args(argv)
    setup_logging("INFO" if args.verbose else "WARNING")
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")  # Hindi / Marathi on a Windows console
    return asyncio.run(main_async(args.lang))


if __name__ == "__main__":
    raise SystemExit(main())
