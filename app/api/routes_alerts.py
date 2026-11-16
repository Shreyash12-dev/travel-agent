"""GET /v1/alerts?booking_id= (Backend Guide section 6; Agent 9; app screen S13).

The booking's unread alerts (delay, ...), oldest first, for the logged-in user only: another
user's booking answers 404 like a missing one. The app polls this every 30 s while the trip screen
is open; FCM push (off by default) covers the closed app.
"""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Query

from app.agents.monitoring import alerts
from app.api.deps import CurrentUser, SessionDep
from app.schemas.response import AlertsResponse

router = APIRouter(prefix="/v1", tags=["alerts"])


@router.get("/alerts", response_model=AlertsResponse)
async def get_alerts(
    booking_id: Annotated[str, Query(min_length=1, max_length=32)],
    user: CurrentUser,
    session: SessionDep,
) -> AlertsResponse:
    found = await alerts.unread_alerts(session, booking_id, user.id)
    return AlertsResponse(booking_id=booking_id, alerts=found)
