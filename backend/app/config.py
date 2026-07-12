"""Runtime settings, sourced from environment variables (see `.env.example`).

Defaults are relative to the repository root, which is where the batch CLI and
Docker services run from. The CLI also accepts explicit path overrides.
"""

from __future__ import annotations

from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    duckdb_path: str = "data/telemetry.duckdb"
    data_dir: str = "data/output"


@lru_cache
def get_settings() -> Settings:
    return Settings()
