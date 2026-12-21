"""Isolated synthetic incident simulator (never modifies host OS or external services)."""

from __future__ import annotations

import random
import threading
import uuid
from datetime import timedelta
from typing import Any

from app.schemas.incident import LogEntry, ScenarioType
from app.services.log_service import get_log_service
from app.storage.repository import get_repository
from app.utils.timestamps import to_utc_iso, utc_now, utc_now_iso

SCENARIO_CATALOG: list[dict[str, str]] = [
    {
        "id": "db_timeout",
        "name": "Database Timeout",
        "description": "Simulates database connection pool exhaustion and slow queries cascading to API latency and HTTP 500s.",
        "primary_service": "postgres-db",
    },
    {
        "id": "cpu_spike",
        "name": "CPU Spike",
        "description": "Simulates sustained synthetic compute saturation on the isolated demo worker service.",
        "primary_service": "demo-worker",
    },
    {
        "id": "memory_spike",
        "name": "Memory Spike",
        "description": "Simulates synthetic heap/memory pressure in the isolated demo API service.",
        "primary_service": "demo-api",
    },
    {
        "id": "slow_api",
        "name": "Slow API Response",
        "description": "Simulates elevated API handler latency without full database outage.",
        "primary_service": "demo-api",
    },
    {
        "id": "http_500_spike",
        "name": "HTTP 500 Error Spike",
        "description": "Simulates elevated unhandled application exceptions and 5xx HTTP responses.",
        "primary_service": "demo-api",
    },
    {
        "id": "dependency_failure",
        "name": "Service Dependency Failure",
        "description": "Simulates downstream payment/auth dependency outage causing retries, errors, and reduced availability.",
        "primary_service": "payment-gateway",
    },
]

SEVERITY_SCALE = {
    "Low": 0.55,
    "Medium": 0.80,
    "High": 1.00,
    "Critical": 1.25,
}


