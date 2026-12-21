# SentriX AI — Sample Agent Reasoning Traces

This document illustrates how SentriX AI traces evidence through all four LangGraph agents during the **`db_timeout`** isolated simulation scenario.

## Trace Walkthrough: `db_timeout` (Severity: `High`)

### Step 1 — Detection Agent
- **Tools used:** `read_metrics_current`, `read_baseline_stats`
- **Signals flagged:**
  - `db_latency_ms` breached Critical threshold (observed synthetic value `> 1000 ms` vs rolling baseline `~42 ms`).
  - `api_latency_ms` breached High/Critical threshold (observed synthetic value `> 1200 ms` vs baseline `~175 ms`).
  - `http_error_rate` and `http_error_count` breached High/Critical thresholds.
  - `IsolationForest` flagged multivariate anomaly relative to healthy baseline window.
- **Output:** Structured `AnomalyRecord[]` with `data_source="SIMULATED"` and explicit `detection_method` (`HYBRID` / `RULE_THRESHOLD`).

### Step 2 — Investigation Agent
- **Tools used:** `read_metrics_history`, `read_application_logs`, `read_service_health`
- **Evidence collected:**
  - Metric evidence items (`ev-m-*`) linking observed deviations to baseline values.
  - Structured error logs (`ev-l-*`) from `postgres-db` (*"Query execution exceeded pool timeout"*) and `demo-api` (*"Upstream database timeout while serving GET /api/orders"*).
  - Contradiction check: confirms DB latency was NOT healthy during the API spike.

### Step 3 — Correlation Agent
- **Tools used:** `correlate_events`
- **Graph built:** `postgres-db (Suspected Cause)` —`slow_query_propagation`→ `demo-api (Symptom)` —`timeout_error_cascade`→ `http-500 (Symptom)`
- **Caveat attached:** *"Temporal coincidence alone does not prove causation; dependency and log evidence are required."*
- **Alternative explanations recorded:** Network congestion between `demo-api` and `postgres-db`; unindexed heavy query or lock contention inside database.

### Step 4 — Diagnosis Agent
- **Tools used:** `validate_evidence`, `calculate_confidence`, `generate_diagnosis_explanation`
- **Independent Confidence Calculation:**
  - Metric component (weight `0.40`): strong alignment across DB latency, API latency, error rate.
  - Log component (weight `0.35`): corroborating timeout & HTTP 500 error logs present.
  - Correlation component (weight `0.25`): 2 directed edges + temporal alignment.
  - Result capped at `95.0` (never claims 100% certainty without human check).
- **Engine provenance:** Honestly stamped `GEMINI` if `GEMINI_API_KEY` is configured and reachable, otherwise `RULE_BASED_FALLBACK` with the exact `fallback_reason`.
- **Recommended next steps:** Read-only human checks (inspect slow query logs, connection pool saturation, lock wait stats).

## Insufficient Evidence Behavior

When no anomalies or corroborating evidence exist, or when contradicting evidence equals/exceeds supporting evidence:
- `confidence.verdict` becomes `"Inconclusive"`
- `diagnosis.status` becomes `"inconclusive"`
- `diagnosis.root_cause_hypothesis` is strictly returned as:
  `"Insufficient evidence to determine root cause."`
