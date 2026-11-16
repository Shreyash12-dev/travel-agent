"""The orchestrator's nodes: a body (normal path) and a fallback each, wrapped by timing.guarded.

    node              body                                         fallback (+ warning code)
    parse_form        ParsedRequest from the form, in code         clarify: check the form
                                                                   (llm_parse_failed)
    conversation      Agent 2 on typed text (LLM parse, places,    one simple question: "say it
                      limits, weights, Redis draft); voice asks    like: from Hinjewadi to COEP"
                      to type until week 5                         (llm_parse_failed)
    route_planner     Agent 3 on OTP (400 ms, then one retry of     error routing_unavailable, or
                      up to 1 s if that timed out: cold OTP);      the planner's own AppError
                      no journey -> error no_route                 (e.g. outside_service_area)
    last_mile         Agent 4, accessibility tags first            journeys as planned, no first /
                                                                   last mile (last_mile_fallback)
    transit_scoring   Agent 5 phase 1: crowd + delay batches       none; finish_scoring asks for
                                                                   them (transit_scoring_fallback)
    finish_scoring    Agent 5: the other batches, reusing phase 1  every model from its stub, no
                                                                   database (scoring_fallback)
    next_bus_what_if  Agent 6: next-bus rule on the plan's next    nothing: no advice, no what-if
                      trips, what-if times, latest safe departure  (next_bus_fallback)
    decision          Agent 7: filter, Pareto, rank, explain       Agent 7 with the rank stub
                                                                   (decision_fallback)
    display           O3 fields from stops / routes + polyline     polyline only (display_fallback)

next_bus_what_if and display are optional: skipped after the global deadline.
"""

from __future__ import annotations

import asyncio
import logging
import time
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.agents import conversation, decision, last_mile, next_bus_whatif, route_planner, scoring
from app.agents.conversation.geocode import Geocode
from app.agents.conversation.partial import PartialStore
from app.agents.last_mile.accessibility import load_accessibility
from app.agents.last_mile.walking import walk_segments
from app.agents.orchestrator.deps import Deps
from app.agents.orchestrator.display import DisplayData, enrich_all, ids_in
from app.agents.orchestrator.form import parsed_from_form
from app.agents.orchestrator.state import OrchestratorState
from app.agents.orchestrator.timing import (
    Budgets,
    NodeSpec,
    TimeoutFn,
    Update,
    conversation_llm_timeout,
    conversation_timeout,
    finish_scoring_timeout,
    guarded,
)
from app.clients.geocoder_client import search_cached
from app.core.errors import AppError, UpstreamDownError
from app.schemas.common import DEFAULT_WEIGHTS, City, Language
from app.schemas.journey import Journey
from app.schemas.request import ParsedRequest, PlanRequest
from app.schemas.response import ErrorBody
from app.utils.i18n import t

log = logging.getLogger(__name__)

LAST_MILE_MODELS = ("lastmile", "fare")


# --------------------------------------------------------------------------- helpers


def language_of(state: OrchestratorState) -> str:
    parsed = state["parsed"]
    if parsed is not None:
        return str(parsed.language)
    return str(state["request"].language_hint or Language.en)


def require_parsed(state: OrchestratorState) -> ParsedRequest:
    parsed = state["parsed"]
    if parsed is None:
        raise ValueError("no parsed request in the state")
    return parsed


def door_to_door(state: OrchestratorState) -> list[Journey]:
    """The journeys the later steps work on: Last-mile's output, else the planner's."""
    return state["enriched"] or state["candidates"]


def clarify(request: PlanRequest, question_key: str) -> ParsedRequest:
    lang = request.language_hint or Language.en
    return ParsedRequest(
        request_id=request.request_id,
        language=lang,
        depart_after=request.now,
        weights=DEFAULT_WEIGHTS,
        needs_clarification=True,
        clarification_question=t(lang, question_key),
        confidence=0.0,
    )


@asynccontextmanager
async def session_of(deps: Deps) -> AsyncIterator[AsyncSession | None]:
    """A session of its own for one node, or None without a database."""
    if deps.sessions is None:
        yield None
        return
    async with deps.sessions() as session:
        yield session


def budget(attr: str) -> TimeoutFn:
    def timeout(state: OrchestratorState, budgets: Budgets) -> float:
        return float(getattr(budgets, attr))

    return timeout


# --------------------------------------------------------------------------- parse


async def _parse_form(state: OrchestratorState, deps: Deps) -> Update:
    return {"parsed": parsed_from_form(state["request"], deps.settings, deps.user_defaults)}


async def _parse_form_fallback(
    state: OrchestratorState, deps: Deps, exc: BaseException | None
) -> Update:
    return {"parsed": clarify(state["request"], "clarify.check_form")}


def geocode_for(deps: Deps, lang: str) -> Geocode | None:
    """The outside geocoder for place names, cached in Redis; None unless GEOCODER_ENABLED."""
    geocoder, cache = deps.geocoder, deps.redis
    if not deps.settings.geocoder_enabled or geocoder is None:
        return None
    language = Language(lang)
    ttl = deps.settings.geocode_cache_ttl_s

    async def geocode(query: str, city: City | None) -> list[Any]:
        if cache is None:
            return await geocoder.search(query, city=city, lang=language.value)
        return await search_cached(cache, geocoder, query, city, language, ttl)

    return geocode


