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
