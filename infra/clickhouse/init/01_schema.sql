-- =============================================================================
-- Telemetrix — ClickHouse Production Schema
-- =============================================================================
-- Database
-- =============================================================================

CREATE DATABASE IF NOT EXISTS telemetrix;

-- =============================================================================
-- Main Events Table: telemetry_events
-- =============================================================================
-- Stores every raw telemetry event emitted by vehicle producers and ingested
-- via the Microbatch buffer.
-- Partitioned by day (toYYYYMMDD) for pruning and TTL drops.
-- Primary key / Order by: (vehicle_id, timestamp_utc)
-- TTL: 30 days
-- =============================================================================

CREATE TABLE IF NOT EXISTS telemetrix.telemetry_events
(
    event_id               String                             CODEC(ZSTD(1)),
    vehicle_id             String                             CODEC(LZ4),
    timestamp_utc          DateTime64(3, 'UTC')               CODEC(DoubleDelta, LZ4),
    latitude               Float32                            CODEC(Gorilla, LZ4),
    longitude              Float32                            CODEC(Gorilla, LZ4),
    speed_kmh              Float32                            CODEC(Gorilla, LZ4),
    engine_temp_c          Float32                            CODEC(Gorilla, LZ4),
    battery_soc_pct        Float32                            CODEC(Gorilla, LZ4),
    tire_pressure_bar      Float32                            CODEC(Gorilla, LZ4),
    vibration_hz           Float32                            CODEC(Gorilla, LZ4),
    is_anomaly             UInt8                              CODEC(T64, LZ4),
    anomaly_type           LowCardinality(String)             CODEC(LZ4),
    ingested_at            DateTime64(3, 'UTC') DEFAULT now64(3) CODEC(DoubleDelta, LZ4),
    processing_latency_ms  Float32 DEFAULT 0.0                CODEC(Gorilla, LZ4)
)
ENGINE = MergeTree()
PARTITION BY toYYYYMMDD(timestamp_utc)
ORDER BY (vehicle_id, timestamp_utc)
TTL toDateTime(timestamp_utc) + INTERVAL 30 DAY
SETTINGS
    index_granularity = 8192,
    merge_with_ttl_timeout = 3600,
    storage_policy = 'default';

-- Compatibility View for vehicle_events
CREATE VIEW IF NOT EXISTS telemetrix.vehicle_events AS
SELECT * FROM telemetrix.telemetry_events;

-- =============================================================================
-- Anomaly Alerts Table: anomaly_alerts
-- =============================================================================
-- Stores real-time detected anomalies published by the streaming engine.
-- =============================================================================

CREATE TABLE IF NOT EXISTS telemetrix.anomaly_alerts
(
    event_id        String                             CODEC(ZSTD(1)),
    vehicle_id      String                             CODEC(LZ4),
    timestamp_utc   DateTime64(3, 'UTC')               CODEC(DoubleDelta, LZ4),
    metric_name     LowCardinality(String)             CODEC(LZ4),
    current_value   Float32                            CODEC(Gorilla, LZ4),
    mean_value      Float32                            CODEC(Gorilla, LZ4),
    std_value       Float32                            CODEC(Gorilla, LZ4),
    z_score         Float32                            CODEC(Gorilla, LZ4),
    threshold_type  LowCardinality(String)             CODEC(LZ4),
    severity        LowCardinality(String)             CODEC(LZ4),
    created_at      DateTime DEFAULT now()             CODEC(DoubleDelta, LZ4)
)
ENGINE = MergeTree()
PARTITION BY toYYYYMMDD(timestamp_utc)
ORDER BY (vehicle_id, metric_name, timestamp_utc)
TTL toDateTime(timestamp_utc) + INTERVAL 90 DAY
SETTINGS index_granularity = 8192;

-- =============================================================================
-- Aggregation Target: vehicle_metrics_minute
-- =============================================================================

CREATE TABLE IF NOT EXISTS telemetrix.vehicle_metrics_minute
(
    vehicle_id            String,
    minute_bucket         DateTime,
    avg_speed_state       AggregateFunction(avg, Float32),
    max_engine_temp_state AggregateFunction(max, Float32),
    min_battery_state     AggregateFunction(min, Float32),
    avg_vibration_state   AggregateFunction(avg, Float32),
    event_count_state     AggregateFunction(count),
    anomaly_count_state   AggregateFunction(sum, UInt8)
)
ENGINE = AggregatingMergeTree()
PARTITION BY toYYYYMM(minute_bucket)
ORDER BY (vehicle_id, minute_bucket)
TTL minute_bucket + INTERVAL 90 DAY
SETTINGS index_granularity = 8192;

