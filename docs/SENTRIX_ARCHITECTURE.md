# SentriX AI — Architecture Document

## High-Level System Architecture

```mermaid
flowchart TD
    A["Monitoring Sources\n(psutil, Prometheus, demo-app)"] --> B["MetricsService & LogService\n(Source Tags: REAL / PROMETHEUS / SIMULATED)"]
    S["Isolated Incident Simulator\n(6 Safe Synthetic Scenarios)"] -.-> B
    B --> C["FastAPI Backend\n(READ_ONLY Middleware + /metrics)"]
    C --> D["Anomaly Detection Engine\n(Rules + Z-Score + Isolation Forest)"]
    D --> E["LangGraph StateGraph Orchestrator"]
    E --> F["Detection Agent"]
    F --> G["Investigation Agent"]
    G --> H["Correlation Agent"]
    H --> I["Diagnosis Agent"]
    I --> J["Google Gemini API\n(Structured JSON)"]
    I -.->|"If unset/error"| K["Rule-Based Fallback\n(Honestly Labeled)"]
    J --> L["Evidence Validation &\nConfidence Scoring (40/35/25)"]
    K --> L
    L --> M["SQLite Repository\n(Reports, Investigations, Audit Logs)"]
    M --> N["React + Vite + Tailwind Dashboard\n(9 Enterprise Pages)"]
```

## Component Map

| Layer | Path | Responsibility |
|---|---|---|
| API Routers | `backend/app/api/` | Health, metrics, logs, anomalies, incidents, simulation, investigations, reports |
| Agents | `backend/app/agents/` | 4 coordinated LangGraph nodes + compiled `StateGraph` orchestrator |
| Detection | `backend/app/detection/` | Rolling baselines, threshold rules, Isolation Forest, transparent confidence scoring |
| Services | `backend/app/services/` | `metrics_service`, `prometheus_service`, `log_service`, `simulation_service`, `gemini_service`, `investigation_service` |
| Storage | `backend/app/storage/repository.py` | Thread-safe SQLite persistence for all records and immutable audit trail |
| Security | `backend/app/utils/security.py` | Tool allowlist, forbidden action blocking, secret redaction, input sanitization |
| Demo Target | `demo-app/main.py` | Isolated FastAPI target exposing Prometheus `/metrics` |
| Monitoring | `monitoring/prometheus.yml` | Prometheus scrape config for backend & demo-app |
| Frontend | `frontend/src/` | 9-page React SPA connected via centralized Axios client (`src/api/client.js`) |

## Agent Workflow Sequence

```mermaid
sequenceDiagram
    participant UI as React Dashboard
    participant API as FastAPI Backend
    participant LG as LangGraph Orchestrator
    participant AI as Gemini / Fallback
    participant DB as SQLite Repository

    UI->>API: POST /api/investigations/start
    API->>DB: Log audit (READ_ONLY, ALLOWED)
    API->>LG: Invoke compiled StateGraph
    LG->>LG: detection_agent (rules + Isolation Forest)
    LG->>LG: investigation_agent (read-only logs/metrics/contradictions)
    LG->>LG: correlation_agent (dependency graph + temporal order)
    LG->>AI: diagnosis_agent (evidence-only JSON request)
    AI-->>LG: Structured hypothesis + steps (no confidence %)
    LG->>LG: Calculate independent confidence (40/35/25, deduped & scaled)
    LG-->>API: Completed InvestigationState
    API->>DB: Persist anomaly, incident, investigation, report, audit (tagged simulation_run_id)
    API-->>UI: 201 InvestigationRecord
```

## Run Isolation Guarantees

- Each `POST /api/simulation/start` assigns a unique `simulation_run_id` (`sim-<hex>`).
- `LogService.get_recent_logs` filters strictly by `simulation_run_id` (or `exclude_simulated=True` for real monitoring) and incident time window `[window_start, window_end]`.
- `MetricsService.get_history`, `InvestigationAgent`, `CorrelationAgent`, and `DiagnosisAgent` enforce defense-in-depth filtering by `simulation_run_id` and `incident_id` so stale PostgreSQL, CPU, or payment-gateway records cannot contaminate another scenario.
- `SentrixRepository` performs idempotent `ALTER TABLE ... ADD COLUMN simulation_run_id TEXT` migrations to preserve existing SQLite databases.

