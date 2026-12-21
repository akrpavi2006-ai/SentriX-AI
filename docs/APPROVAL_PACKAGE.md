# SentriX AI — Governance & Approval Package

## 1. Objectives

Provide an autonomous, explainable, read-only AIOps investigation assistant that accelerates root-cause triage for system metrics and logs while keeping humans fully in control of remediation decisions.

## 2. Scope & Boundaries

- **In Scope:** Read-only host telemetry (`psutil`), read-only Prometheus PromQL queries, structured log analysis, anomaly detection, multi-agent RCA, report generation, and isolated synthetic simulation for demos/tests.
- **Out of Scope:** Automated service restarts, deployment rollbacks, configuration writes, database updates on monitored targets, container orchestration changes, or arbitrary shell command execution.

## 3. Read-Only Guarantees

| Control | Implementation |
|---|---|
| Explicit Tool Allowlist | `ALLOWED_AGENT_TOOLS` in `backend/app/utils/security.py` |
| Forbidden Action Guard | `FORBIDDEN_ACTIONS` raise `ReadOnlyViolationError` |
| HTTP Response Declaration | `X-SentriX-Mode: READ_ONLY` on every backend response |
| Secret Protection | `redact_secrets()` strips API keys/passwords/tokens; `.env` excluded via `.gitignore` |
| Immutable Audit Trail | Every investigation start/complete/error and simulation toggle logged to SQLite `audit_logs` |

## 4. Permissions Required

- Read access to local CPU/memory metrics via `psutil`.
- Optional outbound HTTP `GET` access to Prometheus (`PROMETHEUS_URL`) and isolated `demo-app` (`DEMO_APP_URL`).
- Optional outbound HTTPS access to Google Gemini API (`GEMINI_API_KEY` stored only in `backend/.env`).
- Local filesystem write access strictly within `D:\SentriX-AI\data\` for SQLite storage and backend logs.

## 5. Risk Assessment

| Risk | Likelihood | Impact | Mitigation |
|---|---|---|---|
| LLM Hallucination | Medium | Medium | Strict evidence-ID validation, system prompt grounding, independent confidence calculation, fallback mode |
| Accidental Remediation | Low | High | Hardcoded read-only allowlist; no shell/write tools exist inside agent layer |
| Simulation Misread as Real | Low | Medium | Persistent `SIMULATED` badges, top warning banner, explicit per-metric `data_source` tags |
| Secret Leakage | Low | High | Keys backend-only, `.gitignore`, redaction regex, never returned by `/api/info` |

## 6. Approval Status

> [!NOTE]
> Pending review by hackathon judges / project mentors. No external production approvals are claimed or fabricated.
