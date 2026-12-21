"""Investigation reports API endpoints."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException

from app.schemas.investigation import ReportListResponse, ReportSummary
from app.storage.repository import get_repository
from app.utils.security import sanitize_identifier

router = APIRouter(prefix="/api/reports", tags=["reports"])


@router.get("", response_model=ReportListResponse)
def list_reports() -> ReportListResponse:
    items = get_repository().list_reports(limit=150)
    return ReportListResponse(count=len(items), reports=items)


@router.get("/{report_id}", response_model=ReportSummary)
def get_report(report_id: str) -> ReportSummary:
    clean_id = sanitize_identifier(report_id)
    rec = get_repository().get_report(clean_id)
    if not rec:
        raise HTTPException(status_code=404, detail=f"Report '{clean_id}' not found.")
    return rec
