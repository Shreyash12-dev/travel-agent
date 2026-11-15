"""Request dependencies: settings, Redis, current user from the Bearer token, rate limit.

The user id comes from the token only (Backend Guide section 6): any user_id in a request body is
ignored by the routes.
"""

from __future__ import annotations

import logging
from collections.abc import Callable
from datetime import UTC, datetime
from typing import Annotated

import redis.asyncio as redis
from fastapi import Depends, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings, get_settings
from app.core.errors import RateLimitedError, UnauthorizedError
from app.core.security import InvalidToken, decode_token
from app.data.db import get_session
from app.data.models import User

log = logging.getLogger(__name__)

bearer = HTTPBearer(auto_error=False)

SettingsDep = Annotated[Settings, Depends(get_settings)]
SessionDep = Annotated[AsyncSession, Depends(get_session)]


def get_redis(request: Request) -> redis.Redis:
    client: redis.Redis = request.app.state.redis
    return client


RedisDep = Annotated[redis.Redis, Depends(get_redis)]


async def get_current_user(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)],
    session: SessionDep,
    settings: SettingsDep,
) -> User:
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise UnauthorizedError("missing bearer token")
    try:
        claims = decode_token(credentials.credentials, "access", settings)
    except InvalidToken as exc:
        raise UnauthorizedError(str(exc)) from exc
    user = await session.get(User, claims.user_id)
    if user is None:
        raise UnauthorizedError("unknown user")
    return user


CurrentUser = Annotated[User, Depends(get_current_user)]


def utc_now() -> datetime:
    return datetime.now(UTC)


def get_clock() -> Callable[[], datetime]:
    """The server clock as a dependency, so tests can freeze it (POST /v1/plan checks `now`)."""
    return utc_now


ClockDep = Annotated[Callable[[], datetime], Depends(get_clock)]


class RateLimiter:
    """Fixed window per user: key rate:{user_id}:{minute}, INCR + 60 s expiry.

    If Redis is unreachable the request is allowed and a warning is logged: a cache outage must not
    take the whole API down (golden rule 4). Over the limit -> 429 in the standard error format.
    `clock` gives the current time (UTC wall clock in production); tests pass a frozen one so a
    burst of requests cannot straddle a minute boundary.
    """

    def __init__(
        self,
        limit: int | None = None,
        scope: str = "rate",
        clock: Callable[[], datetime] = utc_now,
    ) -> None:
        self.limit = limit
        self.scope = scope
        self.clock = clock

    async def __call__(self, user: CurrentUser, client: RedisDep, settings: SettingsDep) -> None:
        limit = self.limit if self.limit is not None else settings.plan_rate_limit_per_min
        minute = self.clock().astimezone(UTC).strftime("%Y%m%d%H%M")
        key = f"{self.scope}:{user.id}:{minute}"
        try:
            count = await client.incr(key)
            if count == 1:
                await client.expire(key, 60)
        except Exception as exc:  # noqa: BLE001 - fail open, see docstring
            log.warning("rate limiter unavailable (%s); allowing request", exc)
            return
        if count > limit:
            raise RateLimitedError(f"limit is {limit} plan calls per minute; try again shortly")


plan_rate_limit = RateLimiter()  # limit from PLAN_RATE_LIMIT_PER_MIN at call time
