"""POST /v1/feedback: a crowd tap, a trip rating, or both (Backend Guide section 6)."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.agents.monitoring import feedback_store
from app.data.db import get_session
from app.schemas.request import FeedbackRequest
from app.schemas.response import FeedbackResponse

router = APIRouter(prefix="/v1", tags=["feedback"])


@router.post("/feedback", response_model=FeedbackResponse, response_model_exclude_none=True)
async def post_feedback(
    body: FeedbackRequest, session: Annotated[AsyncSession, Depends(get_session)]
) -> FeedbackResponse:
    # Pydantic already enforced: crowd in Empty/Seats/Standing/Packed, IDs prefixed PUN:/MUM:/NSK:,
    # stars 1..5, and at least one of feedback / rating present.
    async with session.begin():
        if body.feedback is not None:
            await feedback_store.save_crowd_feedback(session, body.feedback)
        rating_saved: bool | None = None
        if body.rating is not None:
            await feedback_store.save_rating(session, body.rating)
            rating_saved = True
    return FeedbackResponse(feedback_saved=body.feedback is not None, rating_saved=rating_saved)
