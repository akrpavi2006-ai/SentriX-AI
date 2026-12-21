"""Agent 4: Diagnosis Agent — Evidence validation, Gemini/fallback explanation, and transparent confidence scoring."""

from __future__ import annotations

import time
import uuid

from app.config import get_settings
from app.detection.rules import merge_severity
from app.detection.scoring import calculate_confidence
from app.schemas.anomaly import AnomalyRecord, SeverityLevel
from app.schemas.diagnosis import DiagnosisReport, EvidenceItem, GeminiDiagnosisOutput
from app.schemas.investigation import AgentExecutionTrace, CorrelationResult, TimelineEvent
from app.services.gemini_service import get_gemini_service, normalize_evidence_items
from app.utils.security import assert_tool_allowed
from app.utils.timestamps import utc_now_iso

INSUFFICIENT_MSG = "Insufficient evidence to determine root cause."


def _rule_based_diagnosis(
    anomalies: list[AnomalyRecord],
    evidence: list[EvidenceItem],
    correlation: CorrelationResult,
) -> GeminiDiagnosisOutput:
    """Deterministic, evidence-grounded fallback diagnosis clearly labeled as RULE_BASED_FALLBACK."""
    supporting = [e for e in evidence if e.supports_root_cause and e.category != "contradicting"]
    contradicting = [e for e in evidence if not e.supports_root_cause or e.category == "contradicting"]

    if not anomalies or not supporting:
        return GeminiDiagnosisOutput(
            root_cause_hypothesis=INSUFFICIENT_MSG,
            explanation=(
                "No abnormal metric thresholds or corroborating error logs were collected during this read-only window. "
                "The monitored services appear within baseline tolerances."
            ),
            alternative_hypotheses=["Intermittent event outside lookback window", "Monitoring probe not scraping target service"],
            contradicting_observations=[c.summary for c in contradicting],
            recommended_next_steps=[
                "Confirm Prometheus and demo-app endpoints are reachable.",
                "Trigger a controlled simulation scenario in Incident Simulator to validate the pipeline.",
            ],
            cited_evidence_ids=[],
            sufficient_evidence=False,
        )

    dep = correlation.suspected_dependency or ""
    metric_names = {a.metric_name for a in anomalies}

    if dep.startswith("postgres-db"):
        hypothesis = "Database response degradation (PostgreSQL connection pool exhaustion / slow queries)."
        explanation = (
            "Current-run database response time increased sharply alongside API latency and/or HTTP timeout errors. "
            "Run-isolated evidence supports postgres-db connection pool exhaustion or slow queries as the primary contributor "
            "(temporal correlation alone does not prove exclusivity)."
        )
        steps = [
            "Inspect read-only database slow query logs and active connection pool metrics.",
            "Compare database lock wait times and CPU/I/O counters during the incident window.",
            "Verify whether a recent query change or traffic spike preceded the latency shift.",
        ]
    elif dep.startswith("payment-gateway"):
        hypothesis = "Downstream dependency outage (payment-gateway unavailable / failing)."
        explanation = (
            "Current-run structured logs record payment-gateway connection failures and circuit breaker activation "
            "aligned with surging API error rates and reduced service availability."
        )
        steps = [
            "Check payment-gateway health status page and outbound network telemetry (read-only).",
            "Inspect retry amplification and circuit breaker transition timestamps in logs.",
        ]
    elif dep.startswith("demo-api (memory"):
        hypothesis = "Memory pressure / excessive memory consumption and garbage collection pauses in demo-api."
        explanation = (
            "Current-run memory utilization breached configured high/critical thresholds while database latency "
            "remained nominal. Run-isolated logs point to memory pressure and repeated GC pauses affecting response latency."
        )
        steps = [
            "Inspect read-only heap allocation trends and GC pause durations.",
            "Compare memory growth slope against recent deployment timestamps.",
            "Review in-memory cache sizes and object retention metrics (read-only).",
        ]
    elif dep.startswith("demo-worker"):
        hypothesis = "CPU saturation / worker processing bottleneck on demo-worker."
        explanation = (
            "Current-run CPU utilization breached configured baseline thresholds while database latency remained nominal. "
            "Run-isolated logs and metrics align with worker compute contention and scheduler queue growth."
        )
        steps = [
            "Review read-only CPU flamegraphs or process telemetry during the spike window.",
            "Check batch job schedules and incoming request throughput changes.",
        ]
    elif dep.startswith("demo-api (HTTP 500"):
        hypothesis = "Application-layer HTTP 500 error spike in demo-api."
        explanation = (
            "Current-run HTTP 5xx error rate/count exceeded configured bounds while database, CPU, and memory "
            "signals remained nominal, narrowing the suspected fault domain to unhandled application exceptions."
        )
        steps = [
            "Review read-only stack traces and request payload metadata for the top failing endpoint.",
            "Compare error distribution across recent releases.",
        ]
    elif dep.startswith("demo-api (API latency"):
        hypothesis = "API processing latency bottleneck in demo-api."
        explanation = (
            "Current-run API response time exceeded normal baselines while database latency stayed nominal, "
            "pointing to handler processing overhead, blocking I/O, or an uninstrumented dependency bottleneck."
        )
        steps = [
            "Inspect per-endpoint latency histograms and handler spans (read-only).",
            "Verify cache hit ratios and outbound HTTP call durations.",
        ]
    elif "db_latency_ms" in metric_names and max(
        (a.observed_value for a in anomalies if a.metric_name == "db_latency_ms"), default=0.0
    ) >= 300.0:
        hypothesis = "Database response degradation (PostgreSQL connection pool exhaustion / slow queries)."
        explanation = "Current-run database response time exceeded high/critical thresholds."
        steps = ["Inspect read-only database slow query logs and active connection pool metrics."]
    elif "memory_percent" in metric_names:
        hypothesis = "Memory pressure / excessive memory consumption and garbage collection pauses in demo-api."
        explanation = "Current-run memory utilization breached configured high/critical thresholds."
        steps = ["Inspect read-only heap allocation trends and GC pause durations."]
    elif "cpu_percent" in metric_names:
        hypothesis = "CPU saturation / worker processing bottleneck on demo-worker."
        explanation = "Current-run CPU utilization breached configured baseline thresholds."
        steps = ["Review read-only CPU flamegraphs or process telemetry during the spike window."]
    elif "http_error_rate" in metric_names or "http_error_count" in metric_names:
        hypothesis = "Application-layer HTTP 500 error spike in demo-api."
        explanation = "Current-run HTTP 5xx error rate/count exceeded configured bounds."
        steps = ["Review read-only stack traces for the top failing endpoint."]
    elif "api_latency_ms" in metric_names:
        hypothesis = "API processing latency bottleneck in demo-api."
        explanation = "Current-run API response time exceeded normal baselines."
        steps = ["Inspect per-endpoint latency histograms and handler spans (read-only)."]
    else:
        hypothesis = f"Abnormal behavior detected on {', '.join(sorted(metric_names))}."
        explanation = (
            "One or more monitoring signals deviated from rolling baselines, though cross-service "
            "evidence is insufficient to isolate a deeper root cause."
        )
        steps = [
            "Expand log collection window and verify cross-service traces (read-only).",
        ]

    return GeminiDiagnosisOutput(
        root_cause_hypothesis=hypothesis,
        explanation=explanation,
        alternative_hypotheses=correlation.alternative_explanations or ["Transient workload spike"],
        contradicting_observations=[c.summary for c in contradicting],
        recommended_next_steps=steps,
        cited_evidence_ids=[e.evidence_id for e in supporting[:12]],
        sufficient_evidence=True,
    )


