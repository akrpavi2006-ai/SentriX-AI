"""Schemas for incidents, simulation control, and synthetic logs."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

from app.schemas.anomaly import SeverityLevel

ScenarioType = Literal[
    "cpu_spike",
    "memory_spike",
    "slow_api",
    "db_timeout",
    "http_500_spike",
    "dependency_failure",
]


class LogEntry(BaseModel):
    """Structured operational or synthetic demo application log line."""

    log_id: str
    timestamp: str
    level: Literal["INFO", "WARN", "ERROR", "CRITICAL"]
    service: str
    message: str
    source: Literal["REAL", "SIMULATED", "DEMO_APP"] = "REAL"
    trace_id: str | None = None
    simulation_run_id: str | None = None
    simulation_scenario: str | None = None
    metadata: dict[str, str | int | float | bool] = Field(default_factory=dict)


class IncidentRecord(BaseModel):
    """Correlated incident record grouping related anomalies."""

    incident_id: str
    title: str
    severity: SeverityLevel
    status: Literal["open", "investigating", "diagnosed", "inconclusive", "closed"]
    affected_services: list[str]
    anomaly_ids: list[str]
    data_source: str
    simulation_scenario: str | None = None
    simulation_run_id: str | None = None
    summary: str
    created_at: str
    updated_at: str


class IncidentListResponse(BaseModel):
    """Payload returned by GET /api/incidents."""

    count: int
    incidents: list[IncidentRecord]


class SimulationStartRequest(BaseModel):
    """Request body for POST /api/simulation/start."""

    scenario: ScenarioType
    severity: Literal["Low", "Medium", "High", "Critical"] = "High"
    duration_seconds: int = Field(default=300, ge=15, le=3600)


class SimulationStatusResponse(BaseModel):
    """Payload returned by GET /api/simulation/status."""

    active: bool
    simulation_run_id: str | None = None
    scenario: ScenarioType | None = None
    severity: str | None = None
    started_at: str | None = None
    expires_at: str | None = None
    isolation_notice: str = (
        "SIMULATED DATA ONLY: Runs inside isolated synthetic generator/demo environment. "
        "Does not modify the host OS or any external monitored service."
    )
    available_scenarios: list[dict[str, str]] = Field(default_factory=list)
    recent_generated_logs: list[LogEntry] = Field(default_factory=list)
    latest_simulated_metrics: dict[str, float | int | str] | None = None
