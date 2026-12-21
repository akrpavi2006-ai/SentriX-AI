"""Unit tests for anomaly detection (rules, baselines, Isolation Forest) and confidence scoring."""

from app.agents.detection_agent import run_detection_scan
from app.config import get_settings
from app.detection.isolation_forest import score_with_isolation_forest
from app.detection.rules import classify_threshold
from app.detection.scoring import calculate_confidence
from app.schemas.diagnosis import EvidenceItem
from app.schemas.metrics import MetricPoint
from app.utils.timestamps import utc_now_iso


def _make_healthy_history(count: int = 16) -> list[MetricPoint]:
    ts = utc_now_iso()
    return [
        MetricPoint(
            timestamp=ts,
            cpu_percent=20.0 + (i % 4),
            memory_percent=45.0 + (i % 3),
            api_latency_ms=170.0 + (i % 10) * 2,
            http_request_count=130 + (i % 8),
            http_error_count=1 if i % 5 == 0 else 0,
            http_error_rate=0.005,
            db_latency_ms=42.0 + (i % 5),
            service_availability=0.999,
            data_source="REAL",
        )
        for i in range(count)
    ]


def test_rule_threshold_classification():
    s = get_settings()
    breached, sev, _ = classify_threshold("db_latency_ms", 1450.0, s)
    assert breached is True
    assert sev == "Critical"

    breached_ok, sev_ok, _ = classify_threshold("db_latency_ms", 48.0, s)
    assert breached_ok is False
    assert sev_ok == "Normal"


def test_isolation_forest_flags_multivariate_spike():
    history = _make_healthy_history(18)
    spike = MetricPoint(
        timestamp=utc_now_iso(),
        cpu_percent=88.0,
        memory_percent=79.0,
        api_latency_ms=2300.0,
        http_request_count=110,
        http_error_count=26,
        http_error_rate=0.236,
        db_latency_ms=1650.0,
        service_availability=0.76,
        data_source="SIMULATED",
        simulation_active=True,
    )
    flagged, score, devs = score_with_isolation_forest(history, spike)
    assert flagged is True
    assert score > 0.3
    assert devs["db_latency_ms"] > 2.0


def test_detection_agent_distinguishes_healthy_from_db_spike():
    history = _make_healthy_history(16)
    healthy = history[-1]
    anomalies_ok, _, trace_ok, _ = run_detection_scan(history, healthy)
    assert len(anomalies_ok) == 0
    assert trace_ok.status == "completed"

    bad = MetricPoint(
        timestamp=utc_now_iso(),
        cpu_percent=30.0,
        memory_percent=52.0,
        api_latency_ms=2400.0,
        http_request_count=120,
        http_error_count=20,
        http_error_rate=0.166,
        db_latency_ms=1700.0,
        service_availability=0.84,
        data_source="SIMULATED",
        simulation_active=True,
    )
    anomalies_bad, _, _, _ = run_detection_scan(history, bad)
    names = {a.metric_name for a in anomalies_bad}
    assert "db_latency_ms" in names
    assert "api_latency_ms" in names
    assert "http_error_rate" in names


def test_confidence_scoring_is_transparent_and_handles_insufficiency():
    empty_conf = calculate_confidence([])
    assert empty_conf.score == 0.0
    assert empty_conf.verdict == "Inconclusive"
    assert empty_conf.evidence_coverage == 0.0

    ts = utc_now_iso()
    rich = [
        EvidenceItem(evidence_id="m1", category="metric", source="db", timestamp=ts, summary="DB spike", supports_root_cause=True),
        EvidenceItem(evidence_id="m2", category="metric", source="api", timestamp=ts, summary="API spike", supports_root_cause=True),
        EvidenceItem(evidence_id="m3", category="metric", source="err", timestamp=ts, summary="5xx spike", supports_root_cause=True),
        EvidenceItem(evidence_id="l1", category="log", source="db", timestamp=ts, summary="timeout", supports_root_cause=True),
        EvidenceItem(evidence_id="l2", category="log", source="api", timestamp=ts, summary="500 error", supports_root_cause=True),
        EvidenceItem(evidence_id="l3", category="log", source="api", timestamp=ts, summary="pool exhausted", supports_root_cause=True),
        EvidenceItem(evidence_id="c1", category="correlation", source="db->api", timestamp=ts, summary="aligned", supports_root_cause=True),
        EvidenceItem(evidence_id="t1", category="temporal", source="temp", timestamp=ts, summary="db led api", supports_root_cause=True),
    ]
    conf = calculate_confidence(rich, correlated_edge_count=2, has_temporal_ordering=True)
    assert conf.score <= 95.0
    assert conf.score >= 75.0
    assert conf.verdict == "High Confidence"
    assert conf.evidence_coverage == 100.0

    contradicted = rich[:1] + [
        EvidenceItem(evidence_id="x1", category="contradicting", source="db", timestamp=ts, summary="DB healthy", supports_root_cause=False),
        EvidenceItem(evidence_id="x2", category="contradicting", source="db", timestamp=ts, summary="No timeout", supports_root_cause=False),
    ]
    c_conf = calculate_confidence(contradicted)
    assert c_conf.verdict == "Inconclusive"
    assert c_conf.contradicting_count == 2


def test_live_detection_deduplicates_active_anomalies_in_window():
    from app.storage.repository import get_repository
    from app.schemas.anomaly import AnomalyRecord

    repo = get_repository()
    ts = utc_now_iso()
    rec = AnomalyRecord(
        anomaly_id="ano-dedup-1",
        metric_name="memory_percent",
        service_name="demo-api",
        observed_value=87.5,
        baseline_value=50.0,
        deviation_pct=75.0,
        anomaly_score=0.82,
        severity="High",
        detection_method="RULE_THRESHOLD",
        threshold_breached=True,
        ml_flagged=False,
        status="active",
        data_source="REAL",
        explanation="Memory utilization high.",
        detected_at=ts,
        simulation_run_id=None,
    )
    repo.save_anomaly(rec)
    found = repo.find_recent_active_anomaly(
        metric_name="memory_percent",
        service_name="demo-api",
        data_source="REAL",
        simulation_run_id=None,
        since_iso="2020-01-01T00:00:00.000Z",
    )
    assert found is not None
    assert found.anomaly_id == "ano-dedup-1"