async def _conversation(state: OrchestratorState, deps: Deps) -> Update:
    request = state["request"]
    if request.input_type == "voice":  # ASR and translation come in week 5
        return {"parsed": clarify(request, "clarify.voice_not_ready")}
    result = await conversation.run(
        request,
        settings=deps.settings,
        llm=deps.llm,
        search=deps.place_search,
        geocode=geocode_for(deps, language_of(state)),
        partials=PartialStore(deps.redis) if deps.redis is not None else None,
        user_defaults=deps.user_defaults,
        user_id=deps.user_id,
        llm_timeout_s=conversation_llm_timeout(state, deps.budgets),
    )
    return {"parsed": result.parsed, "warnings": result.warnings}


async def _conversation_fallback(
    state: OrchestratorState, deps: Deps, exc: BaseException | None
) -> Update:
    """One simple question; its answer ("from X to Y") is understood even without the LLM."""
    return {"parsed": clarify(state["request"], "clarify.llm_failed")}


# --------------------------------------------------------------------------- route planner


def route_planner_timeout(state: OrchestratorState, budgets: Budgets) -> float:
    """The node's own limit covers the first attempt plus the retry (see _route_planner)."""
    return budgets.route_planner_s + budgets.route_planner_retry_s


async def _route_planner(state: OrchestratorState, deps: Deps) -> Update:
    """Agent 3 under its 400 ms budget; one retry with a longer limit if that timed out.

    The first request after OTP (re)starts is slow (cold caches). Instead of answering "routing
    unavailable", the planner is asked once more with up to route_planner_retry_s, cut to what is
    left before the global deadline. The timed-out first attempt keeps running in its thread; its
    answer is dropped.
    """
    parsed = require_parsed(state)
    budgets = deps.budgets
    try:
        journeys = await asyncio.wait_for(
            asyncio.to_thread(route_planner.run, parsed, client=deps.otp),
            budgets.route_planner_s,
        )
    except TimeoutError:
        retry_s = min(budgets.route_planner_retry_s, state["deadline"] - time.perf_counter())
        if retry_s <= 0:
            raise
        log.warning(
            "route_planner: no answer in %.0f ms, retrying once with %.0f ms",
            budgets.route_planner_s * 1000,
            retry_s * 1000,
        )
        journeys = await asyncio.wait_for(
            asyncio.to_thread(route_planner.run, parsed, client=deps.otp), retry_s
        )
    if not journeys:
        return {
            "candidates": [],
            "error": ErrorBody(code="no_route", message=t(parsed.language, "none_found")),
        }
    return {"candidates": journeys}


async def _route_planner_fallback(
    state: OrchestratorState, deps: Deps, exc: BaseException | None
) -> Update:
    """No candidates: the request ends with status error (the one fatal case)."""
    if isinstance(exc, AppError) and not isinstance(exc, UpstreamDownError):
        error = ErrorBody(code=exc.code, message=exc.message)  # e.g. outside_service_area
    else:
        message = t(language_of(state), "error.routing_unavailable")
        error = ErrorBody(code="routing_unavailable", message=message)
    return {"candidates": [], "error": error}


# --------------------------------------------------------------------------- fork: A and B


async def _last_mile(state: OrchestratorState, deps: Deps) -> Update:
    parsed = require_parsed(state)
    candidates = state["candidates"]
    access = None
    async with session_of(deps) as session:
        if session is not None:
            access = await load_accessibility(session, walk_segments(candidates))
    first_call = len(deps.models.calls)
    journeys = await asyncio.to_thread(
        last_mile.run,
        candidates,
        parsed,
        otp=deps.otp,
        models=deps.models,
        accessibility=access,
        settings=deps.settings,
    )
    codes = [
        c.warning
        for c in deps.models.calls[first_call:]
        if c.model in LAST_MILE_MODELS and c.warning
    ]
    return {"enriched": journeys, "warnings": codes}


async def _last_mile_fallback(
    state: OrchestratorState, deps: Deps, exc: BaseException | None
) -> Update:
    return {"enriched": list(state["candidates"])}


async def _transit_scoring(state: OrchestratorState, deps: Deps) -> Update:
    parsed = require_parsed(state)
    async with session_of(deps) as session:
        answers = await scoring.score_transit(
            state["candidates"], parsed, session=session, models=deps.models,
            settings=deps.settings,
        )  # fmt: skip
    return {"transit_scores": answers}


async def _transit_scoring_fallback(
    state: OrchestratorState, deps: Deps, exc: BaseException | None
) -> Update:
    return {"transit_scores": None}


# --------------------------------------------------------------------------- join


