"""Pydantic models = the shared data objects. JSON schemas are exported to contracts/agents/."""

from app.schemas.common import (
    IST,
    Accessibility,
    City,
    Constraints,
    Coordinates,
    CrowdLevel,
    Language,
    Mode,
    Place,
    StrictModel,
    Weights,
    city_from_id,
)
from app.schemas.journey import Journey, Leg, LegEndpoint, MileLeg
from app.schemas.request import (
    BookingRequest,
    FeedbackRequest,
    FormInput,
    ParsedRequest,
    PlanRequest,
    UiOverrides,
    UserDefaults,
)
from app.schemas.response import (
    BookingResponse,
    ErrorResponse,
    FeedbackResponse,
    FinalResponse,
    NextBusAdvice,
    NextBusOption,
    Recommendation,
    RemovedJourney,
    Ticket,
    WhatIfOption,
)
from app.schemas.scoring import Metrics, ScoredJourney

# The four agent contracts exported to contracts/agents/ (Backend Guide section 7).
CONTRACT_MODELS: dict[str, type[StrictModel]] = {
    "parsed_request": ParsedRequest,
    "journey": Journey,
    "scored_journey": ScoredJourney,
    "final_response": FinalResponse,
}

__all__ = [
    "IST",
    "Accessibility",
    "BookingRequest",
    "BookingResponse",
    "CONTRACT_MODELS",
    "City",
    "Constraints",
    "Coordinates",
    "CrowdLevel",
    "ErrorResponse",
    "FeedbackRequest",
    "FeedbackResponse",
    "FinalResponse",
    "FormInput",
    "Journey",
    "Language",
    "Leg",
    "LegEndpoint",
    "Metrics",
    "MileLeg",
    "Mode",
    "NextBusAdvice",
    "NextBusOption",
    "ParsedRequest",
    "Place",
    "PlanRequest",
    "Recommendation",
    "RemovedJourney",
    "ScoredJourney",
    "Ticket",
    "UiOverrides",
    "UserDefaults",
    "Weights",
    "WhatIfOption",
    "city_from_id",
]
