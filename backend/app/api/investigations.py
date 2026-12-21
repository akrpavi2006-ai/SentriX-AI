"""Multi-agent investigation, timeline, agent status, and audit trail API endpoints."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException, Query

from app.schemas.investigation import (
    InvestigationListResponse,
    InvestigationRecord,
    InvestigationStartRequest,
)
from app.services.investigation_service import get_investigation_service
from app.storage.repository import get_repository
from app.utils.security import sanitize_identifier

router = APIRouter(tags=["investigations"])


@router.post("/api/investigations/start", response_model=InvestigationRecord, status_code=201)
def start_investigation(req: InvestigationStartRequest | None = None) -> InvestigationRecord:
    body = req or InvestigationStartRequest()
    return get_investigation_service().start_investigation(
        trigger_reason=body.trigger_reason,
        anomaly_id=body.anomaly_id,
        simulation_run_id=body.simulation_run_id,
        include_recent_seconds=body.include_recent_seconds,
    )


@router.get("/api/investigations", response_model=InvestigationListResponse)
def list_investigations() -> InvestigationListResponse:
    items = get_repository().list_investigations(limit=100)
    return InvestigationListResponse(count=len(items), investigations=items)


@router.get("/api/investigations/{investigation_id}", response_model=InvestigationRecord)
def get_investigation(investigation_id: str) -> InvestigationRecord:
    clean_id = sanitize_identifier(investigation_id)
    rec = get_repository().get_investigation(clean_id)
    if not rec:
        raise HTTPException(status_code=404, detail=f"Investigation '{clean_id}' not found.")
    return rec


@router.get("/api/investigations/{investigation_id}/timeline")
def get_investigation_timeline(investigation_id: str) -> dict[str, object]:
    clean_id = sanitize_identifier(investigation_id)
    rec = get_repository().get_investigation(clean_id)
    if not rec:
        raise HTTPException(status_code=404, detail=f"Investigation '{clean_id}' not found.")
    return {
        "investigation_id": clean_id,
        "count": len(rec.timeline),
        "timeline": [t.model_dump() for t in rec.timeline],
    }


@router.get("/api/agents/status")
def get_agents_status() -> dict[str, object]:
    return get_investigation_service().get_agents_status()


@router.get("/api/audit-logs")
def list_audit_logs(limit: int = Query(default=100, ge=1, le=500)) -> dict[str, object]:
    logs = get_repository().list_audit_logs(limit=limit)
    return {"count": len(logs), "audit_logs": [lg.model_dump() for lg in logs]}
