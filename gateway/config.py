"""
Gateway configuration via Pydantic BaseSettings.
All values can be overridden through environment variables or a .env file.
"""

from __future__ import annotations

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # ── ClickHouse ──────────────────────────────────────────────────────────
    clickhouse_host: str = Field(default="localhost", alias="CLICKHOUSE_HOST")
    clickhouse_port: int = Field(default=8123, alias="CLICKHOUSE_PORT")
    clickhouse_db: str = Field(default="telemetrix", alias="CLICKHOUSE_DB")
    clickhouse_user: str = Field(default="default", alias="CLICKHOUSE_USER")
    clickhouse_password: str = Field(default="", alias="CLICKHOUSE_PASSWORD")

    # ── Redpanda / Kafka ────────────────────────────────────────────────────
    redpanda_brokers: str = Field(default="localhost:9092", alias="REDPANDA_BROKERS")
    topic_anomalies: str = Field(default="telemetry.anomalies", alias="TOPIC_ANOMALIES")

    # ── API ─────────────────────────────────────────────────────────────────
    api_host: str = Field(default="0.0.0.0", alias="API_HOST")
    api_port: int = Field(default=8000, alias="API_PORT")

    # ── CORS ─────────────────────────────────────────────────────────────────
    cors_origins: list[str] | str = Field(
        default=["*"],
        alias="CORS_ORIGINS",
    )

    @field_validator("cors_origins", mode="after")
    @classmethod
    def parse_cors_origins(cls, v: list[str] | str) -> list[str]:
        """Allow CORS_ORIGINS to be a comma-separated string or a JSON list."""
        if isinstance(v, str):
            clean = v.strip()
            if clean.startswith("[") and clean.endswith("]"):
                import json
                try:
                    return json.loads(clean)
                except Exception:
                    pass
            return [origin.strip() for origin in clean.split(",") if origin.strip()]
        return v



# Module-level singleton consumed by all other modules.
settings = Settings()
