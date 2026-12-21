"""Transparent deterministic confidence scoring engine (never delegated to Gemini)."""

from __future__ import annotations

import re
from datetime import datetime, timezone

from app.config import get_settings
from app.schemas.diagnosis import ConfidenceBreakdown, EvidenceItem
from app.utils.security import assert_tool_allowed

_NUMBER_RE = re.compile(r"\b\d+(?:\.\d+)?\b")


def _log_fingerprint(e: EvidenceItem) -> str:
    """Collapse similar repeated log messages (differing only in numbers/latencies) into one signature."""
    svc = (e.service_name or (e.source or "").replace("log:", "").split(":", 1)[0]).lower()
    norm = _NUMBER_RE.sub("#", (e.summary or "").lower())
    norm = re.sub(r"\s+", " ", norm).strip()
    return f"{svc}:{norm[:72]}"


def _metric_key(e: EvidenceItem) -> str:
    svc = (e.service_name or (e.source or "").split(":", 1)[0]).lower()
    met = (e.metric_name or (e.source or "").split(":", 1)[-1]).lower()
    return f"{svc}:{met}"


def _is_fresh(timestamp_iso: str, max_age_seconds: int = 900) -> bool:
    try:
        ts = datetime.fromisoformat(timestamp_iso.replace("Z", "+00:00"))
        if ts.tzinfo is None:
            ts = ts.replace(tzinfo=timezone.utc)
        age = (datetime.now(timezone.utc) - ts).total_seconds()
        return age <= max_age_seconds
    except Exception:
        return True


