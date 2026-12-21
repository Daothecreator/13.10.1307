-- U.S.-Israel Bilateral Primary-Source Auditing WORM Ledger Schema
-- Engine: SQLite 3 (WAL mode, synchronous=FULL, foreign_keys=ON)
-- Immutability invariant: BEFORE UPDATE / BEFORE DELETE triggers raise SQLSTATE 55000

PRAGMA journal_mode = WAL;
PRAGMA synchronous = FULL;
PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS source_registry (
    source_id TEXT PRIMARY KEY,
    domain TEXT NOT NULL,
    authority TEXT NOT NULL,
    endpoint_url TEXT NOT NULL,
    http_method TEXT NOT NULL CHECK (http_method IN ('GET', 'POST')),
    auth_mode TEXT NOT NULL,
    rate_limit_spec TEXT NOT NULL,
    response_encoding TEXT NOT NULL DEFAULT 'utf-8',
    created_utc TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS raw_http_snapshots (
    snapshot_id INTEGER PRIMARY KEY AUTOINCREMENT,
    source_id TEXT NOT NULL REFERENCES source_registry(source_id),
    request_url TEXT NOT NULL,
    http_status INTEGER NOT NULL,
    retrieved_utc TEXT NOT NULL,
    content_type TEXT NOT NULL,
    byte_length INTEGER NOT NULL CHECK (byte_length >= 0),
    payload_sha256 TEXT NOT NULL CHECK (length(payload_sha256) = 64),
    raw_payload TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS parsed_audit_records (
    record_id INTEGER PRIMARY KEY AUTOINCREMENT,
    snapshot_id INTEGER REFERENCES raw_http_snapshots(snapshot_id),
    domain TEXT NOT NULL,
    entity_name TEXT NOT NULL,
    registry_identifier TEXT NOT NULL,
    metric_name TEXT NOT NULL,
    metric_value_text TEXT NOT NULL,
    metric_value_numeric REAL,
    metric_unit TEXT NOT NULL,
    effective_period TEXT NOT NULL,
    provenance_url TEXT NOT NULL,
    record_sha256 TEXT NOT NULL UNIQUE CHECK (length(record_sha256) = 64),
    ingested_utc TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS worm_chain_ledger (
    seq_id INTEGER PRIMARY KEY AUTOINCREMENT,
    utc_timestamp TEXT NOT NULL,
    source_id TEXT NOT NULL,
    event_type TEXT NOT NULL,
    payload_sha256 TEXT NOT NULL CHECK (length(payload_sha256) = 64),
    prev_chain_hash TEXT NOT NULL CHECK (length(prev_chain_hash) = 64),
    chain_hash TEXT NOT NULL UNIQUE CHECK (length(chain_hash) = 64)
);

CREATE INDEX IF NOT EXISTS idx_parsed_domain ON parsed_audit_records(domain);
CREATE INDEX IF NOT EXISTS idx_parsed_entity ON parsed_audit_records(entity_name);
CREATE INDEX IF NOT EXISTS idx_parsed_reg_id ON parsed_audit_records(registry_identifier);
CREATE INDEX IF NOT EXISTS idx_snapshots_source ON raw_http_snapshots(source_id, retrieved_utc);

CREATE TRIGGER IF NOT EXISTS prevent_snapshot_update
BEFORE UPDATE ON raw_http_snapshots
BEGIN
    SELECT RAISE(ABORT, 'SQLSTATE 55000: raw_http_snapshots is append-only WORM storage');
END;

CREATE TRIGGER IF NOT EXISTS prevent_snapshot_delete
BEFORE DELETE ON raw_http_snapshots
BEGIN
    SELECT RAISE(ABORT, 'SQLSTATE 55000: raw_http_snapshots deletion prohibited');
END;

CREATE TRIGGER IF NOT EXISTS prevent_worm_update
BEFORE UPDATE ON worm_chain_ledger
BEGIN
    SELECT RAISE(ABORT, 'SQLSTATE 55000: worm_chain_ledger mutation prohibited');
END;

CREATE TRIGGER IF NOT EXISTS prevent_worm_delete
BEFORE DELETE ON worm_chain_ledger
BEGIN
    SELECT RAISE(ABORT, 'SQLSTATE 55000: worm_chain_ledger deletion prohibited');
END;
