"""SQLite persistent storage repository for SentriX AI (anomalies, incidents, investigations, reports, audit logs)."""

from __future__ import annotations

import json
import sqlite3
import threading
import uuid
from pathlib import Path
from typing import Any

from app.config import get_settings
from app.schemas.anomaly import AnomalyRecord
from app.schemas.incident import IncidentRecord
from app.schemas.investigation import AuditLogRecord, InvestigationRecord, ReportSummary
from app.utils.timestamps import utc_now_iso


class SentrixRepository:
    """Thread-safe SQLite repository storing investigation history and audit trails."""

    def __init__(self, db_path: str | Path | None = None) -> None:
        settings = get_settings()
        self.db_path = Path(db_path or settings.database_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        self._init_schema()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(str(self.db_path), timeout=15.0)
        conn.row_factory = sqlite3.Row
        return conn

    def _init_schema(self) -> None:
        with self._lock, self._connect() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS anomalies (
                    anomaly_id TEXT PRIMARY KEY,
                    metric_name TEXT NOT NULL,
                    service_name TEXT NOT NULL,
                    severity TEXT NOT NULL,
                    status TEXT NOT NULL,
                    detection_method TEXT NOT NULL,
                    data_source TEXT NOT NULL,
                    detected_at TEXT NOT NULL,
                    payload_json TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS incidents (
                    incident_id TEXT PRIMARY KEY,
                    severity TEXT NOT NULL,
                    status TEXT NOT NULL,
                    data_source TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    payload_json TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS investigations (
                    investigation_id TEXT PRIMARY KEY,
                    status TEXT NOT NULL,
                    data_source TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    completed_at TEXT,
                    payload_json TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS reports (
                    report_id TEXT PRIMARY KEY,
                    investigation_id TEXT NOT NULL,
                    severity TEXT NOT NULL,
                    confidence_score REAL NOT NULL,
                    reasoning_engine TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    payload_json TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS audit_logs (
                    audit_id TEXT PRIMARY KEY,
                    timestamp TEXT NOT NULL,
                    actor TEXT NOT NULL,
                    action TEXT NOT NULL,
                    resource TEXT NOT NULL,
                    access_mode TEXT NOT NULL,
                    status TEXT NOT NULL,
                    details TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS metric_samples (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    timestamp TEXT NOT NULL,
                    data_source TEXT NOT NULL,
                    payload_json TEXT NOT NULL
                );

                CREATE INDEX IF NOT EXISTS idx_anomalies_detected_at ON anomalies(detected_at DESC);
                CREATE INDEX IF NOT EXISTS idx_investigations_created_at ON investigations(created_at DESC);
                CREATE INDEX IF NOT EXISTS idx_audit_timestamp ON audit_logs(timestamp DESC);
                CREATE INDEX IF NOT EXISTS idx_metric_samples_ts ON metric_samples(timestamp DESC);
                """
            )
            # Safe idempotent migration for pre-existing SQLite databases
            for table in ("anomalies", "incidents", "investigations", "reports", "metric_samples"):
                cols = {row["name"] for row in conn.execute(f"PRAGMA table_info({table})").fetchall()}
                if "simulation_run_id" not in cols:
                    conn.execute(f"ALTER TABLE {table} ADD COLUMN simulation_run_id TEXT")
            conn.execute("CREATE INDEX IF NOT EXISTS idx_anomalies_run ON anomalies(simulation_run_id)")
            conn.execute("CREATE INDEX IF NOT EXISTS idx_investigations_run ON investigations(simulation_run_id)")

    # ---------- Metric Samples ----------
    def save_metric_sample(self, timestamp: str, data_source: str, payload: dict[str, Any]) -> None:
        with self._lock, self._connect() as conn:
            conn.execute(
                "INSERT INTO metric_samples (timestamp, data_source, simulation_run_id, payload_json) VALUES (?, ?, ?, ?)",
                (timestamp, data_source, payload.get("simulation_run_id"), json.dumps(payload)),
            )
            # Keep DB compact for hackathon demo
            conn.execute(
                """
                DELETE FROM metric_samples
                WHERE id NOT IN (SELECT id FROM metric_samples ORDER BY id DESC LIMIT 1200)
                """
            )

    def get_metric_samples(self, limit: int = 120, simulation_run_id: str | None = None) -> list[dict[str, Any]]:
        with self._lock, self._connect() as conn:
            if simulation_run_id is not None:
                rows = conn.execute(
                    "SELECT payload_json FROM metric_samples WHERE simulation_run_id = ? ORDER BY id DESC LIMIT ?",
                    (simulation_run_id, max(1, min(limit, 1200))),
                ).fetchall()
            else:
                rows = conn.execute(
                    "SELECT payload_json FROM metric_samples ORDER BY id DESC LIMIT ?",
                    (max(1, min(limit, 1200)),),
                ).fetchall()
        return [json.loads(r["payload_json"]) for r in reversed(rows)]

    # ---------- Anomalies ----------
    def save_anomaly(self, record: AnomalyRecord) -> None:
        with self._lock, self._connect() as conn:
            conn.execute(
                """
                INSERT OR REPLACE INTO anomalies
                (anomaly_id, metric_name, service_name, severity, status, detection_method, data_source, simulation_run_id, detected_at, payload_json)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    record.anomaly_id,
                    record.metric_name,
                    record.service_name,
                    record.severity,
                    record.status,
                    record.detection_method,
                    record.data_source,
                    record.simulation_run_id,
                    record.detected_at,
                    record.model_dump_json(),
                ),
            )

    def list_anomalies(
        self,
        severity: str | None = None,
        status: str | None = None,
        metric_name: str | None = None,
        date_prefix: str | None = None,
        simulation_run_id: str | None = None,
        limit: int = 200,
    ) -> list[AnomalyRecord]:
        clauses: list[str] = []
        params: list[Any] = []
        if severity:
            clauses.append("severity = ?")
            params.append(severity)
        if status:
            clauses.append("status = ?")
            params.append(status)
        if metric_name:
            clauses.append("metric_name = ?")
            params.append(metric_name)
        if date_prefix:
            clauses.append("detected_at LIKE ?")
            params.append(f"{date_prefix}%")
        if simulation_run_id is not None:
            clauses.append("simulation_run_id = ?")
            params.append(simulation_run_id)
        where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        params.append(max(1, min(limit, 500)))
        with self._lock, self._connect() as conn:
            rows = conn.execute(
                f"SELECT payload_json FROM anomalies {where} ORDER BY detected_at DESC LIMIT ?",
                params,
            ).fetchall()
        return [AnomalyRecord.model_validate_json(r["payload_json"]) for r in rows]

    def get_anomaly(self, anomaly_id: str) -> AnomalyRecord | None:
        with self._lock, self._connect() as conn:
            row = conn.execute(
                "SELECT payload_json FROM anomalies WHERE anomaly_id = ?",
                (anomaly_id,),
            ).fetchone()
        return AnomalyRecord.model_validate_json(row["payload_json"]) if row else None

    def update_anomaly_status(self, anomaly_id: str, new_status: str) -> None:
        existing = self.get_anomaly(anomaly_id)
        if not existing:
            return
        updated = existing.model_copy(update={"status": new_status})
        self.save_anomaly(updated)

    def _find_recent_anomaly_conn(
        self,
        conn: sqlite3.Connection,
        metric_name: str,
        service_name: str,
        data_source: str,
        simulation_run_id: str | None,
        since_iso: str,
    ) -> AnomalyRecord | None:
        if simulation_run_id is None:
            row = conn.execute(
                """
                SELECT payload_json FROM anomalies
                WHERE metric_name = ? AND service_name = ? AND data_source = ?
                  AND simulation_run_id IS NULL
                  AND status IN ('active', 'investigating')
                  AND detected_at >= ?
                ORDER BY detected_at DESC LIMIT 1
                """,
                (metric_name, service_name, data_source, since_iso),
            ).fetchone()
        else:
            row = conn.execute(
                """
                SELECT payload_json FROM anomalies
                WHERE metric_name = ? AND service_name = ? AND data_source = ?
                  AND simulation_run_id = ?
                  AND status IN ('active', 'investigating')
                  AND detected_at >= ?
                ORDER BY detected_at DESC LIMIT 1
                """,
                (metric_name, service_name, data_source, simulation_run_id, since_iso),
            ).fetchone()
        return AnomalyRecord.model_validate_json(row["payload_json"]) if row else None

    def find_recent_active_anomaly(
        self,
        metric_name: str,
        service_name: str,
        data_source: str,
        simulation_run_id: str | None,
        since_iso: str,
    ) -> AnomalyRecord | None:
        """Return matching active or investigating anomaly inside cooldown window."""
        with self._lock, self._connect() as conn:
            return self._find_recent_anomaly_conn(
                conn,
                metric_name=metric_name,
                service_name=service_name,
                data_source=data_source,
                simulation_run_id=simulation_run_id,
                since_iso=since_iso,
            )

    def upsert_anomaly_dedup(
        self,
        record: AnomalyRecord,
        since_iso: str,
        promote_status: str | None = None,
    ) -> tuple[AnomalyRecord, bool]:
        """Atomically reuse or insert an anomaly inside a single BEGIN IMMEDIATE transaction.

        Matches by (metric_name, service_name, data_source, simulation_run_id) for statuses
        ('active', 'investigating') within the dedup time window. Preserves the existing
        anomaly_id and never downgrades 'investigating' back to 'active'.

        Returns (canonical_record, created_new).
        """
        with self._lock, self._connect() as conn:
            conn.execute("BEGIN IMMEDIATE")
            existing = self._find_recent_anomaly_conn(
                conn,
                metric_name=record.metric_name,
                service_name=record.service_name,
                data_source=record.data_source,
                simulation_run_id=record.simulation_run_id,
                since_iso=since_iso,
            )
            if existing is not None:
                # Never downgrade 'investigating' back to 'active' during polling
                if promote_status == "investigating" or existing.status == "investigating":
                    final_status = "investigating"
                else:
                    final_status = existing.status

                merged = existing.model_copy(
                    update={
                        "observed_value": record.observed_value,
                        "baseline_value": record.baseline_value,
                        "deviation_pct": record.deviation_pct,
                        "anomaly_score": max(existing.anomaly_score, record.anomaly_score),
                        "severity": record.severity,
                        "detection_method": record.detection_method,
                        "threshold_breached": record.threshold_breached,
                        "ml_flagged": record.ml_flagged,
                        "status": final_status,
                        "explanation": record.explanation,
                        "detected_at": record.detected_at,
                        "raw_zscore": record.raw_zscore,
                        "simulation_scenario": record.simulation_scenario or existing.simulation_scenario,
                    }
                )
                canonical = merged
                created = False
            else:
                canonical = (
                    record.model_copy(update={"status": promote_status})
                    if promote_status
                    else record
                )
                created = True

            conn.execute(
                """
                INSERT OR REPLACE INTO anomalies
                (anomaly_id, metric_name, service_name, severity, status, detection_method, data_source, simulation_run_id, detected_at, payload_json)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    canonical.anomaly_id,
                    canonical.metric_name,
                    canonical.service_name,
                    canonical.severity,
                    canonical.status,
                    canonical.detection_method,
                    canonical.data_source,
                    canonical.simulation_run_id,
                    canonical.detected_at,
                    canonical.model_dump_json(),
                ),
            )
            conn.commit()
            return canonical, created

    # ---------- Incidents ----------
    def save_incident(self, record: IncidentRecord) -> None:
        with self._lock, self._connect() as conn:
            conn.execute(
                """
                INSERT OR REPLACE INTO incidents
                (incident_id, severity, status, data_source, simulation_run_id, created_at, updated_at, payload_json)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    record.incident_id,
                    record.severity,
                    record.status,
                    record.data_source,
                    record.simulation_run_id,
                    record.created_at,
                    record.updated_at,
                    record.model_dump_json(),
                ),
            )

    def list_incidents(self, limit: int = 100, simulation_run_id: str | None = None) -> list[IncidentRecord]:
        with self._lock, self._connect() as conn:
            if simulation_run_id is not None:
                rows = conn.execute(
                    "SELECT payload_json FROM incidents WHERE simulation_run_id = ? ORDER BY created_at DESC LIMIT ?",
                    (simulation_run_id, max(1, min(limit, 500))),
                ).fetchall()
            else:
                rows = conn.execute(
                    "SELECT payload_json FROM incidents ORDER BY created_at DESC LIMIT ?",
                    (max(1, min(limit, 500)),),
                ).fetchall()
        return [IncidentRecord.model_validate_json(r["payload_json"]) for r in rows]

    def get_incident(self, incident_id: str) -> IncidentRecord | None:
        with self._lock, self._connect() as conn:
            row = conn.execute(
                "SELECT payload_json FROM incidents WHERE incident_id = ?",
                (incident_id,),
            ).fetchone()
        return IncidentRecord.model_validate_json(row["payload_json"]) if row else None

    # ---------- Investigations ----------
    def save_investigation(self, record: InvestigationRecord) -> None:
        with self._lock, self._connect() as conn:
            conn.execute(
                """
                INSERT OR REPLACE INTO investigations
                (investigation_id, status, data_source, simulation_run_id, created_at, completed_at, payload_json)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    record.investigation_id,
                    record.status,
                    record.data_source,
                    record.simulation_run_id,
                    record.created_at,
                    record.completed_at,
                    record.model_dump_json(),
                ),
            )

    def list_investigations(self, limit: int = 100, simulation_run_id: str | None = None) -> list[InvestigationRecord]:
        with self._lock, self._connect() as conn:
            if simulation_run_id is not None:
                rows = conn.execute(
                    "SELECT payload_json FROM investigations WHERE simulation_run_id = ? ORDER BY created_at DESC LIMIT ?",
                    (simulation_run_id, max(1, min(limit, 200))),
                ).fetchall()
            else:
                rows = conn.execute(
                    "SELECT payload_json FROM investigations ORDER BY created_at DESC LIMIT ?",
                    (max(1, min(limit, 200)),),
                ).fetchall()
        return [InvestigationRecord.model_validate_json(r["payload_json"]) for r in rows]

    def get_investigation(self, investigation_id: str) -> InvestigationRecord | None:
        with self._lock, self._connect() as conn:
            row = conn.execute(
                "SELECT payload_json FROM investigations WHERE investigation_id = ?",
                (investigation_id,),
            ).fetchone()
        return InvestigationRecord.model_validate_json(row["payload_json"]) if row else None

    # ---------- Reports ----------
    def save_report(self, record: ReportSummary) -> None:
        with self._lock, self._connect() as conn:
            conn.execute(
                """
                INSERT OR REPLACE INTO reports
                (report_id, investigation_id, severity, confidence_score, reasoning_engine, simulation_run_id, created_at, payload_json)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    record.report_id,
                    record.investigation_id,
                    record.severity,
                    record.confidence_score,
                    record.reasoning_engine,
                    record.simulation_run_id,
                    record.created_at,
                    record.model_dump_json(),
                ),
            )

    def list_reports(self, limit: int = 100) -> list[ReportSummary]:
        with self._lock, self._connect() as conn:
            rows = conn.execute(
                "SELECT payload_json FROM reports ORDER BY created_at DESC LIMIT ?",
                (max(1, min(limit, 200)),),
            ).fetchall()
        return [ReportSummary.model_validate_json(r["payload_json"]) for r in rows]

    def get_report(self, report_id: str) -> ReportSummary | None:
        with self._lock, self._connect() as conn:
            row = conn.execute(
                "SELECT payload_json FROM reports WHERE report_id = ?",
                (report_id,),
            ).fetchone()
        return ReportSummary.model_validate_json(row["payload_json"]) if row else None

    # ---------- Audit Logs ----------
    def log_audit(
        self,
        actor: str,
        action: str,
        resource: str,
        access_mode: str = "READ_ONLY",
        status: str = "COMPLETED",
        details: str = "",
    ) -> AuditLogRecord:
        entry = AuditLogRecord(
            audit_id=f"aud-{uuid.uuid4().hex[:10]}",
            timestamp=utc_now_iso(),
            actor=actor,
            action=action,
            resource=resource,
            access_mode=access_mode,  # type: ignore[arg-type]
            status=status,  # type: ignore[arg-type]
            details=details,
        )
        with self._lock, self._connect() as conn:
            conn.execute(
                """
                INSERT INTO audit_logs (audit_id, timestamp, actor, action, resource, access_mode, status, details)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    entry.audit_id,
                    entry.timestamp,
                    entry.actor,
                    entry.action,
                    entry.resource,
                    entry.access_mode,
                    entry.status,
                    entry.details,
                ),
            )
        return entry

    def list_audit_logs(self, limit: int = 200) -> list[AuditLogRecord]:
        with self._lock, self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM audit_logs ORDER BY timestamp DESC LIMIT ?",
                (max(1, min(limit, 500)),),
            ).fetchall()
        return [AuditLogRecord(**dict(r)) for r in rows]


_repo_instance: SentrixRepository | None = None
_repo_lock = threading.Lock()


def get_repository() -> SentrixRepository:
    """Return singleton repository instance."""
    global _repo_instance
    if _repo_instance is None:
        with _repo_lock:
            if _repo_instance is None:
                _repo_instance = SentrixRepository()
    return _repo_instance
