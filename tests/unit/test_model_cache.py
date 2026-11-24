"""Redis cache of crowd / safety answers and weather (Backend Guide section 5 keys).

Redis is an in-memory FakeRedis (records every call; can be switched "down"), except in the test
that uses a real closed port. The ML server is httpx.MockTransport answering with stub maths
under a "real" model_version, and counting the items it was asked for.
"""

from __future__ import annotations

import json
import time
from datetime import datetime
from typing import Any

import httpx
import pytest

from app.agents.scoring.warm_cache import Boarding, cron_hours, next_hour, peak_hours, positions
from app.clients.model_client import ModelClient
from app.clients.routing_client import Pattern
from app.clients.weather_client import Weather, WeatherClient
from app.core.config import MODEL_NAMES, Settings
from app.data.model_cache import (
    CROWD_TTL_S,
    SAFETY_TTL_S,
    WEATHER_TTL_S,
    ModelCache,
    crowd_key,
    safety_key,
    segment_entity,
    weather_key,
)
from app.schemas.common import IST
from app.stubs import STUBS

SETTINGS = Settings(_env_file=None)
REAL_VERSION = {"crowd": "crowd-v1.0.0-lgbm", "safety": "safety-v1.0.0-gbm"}


# --------------------------------------------------------------------------- fakes


class FakeRedis:
    """mget, pipeline().set(ex=).execute() and close, in memory; down=True: dead server."""

    def __init__(self) -> None:
        self.data: dict[str, str] = {}
        self.ttl: dict[str, int] = {}
        self.calls: list[str] = []
        self.down = False

    def _check(self, op: str) -> None:
        self.calls.append(op)
        if self.down:
            raise ConnectionError("Error 10061 connecting to localhost:6379")

    def mget(self, keys: list[str]) -> list[str | None]:
        self._check("mget")
        return [self.data.get(k) for k in keys]

    def pipeline(self, transaction: bool = True) -> FakeRedis._Pipe:
        return FakeRedis._Pipe(self)

    def close(self) -> None:
        pass

    class _Pipe:
        def __init__(self, owner: FakeRedis) -> None:
            self.owner = owner
            self.ops: list[tuple[str, str, int]] = []

        def set(self, key: str, value: str, ex: int) -> None:
            self.ops.append((key, value, ex))

        def execute(self) -> None:
            self.owner._check("set")
            for key, value, ex in self.ops:
                self.owner.data[key] = value
                self.owner.ttl[key] = ex


class FakeMl:
    """Stub maths under a real version; counts how many items each model was asked for."""

    def __init__(self, version: dict[str, str] | None = None, status: int = 200) -> None:
        self.version = dict(REAL_VERSION, **(version or {}))
        self.status = status
        self.asked: dict[str, list[int]] = {}

    def __call__(self, request: httpx.Request) -> httpx.Response:
        model = request.url.path.rsplit("/", 1)[-1]
        items = json.loads(request.content)["items"]
        self.asked.setdefault(model, []).append(len(items))
        if self.status != 200:
            return httpx.Response(self.status)
        out = STUBS[model](items)
        for o in out:
            o["model_version"] = self.version.get(model, o["model_version"])
        return httpx.Response(200, json={"items": out})

    def total(self, model: str) -> int:
        return sum(self.asked.get(model, []))


def client(
    ml: FakeMl, redis: FakeRedis | None, *, stub: bool = False, hold_s: float = 30.0
) -> ModelClient:
    return ModelClient(
        settings=SETTINGS,
        base_url="http://ml.test",
        timeout_ms=2000,
        use_stub=dict.fromkeys(MODEL_NAMES, stub),
        transport=httpx.MockTransport(ml),
        cache=ModelCache(redis, hold_s=hold_s) if redis is not None else None,  # type: ignore[arg-type]
    )


def crowd_item(hm: str = "08:45", stop: str = "PUN:SWARGATE", **extra: Any) -> dict[str, Any]:
    item: dict[str, Any] = {
        "city": "pune", "route_id": "PUN:125", "trip_id": f"PUN:125_{hm.replace(':', '')}",
        "stop_id": stop, "stop_sequence": 3, "stops_total": 12,
        "departure_time": f"2026-11-24T{hm}:00+05:30", "prev_bus_gap_min": 12.0,
        "next_bus_gap_min": 10.0, "live_delay_min": 0.0, "bus_type": "standard",
        "weather": None, "is_holiday": False, "event_flag": "none",
    }  # fmt: skip
    item.update(extra)
    return item


def safety_stop(stop: str = "PUN:SWARGATE", hm: str = "22:10") -> dict[str, Any]:
    return {"city": "pune", "entity_type": "stop", "entity_id": stop, "polyline": None,
            "time": f"2026-11-24T{hm}:00+05:30"}  # fmt: skip


# --------------------------------------------------------------------------- keys


