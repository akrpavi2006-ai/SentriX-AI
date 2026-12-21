"""Investigation service persisting multi-agent runs, incidents, reports, agent status, and audit logs."""

from __future__ import annotations

import threading
import uuid
from typing import Any

from app.agents.detection_agent import run_detection_scan
from app.agents.orchestrator import execute_investigation_workflow
from app.schemas.incident import IncidentRecord
from app.schemas.investigation import AgentExecutionTrace, InvestigationRecord, ReportSummary
from app.services.metrics_service import get_metrics_service
from app.storage.repository import get_repository
from app.utils.logger import get_logger
from app.utils.timestamps import utc_now_iso

logger = get_logger("sentrix.investigation")

AGENT_NAMES = [
    "Detection Agent",
    "Investigation Agent",
    "Correlation Agent",
    "Diagnosis Agent",
]


class InvestigationService:
    """Coordinates read-only scans, LangGraph investigations, incident records, and real agent execution state."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._is_running = False
        self._active_agent: str | None = None
        self._last_traces: dict[str, AgentExecutionTrace] = {
            name: AgentExecutionTrace(
                agent_name=name,  # type: ignore[arg-type]
                status="idle",
                output_summary="Idle — waiting for investigation trigger.",
            )
            for name in AGENT_NAMES
        }
        self._agent_history: list[AgentExecutionTrace] = []
        self._latest_baselines: list[dict[str, Any]] = []

    def get_agents_status(self) -> dict[str, Any]:
        with self._lock:
            return {
                "workflow_running": self._is_running,
                "active_agent": self._active_agent,
                "agents": [self._last_traces[name].model_dump() for name in AGENT_NAMES],
                "execution_history": [t.model_dump() for t in self._agent_history[-32:][::-1]],
            }

    def run_live_detection(self) -> tuple[list[Any], list[Any]]:
        """Run a lightweight read-only detection pass on the latest metric snapshot."""
        metrics_svc = get_metrics_service()
        metrics_svc.ensure_warmup(min_points=12)
        collected = metrics_svc.collect_snapshot(persist=True)
        current = collected["snapshot"]
        history = metrics_svc.get_history(limit=80)
        anomalies, baselines, trace, _ = run_detection_scan(history, current)

        from datetime import timedelta
        from app.utils.timestamps import to_utc_iso, utc_now

        repo = get_repository()
        cutoff = to_utc_iso(utc_now() - timedelta(seconds=120)) or ""
        persisted_anomalies = []
        for ano in anomalies:
            canonical, _ = repo.upsert_anomaly_dedup(ano, since_iso=cutoff)
            persisted_anomalies.append(canonical)

        with self._lock:
            self._last_traces["Detection Agent"] = trace
            self._agent_history.append(trace)
            self._agent_history = self._agent_history[-100:]
            self._latest_baselines = [b.model_dump() for b in baselines]

        return persisted_anomalies, baselines

    def start_investigation(
        self,
        trigger_reason: str = "Manual operator investigation trigger",
        anomaly_id: str | None = None,
        simulation_run_id: str | None = None,
        include_recent_seconds: int = 300,
    ) -> InvestigationRecord:
        """Execute full 4-agent LangGraph investigation workflow strictly isolated to one run/window."""
        from datetime import timedelta
        from app.utils.timestamps import to_utc_iso, utc_now

        repo = get_repository()
        metrics_svc = get_metrics_service()
        metrics_svc.ensure_warmup(min_points=12)

        inv_id = f"inv-{uuid.uuid4().hex[:8]}"
        incident_id = f"inc-{uuid.uuid4().hex[:8]}"
        now_dt = utc_now()
        started_at = to_utc_iso(now_dt) or utc_now_iso()
        window_start = to_utc_iso(now_dt - timedelta(seconds=max(30, min(include_recent_seconds, 3600))))
        window_end = to_utc_iso(now_dt + timedelta(seconds=5))

        with self._lock:
            self._is_running = True
            self._active_agent = "Detection Agent"

        repo.log_audit(
            actor="langgraph-orchestrator",
            action="investigation_start",
            resource=inv_id,
            access_mode="READ_ONLY",
            status="ALLOWED",
            details=f"Started read-only multi-agent investigation ({trigger_reason}). anomaly_id={anomaly_id or 'auto'} run_id={simulation_run_id or 'auto'}",
        )

        try:
            collected = metrics_svc.collect_snapshot(persist=True)
            current = collected["snapshot"]
            active_run_id = simulation_run_id if simulation_run_id is not None else current.simulation_run_id

            history = metrics_svc.get_history(
                limit=100,
                simulation_run_id=active_run_id,
                exclude_simulated=(active_run_id is None and not current.simulation_active),
            )

            state = execute_investigation_workflow(
                investigation_id=inv_id,
                trigger_reason=trigger_reason,
                history=history,
                current=current,
                simulation_run_id=active_run_id,
                incident_id=incident_id,
                window_start=window_start,
                window_end=window_end,
            )

            raw_anomalies = state.get("anomalies", [])
            diagnosis = state.get("diagnosis")
            correlation = state.get("correlation")
            traces: list[AgentExecutionTrace] = state.get("agent_traces", [])
            timeline = sorted(state.get("timeline", []), key=lambda e: e.timestamp)

            # Reuse matching active/investigating anomalies atomically inside the dedup window
            # (never prevents creating a new auditable InvestigationRecord for this explicit call)
            dedup_cutoff = to_utc_iso(now_dt - timedelta(seconds=max(120, min(include_recent_seconds, 3600)))) or ""
            anomalies = []
            for ano in raw_anomalies:
                canonical, _ = repo.upsert_anomaly_dedup(
                    ano,
                    since_iso=dedup_cutoff,
                    promote_status="investigating",
                )
                anomalies.append(canonical)

            # Persist correlated incident only when anomalies exist
            persisted_incident_id: str | None = None
            if anomalies:
                persisted_incident_id = incident_id
                inc = IncidentRecord(
                    incident_id=incident_id,
                    title=(diagnosis.root_cause_hypothesis[:90] if diagnosis else "Detected system anomaly"),
                    severity=diagnosis.severity if diagnosis else anomalies[0].severity,
                    status="diagnosed" if (diagnosis and diagnosis.status == "diagnosed") else "inconclusive",
                    affected_services=state.get("related_services", []),
                    anomaly_ids=[a.anomaly_id for a in anomalies],
                    data_source=current.data_source,
                    simulation_scenario=current.active_scenario,
                    simulation_run_id=active_run_id,
                    summary=diagnosis.explanation if diagnosis else "Investigation completed.",
                    created_at=started_at,
                    updated_at=utc_now_iso(),
                )
                repo.save_incident(inc)

            final_status = (
                "inconclusive"
                if (diagnosis and diagnosis.status == "inconclusive")
                else "completed"
            )
            completed_at = utc_now_iso()

            record = InvestigationRecord(
                investigation_id=inv_id,
                incident_id=persisted_incident_id,
                trigger_reason=trigger_reason,
                status=final_status,  # type: ignore[arg-type]
                data_source=current.data_source,
                simulation_active=current.simulation_active,
                simulation_scenario=current.active_scenario,
                simulation_run_id=active_run_id,
                related_services=state.get("related_services", []),
                detected_anomalies=anomalies,
                relevant_logs=state.get("relevant_logs", []),
                metric_observations=state.get("metric_observations", []),
                evidence=state.get("evidence", []),
                timeline=timeline,
                correlation=correlation,
                diagnosis=diagnosis,
                agent_traces=traces,
                created_at=started_at,
                completed_at=completed_at,
                read_only_verified=True,
            )
            repo.save_investigation(record)

            # Generate persistent investigation report
            if diagnosis:
                report_id = f"rep-{uuid.uuid4().hex[:8]}"
                rep = ReportSummary(
                    report_id=report_id,
                    investigation_id=inv_id,
                    title=f"SentriX Report — {diagnosis.root_cause_hypothesis[:72]}",
                    root_cause_hypothesis=diagnosis.root_cause_hypothesis,
                    severity=diagnosis.severity,
                    confidence_score=diagnosis.confidence.score,
                    evidence_coverage=diagnosis.confidence.evidence_coverage,
                    reasoning_engine=diagnosis.reasoning_engine,
                    data_source=current.data_source,
                    simulation_run_id=active_run_id,
                    simulation_scenario=current.active_scenario,
                    status=diagnosis.status,
                    created_at=completed_at,
                    full_report=record.model_dump(),
                )
                repo.save_report(rep)

            with self._lock:
                for tr in traces:
                    self._last_traces[tr.agent_name] = tr
                    self._agent_history.append(tr)
                self._agent_history = self._agent_history[-100:]

            repo.log_audit(
                actor="diagnosis-agent",
                action="investigation_complete",
                resource=inv_id,
                access_mode="READ_ONLY",
                status="COMPLETED",
                details=(
                    f"Completed in READ-ONLY mode. run={active_run_id or 'REAL'}, status={final_status}, "
                    f"engine={diagnosis.reasoning_engine if diagnosis else 'N/A'}, "
                    f"confidence={diagnosis.confidence.score if diagnosis else 0.0}."
                ),
            )
            return record

        except Exception as exc:
            logger.exception("Investigation %s failed", inv_id)
            repo.log_audit(
                actor="langgraph-orchestrator",
                action="investigation_failed",
                resource=inv_id,
                access_mode="READ_ONLY",
                status="ERROR",
                details=str(exc)[:240],
            )
            raise
        finally:
            with self._lock:
                self._is_running = False
                self._active_agent = None


_inv_service: InvestigationService | None = None


def get_investigation_service() -> InvestigationService:
    global _inv_service
    if _inv_service is None:
        _inv_service = InvestigationService()
    return _inv_service
