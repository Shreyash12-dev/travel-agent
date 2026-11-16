"""Orchestrator (Agent 1): the whole LangGraph graph with stub models and fixture OTP answers.

No OTP, ML server or database: OTP is FakeOtp answering BUS with the recorded Hinjewadi ->
Swargate response (tests/fixtures/otp/) and CAR with one street itinerary; models are the stubs
(or a fake ML server for the failure cases); display names come from an in-memory lookup.
Budgets are generous except in the tests about timeouts and the deadline, so a slow CI machine
cannot make them flaky.
"""

from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any

import httpx
import pytest
from jsonschema import Draft202012Validator

from app.agents import last_mile, scoring
from app.agents.orchestrator import Budgets, Deps, run
from app.agents.orchestrator.display import DisplayData, StopInfo
from app.clients.model_client import ModelClient
from app.core.config import MODEL_NAMES, Settings
from app.schemas.journey import Journey
from app.schemas.request import PlanRequest
from app.schemas.response import FinalResponse
from app.stubs import STUBS
from tests.otp_fakes import HINJEWADI, SWARGATE, FakeOtp, plan_body, street_itinerary, ts

ROOT = Path(__file__).resolve().parents[2]
OTP_FIXTURE = ROOT / "tests" / "fixtures" / "otp" / "plan_bus_hinjewadi_swargate.json"
FINAL_SCHEMA = ROOT / "contracts" / "agents" / "final_response.json"

GENEROUS = Budgets(
    conversation_s=10, route_planner_s=10, last_mile_scoring_s=10, next_bus_s=10, decision_s=10,
    display_s=10, deadline_s=60,
)  # fmt: skip
GRAPH_NODES = {"parse_form", "route_planner", "last_mile", "transit_scoring", "finish_scoring",
               "next_bus_what_if", "decision", "display"}  # fmt: skip


# --------------------------------------------------------------------------- helpers


def fixture_otp(**kwargs: Any) -> FakeOtp:
    bus = json.loads(OTP_FIXTURE.read_text(encoding="utf-8"))
    car = plan_body([street_itinerary("CAR", "08:16", "08:58", 19000.0)])
    return FakeOtp({"BUS": bus, "CAR": car}, **kwargs)


def stub_models() -> ModelClient:
    return ModelClient(
        settings=Settings(),
        use_stub=dict.fromkeys(MODEL_NAMES, True),
        transport=httpx.MockTransport(lambda r: httpx.Response(503)),  # no real TLS setup
    )


class FakeMl:
    """MODEL_BASE_URL stand-in: stub maths for every model except those in `broken` (HTTP 500)."""

    def __init__(self, broken: set[str]) -> None:
        self.broken = broken
        self.posts: list[str] = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        model = request.url.path.rsplit("/", 1)[-1]
        self.posts.append(model)
        if model in self.broken:
            return httpx.Response(500)
        items = json.loads(request.content)["items"]
        return httpx.Response(200, json={"items": STUBS[model](items)})


def remote_models(fake: FakeMl) -> ModelClient:
    return ModelClient(
        settings=Settings(),
        base_url="http://ml.test",
        timeout_ms=2000,
        use_stub=dict.fromkeys(MODEL_NAMES, False),
        transport=httpx.MockTransport(fake),
    )


async def display_lookup(stop_ids: set[str], route_ids: set[str]) -> DisplayData:
    stops = {
        "PUN:HINJ_PH1": StopInfo("Hinjewadi Ph 1 (stops table)", 18.5918, 73.7383,
                                 name_hi="हिंजवडी फेज़ 1"),
        "PUN:SWARGATE": StopInfo("Swargate (stops table)", 18.5018, 73.8636),
    }  # fmt: skip
    return DisplayData(stops={k: v for k, v in stops.items() if k in stop_ids})


def deps(
    otp: FakeOtp | None = None, models: ModelClient | None = None, budgets: Budgets = GENEROUS
) -> Deps:
    return Deps(
        settings=Settings(),
        otp=(otp or fixture_otp()).client(),
        models=models or stub_models(),
        budgets=budgets,
        display_lookup=display_lookup,
    )


def form_request(**extra: Any) -> PlanRequest:
    body: dict[str, Any] = {
        "request_id": "r_orch01",
        "input_type": "form",
        "now": ts("08:15"),
        "language_hint": "en",
        "form": {
            "origin": HINJEWADI.model_dump(),
            "destination": SWARGATE.model_dump(),
            "constraints": {"max_cost_inr": 100},
        },
    }
    body.update(extra)
    return PlanRequest.model_validate(body)


