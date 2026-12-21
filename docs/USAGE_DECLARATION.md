# SentriX AI — AI Usage & Transparency Declaration

## 1. AI Models & Frameworks Used

- **Google Gemini API (`google-genai` SDK):** Optional generative reasoning layer invoked solely by the Diagnosis Agent to interpret collected evidence, generate structured explanations, summarize incidents, propose alternative hypotheses, and suggest read-only next investigation steps.
- **Fallback Engine (`sentrix-deterministic-fallback-v1`):** Rule-based deterministic engine used automatically whenever `GEMINI_API_KEY` is unset, rate-limited, times out, or returns invalid output. Fallback output is **never** disguised as Gemini output.
- **LangGraph (`StateGraph`):** Coordinates the sequential multi-agent pipeline (`Detection → Investigation → Correlation → Diagnosis`).
- **Scikit-learn (`IsolationForest`):** Unsupervised machine-learning model detecting multivariate metric deviations against healthy rolling baselines.

## 2. Human Oversight

- SentriX AI provides **advisory, read-only root-cause hypotheses**.
- Human engineers must verify recommended read-only checks before taking any operational action.
- Confidence scores are heuristic weighted scores (`40% Metric + 35% Log + 25% Correlation`), capped at `95.0`, and explicitly **not** statistically calibrated probabilities.

## 3. Data Sources & Simulation Disclosure

- **Real Monitoring (`REAL`):** Local host CPU and memory collected via `psutil`, plus live FastAPI backend request telemetry.
- **Prometheus (`PROMETHEUS`):** Optional real PromQL queries when a Prometheus server is reachable at `PROMETHEUS_URL`.
- **Controlled Simulation (`SIMULATED`):** Synthetic scenarios (`db_timeout`, `cpu_spike`, `memory_spike`, `slow_api`, `http_500_spike`, `dependency_failure`) generated inside an isolated simulator solely for safe testing and hackathon demonstration. Simulated metrics and logs are prominently labeled in API payloads, SQLite records, and UI banners.

## 4. Known Limitations

- If Prometheus and `demo-app` are offline, `db_latency_ms` falls back to a nominal local probe baseline outside simulation mode; the UI `data_source_note` states this explicitly.
- SQLite storage is lightweight and intended for hackathon/single-node deployments rather than multi-region production clusters.
- The frontend build uses `@rollup/wasm-node` to stay compatible with Windows Application Control policies that block native `.node` binaries.
- External Gemini API availability depends on upstream capacity (`503 UNAVAILABLE` / `429 RESOURCE_EXHAUSTED`). SentriX AI uses bounded exponential backoff retries and falls back honestly to `RULE_BASED_FALLBACK` when unavailable.
- Heuristic confidence scores are deterministic and deduplicated (capped at `95.0`) and are **not** statistically calibrated probabilities.
