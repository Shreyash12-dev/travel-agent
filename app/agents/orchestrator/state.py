"""Orchestrator state (Backend Guide section 8): one dict per request, passed between the nodes.

Each node returns only the keys it changes; LangGraph merges them into the state. `warnings` and
`timings` have reducers because the two parallel branches (Last-mile and transit scoring) write
them in the same step: warnings are appended without repeats, timings are merged.

Keys from the guide: request, parsed, candidates, enriched, scored, next_bus, what_if, decision,
warnings, timings, deadline. Two more carry results between steps:
    transit_scores  the transit-scoring branch's crowd/delay answers, used by finish_scoring
    error           set when no candidate journey exists at all (status error)
"""

from __future__ import annotations

from typing import Annotated, TypedDict

from app.agents.decision import DecisionResult
from app.agents.scoring import TransitAnswers
from app.schemas.journey import Journey
from app.schemas.request import ParsedRequest, PlanRequest
from app.schemas.response import ErrorBody, NextBusAdvice, WhatIfOption
from app.schemas.scoring import ScoredJourney


def add_warnings(left: list[str], right: list[str]) -> list[str]:
    """Reducer: keep the order, never repeat a code."""
    out = list(left)
    for code in right:
        if code not in out:
            out.append(code)
    return out


def merge_timings(left: dict[str, int], right: dict[str, int]) -> dict[str, int]:
    """Reducer: node name -> milliseconds."""
    return {**left, **right}


class OrchestratorState(TypedDict):
    request: PlanRequest
    parsed: ParsedRequest | None  # None until parsed; needs_clarification stops the graph
    candidates: list[Journey]  # Route planner output (10-30)
    enriched: list[Journey]  # after Last-mile (door to door, auto variants); display fields last
    transit_scores: TransitAnswers | None
    scored: list[ScoredJourney]
    next_bus: NextBusAdvice | None
    what_if: list[WhatIfOption]
    decision: DecisionResult | None
    warnings: Annotated[list[str], add_warnings]
    timings: Annotated[dict[str, int], merge_timings]
    deadline: float  # time.perf_counter() value after which optional work is skipped
    error: ErrorBody | None


def initial_state(request: PlanRequest, deadline: float) -> OrchestratorState:
    return OrchestratorState(
        request=request,
        parsed=None,
        candidates=[],
        enriched=[],
        transit_scores=None,
        scored=[],
        next_bus=None,
        what_if=[],
        decision=None,
        warnings=[],
        timings={},
        deadline=deadline,
        error=None,
    )
