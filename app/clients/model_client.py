"""ModelClient: one door to every ML model (Backend Guide section 10.1).

predict(model, items):
  1. USE_STUB_<MODEL> true  -> run the stub.
  2. otherwise POST {items} to MODEL_BASE_URL/predict/<model> with MODEL_TIMEOUT_MS per batch,
     validate the body against contracts/models/<model>.output.json and check one output per input.
  3. any failure (connection, timeout, HTTP error, bad JSON, schema violation, wrong length)
     -> log it, run the stub, continue. A model never kills a request (golden rule 4).
Whenever the stub answered, the result carries the matching warning code for the response.

MODEL_TIMEOUT_MS is a hard limit on the WHOLE call (DNS, connect, send, read, parse, validate),
not per connection phase: the HTTP round trip runs in a worker thread and predict() waits for it
at most that long, then falls back to the stub. A call that overran keeps running in its thread
until httpx's own (equal) phase timeouts fire; its answer is dropped. Without this, a refused
connection to "localhost" took over 600 ms on Windows (IPv6 then IPv4), so the default
MODEL_BASE_URL is 127.0.0.1. On this Windows PC a connect to a closed loopback port is not even
refused: Python's socket waits until its timeout, so every call to an absent ML server would cost
the full limit. After such a connection failure the server is therefore left alone for
UNREACHABLE_HOLD_S (the stub answers at once, error "ml server unreachable, held until ...");
the next call after that tries the server again.
"""

from __future__ import annotations

import copy
import json
import logging
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from functools import cache
from pathlib import Path
from types import TracebackType
from typing import Any

import httpx
from jsonschema import Draft202012Validator

from app.core.config import MODEL_NAMES, Settings, get_settings
from app.stubs import STUBS
from app.stubs._base import Items

log = logging.getLogger(__name__)

CONTRACTS_DIR = Path(__file__).resolve().parents[2] / "contracts" / "models"

# Warning code added to the response when the stub (or fallback) answered. eta shows through
# traffic_unavailable; lastmile and rank have no code (last_mile.is_estimate and the unchanged
# order already say it).
STUB_WARNING: dict[str, str | None] = {
    "crowd": "crowd_is_estimate",
    "delay": "delay_is_estimate",
    "safety": "safety_is_estimate",
    "fare": "fare_is_estimate",
    "eta": "traffic_unavailable",
    "lastmile": None,
    "rank": None,
}


UNREACHABLE_HOLD_S = 30.0  # after a connection failure: stubs only, no connection attempts
_CONNECTION_FAILURES = (httpx.ConnectError, httpx.ConnectTimeout, TimeoutError)


class ContractError(ValueError):
    """The remote response does not match contracts/models."""


class ServerUnreachable(ConnectionError):
    """The ML server failed to connect recently; held for UNREACHABLE_HOLD_S (no attempt made)."""


@cache
def load_schema(model: str, kind: str) -> dict[str, Any]:
    path = CONTRACTS_DIR / f"{model}.{kind}.json"
    schema: dict[str, Any] = json.loads(path.read_text(encoding="utf-8"))
    return schema


@cache
def _validator(model: str, kind: str) -> Draft202012Validator:
    return Draft202012Validator(load_schema(model, kind))


def validate_payload(model: str, kind: str, payload: Any) -> None:
    """Raise ContractError listing the first violations of <model>.<kind>.json."""
    errors = sorted(_validator(model, kind).iter_errors(payload), key=lambda e: list(e.path))
    if errors:
        detail = "; ".join(
            f"{'/'.join(str(p) for p in e.path) or '<root>'}: {e.message}" for e in errors[:5]
        )
        raise ContractError(f"{model}.{kind} contract violated: {detail}")


@dataclass
class ModelResult:
    model: str
    items: Items
    used_stub: bool
    latency_ms: int
    error: str | None = None
    model_version: str | None = None
    warning: str | None = None

    @property
    def warnings(self) -> list[str]:
        return [self.warning] if self.warning else []


