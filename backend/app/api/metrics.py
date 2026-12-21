"""Metrics endpoints (real psutil, Prometheus query, history, and Prometheus exposition)."""

from __future__ import annotations

from fastapi import APIRouter, Query

from app.schemas.metrics import (
    CurrentMetricsResponse,
    MetricsHistoryResponse,
    PrometheusQueryResponse,
)
from app.services.log_service import get_log_service
from app.services.metrics_service import get_metrics_service
from app.services.prometheus_service import get_prometheus_service
from app.utils.security import sanitize_identifier

router = APIRouter(prefix="/api", tags=["metrics"])

RANGE_LIMITS = {
    "5m": 15,
    "15m": 30,
    "30m": 60,
    "1h": 120,
    "6h": 240,
}


@router.get("/metrics/current", response_model=CurrentMetricsResponse)
def get_current_metrics() -> CurrentMetricsResponse:
    svc = get_metrics_service()
    svc.ensure_warmup(min_points=12)
    payload = svc.collect_snapshot(persist=True)
    return CurrentMetricsResponse(**payload)


@router.get("/metrics/history", response_model=MetricsHistoryResponse)
def get_metrics_history(
    range_label: str = Query(default="15m", alias="range"),
    limit: int | None = Query(default=None, ge=5, le=300),
) -> MetricsHistoryResponse:
    svc = get_metrics_service()
    svc.ensure_warmup(min_points=12)
    count_limit = limit or RANGE_LIMITS.get(range_label, 40)
    points = svc.get_history(limit=count_limit)
    sources = sorted({p.data_source for p in points})
    return MetricsHistoryResponse(
        range_label=range_label,
        count=len(points),
        points=points,
        data_sources_present=sources,
    )


@router.get("/metrics/prometheus", response_model=PrometheusQueryResponse)
def query_prometheus(query: str = Query(default="up", min_length=1, max_length=256)) -> PrometheusQueryResponse:
    res = get_prometheus_service().query(query)
    return PrometheusQueryResponse(**res)


@router.get("/logs")
def get_logs(
    limit: int = Query(default=50, ge=1, le=200),
    source: str | None = Query(default=None),
    service: str | None = Query(default=None),
    min_level: str | None = Query(default=None),
    simulation_run_id: str | None = Query(default=None),
) -> dict[str, object]:
    clean_service = sanitize_identifier(service) if service else None
    clean_run = sanitize_identifier(simulation_run_id) if simulation_run_id else None
    logs = get_log_service().get_recent_logs(
        limit=limit,
        source=source,
        service=clean_service or None,
        min_level=min_level,
        simulation_run_id=clean_run or None,
    )
    return {"count": len(logs), "logs": [lg.model_dump() for lg in logs]}
