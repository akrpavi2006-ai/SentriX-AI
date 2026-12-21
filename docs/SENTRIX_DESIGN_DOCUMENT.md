# SentriX AI — Design Document

## 1. Problem Analysis

Distributed systems fail in cascading ways. A single bottleneck (e.g., database connection pool saturation) manifests simultaneously as elevated API latency, HTTP 5xx errors, and worker queue growth. Manual root-cause triage requires correlating metrics, logs, and dependencies under pressure.

## 2. Design Goals

- **Autonomous yet Read-Only:** Automate investigation and explanation without granting write, restart, or remediation permissions.
- **Evidence-Grounded & Honest:** Clearly distinguish `REAL`, `PROMETHEUS`, `DEMO_APP`, and `SIMULATED` data sources, and distinguish `GEMINI` output from `RULE_BASED_FALLBACK`.
- **Transparent Confidence:** Never delegate confidence percentages to an LLM. Compute scores deterministically from collected evidence.
- **Modular & Team-Friendly:** Separate API routers, agents, detection math, services, schemas, storage, and frontend views.

## 3. Monitored Metrics (8 Signals)

1. `cpu_percent` (`demo-worker` / host via `psutil`)
2. `memory_percent` (`demo-api` / host via `psutil`)
3. `api_latency_ms` (`demo-api` / Prometheus / backend telemetry)
4. `http_request_count`
5. `http_error_count`
6. `http_error_rate`
7. `db_latency_ms` (`postgres-db` / demo-app / Prometheus)
8. `service_availability`

## 4. Anomaly Detection Methodology

- **Rolling Baselines (`baseline.py`):** Computes mean, guarded standard deviation, min/max, and signed z-score while preferring non-simulated points for baseline estimation.
- **Rule-Based Thresholds (`rules.py`):** Configurable high/critical thresholds classify severity into `Critical`, `High`, `Medium`, `Low`, or `Normal`.
- **Isolation Forest (`isolation_forest.py`):** Trains Scikit-learn `IsolationForest(n_estimators=80, contamination=0.08)` on standardized baseline windows (minimum 10 points) to flag multivariate anomalies.
- **Distinction:** Every `AnomalyRecord` exposes `threshold_breached`, `ml_flagged`, and `detection_method` (`RULE_THRESHOLD`, `STATISTICAL_ZSCORE`, `ISOLATION_FOREST`, or `HYBRID`).

## 5. Multi-Agent Design (LangGraph)

Implemented as a compiled `StateGraph` (`backend/app/agents/orchestrator.py`) sharing typed `InvestigationState`:

1. **Detection Agent** → detects anomalies & produces baseline snapshots.
2. **Investigation Agent** → gathers metrics, structured logs, contradicting observations, and builds the initial timeline.
3. **Correlation Agent** → detects dependency & temporal patterns (`postgres-db -> demo-api -> http-500`, `payment-gateway -> demo-api`, CPU/memory saturation, isolated slow API / 500 spike) with an explicit causation caveat.
4. **Diagnosis Agent** → runs deterministic confidence scoring, validates evidence sufficiency, calls Gemini (`google-genai`) with strict Pydantic JSON schema (or honest rule-based fallback), and outputs `"Insufficient evidence to determine root cause."` when warranted.

## 6. Confidence Scoring Formula

Initial configurable heuristic weights (NOT statistically calibrated probabilities):

$$\text{Score} = \min\Big(95,\; \max\big(0,\; w_m M + w_l L + w_c C - P_{\text{contra}}\big)\Big)$$

- $w_m = 0.40$ (Metric Evidence component $M \in [0, 100]$)
- $w_l = 0.35$ (Log Evidence component $L \in [0, 100]$)
- $w_c = 0.25$ (Temporal & Correlation component $C \in [0, 100]$)
- $P_{\text{contra}}$ = contradiction penalty (`min(40, 18 * contradicting_count)`)
- **Hard Cap:** Capped at `95.0` so an autonomous heuristic never implies 100% certainty without human engineering verification.
- **Evidence Coverage:** Tracks presence of the 3 observability pillars (`metrics`, `logs`, `correlation/temporal`) as `0%`, `33.3%`, `66.7%`, or `100%`.

## 7. Security Model

- `ALLOWED_AGENT_TOOLS` allowlist enforced before tool calls.
- `FORBIDDEN_ACTIONS` explicitly raise `ReadOnlyViolationError`.
- `X-SentriX-Mode: READ_ONLY` response header added globally.
- `redact_secrets()` strips API keys/passwords/tokens from logs and errors.
- Synthetic simulation runs solely in memory inside `SimulationService` (and optional isolated `demo-app` container).