def assert_contract(response: FinalResponse) -> None:
    schema = json.loads(FINAL_SCHEMA.read_text(encoding="utf-8"))
    data = response.model_dump(mode="json", by_alias=True)
    errors = list(Draft202012Validator(schema).iter_errors(data))
    assert not errors, [e.message for e in errors]


def bus_125(response: FinalResponse) -> Journey:
    for rec in response.recommendations:
        if any(leg.route_id == "PUN:125" for leg in rec.journey.legs):
            return rec.journey
    raise AssertionError("no Bus 125 journey in the recommendations")


# --------------------------------------------------------------------------- normal path


async def test_form_request_runs_every_agent_and_returns_ranked_journeys() -> None:
    models = stub_models()
    response = await run(form_request(), deps=deps(models=models))

    assert response.status == "ok"
    assert response.error is None and response.clarification_question is None
    ranks = [r.rank for r in response.recommendations]
    assert ranks and ranks == list(range(1, len(ranks) + 1))
    scores = [r.score for r in response.recommendations]
    assert all(0.0 <= s <= 1.0 for s in scores)
    assert response.explanation_text and response.explanation_text.startswith("Best:")
    # stubs answered: their warning codes are passed on, nothing fell back
    assert {"crowd_is_estimate", "delay_is_estimate", "safety_is_estimate"} <= set(
        response.warnings
    )
    assert not any(w.endswith("_fallback") for w in response.warnings)
    # Agent 6: advice on the plan's next buses (timetable only), what-if rows, no deadline
    advice = response.next_bus_advice
    assert advice is not None and advice.reason_code == "estimate_from_schedule"
    assert advice.buses[0].trip_id == next(
        leg.trip_id for leg in response.recommendations[0].journey.legs if leg.trip_id
    )
    assert all(b.route_short_name == "125" for b in advice.buses)
    assert "live_bus_missing" in response.warnings
    assert [w.label for w in response.what_if] == [
        "Leave now",
        "Leave +20 min",
        "Peak",
        "After peak",
    ]
    assert response.latest_safe_departure is None  # only with arrive_by
    assert response.latency_ms >= 0
    assert_contract(response)

    # the bus journey: door to door (Last-mile), next buses kept, display fields (O3)
    bus = bus_125(response)
    assert bus.first_mile is not None and bus.first_mile.mode == "walk"
    assert [nd.depart.strftime("%H:%M") for nd in bus.next_departures] == ["08:30", "08:40"]
    boarding = next(leg for leg in bus.legs if leg.route_id == "PUN:125")
    assert boarding.from_.stop_name == "Hinjewadi Ph 1 (stops table)"
    assert boarding.route_short_name == "125"
    assert bus.polyline
    # one batch per model for scoring (transit scoring's crowd/delay answers were reused) and
    # one more per model for Agent 6 (all its next buses and what-if times together)
    calls = [c.model for c in models.calls]
    assert calls.count("crowd") == 2 and calls.count("delay") == 2


async def test_stop_names_follow_the_language() -> None:
    response = await run(form_request(language_hint="hi"), deps=deps())
    assert response.language == "hi"
    boarding = next(leg for leg in bus_125(response).legs if leg.route_id == "PUN:125")
    assert boarding.from_.stop_name == "हिंजवडी फेज़ 1"


