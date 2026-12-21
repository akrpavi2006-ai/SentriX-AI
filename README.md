# SentriX AI — Autonomous System Intelligence

**Tagline:** *Detect. Investigate. Diagnose.*

SentriX AI is a read-only, multi-agent autonomous system monitoring and root-cause investigation platform built with **FastAPI**, **LangGraph**, **Google Gemini (`google-genai`)**, **Scikit-learn Isolation Forest**, **Prometheus**, **psutil**, and a **React + Vite + Tailwind CSS** enterprise observability dashboard.

---

## Problem Statement

Modern software systems emit massive volumes of metrics, logs, alerts, and operational signals. When latency or error rates spike, engineers spend valuable time manually inspecting dashboards, grepping logs, comparing baselines, and tracing dependencies to hypothesize a root cause.

## Proposed Solution

SentriX AI automates read-only incident investigation through a coordinated **4-agent LangGraph workflow**:

1. **Detection Agent** — Evaluates 8 core metrics using configurable threshold rules, rolling z-score baselines, and Scikit-learn Isolation Forest.
2. **Investigation Agent** — Gathers read-only contextual metrics, structured error/warning logs, related service health, and contradicting observations into a chronological timeline.
3. **Correlation Agent** — Builds an evidence-based service/metric correlation graph with temporal ordering while explicitly avoiding false causation claims from coincidence alone.
4. **Diagnosis Agent** — Validates evidence, calls Google Gemini (structured JSON via Pydantic) when configured—or falls back honestly to a deterministic rule-based engine—and computes an independent, transparent confidence score (`40% Metric + 35% Log + 25% Temporal/Correlation`).

> **Strict Read-Only Guarantee:** Investigation agents can NEVER restart services, modify configs, delete resources, mutate monitored databases, execute shell commands, or run remediation actions.

---

## Architecture Overview

```text
Monitoring Sources (psutil + Prometheus + isolated demo-app)
            │
            ▼
  FastAPI Backend (READ_ONLY)
            │
            ▼
  Anomaly Detection Engine (Rules + Z-Score + Isolation Forest)
            │
            ▼
  LangGraph StateGraph Orchestrator
   ├─► Detection Agent
   ├─► Investigation Agent
   ├─► Correlation Agent
   └─► Diagnosis Agent
            │
            ├──► Google Gemini API (or honestly labeled Rule-Based Fallback)
            ├──► Evidence Validation & Independent Confidence Scoring (0–95%)
            └──► SQLite Persistent Storage (Anomalies, Incidents, Investigations, Reports, Audit Logs)
            │
            ▼
  React + Vite + Tailwind Enterprise Dashboard (9 Pages)
```

---

## Technology Stack

- **Backend:** Python 3.11, FastAPI, Uvicorn, Pydantic v2, pydantic-settings, HTTPX, SQLite
- **AI & Orchestration:** LangGraph (`StateGraph`), Google Gemini via `google-genai` SDK
- **Anomaly Detection:** Scikit-learn (`IsolationForest`), NumPy, Pandas, statistical rolling baselines
- **Monitoring:** `psutil`, `prometheus-client`, Prometheus HTTP API, isolated `demo-app`
- **Frontend:** React 18, Vite 6 (with WASM Rollup compatibility for Windows Application Control), Tailwind CSS, Recharts, Lucide React, Axios, React Router
- **Testing:** Pytest, FastAPI `TestClient`
- **Infrastructure:** Docker & Docker Compose (`monitoring/prometheus.yml`)

---

## Installation & Running (Windows PowerShell)

### 1. Backend

The virtual environment already exists at `backend\.venv`.

```powershell
# Copy env template (add GEMINI_API_KEY only in your local .env; never commit .env)
Copy-Item D:\SentriX-AI\backend\.env.example D:\SentriX-AI\backend\.env

# Start FastAPI backend on http://localhost:8000
D:\SentriX-AI\backend\.venv\Scripts\uvicorn.exe app.main:app --app-dir D:\SentriX-AI\backend --reload --port 8000
```

Interactive API docs: `http://localhost:8000/docs`  
Prometheus exposition endpoint: `http://localhost:8000/metrics`

### 2. Frontend Dashboard

```powershell
Copy-Item D:\SentriX-AI\frontend\.env.example D:\SentriX-AI\frontend\.env
Set-Location D:\SentriX-AI\frontend
npm run dev
```

Dashboard URL: `http://localhost:5173`

### 3. Optional: Prometheus & Isolated Demo App via Docker Compose

```powershell
Set-Location D:\SentriX-AI
docker compose up --build
```

Prometheus UI: `http://localhost:9090` | Isolated Demo App: `http://localhost:8001`  
*(Docker is optional — the platform works locally using `psutil` and the isolated synthetic simulator if Prometheus/Docker are offline.)*

---

## Running Tests

```powershell
D:\SentriX-AI\backend\.venv\Scripts\python.exe -m pytest -v D:\SentriX-AI\backend\tests
```

---

## Key API Endpoints