def test_keys_follow_section_5() -> None:
    assert crowd_key(crowd_item("08:45")) == "crowd:PUN:125:PUN:SWARGATE:08:weekday"
    sunday = crowd_item("18:05") | {"departure_time": "2026-11-29T18:05:00+05:30"}
    assert crowd_key(sunday) == "crowd:PUN:125:PUN:SWARGATE:18:sunday"
    assert crowd_key(crowd_item(is_holiday=True)).endswith(":08:holiday")  # type: ignore[union-attr]
    assert safety_key(safety_stop()) == "safety:PUN:SWARGATE:22"
    when = datetime(2026, 11, 24, 8, 30, tzinfo=IST)
    assert weather_key("pune", when) == "weather:pune:2026-11-24T08"


def test_hour_is_taken_in_ist_whatever_the_offset() -> None:
    utc = crowd_item() | {"departure_time": "2026-11-24T03:15:00+00:00"}  # 08:45 IST
    assert crowd_key(utc) == "crowd:PUN:125:PUN:SWARGATE:08:weekday"


def test_segment_key_is_stable_and_rounded() -> None:
    a = [{"lat": 18.59131, "lon": 73.73892}, {"lat": 18.5918, "lon": 73.7383}]
    b = [{"lat": 18.59134, "lon": 73.73887}, {"lat": 18.5918, "lon": 73.7383}]  # within ~1 m
    assert segment_entity("pune", a) == segment_entity("pune", b)
    item = {"city": "pune", "entity_type": "route", "entity_id": None, "polyline": a,
            "time": "2026-11-24T21:00:00+05:30"}  # fmt: skip
    assert safety_key(item) == f"safety:{segment_entity('pune', a)}:21"


@pytest.mark.parametrize(
    "extra",
    [{"weather": {"rain_mm": 4.0, "temp_c": 24}}, {"live_delay_min": 6.0}, {"event_flag": "match"}],
)
def test_inputs_the_key_cannot_hold_are_not_cached(extra: dict[str, Any]) -> None:
    assert crowd_key(crowd_item(**extra)) is None


# --------------------------------------------------------------------------- hit / miss


def test_cache_miss_calls_the_model_and_stores_the_answer() -> None:
    ml, redis = FakeMl(), FakeRedis()
    with client(ml, redis) as models:
        res = models.predict("crowd", [crowd_item()])
    assert ml.total("crowd") == 1 and res.cache_hits == 0 and res.used_stub is False
    key = "crowd:PUN:125:PUN:SWARGATE:08:weekday"
    stored = json.loads(redis.data[key])
    assert redis.ttl[key] == CROWD_TTL_S
    assert stored["source"] == "model"
    assert stored["model_version"] == REAL_VERSION["crowd"]
    assert stored["output"] == res.items[0]


def test_cache_hit_skips_the_model_call_and_keeps_model_version() -> None:
    ml, redis = FakeMl(), FakeRedis()
    with client(ml, redis) as models:
        first = models.predict("crowd", [crowd_item("08:45")])
        second = models.predict("crowd", [crowd_item("08:10")])  # same route, stop, hour, day
    assert ml.asked["crowd"] == [1]  # the second call never reached the model
    assert second.cache_hits == 1 and second.used_stub is False and second.warning is None
    assert second.items == first.items
    assert second.model_version == REAL_VERSION["crowd"]
    assert second.items[0]["model_version"] == REAL_VERSION["crowd"]


def test_only_the_misses_go_to_the_model_in_input_order() -> None:
    ml, redis = FakeMl(), FakeRedis()
    with client(ml, redis) as models:
        models.predict("safety", [safety_stop("PUN:A")])
        res = models.predict(
            "safety", [safety_stop("PUN:B"), safety_stop("PUN:A"), safety_stop("PUN:C")]
        )
    assert ml.asked["safety"] == [1, 2]
    assert res.cache_hits == 1 and len(res.items) == 3
    assert redis.ttl["safety:PUN:B:22"] == SAFETY_TTL_S
    assert set(redis.data) == {"safety:PUN:A:22", "safety:PUN:B:22", "safety:PUN:C:22"}


def test_uncacheable_items_always_go_to_the_model() -> None:
    ml, redis = FakeMl(), FakeRedis()
    rainy = crowd_item(weather={"rain_mm": 4.0, "temp_c": 24.0})
    with client(ml, redis) as models:
        models.predict("crowd", [rainy])
        models.predict("crowd", [rainy])
    assert ml.asked["crowd"] == [1, 1] and redis.data == {}


def test_other_models_are_not_cached() -> None:
    ml, redis = FakeMl(), FakeRedis()
    with client(ml, redis) as models:
        item = {"city": "pune", "mode": "bus", "distance_km": 12.0,
                "time": "2026-11-24T08:45:00+05:30", "from_stop_id": "PUN:A",
                "to_stop_id": "PUN:B", "wait_min": None}  # fmt: skip
        models.predict("fare", [item])
    assert redis.calls == []


