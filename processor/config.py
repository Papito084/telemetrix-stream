"""
Processor service configuration loaded from environment variables via Pydantic Settings.
"""
from __future__ import annotations

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """
    All configuration is sourced from environment variables.
    Defaults are suitable for local development with a single-node Redpanda.
    """

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    # Kafka / Redpanda
    redpanda_brokers: str = Field(default="localhost:9092", alias="REDPANDA_BROKERS")
    topic_raw: str = Field(default="telemetry.raw", alias="TOPIC_RAW")
    topic_anomalies: str = Field(default="telemetry.anomalies", alias="TOPIC_ANOMALIES")
    consumer_group: str = Field(default="telemetrix-processor", alias="CONSUMER_GROUP")

    # ClickHouse
    clickhouse_host: str = Field(default="localhost", alias="CLICKHOUSE_HOST")
    clickhouse_port: int = Field(default=9000, alias="CLICKHOUSE_PORT")
    clickhouse_database: str = Field(default="telemetrix", alias="CLICKHOUSE_DATABASE")
    clickhouse_user: str = Field(default="default", alias="CLICKHOUSE_USER")
    clickhouse_password: str = Field(default="", alias="CLICKHOUSE_PASSWORD")

    # Micro-batch
    microbatch_size: int = Field(default=500, alias="MICROBATCH_SIZE")
    microbatch_interval_ms: int = Field(default=200, alias="MICROBATCH_INTERVAL_MS")

    # Anomaly detection
    zscore_threshold: float = Field(default=3.0, alias="ZSCORE_THRESHOLD")
    sliding_window_seconds: int = Field(default=60, alias="SLIDING_WINDOW_SECONDS")

    # Concurrency
    consumer_threads: int = Field(default=2, alias="CONSUMER_THREADS")
    writer_threads: int = Field(default=4, alias="WRITER_THREADS")

    # Kafka consumer poll timeout
    poll_timeout_ms: float = Field(default=100.0, alias="POLL_TIMEOUT_MS")

    @field_validator("zscore_threshold")
    @classmethod
    def _validate_zscore(cls, v: float) -> float:
        if v <= 0:
            raise ValueError("ZSCORE_THRESHOLD must be positive")
        return v

    @field_validator("microbatch_size")
    @classmethod
    def _validate_batch_size(cls, v: int) -> int:
        if v < 1:
            raise ValueError("MICROBATCH_SIZE must be >= 1")
        return v


# Module-level singleton — imported everywhere in the processor package.
settings = Settings()
