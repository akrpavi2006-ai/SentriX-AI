"""Integration tests for FastAPI endpoints, simulation, LangGraph workflow, persistence, and read-only headers."""

from fastapi.testclient import TestClient

from app.main import app


client = TestClient(app)


def test_core_health_info_and_metrics_endpoints():
    r_root = client.get("/")
    assert r_root.status_code == 200
    assert r_root.headers.get("x-sentrix-mode") == "READ_ONLY"
    assert r_root.json()["mode"] == "READ_ONLY"

    r_health = client.get("/health")
    assert r_health.status_code == 200
    assert r_health.json()["status"] == "healthy"

    r_info = client.get("/api/info")
    assert r_info.status_code == 200
    info = r_info.json()
    assert "gemini_api_key" not in str(info).lower()
    assert info["security"]["read_only_mode"] is True

    r_cur = client.get("/api/metrics/current")
    assert r_cur.status_code == 200
    assert "snapshot" in r_cur.json()

    r_hist = client.get("/api/metrics/history?range=15m")
    assert r_hist.status_code == 200
    assert r_hist.json()["count"] >= 1

    r_prom = client.get("/metrics")
    assert r_prom.status_code == 200
    assert "sentrix_cpu_percent" in r_prom.text


def test_full_db_timeout_simulation_and_multi_agent_investigation():
    # 1. Start isolated db_timeout simulation
    r_start = client.post(
        "/api/simulation/start",
        json={"scenario": "db_timeout", "severity": "High", "duration_seconds": 120},
    )
    assert r_start.status_code == 200
    assert r_start.json()["active"] is True
    assert r_start.json()["scenario"] == "db_timeout"

    # 2. Check current metrics honestly tagged SIMULATED
    r_cur = client.get("/api/metrics/current")
    assert r_cur.status_code == 200
    assert r_cur.json()["snapshot"]["data_source"] == "SIMULATED"
    assert r_cur.json()["snapshot"]["db_latency_ms"] >= 300.0

    # 3. Trigger full 4-agent LangGraph investigation
    r_inv = client.post(
        "/api/investigations/start",
        json={"trigger_reason": "pytest db_timeout end-to-end verification"},
    )
    assert r_inv.status_code == 201
    inv = r_inv.json()
    inv_id = inv["investigation_id"]

    assert inv["read_only_verified"] is True
    assert inv["data_source"] == "SIMULATED"
    assert len(inv["agent_traces"]) == 4
    agent_names = [t["agent_name"] for t in inv["agent_traces"]]
    assert agent_names == [
        "Detection Agent",
        "Investigation Agent",
        "Correlation Agent",
        "Diagnosis Agent",
    ]
    assert "database" in inv["diagnosis"]["root_cause_hypothesis"].lower()
    assert 0.0 < inv["diagnosis"]["confidence"]["score"] <= 95.0
    assert inv["diagnosis"]["reasoning_engine"] in ("GEMINI", "RULE_BASED_FALLBACK")
    assert len(inv["correlation"]["edges"]) >= 1

    # 4. Verify timeline, reports, incidents, anomalies, and audit logs persisted
    r_tl = client.get(f"/api/investigations/{inv_id}/timeline")
    assert r_tl.status_code == 200
    assert r_tl.json()["count"] >= 3

    r_get = client.get(f"/api/investigations/{inv_id}")
    assert r_get.status_code == 200

    assert client.get("/api/anomalies").status_code == 200
    assert client.get("/api/incidents").status_code == 200
    assert client.get("/api/reports").json()["count"] >= 1
    assert client.get("/api/agents/status").status_code == 200
    assert client.get("/api/audit-logs").json()["count"] >= 1

    # 5. Stop simulation cleanly
    r_stop = client.post("/api/simulation/stop")
    assert r_stop.status_code == 200
    assert r_stop.json()["active"] is False


def test_missing_resource_returns_404():
    assert client.get("/api/anomalies/does-not-exist").status_code == 404
    assert client.get("/api/incidents/does-not-exist").status_code == 404
    assert client.get("/api/investigations/does-not-exist").status_code == 404
    assert client.get("/api/reports/does-not-exist").status_code == 404