def test_bypass_and_refresh() -> None:
    ml, redis = FakeMl(), FakeRedis()
    with client(ml, redis) as models:
        models.predict("crowd", [crowd_item()], cache="bypass")
        assert redis.calls == [] and ml.total("crowd") == 1
        models.predict("crowd", [crowd_item()], cache="refresh")  # no read, always stored
        assert redis.calls == ["set"] and ml.total("crowd") == 2
        models.predict("crowd", [crowd_item()])
        assert ml.total("crowd") == 2  # served by what refresh stored


# --------------------------------------------------------------------------- stub vs real


def test_stub_answers_are_never_cached_and_stubs_never_read_the_cache() -> None:
    ml, redis = FakeMl(), FakeRedis()
    with client(ml, redis, stub=True) as models:
        res = models.predict("crowd", [crowd_item()])
    assert res.used_stub is True and redis.calls == [] and ml.asked == {}


def test_a_fallback_stub_answer_is_not_stored() -> None:
    ml, redis = FakeMl(status=500), FakeRedis()
    with client(ml, redis) as models:
        res = models.predict("crowd", [crowd_item()])
    assert res.used_stub is True and res.warning == "crowd_is_estimate"
    assert redis.data == {}  # read was tried (a miss), nothing written


def test_switching_stub_to_real_never_serves_a_stub_answer() -> None:
    """An entry that is not a real model's answer (e.g. written by an old build) is ignored."""
    ml, redis = FakeMl(), FakeRedis()
    key = "crowd:PUN:125:PUN:SWARGATE:08:weekday"
    stub_out = STUBS["crowd"]([crowd_item()])[0]
    redis.data[key] = json.dumps(
        {"source": "stub", "model_version": stub_out["model_version"], "output": stub_out}
    )
    with client(ml, redis) as models:
        res = models.predict("crowd", [crowd_item()])
    assert ml.asked["crowd"] == [1] and res.cache_hits == 0
    assert res.items[0]["model_version"] == REAL_VERSION["crowd"]
    assert json.loads(redis.data[key])["source"] == "model"  # replaced by the real answer


def test_a_new_model_version_stops_serving_the_old_versions_entries() -> None:
    redis = FakeRedis()
    with client(FakeMl(), redis) as old:
        old.predict("crowd", [crowd_item(stop="PUN:A")])
        old.predict("crowd", [crowd_item(stop="PUN:B")])
    new_ml = FakeMl(version={"crowd": "crowd-v2.0.0-lgbm"})
    with client(new_ml, redis) as new:
        # until the new version has answered once, entries of v1 are still served (<= 1 h)
        assert new.predict("crowd", [crowd_item(stop="PUN:A")]).cache_hits == 1
        new.predict("crowd", [crowd_item(stop="PUN:C")])  # a miss: v2 answers
        res = new.predict("crowd", [crowd_item(stop="PUN:B")])
    assert res.cache_hits == 0 and res.items[0]["model_version"] == "crowd-v2.0.0-lgbm"


def test_corrupt_or_off_contract_entries_are_misses() -> None:
    ml, redis = FakeMl(), FakeRedis()
    redis.data["safety:PUN:A:22"] = "{not json"
    redis.data["safety:PUN:B:22"] = json.dumps(
        {"source": "model", "model_version": "x", "output": {"safety_score": 7}}
    )
    with client(ml, redis) as models:
        res = models.predict("safety", [safety_stop("PUN:A"), safety_stop("PUN:B")])
    assert res.cache_hits == 0 and ml.asked["safety"] == [2]


# --------------------------------------------------------------------------- Redis down


def test_redis_down_the_request_still_works_and_redis_is_held_off() -> None:
    ml, redis = FakeMl(), FakeRedis()
    redis.down = True
    with client(ml, redis) as models:
        first = models.predict("crowd", [crowd_item()])
        second = models.predict("crowd", [crowd_item()])
    assert first.used_stub is False and first.error is None and first.items
    assert second.used_stub is False and ml.asked["crowd"] == [1, 1]
    assert redis.calls == ["mget"]  # one failed read, then held: no write, no second read


def test_redis_comes_back_after_the_hold() -> None:
    ml, redis = FakeMl(), FakeRedis()
    redis.down = True
    with client(ml, redis, hold_s=0.0) as models:
        models.predict("crowd", [crowd_item()])
        redis.down = False
        models.predict("crowd", [crowd_item()])
        res = models.predict("crowd", [crowd_item()])
    assert res.cache_hits == 1


