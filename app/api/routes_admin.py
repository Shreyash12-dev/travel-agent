"""Admin routes: GET /health (Postgres and Redis) and GET /v1/models/status (versions, stub flags).

/internal/live-events joins this file with the Monitoring agent (week 6).
"""

from __future__ import annotations

import asyncio
import json
from datetime import datetime
from pathlib import Path
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from app.core.config import MODEL_NAMES, Settings, get_settings
from app.data import cache, db
from app.schemas.common import IST
from app.stubs import MODEL_VERSIONS

router = APIRouter(tags=["admin"])


class CheckOut(BaseModel):
    ok: bool
    latency_ms: int
    error: str | None = None


class HealthOut(BaseModel):
    status: str  # ok | degraded
    version: str
    time: datetime
    checks: dict[str, CheckOut]


class ModelStatus(BaseModel):
    name: str
    uses_stub: bool
    source: str  # stub | remote
    model_version: str | None
    stub_version: str
    registry_version: str | None = None
    warning_when_stub: str | None = None


class ModelsStatusOut(BaseModel):
    model_base_url: str
    timeout_ms: int
    registry_path: str
    registry_found: bool
    models: list[ModelStatus]


def read_registry(path: str) -> dict[str, Any] | None:
    """The ML person's registry.json ({model: {current, previous}}) if a copy exists locally."""
    file = Path(path)
    if not file.is_file():
        return None
    try:
        data: dict[str, Any] = json.loads(file.read_text(encoding="utf-8"))
        return data
    except (OSError, ValueError):
        return None


@router.get("/health", response_model=HealthOut, responses={503: {"model": HealthOut}})
async def health(
    request: Request, settings: Annotated[Settings, Depends(get_settings)]
) -> JSONResponse:
    pg, rd = await asyncio.gather(
        db.check_postgres(request.app.state.engine), cache.check_redis(request.app.state.redis)
    )
    checks = {"postgres": pg, "redis": rd}
    all_ok = all(c.ok for c in checks.values())
    body = HealthOut(
        status="ok" if all_ok else "degraded",
        version=settings.app_version,
        time=datetime.now(IST),
        checks={
            k: CheckOut(ok=c.ok, latency_ms=c.latency_ms, error=c.error) for k, c in checks.items()
        },
    )
    return JSONResponse(status_code=200 if all_ok else 503, content=body.model_dump(mode="json"))


@router.get("/v1/models/status", response_model=ModelsStatusOut)
def models_status(settings: Annotated[Settings, Depends(get_settings)]) -> ModelsStatusOut:
    from app.clients.model_client import STUB_WARNING  # local import keeps startup light

    registry = read_registry(settings.registry_path)
    models: list[ModelStatus] = []
    for name in MODEL_NAMES:
        uses_stub = settings.use_stub(name)
        entry = (registry or {}).get(name) or {}
        registry_version = entry.get("current") if isinstance(entry, dict) else None
        if registry_version is not None and not str(registry_version).startswith(f"{name}-"):
            registry_version = f"{name}-{registry_version}"  # registry stores "v0.1.0-rules"
        models.append(
            ModelStatus(
                name=name,
                uses_stub=uses_stub,
                source="stub" if uses_stub else "remote",
                model_version=MODEL_VERSIONS[name] if uses_stub else registry_version,
                stub_version=MODEL_VERSIONS[name],
                registry_version=registry_version,
                warning_when_stub=STUB_WARNING[name],
            )
        )
    return ModelsStatusOut(
        model_base_url=settings.model_base_url,
        timeout_ms=settings.model_timeout_ms,
        registry_path=settings.registry_path,
        registry_found=registry is not None,
        models=models,
    )
