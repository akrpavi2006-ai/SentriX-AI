"""Regression tests for Gemini structured output parsing and evidence_id type normalization."""

from __future__ import annotations

import json
from types import SimpleNamespace
from unittest.mock import patch

from app.agents.diagnosis_agent import run_diagnosis_agent
from app.schemas.anomaly import AnomalyRecord
from app.schemas.diagnosis import EvidenceItem, GeminiDiagnosisOutput
from app.schemas.investigation import CorrelationResult
from app.services.gemini_service import (
    GeminiService,
    normalize_evidence_items,
    parse_gemini_diagnosis_response,
)
from app.utils.timestamps import utc_now_iso


def _sample_evidence() -> list[EvidenceItem]:
    ts = utc_now_iso()
    return [
        EvidenceItem(
            evidence_id="ev-m-001",
            category="metric",
            source="postgres-db:db_latency_ms",
            timestamp=ts,
            summary="db_latency_ms spiked to 1650 ms",
            value="1650",
            supports_root_cause=True,
            data_source="SIMULATED",
        ),
        EvidenceItem(
            evidence_id="ev-l-002",
            category="log",
            source="log:postgres-db",
            timestamp=ts,
            summary="[ERROR] Pool timeout waiting for connection",
            value="ERROR",
            supports_root_cause=True,
            data_source="SIMULATED",
        ),
    ]


class _FakeModels:
    def __init__(self, handler):
        self._handler = handler

    def generate_content(self, **kwargs):
        return self._handler(**kwargs)


class _FakeClient:
    def __init__(self, handler):
        self.models = _FakeModels(handler)

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb):
        return False


def _make_configured_service(max_retries: int = 0) -> GeminiService:
    svc = GeminiService()
    svc.settings = svc.settings.model_copy(
        update={
            "gemini_api_key": "fake-test-key-not-real",
            "gemini_model": "gemini-2.5-flash",
            "gemini_max_retries": max_retries,
        }
    )
    return svc


def test_regression_no_dict_attribute_error_and_validates_cited_ids():
    """Reproduces the exact path that previously threw 'dict' object has no attribute 'evidence_id'."""
    payload = {
        "root_cause_hypothesis": "Database pool exhaustion slowing API handlers.",
        "explanation": "DB latency jumped alongside timeout logs.",
        "alternative_hypotheses": ["Lock contention"],
        "contradicting_observations": [],
        "recommended_next_steps": ["Inspect read-only DB connection pool stats."],
        "cited_evidence_ids": ["ev-m-001", "ev-l-002", "ev-hallucinated-999"],
        "sufficient_evidence": True,
    }
    fake_resp = SimpleNamespace(text=json.dumps(payload), parsed=None)
    svc = _make_configured_service()

    with patch("google.genai.Client", return_value=_FakeClient(lambda **_kw: fake_resp)):
        parsed, engine, fallback_reason = svc.analyze_evidence(
            evidence=_sample_evidence(),
            related_services=["postgres-db", "demo-api"],
            correlation_summary={"suspected_dependency": "postgres-db -> demo-api"},
        )

    assert engine == "GEMINI"
    assert fallback_reason is None
    assert parsed is not None
    assert parsed.cited_evidence_ids == ["ev-m-001", "ev-l-002"]


def test_dict_evidence_and_malformed_entries_normalized_safely():
    ts = utc_now_iso()
    mixed = [
        _sample_evidence()[0],
        {
            "id": "ev-alias-003",
            "category": "log",
            "source": "log:demo-api",
            "timestamp": ts,
            "summary": "[ERROR] Upstream DB timeout",
            "value": "ERROR",
            "supports_root_cause": True,
            "data_source": "SIMULATED",
        },
        {"broken": "missing required fields"},
        "not-even-a-dict",
    ]
    normalized = normalize_evidence_items(mixed)  # type: ignore[arg-type]
    assert len(normalized) == 2
    assert all(isinstance(item, EvidenceItem) for item in normalized)
    assert normalized[0].evidence_id == "ev-m-001"
    assert normalized[1].evidence_id == "ev-alias-003"
    assert normalized[1].data_source == "SIMULATED"


