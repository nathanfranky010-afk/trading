"""Research-only alternative to the fixed 0–100 fusion rule; never produces an order."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from app.analytics.quant_features import ORIENTATION

FUSION_VERSION = "btss-quant-fusion-v1"
RIDGE = 0.1
MIN_CALIBRATION = 8
CANDIDATE_THRESHOLD = 0.55


@dataclass(frozen=True)
class FusionFit:
    names: tuple[str, ...]
    center: np.ndarray
    scale: np.ndarray
    aggregate: np.ndarray
    ridge: np.ndarray
    intercept: float

    def score(self, vector):
        z = (np.asarray(vector) - self.center) / self.scale
        aggregate, ridge = self.aggregate * z, self.ridge * z
        return {
            "standardized": dict(zip(self.names, z.tolist())),
            "aggregate_contributions": dict(zip(self.names, aggregate.tolist())),
            "aggregate_score": float(aggregate.sum()),
            "ridge_contributions": dict(zip(self.names, ridge.tolist())),
            "ridge_intercept": self.intercept,
            "ridge_net_return": float(self.intercept + ridge.sum()),
        }

    def parameters(self):
        return {"names": self.names, "center": self.center.tolist(), "scale": self.scale.tolist(),
                "aggregate": self.aggregate.tolist(), "ridge": self.ridge.tolist(), "intercept": self.intercept}


def fit_fusion(names, vectors, targets) -> FusionFit | None:
    """Targets are signed, dimensionless returns after both exact runtime quotes."""
    if len(vectors) < max(12, 2 * len(names)) or len(set(targets)) < 2:
        return None
    x, y = np.asarray(vectors, dtype=float), np.asarray(targets, dtype=float)
    center, scale = x.mean(axis=0), x.std(axis=0)
    active = scale > 1e-12
    if not active.any():
        return None
    scale[~active] = 1.0
    z = (x - center) / scale
    z[:, ~active] = 0
    correlation = z.T @ z / len(z)
    np.fill_diagonal(correlation, 0)
    weights = active / (1 + np.abs(correlation).sum(axis=1))
    weights /= weights.sum()
    weights *= [ORIENTATION[name] for name in names]
    intercept = float(y.mean())
    ridge = np.linalg.solve(z.T @ z / len(z) + RIDGE * np.eye(len(names)), z.T @ (y - intercept) / len(z))
    return FusionFit(names, center, scale, weights, ridge, intercept)


@dataclass(frozen=True)
class Sigmoid:
    center: float
    scale: float
    intercept: float
    slope: float

    def probability(self, score):
        value = self.intercept + self.slope * ((score - self.center) / self.scale)
        return float(1 / (1 + np.exp(-np.clip(value, -40, 40))))


def calibrate(scores, positive) -> Sigmoid | None:
    """Fit on a second, disjoint block interval. Degenerate inputs are not probabilities."""
    if len(scores) < MIN_CALIBRATION or min(sum(positive), len(positive) - sum(positive)) < 2:
        return None
    center, scale = float(np.mean(scores)), float(np.std(scores))
    if scale < 1e-12:
        return None
    x = np.column_stack((np.ones(len(scores)), (np.asarray(scores) - center) / scale))
    y = np.asarray(positive, dtype=float)
    weights = np.zeros(2)
    penalty = np.diag([0.0, 1.0])
    for _ in range(40):
        p = 1 / (1 + np.exp(-np.clip(x @ weights, -40, 40)))
        hessian = x.T @ ((p * (1-p))[:, None] * x) + penalty
        step = np.linalg.solve(hessian, x.T @ (y-p) - penalty @ weights)
        weights += step
        if np.max(np.abs(step)) < 1e-9:
            break
    return Sigmoid(center, scale, *map(float, weights))
