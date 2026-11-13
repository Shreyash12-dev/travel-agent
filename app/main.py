"""FastAPI entry point. Run: python -m uvicorn app.main:app --reload --port 8000"""

from __future__ import annotations

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api import routes_admin
from app.core.config import Settings, get_settings
from app.core.errors import register_error_handlers
from app.core.logging import RequestIdMiddleware, setup_logging


def create_app(settings: Settings | None = None) -> FastAPI:
    cfg = settings or get_settings()
    setup_logging(cfg.log_level)

    app = FastAPI(
        title=cfg.app_name,
        version=cfg.app_version,
        description="Backend API for the travel decision agent. Routes live under /v1 and /health.",
    )
    if settings is not None:  # tests pass their own settings; routes resolve them via Depends
        app.dependency_overrides[get_settings] = lambda: cfg

    # Middleware order: the last one added is outermost, so request_id is set before CORS runs
    # and is available to every error handler.
    app.add_middleware(
        CORSMiddleware,
        allow_origins=cfg.cors_origins_list,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
        expose_headers=["X-Request-ID"],
    )
    app.add_middleware(RequestIdMiddleware)
    register_error_handlers(app)

    app.include_router(routes_admin.router)
    return app


app = create_app()
