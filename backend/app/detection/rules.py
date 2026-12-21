"""Configurable rule-based threshold detection and severity classification."""

from __future__ import annotations

from app.config import Settings
from app.schemas.anomaly import SeverityLevel


def classify_threshold(metric_name: str, value: float, settings: Settings) -> tuple[bool, SeverityLevel, str]:
    """Evaluate a metric against explicit configurable thresholds.

    Returns (breached, severity, reason).
    """
    if metric_name == "cpu_percent":
        if value >= settings.threshold_cpu_critical:
            return True, "Critical", f"CPU utilization {value:.1f}% >= critical threshold {settings.threshold_cpu_critical:.1f}%"
        if value >= settings.threshold_cpu_high:
            return True, "High", f"CPU utilization {value:.1f}% >= high threshold {settings.threshold_cpu_high:.1f}%"
        if value >= settings.threshold_cpu_high - 12:
            return False, "Low", f"CPU utilization {value:.1f}% slightly elevated"
        return False, "Normal", "CPU utilization within configured bounds"

    if metric_name == "memory_percent":
        if value >= settings.threshold_memory_critical:
            return True, "Critical", f"Memory utilization {value:.1f}% >= critical threshold {settings.threshold_memory_critical:.1f}%"
        if value >= settings.threshold_memory_high:
            return True, "High", f"Memory utilization {value:.1f}% >= high threshold {settings.threshold_memory_high:.1f}%"
        return False, "Normal", "Memory utilization within configured bounds"

    if metric_name == "api_latency_ms":
        if value >= settings.threshold_api_latency_critical_ms:
            return True, "Critical", f"API latency {value:.0f} ms >= critical threshold {settings.threshold_api_latency_critical_ms:.0f} ms"
        if value >= settings.threshold_api_latency_high_ms:
            return True, "High", f"API latency {value:.0f} ms >= high threshold {settings.threshold_api_latency_high_ms:.0f} ms"
        if value >= settings.threshold_api_latency_high_ms * 0.65:
            return True, "Medium", f"API latency {value:.0f} ms elevated above normal operating band"
        return False, "Normal", "API latency within configured bounds"

    if metric_name == "db_latency_ms":
        if value >= settings.threshold_db_latency_critical_ms:
            return True, "Critical", f"Database latency {value:.0f} ms >= critical threshold {settings.threshold_db_latency_critical_ms:.0f} ms"
        if value >= settings.threshold_db_latency_high_ms:
            return True, "High", f"Database latency {value:.0f} ms >= high threshold {settings.threshold_db_latency_high_ms:.0f} ms"
        if value >= settings.threshold_db_latency_high_ms * 0.6:
            return True, "Medium", f"Database latency {value:.0f} ms moderately elevated"
        return False, "Normal", "Database latency within configured bounds"

    if metric_name == "http_error_rate":
        pct = value * 100.0
        if value >= settings.threshold_error_rate_critical:
            return True, "Critical", f"HTTP error rate {pct:.1f}% >= critical threshold {settings.threshold_error_rate_critical * 100:.1f}%"
        if value >= settings.threshold_error_rate_high:
            return True, "High", f"HTTP error rate {pct:.1f}% >= high threshold {settings.threshold_error_rate_high * 100:.1f}%"
        if value >= 0.025:
            return True, "Medium", f"HTTP error rate {pct:.1f}% above nominal tolerance"
        return False, "Normal", "HTTP error rate within configured bounds"

    if metric_name == "http_error_count":
        if value >= 25:
            return True, "Critical", f"HTTP error count {value:.0f} >= 25 errors/window"
        if value >= 10:
            return True, "High", f"HTTP error count {value:.0f} >= 10 errors/window"
        if value >= 5:
            return True, "Medium", f"HTTP error count {value:.0f} elevated"
        return False, "Normal", "HTTP error count nominal"

    if metric_name == "service_availability":
        if value < 0.85:
            return True, "Critical", f"Service availability {value * 100:.1f}% < 85.0%"
        if value < 0.95:
            return True, "High", f"Service availability {value * 100:.1f}% < 95.0%"
        if value < 0.985:
            return True, "Medium", f"Service availability {value * 100:.1f}% slightly degraded"
        return False, "Normal", "Service availability healthy"

    if metric_name == "http_request_count":
        if value >= 400:
            return True, "Medium", f"HTTP request volume spike ({value:.0f} req/window)"
        return False, "Normal", "HTTP request volume within normal range"

    return False, "Normal", "Metric within default range"


def merge_severity(sev_a: SeverityLevel, sev_b: SeverityLevel) -> SeverityLevel:
    order = {"Normal": 0, "Low": 1, "Medium": 2, "High": 3, "Critical": 4}
    return sev_a if order[sev_a] >= order[sev_b] else sev_b
