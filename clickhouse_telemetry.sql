-- ClickHouse Streaming Telemetry DDL (Mode B Lakehouse)
-- Policy: FLA-POL-2026-ZA01 | BiCA-ABSOLUTE v3.2 (Protocol ID: a8f3c9d2e1b40571)
-- Partitioned by toYYYYMM(valid_time_start) and ordered by (h3_res9_u64, valid_time_start)

CREATE DATABASE IF NOT EXISTS reality_telemetry;

CREATE TABLE IF NOT EXISTS reality_telemetry.streaming_observations
(
    query_id          String,
    record_id         String,
    source_layer      LowCardinality(String),
    cid_blake2b       String,
    valid_time_start  DateTime64(9, 'UTC'),
    valid_time_end    Nullable(DateTime64(9, 'UTC')),
    tx_time_start     DateTime64(9, 'UTC'),
    lat               Float64,
    lon               Float64,
    elevation_m       Float64 DEFAULT 0.0,
    h3_res15_u64      UInt64,
    h3_res9_u64       UInt64,
    h3_res5_u64       UInt64,
    s2_cell_id        UInt64,
    entity_key        String,
    attributes_json   String
)
ENGINE = MergeTree()
PARTITION BY toYYYYMM(valid_time_start)
ORDER BY (h3_res9_u64, valid_time_start, source_layer, record_id)
SETTINGS index_granularity = 8192;

CREATE TABLE IF NOT EXISTS reality_telemetry.ais_adsb_kinematics
(
    domain            LowCardinality(String),
    transponder_id    String,
    valid_time_start  DateTime64(9, 'UTC'),
    tx_time_start     DateTime64(9, 'UTC'),
    lat               Float64,
    lon               Float64,
    altitude_m        Float64,
    speed_mps         Float64,
    heading_deg       Float64,
    h3_res9_u64       UInt64,
    spoof_flag        UInt8 DEFAULT 0,
    dark_gap_sec      Float64 DEFAULT 0.0
)
ENGINE = MergeTree()
PARTITION BY toYYYYMM(valid_time_start)
ORDER BY (h3_res9_u64, valid_time_start, transponder_id)
SETTINGS index_granularity = 8192;
