"""Agent 2: Investigation Agent — Collects read-only metrics, logs, related services, and chronological timeline."""

from __future__ import annotations

import time
import uuid
from typing import Any

from app.schemas.anomaly import AnomalyRecord
from app.schemas.diagnosis import EvidenceItem
from app.schemas.incident import LogEntry
from app.schemas.investigation import AgentExecutionTrace, TimelineEvent
from app.schemas.metrics import MetricPoint
from app.services.log_service import get_log_service
from app.utils.security import assert_tool_allowed
from app.utils.timestamps import utc_now_iso


def run_investigation_agent(
    investigation_id: str,
    anomalies: list[AnomalyRecord],
    history: list[MetricPoint],
    current: MetricPoint,
    simulation_run_id: str | None = None,
    incident_id: str | None = None,
    window_start: str | None = None,
    window_end: str | None = None,
) -> tuple[
    list[str],
    list[LogEntry],
    list[dict[str, Any]],
    list[EvidenceItem],
    list[TimelineEvent],
    AgentExecutionTrace,
]:
    """Gather read-only contextual metrics and structured logs strictly isolated to the current run and window."""
    started = utc_now_iso()
    t0 = time.perf_counter()
    assert_tool_allowed("read_metrics_history")
    assert_tool_allowed("read_application_logs")
    assert_tool_allowed("read_service_health")

    active_run_id = simulation_run_id if simulation_run_id is not None else current.simulation_run_id
    is_simulated = bool(current.simulation_active or active_run_id)

    # Filter anomalies defensively so stale anomalies from another run cannot enter
    scoped_anomalies = [
        a
        for a in anomalies
        if (active_run_id is not None and a.simulation_run_id == active_run_id)
        or (active_run_id is None and a.data_source != "SIMULATED")
    ]

    log_svc = get_log_service()
    if is_simulated and active_run_id:
        run_logs = log_svc.get_recent_logs(
            limit=60,
            simulation_run_id=active_run_id,
            since_timestamp=window_start,
            until_timestamp=window_end,
        )
    else:
        run_logs = log_svc.get_recent_logs(
            limit=60,
            exclude_simulated=True,
            since_timestamp=window_start,
            until_timestamp=window_end,
        )

    # Derive related services strictly from current-run anomalies and current-run warning/error logs
    anomaly_services = {a.service_name for a in scoped_anomalies}
    log_error_services = {
        lg.service
        for lg in run_logs
        if lg.level in ("WARN", "ERROR", "CRITICAL") and lg.service != "incident-simulator"
    }
    related_services = sorted(anomaly_services | log_error_services)

    relevant_logs = [
        lg
        for lg in run_logs
        if lg.service != "incident-simulator"
        and (
            lg.level in ("WARN", "ERROR", "CRITICAL")
            or lg.service in anomaly_services
        )
    ][:25]

    evidence: list[EvidenceItem] = []
    timeline: list[TimelineEvent] = []
    metric_observations: list[dict[str, Any]] = []

    for ano in scoped_anomalies:
        ev_id = f"ev-m-{uuid.uuid4().hex[:6]}"
        obs = {
            "evidence_id": ev_id,
            "metric_name": ano.metric_name,
            "service": ano.service_name,
            "baseline": ano.baseline_value,
            "observed": ano.observed_value,
            "deviation_pct": ano.deviation_pct,
            "severity": ano.severity,
            "method": ano.detection_method,
            "data_source": ano.data_source,
            "simulation_run_id": active_run_id,
            "incident_id": incident_id,
            "timestamp": ano.detected_at,
        }
        metric_observations.append(obs)
        evidence.append(
            EvidenceItem(
                evidence_id=ev_id,
                category="metric",
                source=f"{ano.service_name}:{ano.metric_name}",
                timestamp=ano.detected_at,
                summary=f"{ano.metric_name} deviated from baseline {ano.baseline_value} to {ano.observed_value} ({ano.deviation_pct:+.1f}%) [{ano.detection_method}]",
                value=str(ano.observed_value),
                supports_root_cause=True,
                data_source=ano.data_source,
                simulation_run_id=active_run_id,
                incident_id=incident_id,
                service_name=ano.service_name,
                metric_name=ano.metric_name,
            )
        )
        timeline.append(
            TimelineEvent(
                event_id=f"evt-{uuid.uuid4().hex[:8]}",
                timestamp=ano.detected_at,
                agent="Investigation Agent",
                event_type="metric",
                title=f"Metric evidence collected: {ano.metric_name}",
                details=f"Observed {ano.observed_value} vs baseline {ano.baseline_value} ({ano.data_source}, run={active_run_id or 'REAL'}).",
                source=ano.data_source,
            )
        )

    # Collect corroborating ERROR/CRITICAL/WARN logs from THIS run only
    for lg in relevant_logs:
        if lg.level in ("ERROR", "CRITICAL", "WARN"):
            ev_id = f"ev-l-{uuid.uuid4().hex[:6]}"
            evidence.append(
                EvidenceItem(
                    evidence_id=ev_id,
                    category="log",
                    source=f"log:{lg.service}",
                    timestamp=lg.timestamp,
                    summary=f"[{lg.level}] {lg.message}",
                    value=lg.level,
                    supports_root_cause=True,
                    data_source=lg.source,
                    simulation_run_id=lg.simulation_run_id,
                    incident_id=incident_id,
                    service_name=lg.service,
                )
            )
            timeline.append(
                TimelineEvent(
                    event_id=f"evt-{uuid.uuid4().hex[:8]}",
                    timestamp=lg.timestamp,
                    agent="Investigation Agent",
                    event_type="log",
                    title=f"{lg.level} log from {lg.service}",
                    details=lg.message,
                    source=lg.source,
                )
            )

    # Check contradicting observations strictly for DB slowness hypotheses:
    # Only flag healthy DB latency as contradicting when current-run logs actually allege a DB timeout/pool issue.
    metric_names = {a.metric_name for a in scoped_anomalies}
    has_db_log_claim = any(
        ("postgres" in lg.service.lower() or "database timeout" in lg.message.lower() or "pool timeout" in lg.message.lower())
        for lg in relevant_logs
    )
    if has_db_log_claim and "db_latency_ms" not in metric_names and current.db_latency_ms < 120.0:
        ev_id = f"ev-c-{uuid.uuid4().hex[:6]}"
        evidence.append(
            EvidenceItem(
                evidence_id=ev_id,
                category="contradicting",
                source="postgres-db:db_latency_ms",
                timestamp=current.timestamp,
                summary=f"Current-run logs mention database timeouts, but observed DB latency remained healthy ({current.db_latency_ms:.1f} ms).",
                value=f"{current.db_latency_ms:.1f} ms",
                supports_root_cause=False,
                data_source=current.data_source,
                simulation_run_id=active_run_id,
                incident_id=incident_id,
                service_name="postgres-db",
                metric_name="db_latency_ms",
            )
        )

    # Record historical comparison using only baseline real points or same simulation run
    scoped_history = [
        p
        for p in history
        if (not p.simulation_active)
        or (active_run_id is not None and p.simulation_run_id == active_run_id)
    ]
    if len(scoped_history) >= 5:
        prev = scoped_history[-5]
        timeline.append(
            TimelineEvent(
                event_id=f"evt-{uuid.uuid4().hex[:8]}",
                timestamp=current.timestamp,
                agent="Investigation Agent",
                event_type="security",
                title="Read-only isolated historical comparison completed",
                details=(
                    f"Compared current snapshot (run={active_run_id or 'REAL'}) against {len(scoped_history)} isolated samples "
                    f"(baseline API={prev.api_latency_ms:.0f}ms, DB={prev.db_latency_ms:.0f}ms, CPU={prev.cpu_percent:.1f}%, MEM={prev.memory_percent:.1f}%). Zero mutations performed."
                ),
                source=current.data_source,
            )
        )

    duration_ms = round((time.perf_counter() - t0) * 1000.0, 2)
    trace = AgentExecutionTrace(
        agent_name="Investigation Agent",
        status="completed",
        started_at=started,
        completed_at=utc_now_iso(),
        duration_ms=duration_ms,
        tools_used=["read_metrics_history", "read_application_logs", "read_service_health"],
        output_summary=(
            f"Isolated run={active_run_id or 'REAL'}: collected {len(metric_observations)} metric observation(s), "
            f"{len(relevant_logs)} relevant log(s), and {len(evidence)} evidence item(s) across {len(related_services)} service(s)."
        ),
        details={
            "investigation_id": investigation_id,
            "incident_id": incident_id,
            "simulation_run_id": active_run_id,
            "related_services": related_services,
            "evidence_count": len(evidence),
            "log_count": len(relevant_logs),
        },
    )
    return related_services, relevant_logs, metric_observations, evidence, timeline, trace