-- Materialized view feeding vehicle_metrics_minute
CREATE MATERIALIZED VIEW IF NOT EXISTS telemetrix.mv_vehicle_metrics_per_minute
TO telemetrix.vehicle_metrics_minute
AS
SELECT
    vehicle_id,
    toStartOfMinute(timestamp_utc)  AS minute_bucket,
    avgState(speed_kmh)             AS avg_speed_state,
    maxState(engine_temp_c)         AS max_engine_temp_state,
    minState(battery_soc_pct)       AS min_battery_state,
    avgState(vibration_hz)          AS avg_vibration_state,
    countState()                    AS event_count_state,
    sumState(is_anomaly)            AS anomaly_count_state
FROM telemetrix.telemetry_events
GROUP BY
    vehicle_id,
    minute_bucket;

-- =============================================================================
-- Aggregation Target: fleet_throughput
-- =============================================================================

CREATE TABLE IF NOT EXISTS telemetrix.fleet_throughput
(
    second_bucket       DateTime,
    events_count_state  AggregateFunction(count),
    anomaly_count_state AggregateFunction(countIf, UInt8)
)
ENGINE = AggregatingMergeTree()
PARTITION BY toYYYYMMDD(second_bucket)
ORDER BY (second_bucket)
TTL second_bucket + INTERVAL 7 DAY
SETTINGS index_granularity = 8192;

-- Materialized view feeding fleet_throughput
CREATE MATERIALIZED VIEW IF NOT EXISTS telemetrix.mv_fleet_metrics_per_second
TO telemetrix.fleet_throughput
AS
SELECT
    toStartOfSecond(timestamp_utc)       AS second_bucket,
    countState()                         AS events_count_state,
    countIfState(is_anomaly = 1)         AS anomaly_count_state
FROM telemetrix.telemetry_events
GROUP BY
    second_bucket;

-- =============================================================================
-- Aggregation Target: anomaly_summary
-- =============================================================================

CREATE TABLE IF NOT EXISTS telemetrix.anomaly_summary
(
    hour_bucket         DateTime,
    anomaly_type        LowCardinality(String),
    anomaly_count_state AggregateFunction(count)
)
ENGINE = AggregatingMergeTree()
PARTITION BY toYYYYMM(hour_bucket)
ORDER BY (hour_bucket, anomaly_type)
TTL hour_bucket + INTERVAL 180 DAY
SETTINGS index_granularity = 8192;

-- Materialized view feeding anomaly_summary
CREATE MATERIALIZED VIEW IF NOT EXISTS telemetrix.mv_anomaly_summary
TO telemetrix.anomaly_summary
AS
SELECT
    toStartOfHour(timestamp_utc) AS hour_bucket,
    anomaly_type,
    countState()                 AS anomaly_count_state
FROM telemetrix.telemetry_events
WHERE is_anomaly = 1
GROUP BY
    hour_bucket,
    anomaly_type;

-- =============================================================================
-- Helper Query Views (merges AggregateFunction states for read queries)
-- =============================================================================

CREATE VIEW IF NOT EXISTS telemetrix.v_vehicle_metrics_minute AS
SELECT
    vehicle_id,
    minute_bucket,
    avgMerge(avg_speed_state)       AS avg_speed_kmh,
    maxMerge(max_engine_temp_state) AS max_engine_temp_c,
    minMerge(min_battery_state)     AS min_battery_soc_pct,
    avgMerge(avg_vibration_state)   AS avg_vibration_hz,
    countMerge(event_count_state)   AS event_count,
    sumMerge(anomaly_count_state)   AS anomaly_count
FROM telemetrix.vehicle_metrics_minute
GROUP BY vehicle_id, minute_bucket;

CREATE VIEW IF NOT EXISTS telemetrix.v_fleet_throughput AS
SELECT
    second_bucket,
    countMerge(events_count_state)   AS events_count,
    countMerge(anomaly_count_state)  AS anomaly_count
FROM telemetrix.fleet_throughput
GROUP BY second_bucket;

CREATE VIEW IF NOT EXISTS telemetrix.v_anomaly_summary AS
SELECT
    hour_bucket,
    anomaly_type,
    countMerge(anomaly_count_state) AS anomaly_count
FROM telemetrix.anomaly_summary
GROUP BY hour_bucket, anomaly_type;
