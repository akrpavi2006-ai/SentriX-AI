"""Schemas for anomaly detection outputs and baselines."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

SeverityLevel = Literal["Critical", "High", "Medium", "Low", "Normal"]
DetectionMethod = Literal["RULE_THRESHOLD", "STATISTICAL_ZSCORE", "ISOLATION_FOREST", "HYBRID"]
AnomalyStatus = Literal["active", "investigating", "resolved"]


class BaselineStats(BaseModel):
    """Rolling statistical baseline for a single metric."""

    metric_name: str
    mean: float
    std: float
    min_value: float
    max_value: float
    sample_count: int
    updated_at: str


class AnomalyRecord(BaseModel):
    """Structured anomaly detected by rules, statistics, or Isolation Forest."""

    anomaly_id: str
    metric_name: str
    service_name: str
    observed_value: float
    baseline_value: float
    deviation_pct: float
    anomaly_score: float = Field(ge=0.0, le=1.0)
    severity: SeverityLevel
    detection_method: DetectionMethod
    threshold_breached: bool
    ml_flagged: bool
    status: AnomalyStatus = "active"
    data_source: str = "REAL"
    explanation: str
    detected_at: str
    raw_zscore: float | None = None
    simulation_run_id: str | None = None
    simulation_scenario: str | None = None


class AnomalyListResponse(BaseModel):
    """Payload returned by GET /api/anomalies."""

    count: int
    anomalies: list[AnomalyRecord]
    baselines: list[BaselineStats] = Field(default_factory=list)