def test_a_closed_redis_port_costs_one_short_timeout_then_nothing() -> None:
    """Real redis client against a port nobody listens on (this PC: connect waits the timeout)."""
    ml = FakeMl()
    cache = ModelCache.from_url("redis://127.0.0.1:6390/0", timeout_ms=50)
    models = ModelClient(
        settings=SETTINGS, base_url="http://ml.test", timeout_ms=2000,
        use_stub=dict.fromkeys(MODEL_NAMES, False), transport=httpx.MockTransport(ml),
        cache=cache,
    )  # fmt: skip
    try:
        started = time.perf_counter()
        first = models.predict("crowd", [crowd_item()])
        first_ms = (time.perf_counter() - started) * 1000
        started = time.perf_counter()
        second = models.predict("crowd", [crowd_item()])
        second_ms = (time.perf_counter() - started) * 1000
    finally:
        models.close()
        cache.close()
    assert first.items and second.items and not first.used_stub and not second.used_stub
    assert first_ms < 1000  # one failed connect (~50 ms) at most, never a failed request
    assert second_ms < 50  # held: Redis is not tried again


def test_the_ml_server_held_down_still_gets_cached_answers() -> None:
    ml, redis = FakeMl(), FakeRedis()
    with client(ml, redis) as models:
        models.predict("crowd", [crowd_item(stop="PUN:A")])
        ml.status = 500
        res = models.predict("crowd", [crowd_item(stop="PUN:A"), crowd_item(stop="PUN:B")])
    assert res.cache_hits == 1 and res.used_stub is True  # PUN:B came from the stub
    assert res.items[0]["model_version"] == REAL_VERSION["crowd"]


# --------------------------------------------------------------------------- weather


class RealWeather(WeatherClient):
    def __init__(self, cache: ModelCache | None) -> None:
        super().__init__(settings=SETTINGS, cache=cache)
        self.is_stub = False
        self.fetched = 0
        self.answer: Weather | None = Weather(rain_mm=2.5, temp_c=24.0)

    def _fetch(self, city: str, when: datetime) -> Weather | None:
        self.fetched += 1
        return self.answer


WHEN = datetime(2026, 11, 24, 8, 30, tzinfo=IST)


def test_weather_miss_fetches_and_stores_for_an_hour_then_hits() -> None:
    redis = FakeRedis()
    weather = RealWeather(ModelCache(redis))  # type: ignore[arg-type]
    assert weather.at("pune", WHEN) == {"rain_mm": 2.5, "temp_c": 24.0}
    assert redis.ttl["weather:pune:2026-11-24T08"] == WEATHER_TTL_S
    assert weather.at("pune", WHEN.replace(minute=55)) == {"rain_mm": 2.5, "temp_c": 24.0}
    assert weather.fetched == 1


def test_unknown_weather_is_not_remembered_and_redis_down_still_fetches() -> None:
    redis = FakeRedis()
    weather = RealWeather(ModelCache(redis))  # type: ignore[arg-type]
    weather.answer = None
    assert weather.at("pune", WHEN) is None and redis.data == {}
    redis.down = True
    weather.answer = Weather(rain_mm=0.0, temp_c=30.0)
    assert weather.at("pune", WHEN) == {"rain_mm": 0.0, "temp_c": 30.0}


def test_the_weather_stub_never_touches_redis() -> None:
    redis = FakeRedis()
    assert WeatherClient(settings=SETTINGS, cache=ModelCache(redis)).at("pune", WHEN) is None  # type: ignore[arg-type]
    assert redis.calls == []


# --------------------------------------------------------------------------- warm-up schedule


def test_warm_up_runs_before_every_peak_hour() -> None:
    assert peak_hours("pune") == {8, 9, 10, 17, 18, 19, 20}
    assert peak_hours("mumbai") >= {7, 21}  # 07:30-11:00 and 17:30-21:30 overlap those hours
    assert {7, 8, 9, 16, 17, 18, 19} <= cron_hours()
    assert next_hour(datetime(2026, 11, 24, 7, 50, tzinfo=IST)).hour == 8
    assert next_hour(datetime(2026, 11, 24, 8, 40, tzinfo=IST)).hour == 8  # a late run


def test_positions_come_from_the_busiest_pattern_boarding_there() -> None:
    patterns = [
        Pattern("PUN:125", ("PUN:A", "PUN:B", "PUN:C"), trips=10),
        Pattern("PUN:125", ("PUN:C", "PUN:X", "PUN:B", "PUN:A"), trips=30),
    ]
    found = positions(
        patterns,
        [Boarding("PUN:125", "PUN:B"), Boarding("PUN:125", "PUN:A"), Boarding("PUN:9", "PUN:A")],
    )
    assert found[Boarding("PUN:125", "PUN:B")] == (3, 4)  # the 30-trip pattern
    assert found[Boarding("PUN:125", "PUN:A")] == (1, 3)  # last stop of the other: not boarded
    assert Boarding("PUN:9", "PUN:A") not in found