class ModelClient:
    def __init__(
        self,
        *,
        settings: Settings | None = None,
        base_url: str | None = None,
        timeout_ms: int | None = None,
        use_stub: dict[str, bool] | None = None,
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        cfg = settings or get_settings()
        self.base_url = (base_url or cfg.model_base_url).rstrip("/")
        self.timeout_ms = timeout_ms if timeout_ms is not None else cfg.model_timeout_ms
        self._use_stub = {**cfg.stub_flags(), **(use_stub or {})}
        self._http = httpx.Client(
            base_url=self.base_url,
            timeout=httpx.Timeout(self.timeout_ms / 1000.0),
            transport=transport,
        )
        # One thread per in-flight remote call (the scoring agent sends 5 batches at once);
        # views made by copy.copy share it, so only the original client closes it.
        self._pool = ThreadPoolExecutor(max_workers=8, thread_name_prefix="model")
        # perf_counter() until which the server is left alone (shared by the views: one list, so
        # a view's failure holds the server for every request)
        self._held_until: list[float] = [0.0]
        self.calls: list[ModelResult] = []  # feeds model_call_log once the DB layer exists

    # ------------------------------------------------------------------ lifecycle
    def close(self) -> None:
        self._pool.shutdown(wait=False, cancel_futures=True)
        self._http.close()

    def __enter__(self) -> ModelClient:
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        tb: TracebackType | None,
    ) -> None:
        self.close()

    # ------------------------------------------------------------------ API
    def use_stub(self, model: str) -> bool:
        return self._use_stub[model]

    def stubs_only(self) -> ModelClient:
        """A view of this client that answers every model with its stub (orchestrator fallback).

        Shares the HTTP pool and the `calls` log; close only the original client.
        """
        view = copy.copy(self)
        view._use_stub = dict.fromkeys(self._use_stub, True)
        return view

    def for_request(self) -> ModelClient:
        """A view for one request: same settings and HTTP pool, its own empty `calls` log.

        The API keeps one ModelClient for the app's lifetime (building one costs ~0.3 s of TLS
        setup) and gives every /v1/plan request a view, whose calls become model_call_log rows.
        Close only the original client.
        """
        view = copy.copy(self)
        view.calls = []
        return view

    def predict(self, model: str, items: Items) -> ModelResult:
        if model not in MODEL_NAMES:
            raise ValueError(f"unknown model {model!r}; expected one of {MODEL_NAMES}")
        started = time.perf_counter()
        error: str | None = None

        if not items:
            return self._record(ModelResult(model, [], used_stub=False, latency_ms=0))

        if self.use_stub(model):
            out, used_stub = STUBS[model](items), True
        else:
            try:
                out, used_stub = self._call_remote_within_deadline(model, items), False
            except Exception as exc:  # noqa: BLE001 - any failure falls back, by design
                error = f"{type(exc).__name__}: {exc}"
                log.warning("model %s failed, using stub: %s", model, error)
                out, used_stub = STUBS[model](items), True

        latency_ms = int((time.perf_counter() - started) * 1000)
        return self._record(
            ModelResult(
                model=model,
                items=out,
                used_stub=used_stub,
                latency_ms=latency_ms,
                error=error,
                model_version=_version_of(out),
                warning=STUB_WARNING[model] if used_stub else None,
            )
        )

    # ------------------------------------------------------------------ internals
    def _call_remote_within_deadline(self, model: str, items: Items) -> Items:
        """The whole remote call, or TimeoutError once MODEL_TIMEOUT_MS has passed.

        ServerUnreachable (no attempt at all) while a recent connection failure holds the server.
        """
        now = time.perf_counter()
        if now < self._held_until[0]:
            left = self._held_until[0] - now
            raise ServerUnreachable(f"ml server unreachable, held for another {left:.0f} s")
        future = self._pool.submit(self._call_remote, model, items)
        try:
            return future.result(timeout=self.timeout_ms / 1000.0)
        except TimeoutError as exc:
            future.cancel()  # a call still queued never starts; a running one is left to finish
            self._hold("no answer within the time limit")
            raise TimeoutError(f"no answer within {self.timeout_ms} ms") from exc
        except _CONNECTION_FAILURES as exc:
            self._hold(f"{type(exc).__name__}: {exc}")
            raise

    def _hold(self, why: str) -> None:
        self._held_until[0] = time.perf_counter() + UNREACHABLE_HOLD_S
        log.warning(
            "ml server %s: %s; answering from the stubs for the next %.0f s",
            self.base_url,
            why,
            UNREACHABLE_HOLD_S,
        )

    def _call_remote(self, model: str, items: Items) -> Items:
        response = self._http.post(f"/predict/{model}", json={"items": items})
        response.raise_for_status()
        payload = response.json()
        validate_payload(model, "output", payload)
        out: Items = payload["items"]
        if len(out) != len(items):
            raise ContractError(f"{model}: expected {len(items)} outputs, got {len(out)}")
        return out

    def _record(self, result: ModelResult) -> ModelResult:
        self.calls.append(result)
        log.info(
            "model=%s used_stub=%s version=%s latency_ms=%d n=%d",
            result.model,
            result.used_stub,
            result.model_version,
            result.latency_ms,
            len(result.items),
        )
        return result


def _version_of(items: Items) -> str | None:
    if not items:
        return None
    version = items[0].get("model_version")
    return str(version) if version is not None else None
