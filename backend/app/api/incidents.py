"""Incidents API endpoints."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException

from app.schemas.incident import IncidentListResponse, IncidentRecord
from app.storage.repository import get_repository
from app.utils.security import sanitize_identifier

router = APIRouter(prefix="/api/incidents", tags=["incidents"])


@router.get("", response_model=IncidentListResponse)
def list_incidents() -> IncidentListResponse:
    items = get_repository().list_incidents(limit=150)
    return IncidentListResponse(count=len(items), incidents=items)


@router.get("/{incident_id}", response_model=IncidentRecord)
def get_incident(incident_id: str) -> IncidentRecord:
    clean_id = sanitize_identifier(incident_id)
    rec = get_repository().get_incident(clean_id)
    if not rec:
        raise HTTPException(status_code=404, detail=f"Incident '{clean_id}' not found.")
    return rec
