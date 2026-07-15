"""Pydantic response models for the analytics API (typed OpenAPI contract)."""

from __future__ import annotations

from datetime import date

from pydantic import BaseModel


class Health(BaseModel):
    status: str


class Meta(BaseModel):
    """Global overview used to populate filters and headline totals."""

    date_from: date | None
    date_to: date | None
    total_requests: int
    total_errors: int
    total_cost_usd: float
    distinct_users: int
    distinct_sessions: int
    models: list[str]
    practices: list[str]
    levels: list[str]
    locations: list[str]


class ModelCost(BaseModel):
    model: str
    requests: int
    cost_usd: float
    input_tokens: int
    output_tokens: int
    cache_read_tokens: int
    cache_creation_tokens: int


class CostPoint(BaseModel):
    day: date
    cost_usd: float
    requests: int
    input_tokens: int
    output_tokens: int


class CacheEfficiency(BaseModel):
    model: str
    cache_read_tokens: int
    input_tokens: int
    cache_read_share: float


class VolumePoint(BaseModel):
    day: date
    requests: int
    errors: int
    error_rate: float


class ErrorResponse(BaseModel):
    error: str
    detail: str


# --- Manager persona ----------------------------------------------------------


class AdoptionRow(BaseModel):
    group: str
    users: int
    requests: int
    cost_usd: float


class ActiveUsersPoint(BaseModel):
    day: date
    active_users: int


class SessionsPerUserRow(BaseModel):
    user_email: str
    sessions: int
    requests: int
    cost_usd: float


class TerminalRow(BaseModel):
    terminal_type: str
    users: int
    requests: int


class CliVersionRow(BaseModel):
    cli_version: str
    requests: int


# --- FinOps persona -----------------------------------------------------------


class CostByRow(BaseModel):
    group: str
    cost_usd: float
    requests: int


class EffectiveCost(BaseModel):
    """Cache-savings estimate. Assumes a cache-read token bills at ~10% of a fresh
    input token; `est_input_saved_pct` is the input-equivalent fraction avoided."""

    effective_cost_usd: float
    cache_read_tokens: int
    input_tokens: int
    cache_read_share: float
    est_input_saved_pct: float


class ErrorByStatusRow(BaseModel):
    status_code: str
    count: int


# --- DevEx persona ------------------------------------------------------------


class ToolFunnelRow(BaseModel):
    tool_name: str
    decided: int
    accepted: int
    succeeded: int


class ToolSuccessRow(BaseModel):
    tool_name: str
    results: int
    success_rate: float
    p50_ms: float
    p90_ms: float
    p99_ms: float


class RejectionSourceRow(BaseModel):
    source: str
    count: int


class DepthBin(BaseModel):
    turns: int
    sessions: int


class SessionDepth(BaseModel):
    p50: float
    p90: float
    p99: float
    max: int
    histogram: list[DepthBin]


class PromptLength(BaseModel):
    count: int
    p50: float
    p90: float
    p99: float
    min: int
    max: int


class HeatmapCell(BaseModel):
    dow: int  # 0=Sunday .. 6=Saturday (DuckDB dayofweek)
    hour: int
    prompts: int


# --- Advanced statistics (2.3) ------------------------------------------------


class HistogramBin(BaseModel):
    lo: float
    hi: float
    count: int


class Histogram(BaseModel):
    metric: str
    scale: str
    count: int
    bins: list[HistogramBin]


class LevelCorrelation(BaseModel):
    metric: str
    coefficient: float
    p_value: float
    n: int
    note: str


class PracticeCostRow(BaseModel):
    practice: str
    n_users: int
    mean_cost_per_user: float
    ci_low: float
    ci_high: float


class SeasonalityPoint(BaseModel):
    day: date
    observed: float
    trend: float | None
    seasonal: float | None
    resid: float | None


# --- ML: anomalies (4.1) ------------------------------------------------------


class AnomalyRow(BaseModel):
    user_email: str
    day: date
    cost: float
    requests: int
    error_count: int
    off_hours_share: float
    score: float
    reason: str


class HistoryPoint(BaseModel):
    day: date
    cost: float


class ForecastPoint(BaseModel):
    day: date
    forecast: float
    lower: float
    upper: float


class CostForecast(BaseModel):
    history: list[HistoryPoint]
    forecast: list[ForecastPoint]
    backtest_mape: float | None
    horizon: int
