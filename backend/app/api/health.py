"""Health, root info, and read-only configuration endpoints."""

from __future__ import annotations

from fastapi import APIRouter

from app.config import get_settings
from app.storage.repository import get_repository
from app.utils.security import security_posture_summary
from app.utils.timestamps import utc_now_iso

router = APIRouter(tags=["health"])


@router.get("/")
def root() -> dict[str, str]:
    settings = get_settings()
    return {
        "name": settings.app_name,
        "tagline": settings.app_tagline,
        "version": settings.app_version,
        "status": "operational",
        "mode": "READ_ONLY",
        "docs": "/docs",
    }


@router.get("/health")
def health_check() -> dict[str, object]:
    settings = get_settings()
    return {
        "status": "healthy",
        "service": settings.app_name,
        "version": settings.app_version,
        "read_only_mode": settings.read_only_mode,
        "timestamp": utc_now_iso(),
    }


@router.get("/api/info")
def system_info() -> dict[str, object]:
    settings = get_settings()
    repo = get_repository()
    return {
        "name": settings.app_name,
        "tagline": settings.app_tagline,
        "version": settings.app_version,
        "environment": settings.environment,
        "gemini": {
            "configured": settings.gemini_configured,
            "model": settings.gemini_model,
            "fallback_mode_enabled": True,
        },
        "prometheus": {
            "enabled": settings.prometheus_enabled,
            "url": settings.prometheus_url,
        },
        "demo_app_url": settings.demo_app_url,
        "thresholds": {
            "cpu_high": settings.threshold_cpu_high,
            "cpu_critical": settings.threshold_cpu_critical,
            "memory_high": settings.threshold_memory_high,
            "memory_critical": settings.threshold_memory_critical,
            "api_latency_high_ms": settings.threshold_api_latency_high_ms,
            "api_latency_critical_ms": settings.threshold_api_latency_critical_ms,
            "db_latency_high_ms": settings.threshold_db_latency_high_ms,
            "db_latency_critical_ms": settings.threshold_db_latency_critical_ms,
            "error_rate_high": settings.threshold_error_rate_high,
            "error_rate_critical": settings.threshold_error_rate_critical,
        },
        "confidence_weights": settings.normalized_confidence_weights,
        "security": security_posture_summary(settings.read_only_mode),
        "storage": {
            "engine": "SQLite",
            "anomalies_count": len(repo.list_anomalies(limit=500)),
            "incidents_count": len(repo.list_incidents(limit=500)),
            "investigations_count": len(repo.list_investigations(limit=200)),
            "reports_count": len(repo.list_reports(limit=200)),
        },
        "timestamp": utc_now_iso(),
    }
