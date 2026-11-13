"""request_id logging (Backend Guide section 9, Agent 1).

A contextvar holds the current request_id. RequestIdMiddleware sets it for every HTTP request
(from the X-Request-ID header when the app sends one, else a fresh id), and RequestIdFilter copies
it onto every log record, so each log line reads "... [req_ab12cd34ef56] app.x: message".
"""

from __future__ import annotations

import logging
import uuid
from contextvars import ContextVar, Token
from typing import Any

REQUEST_ID_HEADER = "x-request-id"
LOG_FORMAT = "%(asctime)s %(levelname)s [%(request_id)s] %(name)s: %(message)s"

request_id_var: ContextVar[str] = ContextVar("request_id", default="-")


def current_request_id() -> str:
    return request_id_var.get()


def new_request_id() -> str:
    return "req_" + uuid.uuid4().hex[:12]


def bind_request_id(request_id: str) -> Token[str]:
    """Attach a request_id to the current context (e.g. the one in the /v1/plan body)."""
    return request_id_var.set(request_id)


class RequestIdFilter(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        record.request_id = request_id_var.get()
        return True


def setup_logging(level: str = "INFO") -> None:
    """Root logger with the request_id format. Safe to call more than once."""
    root = logging.getLogger()
    root.setLevel(level.upper())
    if not any(getattr(h, "_travel_agent", False) for h in root.handlers):
        handler = logging.StreamHandler()
        handler.setFormatter(logging.Formatter(LOG_FORMAT))
        handler.addFilter(RequestIdFilter())
        handler._travel_agent = True  # type: ignore[attr-defined]
        root.addHandler(handler)
    # uvicorn's own handlers lack the request_id field; let its records flow through ours.
    for name in ("uvicorn", "uvicorn.error", "uvicorn.access"):
        lg = logging.getLogger(name)
        lg.handlers.clear()
        lg.propagate = True


Scope = dict[str, Any]


class RequestIdMiddleware:
    """Pure ASGI middleware: one request_id per request, echoed back as X-Request-ID."""

    def __init__(self, app: Any) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Any, send: Any) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        incoming = next(
            (
                v.decode("latin-1")
                for k, v in scope.get("headers", [])
                if k == REQUEST_ID_HEADER.encode()
            ),
            None,
        )
        request_id = incoming.strip()[:64] if incoming and incoming.strip() else new_request_id()
        token = request_id_var.set(request_id)
        # Also on the scope: Starlette's outermost 500 handler runs after the contextvar is reset.
        scope.setdefault("state", {})["request_id"] = request_id

        async def send_with_header(message: Scope) -> None:
            if message["type"] == "http.response.start":
                headers = list(message.get("headers", []))
                headers.append((REQUEST_ID_HEADER.encode(), request_id.encode("latin-1")))
                message["headers"] = headers
            await send(message)

        try:
            await self.app(scope, receive, send_with_header)
        finally:
            request_id_var.reset(token)
