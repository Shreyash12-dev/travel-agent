"""Outbound shapes: FinalResponse (Orchestrator output = /v1/plan response), the Next-bus and
What-if blocks, booking and feedback responses, and the API error envelope."""

from __future__ import annotations

from typing import Literal

from pydantic import Field, model_validator

from app.schemas.common import (
    CrowdLevel,
    IstDatetime,
    Language,
    Minutes,
    NonNegInt,
    PrefixedId,
    Probability,
    Rupees,
    StrictModel,
    UnitScore,
)
from app.schemas.journey import Journey
from app.schemas.scoring import Metrics

ResponseStatus = Literal["ok", "clarify", "error"]


class Recommendation(StrictModel):
    rank: int = Field(ge=1)
    score: UnitScore
    journey: Journey
    metrics: Metrics
    reasons: list[str] = Field(
        default_factory=list, description="codes, e.g. cheapest, low_walk, 88pct_on_time"
    )


class RemovedJourney(StrictModel):
    journey_id: str = Field(min_length=1)
    reason: str = Field(
        min_length=1, description="over_budget, too_late, over_walk_limit, low_on_time_prob"
    )


class NextBusOption(StrictModel):
    trip_id: PrefixedId
    arrives_in_min: Minutes
    crowd_level: CrowdLevel
    seat_chance: Probability
    route_short_name: str | None = Field(default=None, description="display only (O3)")


class NextBusAdvice(StrictModel):
    decision: Literal["wait", "take_now"]
    extra_wait_min: Minutes = 0.0
    reason_code: str = Field(
        min_length=1, description="e.g. next_bus_less_crowded, estimate_from_schedule"
    )
    buses: list[NextBusOption] = Field(default_factory=list)
    p_on_time_if_wait: Probability | None = None


class WhatIfOption(StrictModel):
    label: str = Field(min_length=1, description="Leave now, Leave +20 min, Peak, After peak")
    depart: IstDatetime
    time_min: Minutes
    cost_inr: Rupees
    crowd_level: CrowdLevel
    p_on_time: Probability


class ErrorBody(StrictModel):
    code: str = Field(min_length=1)
    message: str = Field(min_length=1)


class FinalResponse(StrictModel):
    """Orchestrator (Agent 1) output; what POST /v1/plan returns."""

    request_id: str = Field(min_length=1)
    language: Language
    status: ResponseStatus
    recommendations: list[Recommendation] = Field(default_factory=list)
    removed: list[RemovedJourney] = Field(default_factory=list)
    next_bus_advice: NextBusAdvice | None = None
    what_if: list[WhatIfOption] = Field(default_factory=list)
    latest_safe_departure: IstDatetime | None = None
    explanation_text: str | None = None
    audio_url: str | None = None
    warnings: list[str] = Field(default_factory=list)
    latency_ms: NonNegInt
    clarification_question: str | None = Field(
        default=None, description="set when status is clarify"
    )
    error: ErrorBody | None = Field(default=None, description="set when status is error")

    @model_validator(mode="after")
    def _status_shape(self) -> FinalResponse:
        if self.status == "clarify" and not self.clarification_question:
            raise ValueError("status clarify requires clarification_question")
        if self.status == "error" and self.error is None:
            raise ValueError("status error requires error {code, message}")
        ranks = [r.rank for r in self.recommendations]
        if ranks != list(range(1, len(ranks) + 1)):
            raise ValueError("recommendations must be ordered with ranks 1..n")
        return self


class ErrorResponse(StrictModel):
    """Error envelope for every endpoint: {error: {code, message}, request_id}."""

    error: ErrorBody
    request_id: str | None = None


class Ticket(StrictModel):
    qr_payload: str = Field(min_length=1, description="TKT|booking_id|journey_id")
    valid_from: IstDatetime
    valid_to: IstDatetime

    @model_validator(mode="after")
    def _window(self) -> Ticket:
        if self.valid_to <= self.valid_from:
            raise ValueError("valid_to must be after valid_from")
        return self


class BookingResponse(StrictModel):
    """Booking agent (Agent 8) output."""

    booking_id: str = Field(min_length=1)
    status: Literal["confirmed", "cancelled", "expired"]
    is_demo: bool = True
    ticket: Ticket
    total_cost_inr: Rupees


class FeedbackResponse(StrictModel):
    feedback_saved: bool = True
    rating_saved: bool | None = None