def run_diagnosis_agent(
    anomalies: list[AnomalyRecord],
    related_services: list[str],
    evidence: list[EvidenceItem],
    correlation: CorrelationResult,
    simulation_run_id: str | None = None,
) -> tuple[DiagnosisReport, list[TimelineEvent], AgentExecutionTrace]:
    """Validate run-isolated evidence, invoke Gemini (with honest fallback), and calculate transparent confidence."""
    started = utc_now_iso()
    t0 = time.perf_counter()
    assert_tool_allowed("validate_evidence")
    assert_tool_allowed("calculate_confidence")

    settings = get_settings()
    normalized_evidence = normalize_evidence_items(evidence)

    # Defense-in-depth: strictly reject evidence belonging to any other simulation run
    if simulation_run_id is not None:
        scoped_evidence = [
            e for e in normalized_evidence if e.simulation_run_id == simulation_run_id
        ]
        scoped_anomalies = [a for a in anomalies if a.simulation_run_id == simulation_run_id]
    else:
        scoped_evidence = [e for e in normalized_evidence if e.data_source != "SIMULATED"]
        scoped_anomalies = [a for a in anomalies if a.data_source != "SIMULATED"]

    supporting = [e for e in scoped_evidence if e.supports_root_cause and e.category != "contradicting"]
    contradicting = [e for e in scoped_evidence if (not e.supports_root_cause) or e.category == "contradicting"]

    # Deterministic severity aggregation from current-run anomalies only
    overall_severity: SeverityLevel = "Normal"
    for a in scoped_anomalies:
        overall_severity = merge_severity(overall_severity, a.severity)

    # Transparent confidence score computed INDEPENDENTLY of Gemini
    confidence = calculate_confidence(
        evidence=scoped_evidence,
        correlated_edge_count=len(correlation.edges),
        has_temporal_ordering=bool(correlation.temporal_relationships),
        expected_run_id=simulation_run_id,
        relevant_services=related_services or None,
    )

    corr_summary = {
        "simulation_run_id": simulation_run_id,
        "suspected_dependency": correlation.suspected_dependency,
        "correlated_events": correlation.correlated_events,
        "temporal_relationships": correlation.temporal_relationships,
        "alternative_explanations": correlation.alternative_explanations,
    }

    gemini_svc = get_gemini_service()
    parsed, engine, fallback_reason = gemini_svc.analyze_evidence(
        evidence=scoped_evidence,
        related_services=related_services,
        correlation_summary=corr_summary,
    )

    if parsed is None:
        parsed = _rule_based_diagnosis(scoped_anomalies, scoped_evidence, correlation)
        engine = "RULE_BASED_FALLBACK"

    # Enforce strict insufficiency guardrail
    inconclusive = (
        confidence.verdict == "Inconclusive"
        or not parsed.sufficient_evidence
        or len(supporting) == 0
    )
    if inconclusive:
        hypothesis = INSUFFICIENT_MSG
        diag_status = "inconclusive"
    else:
        hypothesis = parsed.root_cause_hypothesis
        diag_status = "diagnosed"

    now = utc_now_iso()
    report = DiagnosisReport(
        root_cause_hypothesis=hypothesis,
        explanation=parsed.explanation,
        severity=overall_severity,
        status=diag_status,  # type: ignore[arg-type]
        supporting_evidence=supporting,
        contradicting_evidence=contradicting,
        alternative_hypotheses=parsed.alternative_hypotheses or correlation.alternative_explanations,
        recommended_next_steps=parsed.recommended_next_steps,
        confidence=confidence,
        reasoning_engine=engine,  # type: ignore[arg-type]
        model_name=settings.gemini_model if engine == "GEMINI" else "sentrix-deterministic-fallback-v1",
        fallback_reason=fallback_reason,
        generated_at=now,
    )

    timeline = [
        TimelineEvent(
            event_id=f"evt-{uuid.uuid4().hex[:8]}",
            timestamp=now,
            agent="Diagnosis Agent",
            event_type="diagnosis",
            title=f"Diagnosis finalized ({engine}): {diag_status.upper()}",
            details=(
                f"Run={simulation_run_id or 'REAL'} | Hypothesis: {hypothesis} | Confidence: {confidence.score:.1f}/100 "
                f"({confidence.verdict}) | Coverage: {confidence.evidence_coverage:.1f}%."
            ),
            source=scoped_anomalies[0].data_source if scoped_anomalies else ("SIMULATED" if simulation_run_id else "REAL"),
        )
    ]

    duration_ms = round((time.perf_counter() - t0) * 1000.0, 2)
    trace = AgentExecutionTrace(
        agent_name="Diagnosis Agent",
        status="completed",
        started_at=started,
        completed_at=utc_now_iso(),
        duration_ms=duration_ms,
        tools_used=["validate_evidence", "calculate_confidence", "generate_diagnosis_explanation"],
        output_summary=(
            f"{hypothesis} [Engine={engine}, Run={simulation_run_id or 'REAL'}, "
            f"Confidence={confidence.score:.1f}%, Coverage={confidence.evidence_coverage:.1f}%]"
        ),
        details={
            "reasoning_engine": engine,
            "model_name": report.model_name,
            "confidence_score": confidence.score,
            "evidence_coverage": confidence.evidence_coverage,
            "relevance_score": confidence.relevance_score,
            "status": diag_status,
            "simulation_run_id": simulation_run_id,
            "fallback_reason": fallback_reason,
        },
    )
    return report, timeline, trace