def test_parse_response_accepts_dict_parsed_model_and_missing_optional_fields():
    minimal = {
        "root_cause_hypothesis": "Database latency spike.",
        "explanation": "Supported by ev-m-001.",
    }
    out_from_dict = parse_gemini_diagnosis_response(SimpleNamespace(parsed=minimal, text=None))
    assert isinstance(out_from_dict, GeminiDiagnosisOutput)
    assert out_from_dict.alternative_hypotheses == []
    assert out_from_dict.cited_evidence_ids == []
    assert out_from_dict.sufficient_evidence is True

    out_from_fenced = parse_gemini_diagnosis_response(
        SimpleNamespace(parsed=None, text=f"```json\n{json.dumps(minimal)}\n```")
    )
    assert out_from_fenced.root_cause_hypothesis == "Database latency spike."


def test_empty_evidence_skips_gemini_and_returns_honest_fallback():
    svc = _make_configured_service()
    parsed, engine, reason = svc.analyze_evidence([], [], {})
    assert engine == "RULE_BASED_FALLBACK"
    assert parsed is not None
    assert parsed.sufficient_evidence is False
    assert "No evidence" in (reason or "")


def test_invalid_json_returns_rule_based_fallback():
    fake_resp = SimpleNamespace(text="{not valid json", parsed=None)
    svc = _make_configured_service(max_retries=0)
    with patch("google.genai.Client", return_value=_FakeClient(lambda **_kw: fake_resp)):
        parsed, engine, reason = svc.analyze_evidence(_sample_evidence(), ["postgres-db"], {})
    assert parsed is None
    assert engine == "RULE_BASED_FALLBACK"
    assert "Invalid structured JSON" in (reason or "")


def test_timeout_and_rate_limit_fall_back_honestly():
    svc = _make_configured_service(max_retries=0)

    def _raise_timeout(**_kw):
        raise TimeoutError("Read timed out waiting for Gemini")

    with patch("google.genai.Client", return_value=_FakeClient(_raise_timeout)):
        parsed, engine, reason = svc.analyze_evidence(_sample_evidence(), ["postgres-db"], {})
    assert parsed is None
    assert engine == "RULE_BASED_FALLBACK"
    assert "Gemini request timed out" in (reason or "")

    # Verify full Diagnosis Agent still returns a valid diagnosis with honest fallback provenance on timeout
    run_id = "sim-timeout-fb"
    ts = utc_now_iso()
    scoped_ev = [{**e.model_dump(), "simulation_run_id": run_id} for e in _sample_evidence()]
    ano = AnomalyRecord(
        anomaly_id="ano-timeout-1",
        metric_name="db_latency_ms",
        service_name="postgres-db",
        observed_value=1650.0,
        baseline_value=42.0,
        deviation_pct=3828.6,
        anomaly_score=0.95,
        severity="Critical",
        detection_method="HYBRID",
        threshold_breached=True,
        ml_flagged=True,
        data_source="SIMULATED",
        simulation_run_id=run_id,
        explanation="DB latency breached critical threshold.",
        detected_at=ts,
    )
    corr = CorrelationResult(
        correlated_events=["DB latency elevated"],
        suspected_dependency="postgres-db -> demo-api",
        temporal_relationships=["DB led API"],
        simulation_run_id=run_id,
    )
    with (
        patch("app.agents.diagnosis_agent.get_gemini_service", return_value=svc),
        patch("google.genai.Client", return_value=_FakeClient(_raise_timeout)),
    ):
        report, _, trace = run_diagnosis_agent(
            [ano],
            ["postgres-db", "demo-api"],
            scoped_ev,  # type: ignore[arg-type]
            corr,
            simulation_run_id=run_id,
        )
    assert report.reasoning_engine == "RULE_BASED_FALLBACK"
    assert report.model_name == "sentrix-deterministic-fallback-v1"
    assert "Gemini request timed out" in (report.fallback_reason or "")
    assert "database" in report.root_cause_hypothesis.lower()
    assert trace.status == "completed"

    # Separate assertion for 429 rate-limit fallback
    def _raise_429(**_kw):
        raise RuntimeError("429 RESOURCE_EXHAUSTED quota exceeded")

    with patch("google.genai.Client", return_value=_FakeClient(_raise_429)):
        parsed2, engine2, reason2 = svc.analyze_evidence(_sample_evidence(), ["postgres-db"], {})
    assert parsed2 is None
    assert engine2 == "RULE_BASED_FALLBACK"
    assert "rate limit" in (reason2 or "").lower()


