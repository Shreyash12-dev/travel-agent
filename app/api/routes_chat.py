"""POST /v1/plan: the Orchestrator's input and output (Backend Guide section 6).

1. The body is validated by Pydantic (PlanRequest): input_type text, voice or form (open item O1:
   origin, destination, depart_after, constraints; ui_overrides.weights are the sliders and win
   for weights). The user comes from the Bearer token; a user_id in the body is ignored. `now`
   more than 5 minutes away from the server clock is refused (400 clock_skew). 30 calls per
   minute per user (429).
2. Safe retry: a finished ok plan with the same request_id is returned as stored (data/plans.py
   explains why clarify and error run again).
3. The orchestrator runs (agents 2 to 7, LangGraph). Language: language_hint, else the user's.
   The user's saved weights and max_walk_m are the defaults below the sliders and the form.
4. plan_requests, plan_results (24 h) and model_call_log rows are written. A database failure
   here is logged and the response is still returned (CLAUDE.md rule 4).
5. The FinalResponse is returned; latency_ms covers this handler (retry check, orchestrator).
"""

from __future__ import annotations

import logging
import time
from dataclasses import dataclass
from datetime import timedelta
from typing import Annotated

from fastapi import APIRouter, Depends, Request
from sqlalchemy.exc import SQLAlchemyError

from app.agents import orchestrator
from app.api.deps import ClockDep, CurrentUser, SessionDep, SettingsDep, plan_rate_limit
from app.clients.geocoder_client import GeocoderClient
from app.clients.llm_client import LLMClient
from app.clients.model_client import ModelClient
from app.clients.routing_client import RoutingClient
from app.core.errors import AppError
from app.data.models import UserPreferences
from app.data.plans import finished_response, save_plan
from app.schemas.common import Language, Weights
from app.schemas.request import PlanRequest, UserDefaults
from app.schemas.response import FinalResponse

log = logging.getLogger(__name__)

router = APIRouter(prefix="/v1", tags=["plan"])

MAX_CLOCK_SKEW = timedelta(minutes=5)


@dataclass(frozen=True)
class PlanClients:
    otp: RoutingClient
    models: ModelClient  # a per-request view: its calls become model_call_log rows
    llm: LLMClient | None = None  # None: text requests get the no-LLM fallback
    geocoder: GeocoderClient | None = None  # only when GEOCODER_ENABLED


def get_plan_clients(request: Request) -> PlanClients:
    """The app-lifetime clients (tests override this with fakes, so no test reaches the LLM)."""
    models: ModelClient = request.app.state.models
    return PlanClients(
        otp=request.app.state.otp,
        models=models.for_request(),
        llm=getattr(request.app.state, "llm", None),
        geocoder=getattr(request.app.state, "geocoder", None),
    )


ClientsDep = Annotated[PlanClients, Depends(get_plan_clients)]


def _user_defaults(prefs: UserPreferences | None) -> UserDefaults | None:
    if prefs is None:
        return None
    weights = Weights.model_validate(prefs.weights) if prefs.weights else None
    return UserDefaults(weights=weights, max_walk_m=prefs.max_walk_m)


def _language(value: str) -> Language:
    try:
        return Language(value)
    except ValueError:
        return Language.en


@router.post(
    "/plan",
    response_model=FinalResponse,
    dependencies=[Depends(plan_rate_limit)],
    summary="Plan a trip (Orchestrator)",
)
async def post_plan(
    body: PlanRequest,
    user: CurrentUser,
    session: SessionDep,
    settings: SettingsDep,
    clients: ClientsDep,
    clock: ClockDep,
    request: Request,
) -> FinalResponse:
    started = time.perf_counter()
    now = clock()
    if abs(body.now - now) > MAX_CLOCK_SKEW:
        raise AppError(
            f"`now` ({body.now.isoformat()}) is more than 5 minutes away from the server time "
            f"({now.isoformat()}). Check the device clock.",
            code="clock_skew",
        )

    # read what is needed before the session's transaction ends (that expires loaded objects)
    user_id, user_language = user.id, user.language
    stored = await finished_response(session, body.request_id, user_id, now)
    if stored is not None:
        log.info("plan %s: returning the stored response (retry)", body.request_id)
        await session.rollback()
        return stored
    defaults = _user_defaults(await session.get(UserPreferences, user_id))
    await session.rollback()  # no transaction stays open while the orchestrator runs

    plan = body.model_copy(
        update={"user_id": user_id, "language_hint": body.language_hint or _language(user_language)}
    )
    deps = orchestrator.Deps(
        settings=settings,
        otp=clients.otp,
        models=clients.models,
        budgets=orchestrator.Budgets.from_settings(settings),
        sessions=request.app.state.sessionmaker,
        user_defaults=defaults,
        user_id=user_id,
        llm=clients.llm,
        redis=getattr(request.app.state, "redis", None),
        geocoder=clients.geocoder,
    )
    outcome = await orchestrator.execute(plan, deps=deps)
    response = outcome.response.model_copy(
        update={"latency_ms": int((time.perf_counter() - started) * 1000)}
    )

    try:
        await save_plan(
            session,
            request=plan,
            user_id=user_id,
            response=response,
            parsed=outcome.parsed,
            journeys=outcome.journeys,
            calls=list(clients.models.calls),
            now=now,
        )
    except SQLAlchemyError as exc:  # the user still gets the plan; only the record is missing
        log.error("plan %s: could not store the plan: %s", body.request_id, exc)
    return response
