"""LangGraph multi-agent orchestrator coordinating Detection -> Investigation -> Correlation -> Diagnosis."""

from __future__ import annotations

from typing import Any, TypedDict

from langgraph.graph import END, START, StateGraph

from app.agents.correlation_agent import run_correlation_agent
from app.agents.detection_agent import run_detection_scan
from app.agents.diagnosis_agent import run_diagnosis_agent
from app.agents.investigation_agent import run_investigation_agent
from app.schemas.anomaly import AnomalyRecord
from app.schemas.diagnosis import DiagnosisReport, EvidenceItem
from app.schemas.incident import LogEntry
from app.schemas.investigation import AgentExecutionTrace, CorrelationResult, TimelineEvent
from app.schemas.metrics import MetricPoint


class InvestigationState(TypedDict, total=False):
    investigation_id: str
    incident_id: str | None
    simulation_run_id: str | None
    window_start: str | None
    window_end: str | None
    trigger_reason: str
    history: list[MetricPoint]
    current: MetricPoint
    anomalies: list[AnomalyRecord]
    related_services: list[str]
    relevant_logs: list[LogEntry]
    metric_observations: list[dict[str, Any]]
    evidence: list[EvidenceItem]
    timeline: list[TimelineEvent]
    correlation: CorrelationResult
    diagnosis: DiagnosisReport
    agent_traces: list[AgentExecutionTrace]


def _node_detection(state: InvestigationState) -> dict[str, Any]:
    anomalies, _, trace, events = run_detection_scan(state["history"], state["current"])
    return {
        "anomalies": anomalies,
        "timeline": list(state.get("timeline", [])) + events,
        "agent_traces": list(state.get("agent_traces", [])) + [trace],
    }


def _node_investigation(state: InvestigationState) -> dict[str, Any]:
    rel_services, logs, obs, evidence, events, trace = run_investigation_agent(
        state["investigation_id"],
        state.get("anomalies", []),
        state["history"],
        state["current"],
        simulation_run_id=state.get("simulation_run_id"),
        incident_id=state.get("incident_id"),
        window_start=state.get("window_start"),
        window_end=state.get("window_end"),
    )
    return {
        "related_services": rel_services,
        "relevant_logs": logs,
        "metric_observations": obs,
        "evidence": evidence,
        "timeline": list(state.get("timeline", [])) + events,
        "agent_traces": list(state.get("agent_traces", [])) + [trace],
    }


def _node_correlation(state: InvestigationState) -> dict[str, Any]:
    corr, new_ev, events, trace = run_correlation_agent(
        state.get("anomalies", []),
        state.get("relevant_logs", []),
        state.get("evidence", []),
        simulation_run_id=state.get("simulation_run_id"),
        incident_id=state.get("incident_id"),
    )
    return {
        "correlation": corr,
        "evidence": list(state.get("evidence", [])) + new_ev,
        "timeline": list(state.get("timeline", [])) + events,
        "agent_traces": list(state.get("agent_traces", [])) + [trace],
    }


def _node_diagnosis(state: InvestigationState) -> dict[str, Any]:
    report, events, trace = run_diagnosis_agent(
        state.get("anomalies", []),
        state.get("related_services", []),
        state.get("evidence", []),
        state["correlation"],
        simulation_run_id=state.get("simulation_run_id"),
    )
    return {
        "diagnosis": report,
        "timeline": list(state.get("timeline", [])) + events,
        "agent_traces": list(state.get("agent_traces", [])) + [trace],
    }


def build_investigation_graph():
    """Compile the coordinated 4-agent LangGraph StateGraph."""
    graph = StateGraph(InvestigationState)
    graph.add_node("detection_agent", _node_detection)
    graph.add_node("investigation_agent", _node_investigation)
    graph.add_node("correlation_agent", _node_correlation)
    graph.add_node("diagnosis_agent", _node_diagnosis)

    graph.add_edge(START, "detection_agent")
    graph.add_edge("detection_agent", "investigation_agent")
    graph.add_edge("investigation_agent", "correlation_agent")
    graph.add_edge("correlation_agent", "diagnosis_agent")
    graph.add_edge("diagnosis_agent", END)
    return graph.compile()


_compiled_graph = None


def get_investigation_graph():
    global _compiled_graph
    if _compiled_graph is None:
        _compiled_graph = build_investigation_graph()
    return _compiled_graph


def execute_investigation_workflow(
    investigation_id: str,
    trigger_reason: str,
    history: list[MetricPoint],
    current: MetricPoint,
    simulation_run_id: str | None = None,
    incident_id: str | None = None,
    window_start: str | None = None,
    window_end: str | None = None,
) -> InvestigationState:
    """Execute the full coordinated LangGraph multi-agent workflow isolated to one run and window."""
    graph = get_investigation_graph()
    initial_state: InvestigationState = {
        "investigation_id": investigation_id,
        "incident_id": incident_id,
        "simulation_run_id": simulation_run_id,
        "window_start": window_start,
        "window_end": window_end,
        "trigger_reason": trigger_reason,
        "history": history,
        "current": current,
        "anomalies": [],
        "evidence": [],
        "timeline": [],
        "agent_traces": [],
    }
    return graph.invoke(initial_state)
