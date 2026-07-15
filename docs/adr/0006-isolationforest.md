# ADR-0006: IsolationForest + robust z-score for anomaly detection

- **Status:** accepted
- **Date:** 2026-07-15
- **Deciders:** project author

## Context

Step 4.1 flags unusual per-user-day behaviour (cost/usage/error spikes). The
feature space is small (4 features), the data is unlabelled, results must be
explainable and deterministic, and detection must run cheaply in Docker
(consistent with ADR-0002: classical ML only).

## Options considered

1. **IsolationForest + robust median/MAD z-score fallback** — IsolationForest is
   an unsupervised, tree-based multivariate detector; the z-score catches obvious
   univariate spikes even when they are too rare for the forest's contamination
   budget. Combining them (OR) improves recall on the clear cases while keeping
   multivariate sensitivity.
2. **z-score / IQR only** — simple and explainable but purely univariate; misses
   combinations (e.g. moderate cost *and* high off-hours *and* errors together).
3. **Autoencoder / deep model** — rejected by ADR-0002; unjustified at this size,
   heavier, less explainable, non-deterministic without extra care.

## Decision

Use **IsolationForest (`random_state=42`, contamination=0.02)** for the
multivariate signal, **OR-combined with a robust z-score** (|z| > 3.5 on any
feature). The anomaly `score` is the forest's `-score_samples`; the plain-language
`reason` names the top one or two features by z-score.

## Consequences

- Positive: deterministic (fixed seed), explainable reasons, fast, no labels
  needed; the z-score fallback guarantees glaring single-feature spikes are caught.
- Negative / trade-offs: `contamination` is a chosen prior, not learned; the two
  detectors can disagree (handled by OR). Results are persisted to an `anomalies`
  table written by the single writer, so the API stays read-only.
