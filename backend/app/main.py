"""SentriX AI FastAPI application entrypoint."""

from __future__ import annotations

import time
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from prometheus_client import CONTENT_TYPE_LATEST, generate_latest

from app.api import anomalies, health, incidents, investigations, metrics, reports, simulation
from app.config import get_settings
from app.services.log_service import get_log_service
from app.services.metrics_service import get_metrics_service
from app.storage.repository import get_repository
from app.utils.logger import get_logger

logger = get_logger("sentrix.app")


@asynccontextmanager
async def lifespan(_app: FastAPI):
    settings = get_settings()
    logger.info("Starting %s v%s (READ_ONLY=%s)", settings.app_name, settings.app_version, settings.read_only_mode)
    get_repository().log_audit(
        actor="system",
        action="server_start",
        resource="sentrix-backend",
        access_mode="READ_ONLY",
        status="COMPLETED",
        details=f"Started v{settings.app_version}; Gemini configured={settings.gemini_configured}.",
    )
    get_metrics_service().ensure_warmup(min_points=12)
    get_log_service().add_log(
        "INFO",
        "sentrix-backend",
        f"SentriX AI backend initialized (Gemini={'configured' if settings.gemini_configured else 'fallback mode'}, READ_ONLY=true).",
        source="REAL",
    )
    yield
    logger.info("Shutting down %s", settings.app_name)


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(
        title=settings.app_name,
        description="Autonomous System Intelligence — Detect. Investigate. Diagnose. (Strict Read-Only Monitoring & Multi-Agent RCA)",
        version=settings.app_version,
        lifespan=lifespan,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_credentials=True,
        allow_methods=["GET", "POST", "OPTIONS"],
        allow_headers=["*"],
    )

    @app.middleware("http")
    async def telemetry_middleware(request: Request, call_next):
        start = time.perf_counter()
        response = await call_next(request)
        elapsed_ms = (time.perf_counter() - start) * 1000.0
        if request.url.path != "/metrics":
            get_metrics_service().record_backend_request(elapsed_ms, response.status_code)
        response.headers["X-SentriX-Mode"] = "READ_ONLY"
        return response

    app.include_router(health.router)
    app.include_router(metrics.router)
    app.include_router(anomalies.router)
    app.include_router(incidents.router)
    app.include_router(simulation.router)
    app.include_router(investigations.router)
    app.include_router(reports.router)

    @app.get("/metrics", tags=["monitoring"])
    def prometheus_metrics() -> Response:
        return Response(content=generate_latest(), media_type=CONTENT_TYPE_LATEST)

    return app


app = create_app()
