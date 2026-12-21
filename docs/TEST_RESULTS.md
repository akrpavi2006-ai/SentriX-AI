# SentriX AI — Final Post-Fix Validation & Test Results

All results below reflect real executions on **Windows (Python 3.11.9, Node v24.16.0)** against both automated tests and the live running stack (`http://localhost:8000` & `http://localhost:5173`). No results are fabricated, and every remaining limitation is reported honestly.

## 1. Connectivity & Security Checks (`task-376`, Step 1)

- **Backend `http://localhost:8000/health`:** `200`, header `X-SentriX-Mode: READ_ONLY`, `status: healthy`
- **Backend `http://localhost:8000/api/info`:** `read_only=True`, `gemini_configured=True`, `key_leaked=False`
- **Frontend `http://localhost:5173/`:** `200` (`SentriX AI` served)
- **Active Processes:**
  - `uvicorn app.main:app --reload --port 8000` (PID `33776`)
  - `vite` dev server on port `5173` (PID `24732`)

## 2. Live Cross-Status Deduplication (`task-376`, Step 2)

Sequence executed on `simulation_run_id = sim-eb6f4de20a` (`memory_spike`, `High`):
`poll → inv1 → poll × 2 → inv2 → poll`

| Stage | SQLite Anomaly Rows | Canonical IDs Unchanged | Statuses |
|---|---:|---|---|
| `after_poll1` | `3` | — | `active` |
| `after_inv1` (`inv-62d19b9d`, `GEMINI`) | `3` | Yes | `investigating` |
| `after_poll2x2` | `3` | Yes | `investigating` |
| `after_inv2` (`inv-a449c2b2`, `GEMINI`) | `3` | Yes | `investigating` |
| `after_poll3` | `3` | Yes | `investigating` |

- `canonical_ids_unchanged`: **`true`**
- `statuses_after_poll3`: **`["investigating"]`** (never downgraded to `active`)
- `distinct_investigations`: **`true`** (`inv-62d19b9d` ≠ `inv-a449c2b2`)

## 3. Live Six-Scenario Post-Fix Integration Test (`task-376`, Step 3)

Executed sequentially against `http://localhost:8000` with live `gemini-2.5-flash` (polling before investigation, running investigation, then polling again):

| Scenario | Run ID | Investigation ID | Correlation Nodes | Rows (Poll / Inv / Post-Poll) | Dup Rows | Engine | Confidence | Coverage | Isolated | Root Cause Hypothesis |
|---|---|---|---|---|---:|---|---:|---:|---|---|
| `db_timeout` | `sim-0c44f07b1b` | `inv-934b6b31` | `postgres-db`, `demo-api`, `http-500` | `5 / 5 / 5` | `0` | `GEMINI` | 95.0 | 100.0 | Yes | PostgreSQL connection pool exhaustion and query timeouts leading to upstream database timeouts in demo-api. |
| `memory_spike` | `sim-060b16cab4` | `inv-2422397e` | `demo-api-memory`, `demo-api` | `3 / 3 / 3` | `0` | `GEMINI` | 77.0 | 100.0 | Yes | Memory pressure and garbage collection pauses in the demo-api service impacting heap allocation. |
| `cpu_spike` | `sim-cf84fb32a5` | `inv-d26611e3` | `demo-worker`, `demo-api` | `3 / 3 / 3` | `0` | `GEMINI` | 92.8 | 100.0 | Yes | Worker CPU saturation and rising scheduler queue depth in demo-worker. |
| `slow_api` | `sim-cf3d38762d` | `inv-1441890a` | `demo-api` | `2 / 2 / 2` | `0` | `GEMINI` | 61.2 | 100.0 | Yes | API latency bottleneck in demo-api service on the `/api/checkout` endpoint with nominal database performance. |
| `http_500_spike` | `sim-7c9f0e961b` | `inv-c379ecf1` | `demo-api`, `http-500` | `3 / 3 / 3` | `0` | `GEMINI` | 77.0 | 100.0 | Yes | An unhandled application exception spike in demo-api is causing a surge in HTTP 500 responses and a degradation in service availability. |
| `dependency_failure` | `sim-f70c5a6d0b` | `inv-a611bf7c` | `payment-gateway`, `demo-api`, `http-500` | `4 / 4 / 4` | `0` | `GEMINI` | 95.0 | 100.0 | Yes | Downstream failures in `payment-gateway` (connection refused, open circuit breakers) causing retry exhaustion, latency, errors, and reduced availability in `demo-api`. |

Summary: **`total_dups=0 | all_isolated=True | all_kw_match=True`** (`fallback_reason=null` on all 6/6 scenarios).

## 4. Dashboard Telemetry & Health Verification (`task-376`, Step 4)

- `GET /api/metrics/history?range=15m&limit=30` → `count=30`, `sources=['REAL', 'SIMULATED']`
- Live snapshot: `CPU=28.8%`, `MEM=87.6%`, `src=REAL`
- Non-healthy services attributed honestly:
  - `Host System (psutil)`: `degraded` (`REAL`, `CPU 28.8% | Memory 87.6%`)
  - `demo-api`: `critical` (`LOCAL_PROBE`, `p95 2840 ms | Error rate 0.0%` — elevated due to offline Prometheus/`demo-app` probe timeouts)
  - `prometheus`: `unknown` (`PROMETHEUS`, `Offline (optional — psutil active)`)
- SQLite totals (historical records preserved):
  - `anomalies`: `REAL=34`, `SIMULATED=404`
  - `incidents`: `REAL=2`, `SIMULATED=55`
  - `investigations`: `REAL=2`, `SIMULATED=55`

## 5. Automated Test Suite & Production Build

- **Cross-status dedup tests (`task-356`):** `4 passed in 55.96s` (including 8-thread concurrent `BEGIN IMMEDIATE` test)
- **Complete Pytest suite (`task-360`):** `42 passed in 463.72s (0:07:43)` *(isolated temporary DB via `backend/tests/conftest.py`)*
- **Frontend production build (`task-361`):** `✓ built in 11.15s` (`2069 modules transformed`, exit code `0`, `@rollup/wasm-node@^4.30.0`)

## 6. Remaining Limitations / Unverified Checks

- **Browser screenshots & E2E tests:** Automated browser screenshots (`screenshots/`) and React component/E2E tests were not captured in this session (full-width `Layout.jsx` CSS fix and Vite build are verified, visual rendering on physical viewports should be checked directly in the browser).
- **Pre-fix historical SQLite records:** Older rows created before `simulation_run_id` isolation and `upsert_anomaly_dedup` remain preserved in `D:\SentriX-AI\data\sentrix.db`.
- **Offline optional services:** When Prometheus (`9090`) and `demo-app` (`8001`) are offline, localhost TCP probe timeouts elevate `demo-api` local probe latency (`2840 ms` critical during sequential runs) and extend test runtime.
- **External Gemini availability:** Upstream `503`/`429` outages can still occur; bounded exponential backoff retries and honest `RULE_BASED_FALLBACK` are verified by unit tests.
- **Heuristic confidence score:** Deterministic, deduplicated, and capped at `95.0` — **not** a statistically calibrated probability.
