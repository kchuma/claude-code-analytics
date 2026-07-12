# ADR-0002: Classical ML/stats, no deep-learning frameworks

- **Status:** accepted
- **Date:** 2026-07-13
- **Deciders:** project author

## Context

The optional ML enhancements are per-user anomaly detection and daily cost
forecasting. The inputs are small, tabular, and seasonal (per user-day features;
~60 days of daily totals). Results must be explainable for the assignment's
ownership defense, deterministic for reproducibility, and cheap to run inside a
Docker image with no GPU.

## Options considered

1. **Classical ML/stats** — scikit-learn `IsolationForest` (+ a robust z-score
   fallback) for anomalies; statsmodels Holt-Winters for forecasting with weekly
   seasonality. Small, fast, explainable, deterministic with a fixed seed.
2. **Deep learning (PyTorch / TensorFlow)** — LSTM/autoencoder models. Powerful
   for large, complex data, but here: heavy images, slow, GPU expectations, harder
   to explain and to reproduce exactly, and unjustified at this data size.

## Decision

Use **classical ML and statistics only** (scikit-learn, statsmodels, pandas);
**no PyTorch/TensorFlow**. The data does not justify deep learning, and classical
methods are explainable and deterministic.

## Consequences

- Positive: light dependency footprint and fast Docker builds; deterministic
  outputs (`random_state`); explainable results (anomaly feature contributions,
  forecast backtest MAPE).
- Negative / trade-offs: no representation learning; accuracy bounded on complex
  non-linear patterns — acceptable for this dataset and scope.
- Follow-ups: anomaly and forecast steps (4.1, 4.2) commit to these libraries;
  any future DL would need a new ADR superseding this one.
