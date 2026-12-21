"""Isolated SentriX Demo Application exposing real Prometheus metrics and safe simulation endpoints."""

from __future__ import annotations

import random
import time

from fastapi import FastAPI, Response
from prometheus_client import CONTENT_TYPE_LATEST, Counter, Gauge, Histogram, generate_latest

app = FastAPI(title="SentriX Isolated Demo App", version="1.0.0")

REQ_COUNT = Counter("demo_app_http_requests_total", "Total demo app requests", ["endpoint", "status"])
REQ_LATENCY = Histogram("demo_app_request_latency_seconds", "Demo app request latency")
DB_LATENCY_GAUGE = Gauge("demo_app_db_latency_ms", "Demo app database latency ms")
API_LATENCY_GAUGE = Gauge("demo_app_api_latency_ms", "Demo app API latency ms")

state = {
    "mode": "healthy",
    "requests": 120,
    "errors": 1,
    "api_latency_ms": 170.0,
    "db_latency_ms": 42.0,
}


@app.get("/health")
def health() -> dict[str, object]:
    if state["mode"] == "db_timeout":
        api_ms = round(random.uniform(1400, 2400), 2)
        db_ms = round(random.uniform(1100, 1900), 2)
        errs = random.randint(12, 24)
    elif state["mode"] == "slow_api":
        api_ms = round(random.uniform(1200, 2100), 2)
        db_ms = round(random.uniform(55, 85), 2)
        errs = random.randint(1, 5)
    else:
        api_ms = round(random.uniform(140, 210), 2)
        db_ms = round(random.uniform(35, 58), 2)
        errs = random.randint(0, 1)

    state["api_latency_ms"] = api_ms
    state["db_latency_ms"] = db_ms
    state["requests"] += random.randint(5, 15)
    state["errors"] += errs
    API_LATENCY_GAUGE.set(api_ms)
    DB_LATENCY_GAUGE.set(db_ms)
    REQ_COUNT.labels(endpoint="/health", status="200").inc()
    return {
        "status": "healthy" if state["mode"] == "healthy" else "degraded",
        "mode": state["mode"],
        "api_latency_ms": api_ms,
        "db_latency_ms": db_ms,
        "request_count": state["requests"],
        "error_count": state["errors"],
    }


@app.get("/api/orders")
def get_orders() -> dict[str, object]:
    start = time.perf_counter()
    if state["mode"] == "db_timeout":
        time.sleep(0.15)
    elapsed = time.perf_counter() - start
    REQ_LATENCY.observe(elapsed)
    REQ_COUNT.labels(endpoint="/api/orders", status="200").inc()
    return {"orders": [{"id": "ORD-101", "status": "ok"}], "mode": state["mode"]}


@app.post("/simulate/{mode}")
def set_mode(mode: str) -> dict[str, str]:
    allowed = {"healthy", "db_timeout", "slow_api", "http_500_spike", "dependency_failure"}
    state["mode"] = mode if mode in allowed else "healthy"
    return {"mode": state["mode"]}


@app.get("/metrics")
def metrics() -> Response:
    return Response(content=generate_latest(), media_type=CONTENT_TYPE_LATEST)
