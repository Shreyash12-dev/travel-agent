"""Redis helpers: one client per URL and a health check. Key helpers arrive with the agents."""

from __future__ import annotations

import time
from functools import lru_cache

import redis

from app.core.config import get_settings
from app.data.db import CheckResult, _short


@lru_cache(maxsize=4)
def get_redis(url: str | None = None) -> redis.Redis:
    return redis.Redis.from_url(
        url or get_settings().redis_url,
        socket_connect_timeout=1.0,
        socket_timeout=1.0,
        decode_responses=True,
    )


def check_redis(url: str | None = None) -> CheckResult:
    """PING; never raises."""
    started = time.perf_counter()
    try:
        get_redis(url).ping()
        return CheckResult(True, int((time.perf_counter() - started) * 1000))
    except Exception as exc:  # noqa: BLE001 - health check reports, never raises
        return CheckResult(False, int((time.perf_counter() - started) * 1000), _short(exc))
