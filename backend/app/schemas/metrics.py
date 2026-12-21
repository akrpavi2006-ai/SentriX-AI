"""Schemas for metrics, service health, and monitoring sources."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field

DataSource = Literal["REAL", "SIMULATED", "PROMETHEUS", "MIXED"]
ServiceStatus = Literal["healthy", "degraded", "critical", "unknown"]


class MetricPoint(BaseModel):
    """Single timestamped system & application metric snapshot."""

    timestamp: str
    cpu_percent: float = Field(ge=0.0, le=100.0)
    memory_percent: float = Field(ge=0.0, le=100.0)
    api_latency_ms: float = Field(ge=0.0)
    http_request_count: int = Field(ge=0)
    http_error_count: int = Field(ge=0)
    http_error_rate: float = Field(ge=0.0, le=1.0)
    db_latency_ms: float = Field(ge=0.0)
    service_availability: float = Field(ge=0.0, le=1.0)

    # Explicit source labels per metric group — never misrepresent simulation as real
    host_source: Literal["REAL", "SIMULATED"] = "REAL"
    app_source: Literal["PROMETHEUS", "DEMO_APP", "SIMULATED", "REAL"] = "DEMO_APP"
    data_source: DataSource = "REAL"
    simulation_active: bool = False
    active_scenario: str | None = None
    simulation_run_id: str | None = None


class ServiceHealthItem(BaseModel):
    """Health status of a monitored or isolated demo service."""

    service_id: str
    name: str
    status: ServiceStatus
    availability: float = Field(ge=0.0, le=1.0)
    latency_ms: float | None = None
    error_rate: float | None = None
    source: str
    last_checked: str
    details: str = ""


class CurrentMetricsResponse(BaseModel):
    """Payload returned by GET /api/metrics/current."""

    snapshot: MetricPoint
    services: list[ServiceHealthItem]
    prometheus_connected: bool
    demo_app_connected: bool
    simulation_active: bool
    active_scenario: str | None = None
    data_source_note: str
    collected_at: str


class MetricsHistoryResponse(BaseModel):
    """Payload returned by GET /api/metrics/history."""

    range_label: str
    count: int
    points: list[MetricPoint]
    data_sources_present: list[str]


class PrometheusQueryResponse(BaseModel):
    """Payload returned by GET /api/metrics/prometheus."""

    connected: bool
    prometheus_url: str
    query: str
    result_type: str | None = None
    results: list[dict[str, Any]] = Field(default_factory=list)
    error: str | None = None
    checked_at: str
