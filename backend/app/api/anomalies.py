"""Anomaly detection API endpoints with filtering and live scan trigger."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException, Query

from app.schemas.anomaly import AnomalyListResponse, AnomalyRecord
from app.services.investigation_service import get_investigation_service
from app.storage.repository import get_repository
from app.utils.security import sanitize_identifier

router = APIRouter(prefix="/api/anomalies", tags=["anomalies"])


@router.get("", response_model=AnomalyListResponse)
def list_anomalies(
    severity: str | None = Query(default=None),
    status: str | None = Query(default=None),
    metric: str | None = Query(default=None),
    date: str | None = Query(default=None, description="UTC date prefix YYYY-MM-DD"),
    simulation_run_id: str | None = Query(default=None),
    scan_now: bool = Query(default=False, description="Run fresh read-only detection pass first"),
) -> AnomalyListResponse:
    from app.services.simulation_service import get_simulation_service

    inv_svc = get_investigation_service()
    if scan_now or get_simulation_service().is_active() or not inv_svc._latest_baselines:
        _, baselines = inv_svc.run_live_detection()
    else:
        baselines = inv_svc._latest_baselines
    repo = get_repository()
    items = repo.list_anomalies(
        severity=severity or None,
        status=status or None,
        metric_name=sanitize_identifier(metric) if metric else None,
        date_prefix=sanitize_identifier(date) if date else None,
        simulation_run_id=sanitize_identifier(simulation_run_id) if simulation_run_id else None,
        limit=200,
    )
    return AnomalyListResponse(count=len(items), anomalies=items, baselines=baselines)


@router.get("/{anomaly_id}", response_model=AnomalyRecord)
def get_anomaly(anomaly_id: str) -> AnomalyRecord:
    clean_id = sanitize_identifier(anomaly_id)
    rec = get_repository().get_anomaly(clean_id)
    if not rec:
        raise HTTPException(status_code=404, detail=f"Anomaly '{clean_id}' not found.")
    return rec
