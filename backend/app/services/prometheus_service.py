"""Read-only Prometheus HTTP API client service."""

from __future__ import annotations

from typing import Any

import httpx

from app.config import get_settings
from app.utils.logger import get_logger
from app.utils.security import assert_tool_allowed, redact_secrets
from app.utils.timestamps import utc_now_iso

logger = get_logger("sentrix.prometheus")


class PrometheusService:
    """Strictly read-only Prometheus query client."""

    def __init__(self) -> None:
        self.settings = get_settings()

    @property
    def base_url(self) -> str:
        return self.settings.prometheus_url.rstrip("/")

    def is_healthy(self) -> bool:
        if not self.settings.prometheus_enabled:
            return False
        try:
            with httpx.Client(timeout=self.settings.prometheus_timeout_seconds) as client:
                resp = client.get(f"{self.base_url}/-/healthy")
                return resp.status_code == 200
        except Exception:
            return False

    def query(self, promql: str) -> dict[str, Any]:
        """Execute a read-only instant PromQL query against Prometheus."""
        assert_tool_allowed("read_prometheus_query")
        checked_at = utc_now_iso()
        if not self.settings.prometheus_enabled:
            return {
                "connected": False,
                "prometheus_url": self.base_url,
                "query": promql,
                "result_type": None,
                "results": [],
                "error": "Prometheus integration is disabled in configuration.",
                "checked_at": checked_at,
            }
        try:
            with httpx.Client(timeout=self.settings.prometheus_timeout_seconds) as client:
                resp = client.get(
                    f"{self.base_url}/api/v1/query",
                    params={"query": promql},
                )
                resp.raise_for_status()
                payload = resp.json()
                data = payload.get("data", {})
                return {
                    "connected": True,
                    "prometheus_url": self.base_url,
                    "query": promql,
                    "result_type": data.get("resultType"),
                    "results": data.get("result", []),
                    "error": None,
                    "checked_at": checked_at,
                }
        except Exception as exc:
            err_msg = redact_secrets(str(exc))
            logger.debug("Prometheus query failed (%s): %s", promql, err_msg)
            return {
                "connected": False,
                "prometheus_url": self.base_url,
                "query": promql,
                "result_type": None,
                "results": [],
                "error": f"Prometheus unreachable at {self.base_url}: {err_msg}",
                "checked_at": checked_at,
            }

    def fetch_scalar(self, promql: str) -> float | None:
        """Return first numeric scalar result from an instant query, or None."""
        res = self.query(promql)
        if not res["connected"] or not res["results"]:
            return None
        try:
            value_pair = res["results"][0].get("value", [])
            if len(value_pair) >= 2:
                return float(value_pair[1])
        except (ValueError, TypeError, IndexError):
            return None
        return None


_prom_service: PrometheusService | None = None


def get_prometheus_service() -> PrometheusService:
    global _prom_service
    if _prom_service is None:
        _prom_service = PrometheusService()
    return _prom_service
