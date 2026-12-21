"""Rolling statistical baseline calculation for anomaly detection."""

from __future__ import annotations

import math

from app.schemas.anomaly import BaselineStats
from app.schemas.metrics import MetricPoint
from app.utils.security import assert_tool_allowed
from app.utils.timestamps import utc_now_iso

MONITORED_METRICS: list[tuple[str, str, str]] = [
    ("cpu_percent", "demo-worker", "%"),
    ("memory_percent", "demo-api", "%"),
    ("api_latency_ms", "demo-api", "ms"),
    ("http_request_count", "demo-api", "req"),
    ("http_error_count", "demo-api", "err"),
    ("http_error_rate", "demo-api", "ratio"),
    ("db_latency_ms", "postgres-db", "ms"),
    ("service_availability", "demo-api", "ratio"),
]

# Conservative default baselines used only before enough healthy samples accumulate.
DEFAULT_BASELINES: dict[str, tuple[float, float]] = {
    "cpu_percent": (22.0, 8.0),
    "memory_percent": (50.0, 10.0),
    "api_latency_ms": (175.0, 45.0),
    "http_request_count": (130.0, 22.0),
    "http_error_count": (1.0, 1.0),
    "http_error_rate": (0.008, 0.006),
    "db_latency_ms": (45.0, 12.0),
    "service_availability": (0.998, 0.002),
}


def compute_baselines(history: list[MetricPoint]) -> dict[str, BaselineStats]:
    """Compute rolling baseline statistics excluding strongly simulated points when real history exists."""
    assert_tool_allowed("read_baseline_stats")
    real_pts = [p for p in history if not p.simulation_active]
    source_pts = real_pts if len(real_pts) >= 5 else history
    now = utc_now_iso()
    baselines: dict[str, BaselineStats] = {}

    for metric_name, _, _ in MONITORED_METRICS:
        values = [float(getattr(p, metric_name)) for p in source_pts]
        if len(values) < 3:
            mean, std = DEFAULT_BASELINES[metric_name]
            baselines[metric_name] = BaselineStats(
                metric_name=metric_name,
                mean=round(mean, 4),
                std=round(std, 4),
                min_value=round(max(0.0, mean - std), 4),
                max_value=round(mean + std, 4),
                sample_count=len(values),
                updated_at=now,
            )
            continue

        mean = sum(values) / len(values)
        variance = sum((v - mean) ** 2 for v in values) / len(values)
        std = max(math.sqrt(variance), DEFAULT_BASELINES[metric_name][1] * 0.15)
        baselines[metric_name] = BaselineStats(
            metric_name=metric_name,
            mean=round(mean, 4),
            std=round(std, 4),
            min_value=round(min(values), 4),
            max_value=round(max(values), 4),
            sample_count=len(values),
            updated_at=now,
        )
    return baselines


def compute_zscore(value: float, baseline: BaselineStats) -> float:
    """Return signed z-score relative to baseline mean and guarded std."""
    if baseline.std <= 1e-6:
        return 0.0
    return (value - baseline.mean) / baseline.std