async def test_timings_cover_every_node_on_the_path(caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level("INFO", logger="app.agents.orchestrator.graph")
    await run(form_request(), deps=deps())
    line = next(r.getMessage() for r in caplog.records if "orchestrator status=" in r.getMessage())
    for node in GRAPH_NODES:
        assert f"'{node}':" in line


# --------------------------------------------------------------------------- fatal: no candidate


async def test_otp_down_gives_status_error_with_retry_message() -> None:
    otp = fixture_otp(down=True)
    response = await run(form_request(), deps=deps(otp))

    assert response.status == "error"
    assert response.error is not None and response.error.code == "routing_unavailable"
    assert "retry" in response.error.message.lower()
    assert response.recommendations == [] and response.explanation_text is None
    assert_contract(response)


class ColdOtp(FakeOtp):
    """Fixture OTP that answers slowly until `ready_at`, then at once (a cold start)."""

    def __init__(self, slow_for_s: float, slow_s: float) -> None:
        bus = json.loads(OTP_FIXTURE.read_text(encoding="utf-8"))
        car = plan_body([street_itinerary("CAR", "08:16", "08:58", 19000.0)])
        super().__init__({"BUS": bus, "CAR": car})
        self.ready_at = time.perf_counter() + slow_for_s
        self.slow_s = slow_s

    def __call__(self, request: httpx.Request) -> httpx.Response:
        if time.perf_counter() < self.ready_at:
            time.sleep(self.slow_s)
        return super().__call__(request)


async def test_a_cold_otp_gets_one_retry_with_a_longer_timeout() -> None:
    """R3: the first attempt (200 ms) times out, the retry (up to 1 s) answers: status ok."""
    otp = ColdOtp(slow_for_s=0.3, slow_s=0.8)
    budgets = Budgets(**{**GENEROUS.__dict__, "route_planner_s": 0.2, "route_planner_retry_s": 1.0})
    timings: dict[str, int] = {}
    response = await run(form_request(), deps=deps(otp, budgets=budgets), timings=timings)

    assert response.status == "ok" and response.recommendations
    assert "routing_unavailable" not in (response.error.code if response.error else "")
    assert 200 <= timings["route_planner"] < 1300  # first attempt + the retry
    kinds = otp.kinds()
    assert kinds.count("BUS") == 2  # every query went out twice: attempt one, then the retry


async def test_no_retry_past_the_global_deadline() -> None:
    otp = ColdOtp(slow_for_s=5.0, slow_s=0.6)
    budgets = Budgets(**{**GENEROUS.__dict__, "route_planner_s": 0.2, "deadline_s": 0.1})
    started = time.perf_counter()
    response = await run(form_request(), deps=deps(otp, budgets=budgets))
    assert response.status == "error"
    assert response.error is not None and response.error.code == "routing_unavailable"
    assert time.perf_counter() - started < 1.0  # gave up after the first attempt


async def test_no_route_at_all_is_an_error_too() -> None:
    response = await run(form_request(), deps=deps(FakeOtp()))  # OTP up, every answer empty
    assert response.status == "error"
    assert response.error is not None and response.error.code == "no_route"


async def test_outside_the_service_area_keeps_the_planners_error() -> None:
    far = {"name": "Delhi", "lat": 28.61, "lon": 77.21}
    form = {"origin": far, "destination": SWARGATE.model_dump()}
    otp = fixture_otp()
    response = await run(form_request(form=form), deps=deps(otp))
    assert response.status == "error"
    assert response.error is not None and response.error.code == "outside_service_area"
    assert otp.calls == []


# --------------------------------------------------------------------------- clarify


def text_request(text: str, **extra: Any) -> PlanRequest:
    body = {"request_id": "r_text01", "input_type": "text", "now": ts("08:15"), "text": text,
            "language_hint": "en", **extra}  # fmt: skip
    return PlanRequest.model_validate(body)


async def test_text_request_is_parsed_by_the_conversation_agent_and_planned() -> None:
    from tests.unit.test_conversation import FakeGazetteer, FakeLLM, said

    llm = FakeLLM(said("Hinjewadi Phase 1", "Swargate", max_cost=100, walk="high"))
    d = deps()
    d.llm, d.place_search = llm, FakeGazetteer()
    response = await run(text_request("Hinjewadi Phase 1 to Swargate, I have Rs 100"), deps=d)

    assert response.status == "ok" and response.recommendations
    assert "llm_parse_failed" not in response.warnings
    assert len(llm.calls) == 1
    assert_contract(response)


async def test_text_request_with_a_missing_place_asks_one_question() -> None:
    otp = fixture_otp()
    request = text_request("college by 9, Rs 100", language_hint="mr")
    response = await run(request, deps=deps(otp))  # no LLM configured: the no-LLM fallback

    assert response.status == "clarify"
    assert response.language == "mr"
    assert response.clarification_question
    assert "llm_parse_failed" in response.warnings
    assert response.recommendations == []
    assert otp.calls == []  # stopped before the route planner
    assert_contract(response)


async def test_voice_asks_to_type_until_week_5() -> None:
    request = PlanRequest.model_validate(
        {"request_id": "r_voice01", "input_type": "voice", "now": ts("08:15"),
         "audio_url": "https://example.test/a.wav", "language_hint": "en"}
    )  # fmt: skip
    response = await run(request, deps=deps())
    assert response.status == "clarify"
    assert response.clarification_question == (
        "I cannot understand spoken trips yet. Please type your trip or use the trip form."
    )


async def test_a_crashing_conversation_agent_falls_back_to_one_question(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from app.agents import conversation

    async def crash(*args: Any, **kwargs: Any) -> Any:
        raise RuntimeError("conversation bug")

    monkeypatch.setattr(conversation, "run", crash)
    response = await run(text_request("from Hinjewadi Phase 1 to Swargate"), deps=deps())
    assert response.status == "clarify" and "llm_parse_failed" in response.warnings
    assert response.clarification_question == (
        "Sorry, I did not understand. Please say it like: from Hinjewadi to COEP."
    )


# --------------------------------------------------------------------------- fallbacks


async def test_a_failing_model_gives_a_warning_but_still_ranked_results() -> None:
    fake = FakeMl(broken={"crowd"})
    response = await run(form_request(), deps=deps(models=remote_models(fake)))

    assert response.status == "ok"
    assert response.recommendations and response.recommendations[0].rank == 1
    assert "crowd_is_estimate" in response.warnings  # the crowd stub stood in
    assert "delay_is_estimate" not in response.warnings  # the delay model answered
    assert "crowd" in fake.posts


async def test_a_crashing_agent_falls_back_and_the_request_still_ranks(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def boom(*args: Any, **kwargs: Any) -> list[Journey]:
        raise RuntimeError("last-mile bug")

    monkeypatch.setattr(last_mile, "run", boom)
    response = await run(form_request(), deps=deps())

    assert response.status == "ok"
    assert "last_mile_fallback" in response.warnings
    assert response.recommendations
    assert bus_125(response).first_mile is None  # journeys as planned


async def test_scoring_failure_falls_back_to_the_stubs(monkeypatch: pytest.MonkeyPatch) -> None:
    real = scoring.run
    calls: list[bool] = []

    async def first_call_fails(*args: Any, **kwargs: Any) -> Any:
        calls.append(True)
        if len(calls) == 1:
            raise RuntimeError("scoring bug")
        return await real(*args, **kwargs)

    monkeypatch.setattr(scoring, "run", first_call_fails)
    response = await run(form_request(), deps=deps(models=remote_models(FakeMl(broken=set()))))

    assert response.status == "ok" and response.recommendations
    assert "scoring_fallback" in response.warnings
    assert "crowd_is_estimate" in response.warnings  # the fallback scored with the stubs
    assert len(calls) == 3  # finish_scoring, its fallback, then Agent 6 (next bus, what-if)


async def test_a_slow_node_times_out_and_falls_back(monkeypatch: pytest.MonkeyPatch) -> None:
    real = last_mile.run

    def slow(*args: Any, **kwargs: Any) -> list[Journey]:
        time.sleep(1.0)
        return real(*args, **kwargs)

    monkeypatch.setattr(last_mile, "run", slow)
    budgets = Budgets(**{**GENEROUS.__dict__, "last_mile_scoring_s": 0.3})
    started = time.perf_counter()
    response = await run(form_request(), deps=deps(budgets=budgets))

    assert response.status == "ok" and response.recommendations
    assert "last_mile_fallback" in response.warnings
    assert time.perf_counter() - started < 5  # did not wait for the slow thread
    assert bus_125(response).first_mile is None


async def test_past_the_deadline_optional_work_is_skipped() -> None:
    budgets = Budgets(**{**GENEROUS.__dict__, "deadline_s": 0.0})
    response = await run(form_request(), deps=deps(budgets=budgets))

    assert response.status == "ok" and response.recommendations  # required steps still ran
    assert {"next_bus_fallback", "display_fallback"} <= set(response.warnings)
    boarding = next(leg for leg in bus_125(response).legs if leg.route_id == "PUN:125")
    assert boarding.from_.stop_name == "Hinjewadi Phase 1"  # the planner's name, no DB lookup
    assert bus_125(response).polyline  # drawn in code even when skipped


async def test_an_unexpected_crash_still_answers_in_the_response_format(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def broken(state: Any, latency_ms: int) -> FinalResponse:
        raise RuntimeError("response bug")

    monkeypatch.setattr("app.agents.orchestrator.graph.build_response", broken)
    response = await run(form_request(), deps=deps())
    assert response.status == "error"
    assert response.error is not None and response.error.code == "internal_error"
