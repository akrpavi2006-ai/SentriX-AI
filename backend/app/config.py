"""Centralized configuration for SentriX AI loaded via pydantic-settings."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import List

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

PROJECT_ROOT = Path(__file__).resolve().parents[2]
BACKEND_DIR = PROJECT_ROOT / "backend"
DEFAULT_DB_PATH = PROJECT_ROOT / "data" / "sentrix.db"


class Settings(BaseSettings):
    """Application settings with strict defaults for read-only operation."""

    model_config = SettingsConfigDict(
        env_file=str(BACKEND_DIR / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    app_name: str = "SentriX AI"
    app_tagline: str = "Detect. Investigate. Diagnose."
    app_version: str = "1.0.0"
    environment: str = "development"
    host: str = "0.0.0.0"
    port: int = 8000
    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173"

    # Gemini AI (optional; safe fallback when missing or unreachable)
    gemini_api_key: str = ""
    gemini_model: str = "gemini-2.5-flash"
    gemini_timeout_seconds: int = Field(default=25, ge=5, le=120)
    gemini_max_retries: int = Field(default=2, ge=0, le=5)

    # Prometheus
    prometheus_url: str = "http://localhost:9090"
    prometheus_timeout_seconds: float = Field(default=4.0, ge=0.5, le=30.0)
    prometheus_enabled: bool = True

    # Isolated Demo App
    demo_app_url: str = "http://localhost:8001"

    # Storage
    database_path: str = str(DEFAULT_DB_PATH)

    # Collector
    collection_interval_seconds: int = Field(default=5, ge=2, le=60)
    max_history_points: int = Field(default=300, ge=30, le=2000)

    # Strict read-only guardrails
    read_only_mode: bool = True
    allow_shell_execution: bool = False
    allow_remediation: bool = False

    # Detection Thresholds
    threshold_cpu_high: float = 75.0
    threshold_cpu_critical: float = 90.0
    threshold_memory_high: float = 80.0
    threshold_memory_critical: float = 92.0
    threshold_api_latency_high_ms: float = 800.0
    threshold_api_latency_critical_ms: float = 1800.0
    threshold_db_latency_high_ms: float = 300.0
    threshold_db_latency_critical_ms: float = 1000.0
    threshold_error_rate_high: float = 0.05
    threshold_error_rate_critical: float = 0.15

    # Transparent confidence weights (configurable, non-calibrated)
    confidence_weight_metrics: float = Field(default=0.40, ge=0.0, le=1.0)
    confidence_weight_logs: float = Field(default=0.35, ge=0.0, le=1.0)
    confidence_weight_correlation: float = Field(default=0.25, ge=0.0, le=1.0)

    @property
    def cors_origin_list(self) -> List[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    @property
    def gemini_configured(self) -> bool:
        key = (self.gemini_api_key or "").strip()
        return bool(key) and key != "your_api_key_here"

    @property
    def normalized_confidence_weights(self) -> dict[str, float]:
        total = (
            self.confidence_weight_metrics
            + self.confidence_weight_logs
            + self.confidence_weight_correlation
        )
        if total <= 0:
            return {"metrics": 0.40, "logs": 0.35, "correlation": 0.25}
        return {
            "metrics": self.confidence_weight_metrics / total,
            "logs": self.confidence_weight_logs / total,
            "correlation": self.confidence_weight_correlation / total,
        }


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return cached settings singleton."""
    return Settings()
