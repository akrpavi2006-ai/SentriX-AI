"""Structured operational and isolated synthetic log collection service."""

from __future__ import annotations

import threading
import uuid
from collections import deque
from typing import Literal

from app.schemas.incident import LogEntry
from app.utils.security import assert_tool_allowed, redact_secrets
from app.utils.timestamps import utc_now_iso


class LogService:
    """In-memory ring buffer of structured logs labeled by source (REAL, DEMO_APP, SIMULATED)."""

    def __init__(self, max_entries: int = 500) -> None:
        self._lock = threading.Lock()
        self._logs: deque[LogEntry] = deque(maxlen=max_entries)

    def add_log(
        self,
        level: Literal["INFO", "WARN", "ERROR", "CRITICAL"],
        service: str,
        message: str,
        source: Literal["REAL", "SIMULATED", "DEMO_APP"] = "REAL",
        trace_id: str | None = None,
        metadata: dict[str, str | int | float | bool] | None = None,
        simulation_run_id: str | None = None,
        simulation_scenario: str | None = None,
    ) -> LogEntry:
        entry = LogEntry(
            log_id=f"log-{uuid.uuid4().hex[:10]}",
            timestamp=utc_now_iso(),
            level=level,
            service=service,
            message=redact_secrets(message),
            source=source,
            trace_id=trace_id or f"tr-{uuid.uuid4().hex[:8]}",
            simulation_run_id=simulation_run_id,
            simulation_scenario=simulation_scenario,
            metadata=metadata or {},
        )
        with self._lock:
            self._logs.append(entry)
        return entry

    def get_recent_logs(
        self,
        limit: int = 100,
        source: str | None = None,
        service: str | None = None,
        min_level: str | None = None,
        simulation_run_id: str | None = None,
        exclude_simulated: bool = False,
        since_timestamp: str | None = None,
        until_timestamp: str | None = None,
        services: set[str] | None = None,
    ) -> list[LogEntry]:
        """Read-only retrieval of recent structured logs with strict run and time-window isolation."""
        assert_tool_allowed("read_application_logs")
        level_rank = {"INFO": 1, "WARN": 2, "ERROR": 3, "CRITICAL": 4}
        threshold = level_rank.get(min_level, 0) if min_level else 0
        with self._lock:
            items = list(self._logs)
        filtered: list[LogEntry] = []
        for e in items:
            if source and e.source != source:
                continue
            if exclude_simulated and e.source == "SIMULATED":
                continue
            if simulation_run_id is not None and e.simulation_run_id != simulation_run_id:
                continue
            if service and e.service != service:
                continue
            if services is not None and e.service not in services:
                continue
            if level_rank.get(e.level, 0) < threshold:
                continue
            if since_timestamp and e.timestamp < since_timestamp:
                continue
            if until_timestamp and e.timestamp > until_timestamp:
                continue
            filtered.append(e)
        return list(reversed(filtered[-limit:]))

    def clear_simulated_logs(self, simulation_run_id: str | None = None) -> None:
        """Clear synthetic logs (all or for a specific run) without touching REAL logs."""
        with self._lock:
            if simulation_run_id is None:
                kept = [e for e in self._logs if e.source != "SIMULATED"]
            else:
                kept = [e for e in self._logs if e.simulation_run_id != simulation_run_id]
            self._logs.clear()
            self._logs.extend(kept)


_log_service: LogService | None = None


def get_log_service() -> LogService:
    global _log_service
    if _log_service is None:
        _log_service = LogService()
    return _log_service
