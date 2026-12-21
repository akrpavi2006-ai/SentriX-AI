"""Read-only security boundaries, tool allowlist, and secret redaction."""

from __future__ import annotations

import re
from typing import Any, FrozenSet

# Strict allowlist of actions that investigation agents may invoke.
ALLOWED_AGENT_TOOLS: FrozenSet[str] = frozenset(
    {
        "read_metrics_current",
        "read_metrics_history",
        "read_prometheus_query",
        "read_service_health",
        "read_application_logs",
        "read_anomaly_history",
        "read_baseline_stats",
        "correlate_events",
        "validate_evidence",
        "calculate_confidence",
        "generate_diagnosis_explanation",
    }
)

# Explicitly prohibited action keywords for defense-in-depth checks.
FORBIDDEN_ACTIONS: FrozenSet[str] = frozenset(
    {
        "restart_service",
        "stop_service",
        "delete_resource",
        "modify_config",
        "update_database",
        "drop_table",
        "execute_shell",
        "run_command",
        "remediate",
        "kill_process",
        "scale_service",
    }
)

_SECRET_PATTERN = re.compile(
    r"(AIza[0-9A-Za-z\-_]{20,}|sk-[0-9A-Za-z]{20,}|(api[_-]?key|token|password|secret)\s*[:=]\s*[^\s,;]+)",
    re.IGNORECASE,
)


class ReadOnlyViolationError(PermissionError):
    """Raised when any component attempts an unauthorized write/remediation action."""


def assert_tool_allowed(tool_name: str) -> None:
    """Ensure only explicitly allowlisted read-only investigation tools execute."""
    normalized = (tool_name or "").strip().lower()
    if normalized in FORBIDDEN_ACTIONS:
        raise ReadOnlyViolationError(
            f"Blocked forbidden action '{tool_name}': SentriX AI operates in strict READ-ONLY mode."
        )
    if normalized not in ALLOWED_AGENT_TOOLS:
        raise ReadOnlyViolationError(
            f"Blocked non-allowlisted tool '{tool_name}': not in ALLOWED_AGENT_TOOLS."
        )


def redact_secrets(text: str) -> str:
    """Redact potential secrets/API keys from logs, errors, and diagnostic text."""
    if not text:
        return ""
    return _SECRET_PATTERN.sub("[REDACTED]", str(text))


def sanitize_identifier(value: str, max_len: int = 80) -> str:
    """Allow only safe identifier characters for IDs and metric names."""
    cleaned = re.sub(r"[^a-zA-Z0-9_\-:.]", "", (value or "").strip())
    return cleaned[:max_len]


def security_posture_summary(read_only_mode: bool = True) -> dict[str, Any]:
    """Return non-sensitive summary of active read-only guarantees."""
    return {
        "read_only_mode": read_only_mode,
        "allow_shell_execution": False,
        "allow_remediation": False,
        "allow_config_modification": False,
        "allow_database_mutation_on_monitored": False,
        "allowed_agent_tools": sorted(ALLOWED_AGENT_TOOLS),
        "blocked_action_categories": sorted(FORBIDDEN_ACTIONS),
        "simulation_isolated": True,
    }
