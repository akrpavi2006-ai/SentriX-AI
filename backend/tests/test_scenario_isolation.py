"""Regression tests proving zero cross-scenario evidence contamination across sequential and reordered runs."""

from __future__ import annotations

from unittest.mock import patch

from fastapi.testclient import TestClient

from app.detection.scoring import calculate_confidence
from app.main import app
from app.schemas.diagnosis import EvidenceItem
from app.utils.timestamps import utc_now_iso

client = TestClient(app)

EXPECTED_KEYWORDS = {
    "db_timeout": ("database", "postgresql"),
    "memory_spike": ("memory", "gc"),
    "cpu_spike": ("cpu", "worker"),
    "slow_api": ("api", "latency"),
    "http_500_spike": ("500", "5xx", "application"),
    "dependency_failure": ("dependency", "payment-gateway"),
}

FORBIDDEN_LEAK_TERMS = {
    "memory_spike": ("postgresql", "postgres-db", "connection pool", "payment-gateway"),
    "cpu_spike": ("postgresql", "postgres-db", "connection pool", "payment-gateway"),
    "slow_api": ("postgresql", "postgres-db", "connection pool", "payment-gateway"),
    "http_500_spike": ("postgresql", "postgres-db", "connection pool", "payment-gateway"),
    "dependency_failure": ("postgresql", "postgres-db", "connection pool"),
}


def _run_sequence(order: list[str]) -> list[str]:
    seen_run_ids: list[str] = []
    with patch(
        "app.services.gemini_service.GeminiService.analyze_evidence",
        return_value=(None, "RULE_BASED_FALLBACK", "Forced fallback for deterministic isolation test"),
    ):
        for scenario in order:
            r_start = client.post(
                "/api/simulation/start",
                json={"scenario": scenario, "severity": "High", "duration_seconds": 120},
            )
            assert r_start.status_code == 200
            sim = r_start.json()
            run_id = sim["simulation_run_id"]
            assert run_id and run_id.startswith("sim-")
            assert run_id not in seen_run_ids
            seen_run_ids.append(run_id)

            r_inv = client.post(
                "/api/investigations/start",
                json={"trigger_reason": f"isolation test {scenario}", "simulation_run_id": run_id},
            )
            assert r_inv.status_code == 201
            inv = r_inv.json()

            assert inv["simulation_run_id"] == run_id
            assert inv["simulation_scenario"] == scenario
            assert inv["diagnosis"]["reasoning_engine"] == "RULE_BASED_FALLBACK"

            # Every anomaly, log, and evidence record MUST belong strictly to this run_id
            for ano in inv["detected_anomalies"]:
                assert ano["simulation_run_id"] == run_id, f"{scenario} leaked anomaly from {ano['simulation_run_id']}"
            for lg in inv["relevant_logs"]:
                assert lg["simulation_run_id"] == run_id, f"{scenario} leaked log from {lg['simulation_run_id']}"
            for ev in inv["evidence"]:
                assert ev["simulation_run_id"] == run_id, f"{scenario} leaked evidence from {ev['simulation_run_id']}"

            # Primary diagnosis matches scenario evidence
            hyp = inv["diagnosis"]["root_cause_hypothesis"].lower()
            assert any(kw in hyp for kw in EXPECTED_KEYWORDS[scenario]), (
                f"Expected {EXPECTED_KEYWORDS[scenario]} in '{hyp}' for scenario={scenario}"
            )

            # No stale terms from prior scenarios in hypothesis or correlation graph nodes
            node_ids = " ".join(n["id"].lower() for n in inv["correlation"]["nodes"])
            for bad in FORBIDDEN_LEAK_TERMS.get(scenario, ()):
                assert bad not in hyp, f"Leaked '{bad}' into hypothesis for {scenario}: {hyp}"
                assert bad not in node_ids, f"Leaked '{bad}' into correlation graph for {scenario}: {node_ids}"

            # Heuristic disclaimer preserved (never claims statistical calibration)
            note = inv["diagnosis"]["confidence"]["methodology_note"].lower()
            assert "not a statistically calibrated probability" in note

            client.post("/api/simulation/stop")

    return seen_run_ids


def test_sequential_all_six_scenarios_isolated():
    order_1 = [
        "db_timeout",
        "memory_spike",
        "cpu_spike",
        "slow_api",
        "http_500_spike",
        "dependency_failure",
    ]
    ids_1 = _run_sequence(order_1)
    assert len(set(ids_1)) == 6


def test_reordered_all_six_scenarios_isolated():
    order_2 = [
        "dependency_failure",
        "http_500_spike",
        "cpu_spike",
        "db_timeout",
        "slow_api",
        "memory_spike",
    ]
    ids_2 = _run_sequence(order_2)
    assert len(set(ids_2)) == 6


