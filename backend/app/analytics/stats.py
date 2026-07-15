"""Pure statistical helpers for the advanced-stats endpoints (roadmap step 2.3).

Kept free of DB/HTTP concerns so they are unit-testable on plain arrays. The
routes fetch raw values from DuckDB and feed them here (classical stats only, per
ADR-0002 — scipy + statsmodels, no deep learning).
"""

from __future__ import annotations

import numpy as np
from scipy import stats as scipy_stats
from statsmodels.tsa.seasonal import seasonal_decompose

Bin = tuple[float, float, int]


def histogram(values: list[float], nbins: int = 30, *, log: bool = False) -> list[Bin]:
    """Return (lo, hi, count) bins. Log scale bins geometrically over v > 0, which
    makes a lognormal distribution (e.g. prompt_length) look roughly bell-shaped."""
    arr = np.asarray(values, dtype=float)
    arr = arr[np.isfinite(arr)]
    if log:
        arr = arr[arr > 0]
    if arr.size == 0 or np.ptp(arr) == 0:
        return []
    if log:
        edges = np.logspace(np.log10(arr.min()), np.log10(arr.max()), nbins + 1)
    else:
        edges = np.linspace(arr.min(), arr.max(), nbins + 1)
    counts, edges = np.histogram(arr, bins=edges)
    return [(float(edges[i]), float(edges[i + 1]), int(counts[i])) for i in range(len(counts))]


def spearman(x: list[float], y: list[float]) -> tuple[float, float]:
    """Spearman rank correlation → (coefficient, p_value)."""
    if len(x) < 3:
        return 0.0, 1.0
    result = scipy_stats.spearmanr(x, y)
    return float(result.statistic), float(result.pvalue)


def mean_ci(samples: list[float], conf: float = 0.95) -> tuple[float, float, float, int]:
    """Sample mean and a t-based confidence interval → (mean, lo, hi, n)."""
    arr = np.asarray(samples, dtype=float)
    n = int(arr.size)
    if n == 0:
        return 0.0, 0.0, 0.0, 0
    mean = float(arr.mean())
    if n < 2:
        return mean, mean, mean, n
    sem = float(arr.std(ddof=1) / np.sqrt(n))
    half = sem * float(scipy_stats.t.ppf((1 + conf) / 2, n - 1))
    return mean, mean - half, mean + half, n


def weekly_decompose(
    values: list[float], period: int = 7
) -> tuple[list[float | None], list[float | None], list[float | None]] | None:
    """Additive seasonal decomposition (trend, seasonal, resid); None if too short.

    NaNs at the trend's edges are returned as None so they serialize to JSON null.
    """
    arr = np.asarray(values, dtype=float)
    if arr.size < 2 * period:
        return None
    result = seasonal_decompose(arr, period=period, model="additive")

    def clean(series: np.ndarray) -> list[float | None]:
        return [None if not np.isfinite(v) else float(v) for v in series]

    return clean(result.trend), clean(result.seasonal), clean(result.resid)