def test_diagnosis_agent_handles_dict_evidence_with_mocked_gemini():
    run_id = "sim-regtest-1"
    raw_dict_evidence = [{**e.model_dump(), "simulation_run_id": run_id} for e in _sample_evidence()]
    ano = AnomalyRecord(
        anomaly_id="ano-1",
        metric_name="db_latency_ms",
        service_name="postgres-db",
        observed_value=1650.0,
        baseline_value=42.0,
        deviation_pct=3828.6,
        anomaly_score=0.95,
        severity="Critical",
        detection_method="HYBRID",
        threshold_breached=True,
        ml_flagged=True,
        data_source="SIMULATED",
        simulation_run_id=run_id,
        explanation="DB latency breached critical threshold.",
        detected_at=utc_now_iso(),
    )
    corr = CorrelationResult(
        correlated_events=["DB latency aligned with API latency"],
        suspected_dependency="postgres-db -> demo-api",
        temporal_relationships=["DB latency led API latency"],
        simulation_run_id=run_id,
    )
    fake_out = GeminiDiagnosisOutput(
        root_cause_hypothesis="Database pool timeout caused degradation.",
        explanation="Grounded in ev-m-001 and ev-l-002.",
        cited_evidence_ids=["ev-m-001", "ev-l-002"],
        recommended_next_steps=["Inspect slow query logs (read-only)."],
        sufficient_evidence=True,
    )
    with patch(
        "app.services.gemini_service.GeminiService.analyze_evidence",
        return_value=(fake_out, "GEMINI", None),
    ):
        report, _, trace = run_diagnosis_agent(
            [ano],
            ["postgres-db", "demo-api"],
            raw_dict_evidence,  # type: ignore[arg-type]
            corr,
            simulation_run_id=run_id,
        )

    assert report.reasoning_engine == "GEMINI"
    assert report.status == "diagnosed"
    assert len(report.supporting_evidence) == 2
    assert trace.status == "completed"


def test_503_unavailable_retries_with_backoff_and_falls_back_honestly():
    svc = _make_configured_service(max_retries=2)
    calls = {"count": 0}
    sleeps: list[float] = []

    def _raise_503(**_kw):
        calls["count"] += 1
        raise RuntimeError("503 UNAVAILABLE. This model is currently experiencing high demand.")

    with (
        patch("google.genai.Client", return_value=_FakeClient(_raise_503)),
        patch("app.services.gemini_service.time.sleep", side_effect=sleeps.append),
    ):
        parsed, engine, reason = svc.analyze_evidence(_sample_evidence(), ["demo-api"], {})

    assert parsed is None
    assert engine == "RULE_BASED_FALLBACK"
    assert "503 UNAVAILABLE" in (reason or "")
    assert calls["count"] == 3
    assert sleeps == [1.5, 3.0]


def test_auth_error_fails_fast_without_retrying():
    svc = _make_configured_service(max_retries=2)
    calls = {"count": 0}

    def _raise_401(**_kw):
        calls["count"] += 1
        raise RuntimeError("401 API_KEY_INVALID")

    with patch("google.genai.Client", return_value=_FakeClient(_raise_401)):
        parsed, engine, reason = svc.analyze_evidence(_sample_evidence(), ["demo-api"], {})

    assert parsed is None
    assert engine == "RULE_BASED_FALLBACK"
    assert "authentication" in (reason or "").lower()
    assert calls["count"] == 1
