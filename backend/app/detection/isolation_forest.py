"""Scikit-learn Isolation Forest anomaly detector over multivariate metric snapshots."""

from __future__ import annotations

import numpy as np
from sklearn.ensemble import IsolationForest

from app.schemas.metrics import MetricPoint

FEATURE_COLUMNS = [
    "cpu_percent",
    "memory_percent",
    "api_latency_ms",
    "http_request_count",
    "http_error_count",
    "http_error_rate",
    "db_latency_ms",
    "service_availability",
]


def score_with_isolation_forest(
    history: list[MetricPoint],
    current: MetricPoint,
) -> tuple[bool, float, dict[str, float]]:
    """Run Isolation Forest on baseline history and score the current snapshot.

    Returns (is_ml_anomaly, normalized_anomaly_score_0_to_1, feature_deviations).
    """
    baseline_pts = [p for p in history if not p.simulation_active]
    train_pts = baseline_pts if len(baseline_pts) >= 10 else history
    if len(train_pts) < 10:
        return False, 0.0, {}

    X_train = np.array(
        [[float(getattr(p, col)) for col in FEATURE_COLUMNS] for p in train_pts],
        dtype=float,
    )
    x_curr = np.array(
        [[float(getattr(current, col)) for col in FEATURE_COLUMNS]],
        dtype=float,
    )

    means = np.mean(X_train, axis=0)
    stds = np.where(np.std(X_train, axis=0) < 1e-4, 1.0, np.std(X_train, axis=0))

    X_scaled = (X_train - means) / stds
    x_curr_scaled = (x_curr - means) / stds

    model = IsolationForest(
        n_estimators=80,
        contamination=0.08,
        random_state=42,
    )
    model.fit(X_scaled)
    pred = int(model.predict(x_curr_scaled)[0])  # -1 anomaly, 1 normal
    decision = float(model.decision_function(x_curr_scaled)[0])

    # Map decision_function (roughly [-0.35, +0.25]) into [0, 1] where higher = more anomalous
    norm_score = float(np.clip((0.12 - decision) / 0.38, 0.0, 1.0))

    deviations = {
        col: round(float(abs(x_curr_scaled[0, idx])), 2)
        for idx, col in enumerate(FEATURE_COLUMNS)
    }

    return pred == -1, round(norm_score, 4), deviations
