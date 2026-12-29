"""Forecast metrics shared by the fertility forecasting methods."""
from __future__ import annotations

import numpy as np


def _paired(actual, predicted):
    y = np.asarray(actual, dtype=float)
    p = np.asarray(predicted, dtype=float)
    if y.shape != p.shape:
        raise ValueError(f"shape mismatch: actual {y.shape}, predicted {p.shape}")
    mask = np.isfinite(y) & np.isfinite(p)
    if not mask.any():
        raise ValueError("no finite paired observations")
    return y[mask], p[mask]


def mae(actual, predicted) -> float:
    y, p = _paired(actual, predicted)
    return float(np.mean(np.abs(y - p)))


def rmse(actual, predicted) -> float:
    y, p = _paired(actual, predicted)
    return float(np.sqrt(np.mean(np.square(y - p))))


def smape(actual, predicted) -> float:
    """Symmetric MAPE in percentage points; both-zero pairs contribute zero."""
    y, p = _paired(actual, predicted)
    denom = np.abs(y) + np.abs(p)
    terms = np.divide(2.0 * np.abs(y - p), denom, out=np.zeros_like(denom), where=denom > 0)
    return float(100.0 * np.mean(terms))


def pinball_loss(actual, predicted, quantile: float) -> float:
    if not 0.0 < quantile < 1.0:
        raise ValueError("quantile must be strictly between 0 and 1")
    y, p = _paired(actual, predicted)
    error = y - p
    return float(np.mean(np.maximum(quantile * error, (quantile - 1.0) * error)))


def interval_coverage(actual, lower, upper) -> float:
    y, lo = _paired(actual, lower)
    y2, hi = _paired(actual, upper)
    if not np.array_equal(y, y2):
        raise ValueError("lower and upper intervals have different finite masks")
    if np.any(lo > hi):
        raise ValueError("lower interval bound exceeds upper bound")
    return float(np.mean((y >= lo) & (y <= hi)))


def interval_score(actual, lower, upper, alpha: float) -> float:
    """Winkler interval score; lower is better."""
    if not 0.0 < alpha < 1.0:
        raise ValueError("alpha must be strictly between 0 and 1")
    y, lo = _paired(actual, lower)
    y2, hi = _paired(actual, upper)
    if not np.array_equal(y, y2):
        raise ValueError("lower and upper intervals have different finite masks")
    if np.any(lo > hi):
        raise ValueError("lower interval bound exceeds upper bound")
    width = hi - lo
    below = (2.0 / alpha) * (lo - y) * (y < lo)
    above = (2.0 / alpha) * (y - hi) * (y > hi)
    return float(np.mean(width + below + above))
