"""Agent 3: Correlation Agent — Identifies cross-service relationships, temporal ordering, and correlation graph."""

from __future__ import annotations

import time
import uuid

from app.schemas.anomaly import AnomalyRecord
from app.schemas.diagnosis import EvidenceItem
from app.schemas.incident import LogEntry
from app.schemas.investigation import (
    AgentExecutionTrace,
    CorrelationEdge,
    CorrelationNode,
    CorrelationResult,
    TimelineEvent,
)
from app.utils.security import assert_tool_allowed
from app.utils.timestamps import utc_now_iso


def run_correlation_agent(
    anomalies: list[AnomalyRecord],
    logs: list[LogEntry],
    evidence: list[EvidenceItem],
    simulation_run_id: str | None = None,
    incident_id: str | None = None,
) -> tuple[CorrelationResult, list[EvidenceItem], list[TimelineEvent], AgentExecutionTrace]:
    """Correlate ONLY current-run anomalies, service dependencies, and logs without assuming causation."""
    started = utc_now_iso()
    t0 = time.perf_counter()
    assert_tool_allowed("correlate_events")

    # Defense-in-depth: strictly isolate inputs to the requested simulation run (or non-simulated in real mode)
    if simulation_run_id is not None:
        scoped_anomalies = [a for a in anomalies if a.simulation_run_id == simulation_run_id]
        scoped_logs = [lg for lg in logs if lg.simulation_run_id == simulation_run_id and lg.service != "incident-simulator"]
    else:
        scoped_anomalies = [a for a in anomalies if a.data_source != "SIMULATED"]
        scoped_logs = [lg for lg in logs if lg.source != "SIMULATED" and lg.service != "incident-simulator"]

    anomaly_map = {a.metric_name: a for a in scoped_anomalies}
    log_text = " ".join(lg.message.lower() for lg in scoped_logs)
    log_services = {lg.service for lg in scoped_logs if lg.level in ("ERROR", "CRITICAL", "WARN")}

    correlated_events: list[str] = []
    temporal_relationships: list[str] = []
    supporting: list[str] = []
    alternatives: list[str] = []
    nodes: dict[str, CorrelationNode] = {}
    edges: list[CorrelationEdge] = []
    suspected_dependency: str | None = None
    new_evidence: list[EvidenceItem] = []
    timeline: list[TimelineEvent] = []
    now = utc_now_iso()
    data_source = scoped_anomalies[0].data_source if scoped_anomalies else ("SIMULATED" if simulation_run_id else "REAL")

    def ensure_node(node_id: str, label: str, node_type: str, severity: str = "Normal", value: str | None = None) -> None:
        if node_id not in nodes:
            nodes[node_id] = CorrelationNode(
                id=node_id,
                label=label,
                node_type=node_type,  # type: ignore[arg-type]
                severity=severity,
                observed_value=value,
            )

    # Pattern 1: Database latency degradation propagating to API latency & HTTP 500s
    if "db_latency_ms" in anomaly_map and ("api_latency_ms" in anomaly_map or "postgres-db" in log_services):
        db_a = anomaly_map["db_latency_ms"]
        suspected_dependency = "postgres-db -> demo-api" if "api_latency_ms" in anomaly_map else "postgres-db"
        has_db_logs = "timeout" in log_text or "pool" in log_text or "postgres-db" in log_services
        nodes["postgres-db"] = CorrelationNode(
            id="postgres-db",
            label="postgres-db (Suspected Cause)",
            node_type="suspected_cause",
            severity=db_a.severity,
            observed_value=f"{db_a.observed_value:.0f} ms",
        )
        if "api_latency_ms" in anomaly_map:
            api_a = anomaly_map["api_latency_ms"]
            ensure_node("demo-api", "demo-api (Symptom)", "symptom", api_a.severity, f"{api_a.observed_value:.0f} ms")
            edges.append(
                CorrelationEdge(
                    source="postgres-db",
                    target="demo-api",
                    relation="slow_query_propagation",
                    strength=0.92 if has_db_logs else 0.72,
                    temporal_order="concurrent_or_leading",
                )
            )
            correlated_events.append(
                f"Database latency ({db_a.observed_value:.0f} ms) elevated alongside API latency ({api_a.observed_value:.0f} ms)."
            )
            temporal_relationships.append("Database latency spike aligns with or precedes elevated API handler duration.")
        else:
            correlated_events.append(f"Database latency breached threshold ({db_a.observed_value:.0f} ms).")
        if has_db_logs:
            supporting.append("Current-run logs explicitly record PostgreSQL pool exhaustion / query timeout messages.")
        if "http_error_rate" in anomaly_map or "http_error_count" in anomaly_map:
            err_a = anomaly_map.get("http_error_rate") or anomaly_map["http_error_count"]
            ensure_node("http-500", "HTTP 5xx Errors", "symptom", err_a.severity, str(err_a.observed_value))
            edges.append(
                CorrelationEdge(
                    source="demo-api" if "demo-api" in nodes else "postgres-db",
                    target="http-500",
                    relation="timeout_error_cascade",
                    strength=0.86,
                    temporal_order="following",
                )
            )
            correlated_events.append(f"HTTP error signal ({err_a.observed_value}) surged during the same incident window.")
        alternatives.extend(
            [
                "Network congestion between demo-api and postgres-db",
                "Unindexed heavy query or lock contention inside PostgreSQL",
            ]
        )

    # Pattern 2: Downstream dependency failure (only when current-run logs name it)
    elif "payment-gateway" in log_services or "circuit breaker" in log_text or "connection refused" in log_text:
        suspected_dependency = "payment-gateway -> demo-api"
        ensure_node("payment-gateway", "payment-gateway (Suspected Cause)", "suspected_cause", "Critical", "unreachable")
        api_val = f"{anomaly_map['api_latency_ms'].observed_value:.0f} ms" if "api_latency_ms" in anomaly_map else "degraded"
        ensure_node("demo-api", "demo-api (Symptom)", "symptom", "High", api_val)
        edges.append(
            CorrelationEdge(
                source="payment-gateway",
                target="demo-api",
                relation="dependency_outage",
                strength=0.90,
                temporal_order="leading",
            )
        )
        if "http_error_rate" in anomaly_map or "http_error_count" in anomaly_map:
            err_a = anomaly_map.get("http_error_rate") or anomaly_map["http_error_count"]
            ensure_node("http-500", "HTTP 5xx Errors", "symptom", err_a.severity, str(err_a.observed_value))
            edges.append(
                CorrelationEdge(
                    source="demo-api",
                    target="http-500",
                    relation="retry_exhaustion_5xx",
                    strength=0.85,
                    temporal_order="following",
                )
            )
        correlated_events.append("Current-run payment-gateway errors co-occur with elevated API error rates and reduced availability.")
        temporal_relationships.append("Circuit breaker/refused connection log precedes API retry exhaustion.")
        supporting.append("Current-run structured logs directly name payment-gateway connection failure.")
        alternatives.extend(
            [
                "Upstream TLS/DNS misconfiguration affecting outbound calls",
                "Rate limiting or maintenance window on external payment provider",
            ]
        )

    # Pattern 3: Memory pressure / GC pauses
    elif "memory_percent" in anomaly_map:
        mem_a = anomaly_map["memory_percent"]
        suspected_dependency = "demo-api (memory pressure)"
        nodes["demo-api-memory"] = CorrelationNode(
            id="demo-api-memory",
            label="demo-api Memory (Suspected Cause)",
            node_type="suspected_cause",
            severity=mem_a.severity,
            observed_value=f"{mem_a.observed_value:.1f}%",
        )
        if "api_latency_ms" in anomaly_map:
            api_a = anomaly_map["api_latency_ms"]
            ensure_node("demo-api", "demo-api Latency (Symptom)", "symptom", api_a.severity, f"{api_a.observed_value:.0f} ms")
            edges.append(
                CorrelationEdge(
                    source="demo-api-memory",
                    target="demo-api",
                    relation="gc_pause_latency",
                    strength=0.84 if ("gc" in log_text or "memory" in log_text) else 0.70,
                    temporal_order="concurrent",
                )
            )
            temporal_relationships.append("Memory pressure and GC pauses occurred alongside elevated API latency.")
        correlated_events.append(
            f"Memory utilization spiked to {mem_a.observed_value:.1f}% (baseline {mem_a.baseline_value:.1f}%) with nominal database latency."
        )
        if "gc" in log_text or "memory" in log_text:
            supporting.append("Current-run logs report memory pressure and repeated GC pauses.")
        alternatives.extend(["Memory leak in recent deployment", "Unbounded in-memory cache growth"])

    # Pattern 4: CPU saturation on demo-worker
    elif "cpu_percent" in anomaly_map:
        cpu_a = anomaly_map["cpu_percent"]
        suspected_dependency = "demo-worker (CPU saturation)"
        nodes["demo-worker"] = CorrelationNode(
            id="demo-worker",
            label="demo-worker (Suspected Cause)",
            node_type="suspected_cause",
            severity=cpu_a.severity,
            observed_value=f"{cpu_a.observed_value:.1f}%",
        )
        if "api_latency_ms" in anomaly_map:
            ensure_node("demo-api", "demo-api Latency (Symptom)", "symptom", anomaly_map["api_latency_ms"].severity, f"{anomaly_map['api_latency_ms'].observed_value:.0f} ms")
            edges.append(
                CorrelationEdge(
                    source="demo-worker",
                    target="demo-api",
                    relation="compute_contention",
                    strength=0.82,
                    temporal_order="concurrent",
                )
            )
            correlated_events.append("Worker CPU saturation co-occurred with elevated API response latency.")
            temporal_relationships.append("Worker CPU climbed concurrently with response queueing.")
        else:
            correlated_events.append(f"Worker CPU utilization saturated at {cpu_a.observed_value:.1f}%.")
        if "cpu" in log_text or "scheduler" in log_text or "queue" in log_text:
            supporting.append("Current-run logs report worker CPU saturation and scheduler queue growth.")
        alternatives.extend(
            [
                "Background batch job or runaway loop consuming CPU",
                "Sudden burst in compute-heavy requests",
            ]
        )

    # Pattern 5: HTTP 500 error spike without DB/dependency/memory/CPU cause
    elif "http_error_rate" in anomaly_map or "http_error_count" in anomaly_map:
        err_a = anomaly_map.get("http_error_rate") or anomaly_map["http_error_count"]
        suspected_dependency = "demo-api (HTTP 500 exceptions)"
        nodes["demo-api"] = CorrelationNode(
            id="demo-api",
            label="demo-api (Suspected Cause)",
            node_type="suspected_cause",
            severity=err_a.severity,
            observed_value=str(err_a.observed_value),
        )
        ensure_node("http-500", "HTTP 500 Responses (Symptom)", "symptom", err_a.severity, str(err_a.observed_value))
        edges.append(
            CorrelationEdge(
                source="demo-api",
                target="http-500",
                relation="unhandled_exception_500",
                strength=0.85,
                temporal_order="concurrent",
            )
        )
        correlated_events.append(f"HTTP 5xx error spike detected ({err_a.observed_value}) with nominal database latency.")
        temporal_relationships.append("Unhandled exception logs align with the HTTP 500 spike window.")
        supporting.append("Absence of DB/dependency/resource anomaly narrows focus to application handler exceptions.")
        alternatives.extend(["Recent code defect or missing null guard", "Invalid upstream request payload burst"])

    # Pattern 6: Isolated slow API
    elif "api_latency_ms" in anomaly_map:
        api_a = anomaly_map["api_latency_ms"]
        suspected_dependency = "demo-api (API latency bottleneck)"
        nodes["demo-api"] = CorrelationNode(
            id="demo-api",
            label="demo-api (Slow Endpoint)",
            node_type="suspected_cause",
            severity=api_a.severity,
            observed_value=f"{api_a.observed_value:.0f} ms",
        )
        correlated_events.append(f"API latency increased to {api_a.observed_value:.0f} ms while DB remained nominal.")
        temporal_relationships.append("API handler p95 latency rose independently of database latency.")
        if "checkout" in log_text or "api" in log_text:
            supporting.append("Current-run logs report elevated API handler latency with nominal DB latency.")
        alternatives.extend(["Slow serialization or synchronous blocking I/O in handler", "External dependency latency not captured in DB probe"])

    # Attach correlation & temporal evidence items tagged with current simulation_run_id
    if correlated_events:
        ev_id = f"ev-cor-{uuid.uuid4().hex[:6]}"
        new_evidence.append(
            EvidenceItem(
                evidence_id=ev_id,
                category="correlation",
                source=suspected_dependency or "cross-service",
                timestamp=now,
                summary=correlated_events[0],
                value=f"{len(edges)} edge(s)",
                supports_root_cause=True,
                data_source=data_source,
                simulation_run_id=simulation_run_id,
                incident_id=incident_id,
            )
        )
        timeline.append(
            TimelineEvent(
                event_id=f"evt-{uuid.uuid4().hex[:8]}",
                timestamp=now,
                agent="Correlation Agent",
                event_type="correlation",
                title=f"Correlated dependency path: {suspected_dependency or 'single-service'}",
                details="; ".join(correlated_events),
                source=data_source,
            )
        )
    if temporal_relationships:
        ev_id = f"ev-tmp-{uuid.uuid4().hex[:6]}"
        new_evidence.append(
            EvidenceItem(
                evidence_id=ev_id,
                category="temporal",
                source="temporal-analyzer",
                timestamp=now,
                summary=temporal_relationships[0],
                value="ordered",
                supports_root_cause=True,
                data_source=data_source,
                simulation_run_id=simulation_run_id,
                incident_id=incident_id,
            )
        )

    result = CorrelationResult(
        correlated_events=correlated_events,
        suspected_dependency=suspected_dependency,
        temporal_relationships=temporal_relationships,
        supporting_evidence=supporting,
        alternative_explanations=alternatives,
        nodes=list(nodes.values()),
        edges=edges,
        simulation_run_id=simulation_run_id,
    )

    duration_ms = round((time.perf_counter() - t0) * 1000.0, 2)
    trace = AgentExecutionTrace(
        agent_name="Correlation Agent",
        status="completed",
        started_at=started,
        completed_at=utc_now_iso(),
        duration_ms=duration_ms,
        tools_used=["correlate_events"],
        output_summary=(
            f"Built isolated correlation graph (run={simulation_run_id or 'REAL'}, "
            f"{len(result.nodes)} node(s), {len(result.edges)} edge(s)); "
            f"suspected dependency: {suspected_dependency or 'none identified'}."
        ),
        details={
            "nodes": len(result.nodes),
            "edges": len(result.edges),
            "suspected_dependency": suspected_dependency,
            "simulation_run_id": simulation_run_id,
        },
    )
    return result, new_evidence, timeline, trace