def test_real_mode_never_inherits_simulated_logs():
    # Seed a simulated db_timeout run, stop it, then run a REAL investigation
    r_sim = client.post(
        "/api/simulation/start",
        json={"scenario": "db_timeout", "severity": "Critical", "duration_seconds": 60},
    )
    assert r_sim.status_code == 200
    client.post("/api/simulation/stop")

    with patch(
        "app.services.gemini_service.GeminiService.analyze_evidence",
        return_value=(None, "RULE_BASED_FALLBACK", "Forced fallback"),
    ):
        r_inv = client.post(
            "/api/investigations/start",
            json={"trigger_reason": "real-mode check after simulation"},
        )
    assert r_inv.status_code == 201
    inv = r_inv.json()
    assert inv["simulation_active"] is False
    for lg in inv["relevant_logs"]:
        assert lg["source"] != "SIMULATED", f"REAL investigation leaked simulated log: {lg}"
    for ev in inv["evidence"]:
        assert ev["data_source"] != "SIMULATED", f"REAL investigation leaked simulated evidence: {ev}"


def test_confidence_does_not_inflate_coverage_with_unrelated_or_stale_evidence():
    now = utc_now_iso()
    stale_ts = "2020-01-01T00:00:00.000Z"
    unrelated_and_stale = [
        EvidenceItem(
            evidence_id="old-db-1",
            category="log",
            source="log:postgres-db",
            timestamp=stale_ts,
            summary="[ERROR] Old DB timeout",
            supports_root_cause=True,
            data_source="SIMULATED",
            simulation_run_id="sim-old-db",
            service_name="postgres-db",
        ),
        EvidenceItem(
            evidence_id="old-cpu-1",
            category="metric",
            source="demo-worker:cpu_percent",
            timestamp=stale_ts,
            summary="Old CPU spike",
            supports_root_cause=True,
            data_source="SIMULATED",
            simulation_run_id="sim-old-cpu",
            service_name="demo-worker",
        ),
        EvidenceItem(
            evidence_id="cur-mem-1",
            category="metric",
            source="demo-api:memory_percent",
            timestamp=now,
            summary="Current memory spike",
            supports_root_cause=True,
            data_source="SIMULATED",
            simulation_run_id="sim-current-mem",
            service_name="demo-api",
        ),
    ]
    conf = calculate_confidence(
        unrelated_and_stale,
        expected_run_id="sim-current-mem",
        relevant_services=["demo-api"],
    )
    assert conf.evidence_coverage < 100.0
    assert conf.supporting_count == 1
    assert conf.relevance_score < 50.0
    assert conf.verdict == "Inconclusive"
    assert conf.score <= 40.0


def test_duplicate_similar_logs_do_not_inflate_confidence():
    now = utc_now_iso()
    base_metric = EvidenceItem(
        evidence_id="m1",
        category="metric",
        source="demo-api:memory_percent",
        timestamp=now,
        summary="memory_percent deviated to 91.2%",
        supports_root_cause=True,
        data_source="SIMULATED",
        simulation_run_id="sim-mem",
        service_name="demo-api",
        metric_name="memory_percent",
    )
    single_log = [
        base_metric,
        EvidenceItem(
            evidence_id="l1",
            category="log",
            source="log:demo-api",
            timestamp=now,
            summary="[ERROR] Memory pressure detected at 91.2%; repeated GC pauses.",
            supports_root_cause=True,
            data_source="SIMULATED",
            simulation_run_id="sim-mem",
            service_name="demo-api",
        ),
    ]
    repeated_logs = single_log + [
        EvidenceItem(
            evidence_id=f"l-{i}",
            category="log",
            source="log:demo-api",
            timestamp=now,
            summary=f"[ERROR] Memory pressure detected at 91.{i}%; repeated GC pauses.",
            supports_root_cause=True,
            data_source="SIMULATED",
            simulation_run_id="sim-mem",
            service_name="demo-api",
        )
        for i in range(3, 9)
    ]
    c_single = calculate_confidence(single_log, expected_run_id="sim-mem", relevant_services=["demo-api"])
    c_spam = calculate_confidence(repeated_logs, expected_run_id="sim-mem", relevant_services=["demo-api"])
    assert c_spam.log_component == c_single.log_component
    assert c_spam.score == c_single.score


def test_memory_spike_has_no_postgres_correlation_or_bogus_db_contradiction():
    r_start = client.post(
        "/api/simulation/start",
        json={"scenario": "memory_spike", "severity": "High", "duration_seconds": 120},
    )
    assert r_start.status_code == 200
    run_id = r_start.json()["simulation_run_id"]

    with patch(
        "app.services.gemini_service.GeminiService.analyze_evidence",
        return_value=(None, "RULE_BASED_FALLBACK", "Forced fallback"),
    ):
        r_inv = client.post(
            "/api/investigations/start",
            json={"trigger_reason": "memory spike quality audit", "simulation_run_id": run_id},
        )
    assert r_inv.status_code == 201
    inv = r_inv.json()
    client.post("/api/simulation/stop")

    assert inv["correlation"]["suspected_dependency"].startswith("demo-api (memory")
    assert all("postgres" not in n["id"].lower() for n in inv["correlation"]["nodes"])
    assert all(e["simulation_run_id"] == run_id for e in inv["evidence"])
    assert all(e["incident_id"] == inv["incident_id"] for e in inv["evidence"])
    assert len(inv["diagnosis"]["contradicting_evidence"]) == 0