async def _finish_scoring(state: OrchestratorState, deps: Deps) -> Update:
    parsed = require_parsed(state)
    journeys = door_to_door(state)
    transit = state["transit_scores"]
    warnings: list[str] = []
    if transit is not None:  # its database context is reused: no session needed
        scored = await scoring.run(
            journeys, parsed, models=deps.models, settings=deps.settings, warnings=warnings,
            transit=transit,
        )  # fmt: skip
    else:
        async with session_of(deps) as session:
            scored = await scoring.run(
                journeys, parsed, session=session, models=deps.models, settings=deps.settings,
                warnings=warnings,
            )  # fmt: skip
    return {"enriched": journeys, "scored": scored, "warnings": warnings}


async def _finish_scoring_fallback(
    state: OrchestratorState, deps: Deps, exc: BaseException | None
) -> Update:
    """Every model from its stub, no database: pure computation, never drops a journey."""
    journeys = door_to_door(state)
    warnings: list[str] = []
    scored = await scoring.run(
        journeys, require_parsed(state), models=deps.models.stubs_only(), settings=deps.settings,
        warnings=warnings,
    )  # fmt: skip
    return {"enriched": journeys, "scored": scored, "warnings": warnings}


# --------------------------------------------------------------------------- next bus, what-if


async def _next_bus_what_if(state: OrchestratorState, deps: Deps) -> Update:
    """Agent 6 on the scored journeys; reuses transit scoring's database context and answers."""
    result = await next_bus_whatif.run(
        state["scored"],
        door_to_door(state),
        require_parsed(state),
        models=deps.models,
        settings=deps.settings,
        transit=state["transit_scores"],
    )
    return {
        "next_bus": result.next_bus_advice,
        "what_if": result.what_if,
        "latest_safe_departure": result.latest_safe_departure,
        "next_bus_rule": result.rule_code,
        "warnings": result.warnings,
    }


async def _next_bus_fallback(
    state: OrchestratorState, deps: Deps, exc: BaseException | None
) -> Update:
    return {"next_bus": None, "what_if": [], "latest_safe_departure": None, "next_bus_rule": None}


# --------------------------------------------------------------------------- decision


async def _decision(state: OrchestratorState, deps: Deps) -> Update:
    result = await asyncio.to_thread(
        decision.run,
        state["scored"],
        door_to_door(state),
        require_parsed(state),
        models=deps.models,
        user_id=deps.user_id,
        settings=deps.settings,
    )
    return {"decision": result}


async def _decision_fallback(
    state: OrchestratorState, deps: Deps, exc: BaseException | None
) -> Update:
    """Same rules with the rank stub (keeps the formula's order); no waiting on a slow ranker."""
    result = await asyncio.to_thread(
        decision.run,
        state["scored"],
        door_to_door(state),
        require_parsed(state),
        models=deps.models.stubs_only(),
        user_id=deps.user_id,
        settings=deps.settings,
    )
    return {"decision": result}


# --------------------------------------------------------------------------- display fields


async def _display(state: OrchestratorState, deps: Deps) -> Update:
    journeys = door_to_door(state)
    data = DisplayData()
    if deps.display_lookup is not None:
        data = await deps.display_lookup(*ids_in(journeys))
    return {"enriched": enrich_all(journeys, data, language_of(state))}


async def _display_fallback(
    state: OrchestratorState, deps: Deps, exc: BaseException | None
) -> Update:
    return {"enriched": enrich_all(door_to_door(state), DisplayData(), language_of(state))}


# --------------------------------------------------------------------------- wrapped nodes

NODES = {
    "parse_form": guarded(
        NodeSpec("parse_form", budget("conversation_s"), "llm_parse_failed"),
        _parse_form,
        _parse_form_fallback,
    ),
    "conversation": guarded(
        NodeSpec("conversation", conversation_timeout, "llm_parse_failed"),
        _conversation,
        _conversation_fallback,
    ),
    "route_planner": guarded(
        NodeSpec("route_planner", route_planner_timeout, None),
        _route_planner,
        _route_planner_fallback,
    ),
    "last_mile": guarded(
        NodeSpec("last_mile", budget("last_mile_scoring_s"), "last_mile_fallback"),
        _last_mile,
        _last_mile_fallback,
    ),
    "transit_scoring": guarded(
        NodeSpec("transit_scoring", budget("last_mile_scoring_s"), "transit_scoring_fallback"),
        _transit_scoring,
        _transit_scoring_fallback,
    ),
    "finish_scoring": guarded(
        NodeSpec("finish_scoring", finish_scoring_timeout, "scoring_fallback"),
        _finish_scoring,
        _finish_scoring_fallback,
    ),
    "next_bus_what_if": guarded(
        NodeSpec("next_bus_what_if", budget("next_bus_s"), "next_bus_fallback", optional=True),
        _next_bus_what_if,
        _next_bus_fallback,
    ),
    "decision": guarded(
        NodeSpec("decision", budget("decision_s"), "decision_fallback"),
        _decision,
        _decision_fallback,
    ),
    "display": guarded(
        NodeSpec("display", budget("display_s"), "display_fallback", optional=True),
        _display,
        _display_fallback,
    ),
}