class SimulationService:
    """Thread-safe synthetic data & log generator strictly isolated by simulation_run_id."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._active = False
        self._run_id: str | None = None
        self._scenario: ScenarioType | None = None
        self._severity: str | None = None
        self._started_at: str | None = None
        self._expires_dt = None
        self._tick = 0
        self._latest_metrics: dict[str, float | int | str] | None = None
        self._recent_logs: list[LogEntry] = []

    def start(self, scenario: ScenarioType, severity: str = "High", duration_seconds: int = 300) -> dict[str, Any]:
        now = utc_now()
        run_id = f"sim-{uuid.uuid4().hex[:10]}"
        with self._lock:
            self._active = True
            self._run_id = run_id
            self._scenario = scenario
            self._severity = severity
            self._started_at = to_utc_iso(now)
            self._expires_dt = now + timedelta(seconds=duration_seconds)
            self._tick = 0
            self._latest_metrics = None
            self._recent_logs = []

        log_svc = get_log_service()
        log_svc.add_log(
            level="WARN",
            service="incident-simulator",
            message=f"[SIMULATED] Started isolated scenario '{scenario}' (run_id={run_id}, severity={severity}, duration={duration_seconds}s).",
            source="SIMULATED",
            simulation_run_id=run_id,
            simulation_scenario=scenario,
            metadata={"scenario": scenario, "severity": severity, "simulation_run_id": run_id},
        )
        get_repository().log_audit(
            actor="operator",
            action="simulation_start",
            resource=f"simulator:{scenario}:{run_id}",
            access_mode="ISOLATED_SIMULATION",
            status="COMPLETED",
            details=f"Started isolated synthetic run={run_id} scenario={scenario} severity={severity} duration={duration_seconds}s (no host OS changes).",
        )
        # Emit initial burst scoped to this simulation_run_id
        self.generate_sample(base_cpu=18.0, base_mem=42.0)
        return self.get_status()

    def stop(self) -> dict[str, Any]:
        with self._lock:
            prev = self._scenario
            prev_run = self._run_id
            self._active = False
            self._run_id = None
            self._scenario = None
            self._severity = None
            self._started_at = None
            self._expires_dt = None
            self._tick = 0
            self._latest_metrics = None
            self._recent_logs = []

        if prev:
            get_log_service().add_log(
                level="INFO",
                service="incident-simulator",
                message=f"[SIMULATED] Stopped isolated scenario '{prev}' (run_id={prev_run}). Returning to baseline monitoring.",
                source="SIMULATED",
                simulation_run_id=prev_run,
                simulation_scenario=prev,
                metadata={"scenario": prev, "simulation_run_id": prev_run or ""},
            )
            get_repository().log_audit(
                actor="operator",
                action="simulation_stop",
                resource=f"simulator:{prev}:{prev_run}",
                access_mode="ISOLATED_SIMULATION",
                status="COMPLETED",
                details=f"Stopped synthetic run={prev_run} scenario={prev}.",
            )
        return self.get_status()

    def is_active(self) -> bool:
        with self._lock:
            if not self._active:
                return False
            if self._expires_dt and utc_now() >= self._expires_dt:
                self._active = False
                self._run_id = None
                self._scenario = None
                self._severity = None
                self._expires_dt = None
                return False
            return True

    def get_active_run_id(self) -> str | None:
        return self._run_id if self.is_active() else None

    def get_status(self) -> dict[str, Any]:
        active = self.is_active()
        with self._lock:
            return {
                "active": active,
                "simulation_run_id": self._run_id if active else None,
                "scenario": self._scenario if active else None,
                "severity": self._severity if active else None,
                "started_at": self._started_at if active else None,
                "expires_at": to_utc_iso(self._expires_dt) if (active and self._expires_dt) else None,
                "isolation_notice": (
                    "SIMULATED DATA ONLY: Runs inside isolated synthetic generator/demo environment. "
                    "Each run is isolated by simulation_run_id and does not modify the host OS or external services."
                ),
                "available_scenarios": SCENARIO_CATALOG,
                "recent_generated_logs": list(self._recent_logs[-20:]) if active else [],
                "latest_simulated_metrics": self._latest_metrics if active else None,
            }

    def generate_sample(self, base_cpu: float, base_mem: float) -> dict[str, float | int | str] | None:
        """Return synthetic metric overrides tagged with the active simulation_run_id, else None."""
        if not self.is_active():
            return None

        with self._lock:
            scenario = self._scenario
            run_id = self._run_id
            severity = self._severity or "High"
            self._tick += 1
            tick = self._tick

        if not scenario or not run_id:
            return None

        scale = SEVERITY_SCALE.get(severity, 1.0)
        rng = random.Random()
        log_svc = get_log_service()

        # Nominal healthy baseline defaults so unrelated metrics do not contaminate primary diagnosis
        cpu = 24.0 + rng.uniform(-3.0, 4.0)
        mem = 46.0 + rng.uniform(-2.0, 3.0)
        api_latency = 172.0 + rng.uniform(-16, 18)
        db_latency = 42.0 + rng.uniform(-5, 6)
        req_count = rng.randint(120, 155)
        error_count = rng.randint(0, 1)
        availability = 0.999

        emitted: list[LogEntry] = []

        if scenario == "db_timeout":
            db_latency = min(3800.0, (1250.0 + rng.uniform(150, 750)) * scale)
            api_latency = min(4500.0, (1550.0 + rng.uniform(250, 850)) * scale)
            req_count = rng.randint(95, 145)
            error_count = int(max(6, min(req_count, req_count * rng.uniform(0.12, 0.24) * scale)))
            availability = max(0.72, round(0.95 - 0.08 * scale, 4))
            emitted.append(
                log_svc.add_log(
                    "ERROR",
                    "postgres-db",
                    f"[SIMULATED] PostgreSQL connection pool exhausted / query timeout ({db_latency:.0f} ms). Active connections 49/50.",
                    source="SIMULATED",
                    simulation_run_id=run_id,
                    simulation_scenario=scenario,
                    metadata={"scenario": scenario, "simulation_run_id": run_id, "db_latency_ms": round(db_latency, 1)},
                )
            )
            emitted.append(
                log_svc.add_log(
                    "ERROR",
                    "demo-api",
                    f"[SIMULATED] Upstream database timeout while serving GET /api/orders (HTTP 500, {api_latency:.0f} ms).",
                    source="SIMULATED",
                    simulation_run_id=run_id,
                    simulation_scenario=scenario,
                    metadata={"scenario": scenario, "simulation_run_id": run_id, "http_status": 500},
                )
            )

        elif scenario == "cpu_spike":
            cpu = min(99.2, max(82.0, (84.0 + rng.uniform(4, 12)) * min(scale, 1.12)))
            api_latency = min(1400.0, (540.0 + rng.uniform(50, 180)) * scale)
            db_latency = 46.0 + rng.uniform(-4, 12)
            error_count = rng.randint(1, 3)
            availability = max(0.94, round(0.992 - 0.02 * scale, 4))
            emitted.append(
                log_svc.add_log(
                    "CRITICAL" if cpu >= 90 else "WARN",
                    "demo-worker",
                    f"[SIMULATED] Worker CPU saturation at {cpu:.1f}%; request scheduler queue depth rising.",
                    source="SIMULATED",
                    simulation_run_id=run_id,
                    simulation_scenario=scenario,
                    metadata={"scenario": scenario, "simulation_run_id": run_id, "cpu_percent": round(cpu, 1)},
                )
            )

        elif scenario == "memory_spike":
            mem = min(98.5, max(85.0, (86.0 + rng.uniform(3, 10)) * min(scale, 1.10)))
            api_latency = min(1250.0, (510.0 + rng.uniform(40, 160)) * scale)
            db_latency = 44.0 + rng.uniform(-4, 10)
            error_count = rng.randint(1, 4)
            availability = max(0.93, round(0.99 - 0.025 * scale, 4))
            emitted.append(
                log_svc.add_log(
                    "ERROR" if mem >= 88 else "WARN",
                    "demo-api",
                    f"[SIMULATED] Memory pressure detected at {mem:.1f}%; repeated GC pauses impacting heap allocation and response latency.",
                    source="SIMULATED",
                    simulation_run_id=run_id,
                    simulation_scenario=scenario,
                    metadata={"scenario": scenario, "simulation_run_id": run_id, "memory_percent": round(mem, 1)},
                )
            )

        elif scenario == "slow_api":
            api_latency = min(3600.0, (1350.0 + rng.uniform(180, 650)) * scale)
            db_latency = 48.0 + rng.uniform(-6, 12)
            error_count = rng.randint(0, 3)
            availability = max(0.95, round(0.996 - 0.015 * scale, 4))
            emitted.append(
                log_svc.add_log(
                    "WARN",
                    "demo-api",
                    f"[SIMULATED] API handler p95 latency elevated to {api_latency:.0f} ms on /api/checkout; DB latency nominal ({db_latency:.0f} ms).",
                    source="SIMULATED",
                    simulation_run_id=run_id,
                    simulation_scenario=scenario,
                    metadata={"scenario": scenario, "simulation_run_id": run_id, "api_latency_ms": round(api_latency, 1)},
                )
            )

        elif scenario == "http_500_spike":
            error_count = int(max(12, min(req_count, req_count * rng.uniform(0.18, 0.34) * scale)))
            api_latency = min(980.0, (360.0 + rng.uniform(40, 140)) * scale)
            db_latency = 45.0 + rng.uniform(-5, 10)
            availability = max(0.68, round(0.92 - 0.10 * scale, 4))
            emitted.append(
                log_svc.add_log(
                    "ERROR",
                    "demo-api",
                    f"[SIMULATED] Unhandled application exception spike causing {error_count} HTTP 500 responses in last window.",
                    source="SIMULATED",
                    simulation_run_id=run_id,
                    simulation_scenario=scenario,
                    metadata={"scenario": scenario, "simulation_run_id": run_id, "error_count": error_count},
                )
            )

        elif scenario == "dependency_failure":
            api_latency = min(4200.0, (1650.0 + rng.uniform(250, 900)) * scale)
            db_latency = 49.0 + rng.uniform(-5, 12)
            error_count = int(max(14, min(req_count, req_count * rng.uniform(0.22, 0.42) * scale)))
            availability = max(0.55, round(0.84 - 0.14 * scale, 4))
            emitted.append(
                log_svc.add_log(
                    "CRITICAL",
                    "payment-gateway",
                    "[SIMULATED] Downstream dependency payment-gateway connection refused (circuit breaker OPEN).",
                    source="SIMULATED",
                    simulation_run_id=run_id,
                    simulation_scenario=scenario,
                    metadata={"scenario": scenario, "simulation_run_id": run_id},
                )
            )
            emitted.append(
                log_svc.add_log(
                    "ERROR",
                    "demo-api",
                    f"[SIMULATED] Retries exhausted calling payment-gateway; HTTP 502/500 errors surging ({error_count}/{req_count}).",
                    source="SIMULATED",
                    simulation_run_id=run_id,
                    simulation_scenario=scenario,
                    metadata={"scenario": scenario, "simulation_run_id": run_id, "http_errors": error_count},
                )
            )

        error_rate = round(min(1.0, error_count / max(1, req_count)), 4)
        sample: dict[str, float | int | str] = {
            "timestamp": utc_now_iso(),
            "simulation_run_id": run_id,
            "scenario": str(scenario),
            "severity": severity,
            "cpu_percent": round(cpu, 2),
            "memory_percent": round(mem, 2),
            "api_latency_ms": round(api_latency, 2),
            "db_latency_ms": round(db_latency, 2),
            "http_request_count": req_count,
            "http_error_count": error_count,
            "http_error_rate": error_rate,
            "service_availability": round(availability, 4),
        }

        with self._lock:
            # Guard against race if stop() happened while generating
            if self._run_id == run_id and self._active:
                self._latest_metrics = sample
                if emitted:
                    self._recent_logs.extend(emitted)
                    self._recent_logs = self._recent_logs[-40:]

        return sample


_sim_service: SimulationService | None = None


def get_simulation_service() -> SimulationService:
    global _sim_service
    if _sim_service is None:
        _sim_service = SimulationService()
    return _sim_service
