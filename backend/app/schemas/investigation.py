"""Schemas for multi-agent investigation workflows, timelines, correlation graphs, and audit logs."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field

from app.schemas.anomaly import AnomalyRecord
from app.schemas.diagnosis import DiagnosisReport, EvidenceItem
from app.schemas.incident import LogEntry


class TimelineEvent(BaseModel):
    """Chronological event in an investigation timeline."""

    event_id: str
    timestamp: str
    agent: str
    event_type: Literal["detection", "metric", "log", "correlation", "diagnosis", "security"]
    title: str
    details: str
    source: str = "REAL"


class CorrelationNode(BaseModel):
    """Node in the evidence-based service/metric correlation graph."""

    id: str
    label: str
    node_type: Literal["service", "metric", "symptom", "suspected_cause"]
    severity: str = "Normal"
    observed_value: str | None = None


class CorrelationEdge(BaseModel):
    """Directed edge representing temporal or dependency relationship (not proven causation)."""

    source: str
    target: str
    relation: str
    strength: float = Field(ge=0.0, le=1.0)
    temporal_order: str


class CorrelationResult(BaseModel):
    """Structured output of Correlation Agent."""

    correlated_events: list[str] = Field(default_factory=list)
    suspected_dependency: str | None = None
    temporal_relationships: list[str] = Field(default_factory=list)
    supporting_evidence: list[str] = Field(default_factory=list)
    alternative_explanations: list[str] = Field(default_factory=list)
    nodes: list[CorrelationNode] = Field(default_factory=list)
    edges: list[CorrelationEdge] = Field(default_factory=list)
    simulation_run_id: str | None = None
    causation_caveat: str = (
        "Temporal coincidence alone does not prove causation; dependency and log evidence are required."
    )


class AgentExecutionTrace(BaseModel):
    """Execution audit entry for a single LangGraph agent node."""

    agent_name: Literal["Detection Agent", "Investigation Agent", "Correlation Agent", "Diagnosis Agent"]
    status: Literal["idle", "running", "completed", "failed"]
    started_at: str | None = None
    completed_at: str | None = None
    duration_ms: float | None = None
    tools_used: list[str] = Field(default_factory=list)
    output_summary: str = ""
    details: dict[str, Any] = Field(default_factory=dict)


class AuditLogRecord(BaseModel):
    """Immutable read-only security audit entry."""

    audit_id: str
    timestamp: str
    actor: str
    action: str
    resource: str
    access_mode: Literal["READ_ONLY", "ISOLATED_SIMULATION"] = "READ_ONLY"
    status: Literal["ALLOWED", "BLOCKED", "COMPLETED", "ERROR"] = "COMPLETED"
    details: str = ""


class InvestigationStartRequest(BaseModel):
    """Request body for POST /api/investigations/start."""

    anomaly_id: str | None = None
    simulation_run_id: str | None = None
    trigger_reason: str = "Manual operator investigation trigger"
    include_recent_seconds: int = Field(default=300, ge=30, le=3600)


class InvestigationRecord(BaseModel):
    """Complete record of an autonomous multi-agent investigation."""

    investigation_id: str
    incident_id: str | None = None
    trigger_reason: str
    status: Literal["running", "completed", "inconclusive", "failed"]
    data_source: str
    simulation_active: bool = False
    simulation_scenario: str | None = None
    simulation_run_id: str | None = None
    related_services: list[str] = Field(default_factory=list)
    detected_anomalies: list[AnomalyRecord] = Field(default_factory=list)
    relevant_logs: list[LogEntry] = Field(default_factory=list)
    metric_observations: list[dict[str, Any]] = Field(default_factory=list)
    evidence: list[EvidenceItem] = Field(default_factory=list)
    timeline: list[TimelineEvent] = Field(default_factory=list)
    correlation: CorrelationResult | None = None
    diagnosis: DiagnosisReport | None = None
    agent_traces: list[AgentExecutionTrace] = Field(default_factory=list)
    created_at: str
    completed_at: str | None = None
    read_only_verified: bool = True


class InvestigationListResponse(BaseModel):
    """Payload returned by GET /api/investigations."""

    count: int
    investigations: list[InvestigationRecord]


class ReportSummary(BaseModel):
    """Stored investigation report summary returned by GET /api/reports."""

    report_id: str
    investigation_id: str
    title: str
    root_cause_hypothesis: str
    severity: str
    confidence_score: float
    evidence_coverage: float
    reasoning_engine: str
    data_source: str
    simulation_run_id: str | None = None
    simulation_scenario: str | None = None
    status: str
    created_at: str
    full_report: dict[str, Any] = Field(default_factory=dict)


class ReportListResponse(BaseModel):
    """Payload returned by GET /api/reports."""

    count: int
    reports: list[ReportSummary]
