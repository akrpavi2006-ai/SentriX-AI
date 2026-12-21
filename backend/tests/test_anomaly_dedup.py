"""Regression tests for cross-status (active/investigating) atomic anomaly deduplication."""

from __future__ import annotations

import concurrent.futures
import sqlite3
from unittest.mock import patch

from fastapi.testclient import TestClient

from app.main import app
from app.schemas.anomaly import AnomalyRecord
from app.storage.repository import get_repository
from app.utils.timestamps import utc_now_iso

client = TestClient(app)


def _make_anomaly(
    anomaly_id: str,
    metric_name: str = "memory_percent",
    service_name: str = "demo-api",
    observed_value: float = 89.0,
    status: str = "active",
    data_source: str = "SIMULATED",
    simulation_run_id: str | None = "sim-dedup-a",
) -> AnomalyRecord:
    return AnomalyRecord(
        anomaly_id=anomaly_id,
        metric_name=metric_name,
        service_name=service_name,
        observed_value=observed_value,
        baseline_value=50.0,
        deviation_pct=78.0,
        anomaly_score=0.85,
        severity="High",
        detection_method="RULE_THRESHOLD",
        threshold_breached=True,
        ml_flagged=False,
        status=status,  # type: ignore[arg-type]
        data_source=data_source,
        explanation=f"{metric_name} elevated to {observed_value}.",
        detected_at=utc_now_iso(),
        simulation_run_id=simulation_run_id,
    )


def _count_anomalies_for_run(run_id: str | None) -> int:
    repo = get_repository()
    with sqlite3.connect(str(repo.db_path)) as conn:
        if run_id is None:
            return conn.execute("SELECT COUNT(*) FROM anomalies WHERE simulation_run_id IS NULL").fetchone()[0]
        return conn.execute("SELECT COUNT(*) FROM anomalies WHERE simulation_run_id = ?", (run_id,)).fetchone()[0]


def test_active_and_investigating_anomalies_reused_without_downgrade():
    repo = get_repository()
    run_id = "sim-status-reuse-1"
    since = "2020-01-01T00:00:00.000Z"

    first, created1 = repo.upsert_anomaly_dedup(_make_anomaly("ano-orig-1", status="active", simulation_run_id=run_id), since_iso=since)
    assert created1 is True
    assert first.anomaly_id == "ano-orig-1"
    assert first.status == "active"

    # Polling while active reuses same anomaly_id and updates observed_value
    second, created2 = repo.upsert_anomaly_dedup(
        _make_anomaly("ano-poll-2", observed_value=91.5, status="active", simulation_run_id=run_id),
        since_iso=since,
    )
    assert created2 is False
    assert second.anomaly_id == "ano-orig-1"
    assert second.observed_value == 91.5
    assert second.status == "active"

    # Investigation promotes the SAME anomaly_id to 'investigating'
    promoted, created3 = repo.upsert_anomaly_dedup(
        _make_anomaly("ano-inv-3", observed_value=92.0, status="active", simulation_run_id=run_id),
        since_iso=since,
        promote_status="investigating",
    )
    assert created3 is False
    assert promoted.anomaly_id == "ano-orig-1"
    assert promoted.status == "investigating"

    # Subsequent polling sees 'investigating', reuses it, and NEVER downgrades to 'active'
    after_poll, created4 = repo.upsert_anomaly_dedup(
        _make_anomaly("ano-poll-4", observed_value=93.2, status="active", simulation_run_id=run_id),
        since_iso=since,
    )
    assert created4 is False
    assert after_poll.anomaly_id == "ano-orig-1"
    assert after_poll.status == "investigating"
    assert after_poll.observed_value == 93.2
    assert _count_anomalies_for_run(run_id) == 1


def test_different_services_metrics_and_runs_remain_separate():
    repo = get_repository()
    since = "2020-01-01T00:00:00.000Z"

    a1, c1 = repo.upsert_anomaly_dedup(_make_anomaly("ano-sep-1", metric_name="memory_percent", service_name="demo-api", simulation_run_id="sim-sep-1"), since)
    a2, c2 = repo.upsert_anomaly_dedup(_make_anomaly("ano-sep-2", metric_name="cpu_percent", service_name="demo-api", simulation_run_id="sim-sep-1"), since)
    a3, c3 = repo.upsert_anomaly_dedup(_make_anomaly("ano-sep-3", metric_name="memory_percent", service_name="demo-worker", simulation_run_id="sim-sep-1"), since)
    a4, c4 = repo.upsert_anomaly_dedup(_make_anomaly("ano-sep-4", metric_name="memory_percent", service_name="demo-api", simulation_run_id="sim-sep-2"), since)

    assert all((c1, c2, c3, c4))
    assert len({a1.anomaly_id, a2.anomaly_id, a3.anomaly_id, a4.anomaly_id}) == 4
    assert _count_anomalies_for_run("sim-sep-1") == 3
    assert _count_anomalies_for_run("sim-sep-2") == 1


def test_concurrent_polling_does_not_create_duplicates():
    repo = get_repository()
    run_id = "sim-concurrent-1"
    since = "2020-01-01T00:00:00.000Z"

    def _worker(i: int):
        return repo.upsert_anomaly_dedup(
            _make_anomaly(f"ano-race-{i}", observed_value=88.0 + i * 0.1, simulation_run_id=run_id),
            since_iso=since,
        )

    with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:
        results = list(pool.map(_worker, range(12)))

    created_count = sum(1 for _, created in results if created)
    canonical_ids = {rec.anomaly_id for rec, _ in results}
    assert created_count == 1
    assert len(canonical_ids) == 1
    assert _count_anomalies_for_run(run_id) == 1


def test_explicit_investigations_create_new_records_while_reusing_anomalies():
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
        # Poll first -> creates 'active' anomalies
        client.get("/api/anomalies", params={"simulation_run_id": run_id, "scan_now": "true"})
        count_after_poll = _count_anomalies_for_run(run_id)

        # Investigation #1 -> promotes anomalies to 'investigating' and creates inv #1
        r_inv1 = client.post(
            "/api/investigations/start",
            json={"trigger_reason": "explicit run 1", "simulation_run_id": run_id},
        )
        assert r_inv1.status_code == 201
        inv1 = r_inv1.json()
        count_after_inv1 = _count_anomalies_for_run(run_id)

        # Poll again -> MUST reuse 'investigating' anomalies without adding rows
        client.get("/api/anomalies", params={"simulation_run_id": run_id, "scan_now": "true"})
        count_after_poll2 = _count_anomalies_for_run(run_id)

        # Investigation #2 -> creates a BRAND-NEW investigation record, reuses same anomalies
        r_inv2 = client.post(
            "/api/investigations/start",
            json={"trigger_reason": "explicit run 2", "simulation_run_id": run_id},
        )
        assert r_inv2.status_code == 201
        inv2 = r_inv2.json()
        count_after_inv2 = _count_anomalies_for_run(run_id)

    client.post("/api/simulation/stop")

    # Separate auditable investigation records created
    assert inv1["investigation_id"] != inv2["investigation_id"]
    # Zero duplicate anomaly rows across poll -> inv1 -> poll -> inv2
    assert count_after_poll >= 1
    assert count_after_inv1 == count_after_poll
    assert count_after_poll2 == count_after_poll
    assert count_after_inv2 == count_after_poll
    assert {a["anomaly_id"] for a in inv1["detected_anomalies"]} == {
        a["anomaly_id"] for a in inv2["detected_anomalies"]
    }
    assert all(a["status"] == "investigating" for a in inv2["detected_anomalies"])
