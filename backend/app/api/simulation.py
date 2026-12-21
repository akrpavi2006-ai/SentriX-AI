"""Isolated incident simulation API endpoints."""

from __future__ import annotations

from fastapi import APIRouter

from app.schemas.incident import SimulationStartRequest, SimulationStatusResponse
from app.services.metrics_service import get_metrics_service
from app.services.simulation_service import get_simulation_service

router = APIRouter(prefix="/api/simulation", tags=["simulation"])


@router.post("/start", response_model=SimulationStatusResponse)
def start_simulation(req: SimulationStartRequest) -> SimulationStatusResponse:
    sim = get_simulation_service()
    status = sim.start(
        scenario=req.scenario,
        severity=req.severity,
        duration_seconds=req.duration_seconds,
    )
    # Trigger one metric collection so dashboards immediately display the simulated shift
    get_metrics_service().collect_snapshot(persist=True)
    return SimulationStatusResponse(**status)


@router.post("/stop", response_model=SimulationStatusResponse)
def stop_simulation() -> SimulationStatusResponse:
    sim = get_simulation_service()
    status = sim.stop()
    get_metrics_service().collect_snapshot(persist=True)
    return SimulationStatusResponse(**status)


@router.get("/status", response_model=SimulationStatusResponse)
def get_simulation_status() -> SimulationStatusResponse:
    return SimulationStatusResponse(**get_simulation_service().get_status())
