"""PostgreSQL / PostGIS access: one SQLAlchemy engine per URL and a health check."""

from __future__ import annotations

import time
from dataclasses import dataclass
from functools import lru_cache

from sqlalchemy import Engine, create_engine, text

from app.core.config import get_settings


@dataclass(frozen=True)
class CheckResult:
    ok: bool
    latency_ms: int
    error: str | None = None


@lru_cache(maxsize=4)
def get_engine(url: str | None = None) -> Engine:
    """Engine with pre-ping (drops dead pooled connections) and a short connect timeout."""
    return create_engine(
        url or get_settings().database_url,
        pool_pre_ping=True,
        pool_size=5,
        max_overflow=5,
        connect_args={"timeout": 2},  # pg8000 connect timeout in seconds
    )


def check_postgres(url: str | None = None) -> CheckResult:
    """SELECT 1 against Postgres; never raises."""
    started = time.perf_counter()
    try:
        with get_engine(url).connect() as conn:
            conn.execute(text("SELECT 1"))
        return CheckResult(True, int((time.perf_counter() - started) * 1000))
    except Exception as exc:  # noqa: BLE001 - health check reports, never raises
        return CheckResult(False, int((time.perf_counter() - started) * 1000), _short(exc))


def _short(exc: Exception) -> str:
    return f"{type(exc).__name__}: {str(exc).splitlines()[0][:200]}"
