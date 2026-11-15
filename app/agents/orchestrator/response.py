"""Final state -> FinalResponse (Document 2, Agent 1 output; the /v1/plan response).

- status clarify: the parse asked a question (or there is no parse at all).
- status error: no candidate journey at all (OTP down, no route, outside the service area).
- status ok: everything else, also when steps fell back (their warning codes say so) and when
  nothing passed the filters (the closest options are ranked).
"""

from __future__ import annotations

from app.agents.orchestrator.nodes import door_to_door, language_of
from app.agents.orchestrator.state import OrchestratorState
from app.schemas.response import ErrorBody, FinalResponse, Recommendation
from app.utils.i18n import t


def build_response(state: OrchestratorState, latency_ms: int) -> FinalResponse:
    request, parsed = state["request"], state["parsed"]
    lang = language_of(state)
    common = {
        "request_id": request.request_id,
        "language": lang,
        "warnings": list(state["warnings"]),
        "latency_ms": latency_ms,
    }

    if parsed is None or parsed.needs_clarification:
        question = parsed.clarification_question if parsed is not None else None
        return FinalResponse(
            status="clarify",
            clarification_question=question or t(lang, "clarify.check_form"),
            **common,
        )

    if state["error"] is not None or not state["candidates"]:
        error = state["error"] or ErrorBody(
            code="routing_unavailable", message=t(lang, "error.routing_unavailable")
        )
        return FinalResponse(status="error", error=error, **common)

    journeys = {j.journey_id: j for j in door_to_door(state)}
    scored = {s.journey_id: s for s in state["scored"]}
    result = state["decision"]
    recommendations: list[Recommendation] = []
    if result is not None:
        for item in result.ranked:
            journey, metrics = journeys.get(item.journey_id), scored.get(item.journey_id)
            if journey is None or metrics is None:
                continue
            recommendations.append(
                Recommendation(
                    rank=len(recommendations) + 1,
                    score=item.score,
                    journey=journey,
                    metrics=metrics.metrics,
                    reasons=item.reasons,
                    model_versions=metrics.model_versions or None,
                )
            )
    return FinalResponse(
        status="ok",
        recommendations=recommendations,
        removed=result.removed if result is not None else [],
        next_bus_advice=state["next_bus"],
        what_if=state["what_if"],
        explanation_text=result.explanation_text if result is not None else None,
        **common,
    )
