"""PostgreSQL / PostGIS access (asyncpg).

The engine lives on app.state for the app's lifetime (created in main.py's lifespan, disposed on
shutdown) so that one pool belongs to one event loop. Handlers get a session through get_session.
"""

from __future__ import annotations

import time
from collections.abc import AsyncIterator
from dataclasses import dataclass

from fastapi import Request
from sqlalchemy import text
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.pool import NullPool


@dataclass(frozen=True)
class CheckResult:
    ok: bool
    latency_ms: int
    error: str | None = None


def make_engine(url: str, *, pooled: bool = True) -> AsyncEngine:
    """Pre-ping drops dead pooled connections; pooled=False gives a throwaway engine for scripts."""
    kwargs: dict[str, object] = {"connect_args": {"timeout": 2}, "pool_pre_ping": True}
    if pooled:
        kwargs.update(pool_size=5, max_overflow=5)
    else:
        kwargs["poolclass"] = NullPool
    return create_async_engine(url, **kwargs)


def make_sessionmaker(engine: AsyncEngine) -> async_sessionmaker[AsyncSession]:
    return async_sessionmaker(engine, expire_on_commit=False)


async def get_session(request: Request) -> AsyncIterator[AsyncSession]:
    """FastAPI dependency: one session per request from the app's sessionmaker."""
    sessionmaker: async_sessionmaker[AsyncSession] = request.app.state.sessionmaker
    async with sessionmaker() as session:
        yield session


async def check_postgres(engine: AsyncEngine) -> CheckResult:
    """SELECT 1 through the app's engine; never raises."""
    started = time.perf_counter()
    try:
        async with engine.connect() as conn:
            await conn.execute(text("SELECT 1"))
        return CheckResult(True, int((time.perf_counter() - started) * 1000))
    except Exception as exc:  # noqa: BLE001 - health check reports, never raises
        return CheckResult(False, int((time.perf_counter() - started) * 1000), short_error(exc))


def short_error(exc: BaseException) -> str:
    first_line = str(exc).splitlines()[0][:200] if str(exc) else ""
    return f"{type(exc).__name__}: {first_line}".rstrip(": ")