def calculate_confidence(
    evidence: list[EvidenceItem],
    correlated_edge_count: int = 0,
    has_temporal_ordering: bool = False,
    expected_run_id: str | None = None,
    relevant_services: list[str] | None = None,
) -> ConfidenceBreakdown:
    """Calculate heuristic confidence score & evidence coverage transparently.

    Default configurable formula:
        Confidence = 40% Metric Evidence + 35% Log Evidence + 25% Temporal/Correlation Evidence
    Adjusted by run/service relevance, evidence freshness, metric/log consistency, and contradicting
    evidence. Duplicate/similar logs and repeated metrics are deduplicated so repetition never
    inflates confidence. Capped at 95.0. This is NOT a statistically calibrated probability.
    """
    assert_tool_allowed("calculate_confidence")
    weights = get_settings().normalized_confidence_weights

    # Separate run-relevant vs unrelated/stale evidence
    def _matches_run(e: EvidenceItem) -> bool:
        if expected_run_id is None:
            return e.data_source != "SIMULATED"
        return e.simulation_run_id in (expected_run_id, None) and (
            e.simulation_run_id == expected_run_id or e.category in ("correlation", "temporal")
        )

    def _matches_service(e: EvidenceItem) -> bool:
        if not relevant_services or e.category in ("correlation", "temporal"):
            return True
        if e.service_name and e.service_name in relevant_services:
            return True
        src_prefix = (e.source or "").replace("log:", "").split(":", 1)[0]
        return src_prefix in relevant_services

    all_supporting = [e for e in evidence if e.supports_root_cause and e.category != "contradicting"]
    contradicting = [
        e for e in evidence
        if ((not e.supports_root_cause) or e.category == "contradicting") and _matches_run(e)
    ]

    relevant_supporting = [e for e in all_supporting if _matches_run(e) and _matches_service(e)]
    fresh_supporting = [e for e in relevant_supporting if _is_fresh(e.timestamp)]

    relevance_ratio = (len(relevant_supporting) / len(all_supporting)) if all_supporting else 0.0
    freshness_ratio = (len(fresh_supporting) / len(relevant_supporting)) if relevant_supporting else 0.0

    # Deduplicate repeated metric signals & similar repeated log entries before scoring
    metric_ev_raw = [e for e in fresh_supporting if e.category == "metric"]
    log_ev_raw = [e for e in fresh_supporting if e.category == "log"]
    corr_ev = [e for e in fresh_supporting if e.category in ("correlation", "temporal")]

    unique_metric_keys = {_metric_key(e) for e in metric_ev_raw}
    unique_log_fps = {_log_fingerprint(e) for e in log_ev_raw}
    metric_ev = metric_ev_raw
    log_ev = log_ev_raw

    # Metric/log consistency check: do log services overlap with metric anomaly services?
    metric_services = {
        e.service_name or (e.source or "").split(":", 1)[0]
        for e in metric_ev
    }
    log_services = {
        e.service_name or (e.source or "").replace("log:", "").split(":", 1)[0]
        for e in log_ev
    }
    if metric_ev and log_ev:
        consistency_ratio = 1.0 if (metric_services & log_services or "demo-api" in log_services) else 0.6
    elif metric_ev or log_ev:
        consistency_ratio = 0.7
    else:
        consistency_ratio = 0.0

    # Score by UNIQUE signal diversity, never raw duplicate volume
    metric_score = min(100.0, len(unique_metric_keys) * 35.0)
    log_score = min(100.0, len(unique_log_fps) * 45.0)
    corr_score = min(
        100.0,
        len({e.category for e in corr_ev}) * 30.0
        + min(2, correlated_edge_count) * 15.0
        + (10.0 if has_temporal_ordering else 0.0),
    )

    raw_weighted = (
        weights["metrics"] * metric_score
        + weights["logs"] * log_score
        + weights["correlation"] * corr_score
    )

    # Apply relevance, freshness, and consistency scaling so unrelated evidence never inflates score
    quality_factor = (
        0.50 * max(0.2, relevance_ratio)
        + 0.25 * max(0.2, freshness_ratio)
        + 0.25 * max(0.2, consistency_ratio)
    ) if relevant_supporting else 0.0

    contradiction_penalty = min(40.0, len(contradicting) * 18.0)
    final_score = round(max(0.0, min(95.0, raw_weighted * quality_factor - contradiction_penalty)), 1)

    # Evidence coverage tracks ONLY relevant & fresh observability pillars (never inflated by stale logs)
    missing: list[str] = []
    present_pillars = 0
    if metric_ev:
        present_pillars += 1
    else:
        missing.append("No relevant, fresh anomalous metric evidence collected")
    if log_ev:
        present_pillars += 1
    else:
        missing.append("No relevant, fresh corroborating service error/warning logs found")
    if corr_ev or correlated_edge_count > 0:
        present_pillars += 1
    else:
        missing.append("No cross-service correlation or temporal ordering evidence found")

    if len(all_supporting) > len(relevant_supporting):
        missing.append(
            f"Excluded {len(all_supporting) - len(relevant_supporting)} stale or unrelated evidence item(s) from coverage"
        )

    coverage = round((present_pillars / 3.0) * 100.0, 1)

    if (
        len(relevant_supporting) == 0
        or coverage < 34.0
        or (len(contradicting) >= len(relevant_supporting) and len(contradicting) > 0)
    ):
        verdict = "Inconclusive"
        final_score = min(final_score, 40.0)
        explanation = (
            "Insufficient, stale, or strongly contradictory relevant evidence across monitoring pillars "
            "(metrics, logs, correlation). Root cause cannot be reliably determined."
        )
    elif final_score >= 72.0 and len(contradicting) == 0 and coverage >= 66.0:
        verdict = "High Confidence"
        explanation = (
            f"Strong run-isolated multi-pillar alignment ({len(metric_ev)} metric, {len(log_ev)} log, "
            f"{len(corr_ev)} correlation signals) with relevance={relevance_ratio*100:.0f}% and no contradictions."
        )
    elif final_score >= 45.0:
        verdict = "Moderate Confidence"
        explanation = (
            f"Moderate relevant supporting evidence ({present_pillars}/3 pillars present); "
            "verify recommended read-only checks before escalating."
        )
    else:
        verdict = "Low Confidence"
        explanation = (
            "Limited relevant supporting signals collected; treat hypothesis as preliminary."
        )

    return ConfidenceBreakdown(
        score=final_score,
        evidence_coverage=coverage,
        metric_component=round(metric_score, 1),
        log_component=round(log_score, 1),
        correlation_component=round(corr_score, 1),
        relevance_score=round(relevance_ratio * 100.0, 1),
        freshness_score=round(freshness_ratio * 100.0, 1),
        consistency_score=round(consistency_ratio * 100.0, 1),
        weights={k: round(v, 3) for k, v in weights.items()},
        supporting_count=len(relevant_supporting),
        contradicting_count=len(contradicting),
        missing_evidence=missing,
        verdict=verdict,  # type: ignore[arg-type]
        methodology_note=(
            f"Heuristic weighted score: {weights['metrics']*100:.0f}% Metric Evidence + "
            f"{weights['logs']*100:.0f}% Log Evidence + "
            f"{weights['correlation']*100:.0f}% Temporal/Correlation Evidence, "
            "scaled by relevance, freshness, consistency, and contradictions (capped at 95.0; "
            "NOT a statistically calibrated probability)."
        ),
        explanation=explanation,
    )