| Method | Endpoint | Purpose |
|---|---|---|
| `GET` | `/` `/health` `/api/info` | Service metadata, health, non-secret config & security posture |
| `GET` | `/api/metrics/current` | Live host/service snapshot with `REAL`/`PROMETHEUS`/`SIMULATED` source labels |
| `GET` | `/api/metrics/history?range=15m` | Historical metric points |
| `GET` | `/api/metrics/prometheus?query=up` | Read-only Prometheus PromQL proxy |
| `GET` | `/api/logs` | Structured logs tagged by source (supports `?simulation_run_id=...`) |
| `GET` | `/api/anomalies` `/api/anomalies/{id}` | Detected anomalies with filters (`severity`, `status`, `metric`, `date`, `simulation_run_id`) |
| `GET` | `/api/incidents` `/api/incidents/{id}` | Correlated incident records |
| `POST` | `/api/simulation/start` `/stop` | Isolated synthetic scenario control with unique `simulation_run_id` (never modifies host OS) |
| `GET` | `/api/simulation/status` | Active scenario, `simulation_run_id`, generated metrics, generated logs |
| `POST` | `/api/investigations/start` | Executes run-isolated 4-agent LangGraph investigation workflow (accepts optional `simulation_run_id`) |
| `GET` | `/api/investigations` `/{id}` `/{id}/timeline` | Investigation records & chronological timelines |
| `GET` | `/api/agents/status` | Real idle/running/completed execution traces |
| `GET` | `/api/reports` `/{id}` | Saved investigation reports (exportable as JSON/PDF) |
| `GET` | `/api/audit-logs` | Immutable read-only security audit trail |
| `GET` | `/metrics` | Prometheus scrape endpoint |

### Run Isolation, Gemini Reliability & Confidence Scoring

- **Zero Cross-Scenario Contamination:** Every simulation execution receives a unique `simulation_run_id` (`sim-<id>`), stamped on metric samples, logs, anomalies, evidence items, correlation graphs, incidents, investigations, and reports (migrated safely into SQLite). Real-mode investigations exclude all `SIMULATED` logs/evidence.
- **Gemini `503 UNAVAILABLE` / `429` Resilience:** Transient `503`, `429`, and timeout failures use bounded exponential backoff retries (up to `GEMINI_MAX_RETRIES`, auth errors fail fast) and gracefully fall back to the honestly labeled `RULE_BASED_FALLBACK` engine.
- **Anti-Inflation Confidence Scoring:** Deterministic weighted score (`40% Metric + 35% Log + 25% Correlation`) adjusted for relevance, freshness, consistency, and contradictions. Repeated similar logs are deduplicated via normalized message fingerprinting so log spam cannot inflate confidence. Capped at `95.0` and explicitly NOT a statistically calibrated probability.

---

## Hackathon Demo Scenario (`db_timeout`)

1. Open **Overview Dashboard** (`http://localhost:5173`) to show healthy real `psutil` metrics (`REAL` badge).
2. Navigate to **Incident Simulator**, choose **Database Timeout** (`High`), and click **Start Simulation** (`SIMULATED` banner appears clearly).
3. Click **Trigger Investigation & Open RCA**.
4. Inspect the **Root Cause Analysis** page:
   - Root cause hypothesis (`Database response degradation`)
   - Transparent confidence score breakdown (`40% Metric / 35% Log / 25% Correlation`, capped at 95%)
   - Evidence coverage & supporting/contradicting evidence
   - Directed SVG correlation graph (`postgres-db -> demo-api -> http-500`)
   - Provenance label (`Gemini AI` when key configured, otherwise honestly labeled `Rule-Based Fallback`)
5. Open **Investigation Center** to walk through the chronological timeline & **Read-Only Security Audit Trail**.
6. Open **Reports & History** to export the report as JSON or Print/PDF.
7. Stop the simulation cleanly from **Incident Simulator**.

---

## Security Controls

- Explicit tool allowlist (`ALLOWED_AGENT_TOOLS`) enforced via `assert_tool_allowed()` in `backend/app/utils/security.py`.
- Mutating/remediation actions (`restart_service`, `execute_shell`, `drop_table`, etc.) raise `ReadOnlyViolationError`.
- API responses include `X-SentriX-Mode: READ_ONLY`.
- Secrets are redacted in logs/errors via `redact_secrets()`, and `GEMINI_API_KEY` is never exposed to the frontend or committed to Git.

---

## Team Contributions (4-Member Structure)

- **Member 1 — Backend & Monitoring:** FastAPI architecture (`app/api`, `app/main.py`), `psutil` & Prometheus services (`metrics_service.py`, `prometheus_service.py`), SQLite repository, Docker Compose.
- **Member 2 — AI Agents:** LangGraph orchestrator (`orchestrator.py`), Detection/Investigation/Correlation/Diagnosis agents, `google-genai` Gemini service with structured output & honest fallback.
- **Member 3 — Anomaly Detection & Simulation:** Rolling statistical baselines (`baseline.py`), configurable rules (`rules.py`), Isolation Forest (`isolation_forest.py`), transparent confidence scoring (`scoring.py`), isolated incident simulator & `demo-app`.
- **Member 4 — Frontend & Integration:** 9-page React + Vite + Tailwind dashboard, Recharts visualizations, SVG correlation graph, Axios client, documentation, and hackathon demo flow.

---

## Screenshots

*(Capture live screenshots into `screenshots/` once running locally and embed here.)*

## Live Deployment

- Frontend: https://sentrix-ai-frontend.vercel.app/
- Backend: https://sentrix-ai-backend-0gz4.onrender.com/
- API Documentation: https://sentrix-ai-backend-0gz4.onrender.com/docs
- Health Check: https://sentrix-ai-backend-0gz4.onrender.com/health
