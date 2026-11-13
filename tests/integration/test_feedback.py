"""POST /v1/feedback. Validation failures never touch the database; the happy paths write to the
real docker Postgres (migrated with alembic) and are skipped when it is not reachable."""

from __future__ import annotations

import uuid
from collections.abc import AsyncIterator, Iterator
from datetime import datetime, timedelta
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncEngine

from app.core.config import Settings
from app.data import db
from app.data.models import Booking, CrowdFeedback, TripRating
from app.main import create_app
from app.schemas.common import IST

SETTINGS = Settings()  # reads .env: the docker services

VALID_TAP: dict[str, Any] = {
    "route_id": "PUN:125",
    "stop_id": "PUN:S_2231",
    "time": "2026-11-10T08:12:00+05:30",
    "crowd": "Standing",
    "could_board": True,
}


@pytest.fixture
def client() -> Iterator[TestClient]:
    # Context manager: the app lifespan creates its own engine on the TestClient's event loop.
    with TestClient(create_app(SETTINGS), raise_server_exceptions=False) as c:
        yield c


@pytest.fixture
async def live_db() -> AsyncIterator[AsyncEngine]:
    """A throwaway (unpooled) engine on the test's own event loop for verification queries."""
    engine = db.make_engine(SETTINGS.database_url, pooled=False)
    check = await db.check_postgres(engine)
    if not check.ok:
        await engine.dispose()
        pytest.skip(f"docker Postgres not reachable: {check.error}")
    async with engine.connect() as conn:
        migrated = await conn.scalar(
            text("select to_regclass('public.crowd_feedback') is not null")
        )
    if not migrated:
        await engine.dispose()
        pytest.skip("database not migrated: python -m alembic upgrade head")
    try:
        yield engine
    finally:
        await engine.dispose()


# ------------------------------------------------------------------ validation (no DB)


def test_invalid_crowd_value_is_rejected(client: TestClient) -> None:
    r = client.post("/v1/feedback", json={"feedback": {**VALID_TAP, "crowd": "Full"}})
    assert r.status_code == 422
    body = r.json()
    assert body["error"]["code"] == "validation_error"
    assert body["error"]["message"].startswith("feedback.crowd:")
    assert body["request_id"].startswith("req_")


@pytest.mark.parametrize("bad_id", ["125", "DEL:125", "pun:125", "PUN:"])
def test_wrong_route_prefix_is_rejected(client: TestClient, bad_id: str) -> None:
    r = client.post("/v1/feedback", json={"feedback": {**VALID_TAP, "route_id": bad_id}})
    assert r.status_code == 422
    assert r.json()["error"]["code"] == "validation_error"
    assert "feedback.route_id" in r.json()["error"]["message"]


def test_route_and_stop_in_different_cities_is_rejected(client: TestClient) -> None:
    r = client.post("/v1/feedback", json={"feedback": {**VALID_TAP, "stop_id": "MUM:S_1"}})
    assert r.status_code == 422
    assert "different cities" in r.json()["error"]["message"]


def test_empty_body_is_rejected(client: TestClient) -> None:
    r = client.post("/v1/feedback", json={})
    assert r.status_code == 422
    assert "feedback, rating or both" in r.json()["error"]["message"]


def test_rating_out_of_range_is_rejected(client: TestClient) -> None:
    r = client.post("/v1/feedback", json={"rating": {"booking_id": "b_1", "stars": 6}})
    assert r.status_code == 422
    assert "rating.stars" in r.json()["error"]["message"]


# ------------------------------------------------------------------ writes (docker Postgres)


async def test_valid_feedback_is_stored_without_user_id(
    client: TestClient, live_db: AsyncEngine
) -> None:
    route_id = f"PUN:T_{uuid.uuid4().hex[:8]}"  # unique route so the row can be found and removed
    r = client.post("/v1/feedback", json={"feedback": {**VALID_TAP, "route_id": route_id}})
    assert r.status_code == 200
    assert r.json() == {"feedback_saved": True}

    async with db.make_sessionmaker(live_db)() as session:
        row = await session.scalar(select(CrowdFeedback).where(CrowdFeedback.route_id == route_id))
        assert row is not None
        assert row.city == "pune"  # from the PUN: prefix
        assert row.stop_id == "PUN:S_2231"
        assert row.crowd == "Standing" and row.could_board is True
        assert row.time == datetime.fromisoformat("2026-11-10T08:12:00+05:30")
        assert not hasattr(row, "user_id")  # the table has no such column by design
        await session.delete(row)
        await session.commit()


def test_user_id_in_body_is_rejected_not_stored(client: TestClient) -> None:
    """The contract has no user field anywhere in a feedback tap; an extra key is a 422."""
    r = client.post("/v1/feedback", json={"feedback": {**VALID_TAP, "user_id": "u_102"}})
    assert r.status_code == 422


async def test_rating_for_unknown_booking_is_404(client: TestClient, live_db: AsyncEngine) -> None:
    r = client.post("/v1/feedback", json={"rating": {"booking_id": "b_missing", "stars": 4}})
    assert r.status_code == 404
    assert r.json()["error"]["code"] == "not_found"


async def test_feedback_with_rating_writes_both(client: TestClient, live_db: AsyncEngine) -> None:
    booking_id = f"b_{uuid.uuid4().hex[:8]}"
    route_id = f"PUN:T_{uuid.uuid4().hex[:8]}"
    now = datetime.now(IST)
    async with db.make_sessionmaker(live_db)() as session:
        session.add(
            Booking(
                booking_id=booking_id,
                request_id="r_test",
                journey_id="j_001",
                status="confirmed",
                total_cost_inr=35,
                qr_payload=f"TKT|{booking_id}|j_001",
                valid_from=now,
                valid_to=now + timedelta(hours=2),
            )
        )
        await session.commit()

    try:
        r = client.post(
            "/v1/feedback",
            json={
                "feedback": {**VALID_TAP, "route_id": route_id},
                "rating": {"booking_id": booking_id, "stars": 5},
            },
        )
        assert r.status_code == 200
        assert r.json() == {"feedback_saved": True, "rating_saved": True}
        async with db.make_sessionmaker(live_db)() as session:
            stars = await session.scalar(
                select(TripRating.stars).where(TripRating.booking_id == booking_id)
            )
            assert stars == 5
    finally:
        async with db.make_sessionmaker(live_db)() as session:
            await session.execute(
                text("delete from crowd_feedback where route_id = :r"), {"r": route_id}
            )
            await session.execute(
                text("delete from bookings where booking_id = :b"), {"b": booking_id}
            )
            await session.commit()
