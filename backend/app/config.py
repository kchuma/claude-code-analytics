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
    # Comma-separated allowed CORS origins for the SPA ("*" allows any).
    cors_origins: str = "*"

    # Streaming (Phase 5).
    kafka_bootstrap: str = "localhost:9092"
    kafka_topic: str = "telemetry.events"
    replay_speed: float = 30.0  # wall-clock seconds per simulated day

    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
