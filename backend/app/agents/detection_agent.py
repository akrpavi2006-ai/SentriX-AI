"""Agent 1: Detection Agent — Hybrid rule-based threshold + statistical z-score + Isolation Forest detection."""

from __future__ import annotations

import time
import uuid

from app.config import get_settings
from app.detection.baseline import MONITORED_METRICS, compute_baselines, compute_zscore
from app.detection.isolation_forest import score_with_isolation_forest
from app.detection.rules import classify_threshold, merge_severity
from app.schemas.anomaly import AnomalyRecord, BaselineStats, DetectionMethod, SeverityLevel
from app.schemas.investigation import AgentExecutionTrace, TimelineEvent
from app.schemas.metrics import MetricPoint
from app.utils.security import assert_tool_allowed
from app.utils.timestamps import utc_now_iso


def run_detection_scan(
    history: list[MetricPoint],
    current: MetricPoint,
) -> tuple[list[AnomalyRecord], list[BaselineStats], AgentExecutionTrace, list[TimelineEvent]]:
    """Evaluate current snapshot against rolling baselines, rules, and Isolation Forest."""
    started = utc_now_iso()
    t0 = time.perf_counter()
    assert_tool_allowed("read_metrics_current")
    assert_tool_allowed("read_baseline_stats")

    settings = get_settings()
    baselines = compute_baselines(history)
    ml_flagged_global, ml_score, feature_devs = score_with_isolation_forest(history, current)

    anomalies: list[AnomalyRecord] = []
    timeline: list[TimelineEvent] = []

    for metric_name, service_name, unit in MONITORED_METRICS:
        value = float(getattr(current, metric_name))
        baseline = baselines[metric_name]
        zscore = compute_zscore(value, baseline)
        breached, rule_severity, rule_reason = classify_threshold(metric_name, value, settings)

        # Minimum operational floor prevents false-positive z-score / ML alerts on healthy fluctuations
        MIN_ALERT_FLOOR = {
            "cpu_percent": 60.0,
            "memory_percent": 70.0,
            "api_latency_ms": 350.0,
            "db_latency_ms": 150.0,
            "http_error_count": 5.0,
            "http_error_rate": 0.03,
            "http_request_count": 300.0,
        }
        meets_floor = (
            value <= 0.97 if metric_name == "service_availability" else value >= MIN_ALERT_FLOOR.get(metric_name, 0.0)
        )

        # For service_availability, lower is worse; for others, higher is worse
        adverse_z = -zscore if metric_name == "service_availability" else zscore
        stat_flagged = meets_floor and adverse_z >= 3.0 and (
            (metric_name == "http_error_rate" and value >= 0.03)
            or (metric_name == "service_availability" and value <= 0.97)
            or (metric_name not in ("http_error_rate", "service_availability") and abs(value - baseline.mean) > 10.0)
        )

        # Per-feature contribution to global Isolation Forest flag (respecting operational floor)
        feat_dev = feature_devs.get(metric_name, 0.0)
        ml_metric_flagged = meets_floor and ml_flagged_global and feat_dev >= 2.2

        if not (breached or stat_flagged or ml_metric_flagged):
            continue

        # Combine detection method transparently
        if breached and ml_metric_flagged:
            method: DetectionMethod = "HYBRID"
        elif breached:
            method = "RULE_THRESHOLD"
        elif ml_metric_flagged:
            method = "ISOLATION_FOREST"
        else:
            method = "STATISTICAL_ZSCORE"

        severity: SeverityLevel = rule_severity
        if severity == "Normal":
            severity = "High" if (adverse_z >= 4.5 or ml_score >= 0.78) else "Medium"
        elif ml_metric_flagged and ml_score >= 0.85:
            severity = merge_severity(severity, "High")

        dev_pct = (
            round(((value - baseline.mean) / baseline.mean) * 100.0, 1)
            if abs(baseline.mean) > 1e-6
            else round(value * 100.0, 1)
        )
        combined_score = round(
            min(
                1.0,
                max(
                    ml_score if ml_metric_flagged else 0.0,
                    min(1.0, abs(zscore) / 6.0),
                    0.95 if severity == "Critical" else (0.78 if severity == "High" else 0.55),
                ),
            ),
            4,
        )

        explanation_parts = [rule_reason]
        if ml_metric_flagged:
            explanation_parts.append(f"Isolation Forest flagged multivariate anomaly (score={ml_score:.2f}, z={zscore:.2f})")
        elif stat_flagged:
            explanation_parts.append(f"Statistical deviation z={zscore:.2f} from rolling mean {baseline.mean:.2f} {unit}")
        if breached and not ml_metric_flagged:
            explanation_parts.append("Threshold breach detected deterministically")

        rec = AnomalyRecord(
            anomaly_id=f"ano-{uuid.uuid4().hex[:8]}",
            metric_name=metric_name,
            service_name=service_name,
            observed_value=round(value, 4),
            baseline_value=round(baseline.mean, 4),
            deviation_pct=dev_pct,
            anomaly_score=combined_score,
            severity=severity,
            detection_method=method,
            threshold_breached=breached,
            ml_flagged=ml_metric_flagged,
            status="active",
            data_source=current.data_source,
            explanation=". ".join(explanation_parts) + ".",
            detected_at=current.timestamp,
            raw_zscore=round(zscore, 2),
            simulation_run_id=current.simulation_run_id,
            simulation_scenario=current.active_scenario,
        )
        anomalies.append(rec)
        timeline.append(
            TimelineEvent(
                event_id=f"evt-{uuid.uuid4().hex[:8]}",
                timestamp=current.timestamp,
                agent="Detection Agent",
                event_type="detection",
                title=f"{severity} anomaly on {metric_name} ({service_name})",
                details=rec.explanation,
                source=current.data_source,
            )
        )

    duration_ms = round((time.perf_counter() - t0) * 1000.0, 2)
    summary = (
        f"Detected {len(anomalies)} anomalous signal(s) (Isolation Forest global score={ml_score:.2f}, flagged={ml_flagged_global})."
        if anomalies
        else f"All 8 monitored metrics within nominal baselines (Isolation Forest score={ml_score:.2f})."
    )
    trace = AgentExecutionTrace(
        agent_name="Detection Agent",
        status="completed",
        started_at=started,
        completed_at=utc_now_iso(),
        duration_ms=duration_ms,
        tools_used=["read_metrics_current", "read_baseline_stats"],
        output_summary=summary,
        details={
            "anomaly_count": len(anomalies),
            "ml_global_flagged": ml_flagged_global,
            "ml_score": ml_score,
            "data_source": current.data_source,
            "simulation_run_id": current.simulation_run_id,
        },
    )
    return anomalies, list(baselines.values()), trace, timeline
