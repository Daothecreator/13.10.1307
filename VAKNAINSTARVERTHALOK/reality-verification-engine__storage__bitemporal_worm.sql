-- BiCA-ABSOLUTE v3.2 Immutable Bitemporal WORM Ledger Schema (FLA-POL-2026-ZA01)
-- Enforces strict Write-Once-Read-Many (WORM) append-only semantics via database triggers
-- and tracks orthogonal Valid Time [valid_time_start, valid_time_end] vs Transaction Time [tx_time_start, tx_time_end].

PRAGMA journal_mode = WAL;
PRAGMA synchronous = FULL;
PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS worm_facts (
    seq_id            INTEGER PRIMARY KEY AUTOINCREMENT,
    cid_blake2b       TEXT NOT NULL,
    sha256_hex        TEXT NOT NULL,
    sha3_256_hex      TEXT NOT NULL,
    prev_seal_hash    TEXT NOT NULL,
    seal_hash         TEXT NOT NULL UNIQUE,
    ed25519_pubkey    TEXT NOT NULL,
    ed25519_sig       TEXT NOT NULL,
    sphincs_pubkey    TEXT NOT NULL,
    sphincs_sig       TEXT NOT NULL,
    h3_res15           INTEGER,
    s2_cell_id        INTEGER,
    valid_time_start  TEXT NOT NULL,
    valid_time_end    TEXT NOT NULL,
    tx_time_start     TEXT NOT NULL,
    tx_time_end       TEXT NOT NULL DEFAULT '9999-12-31T23:59:59.999999999Z',
    source_uri        TEXT NOT NULL,
    record_kind       TEXT NOT NULL DEFAULT 'EVIDENCE_FACT',
    payload_jcs       TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_worm_facts_source_bitemporal
    ON worm_facts (source_uri, valid_time_start, tx_time_start);

CREATE INDEX IF NOT EXISTS idx_worm_facts_spatial
    ON worm_facts (h3_res15, s2_cell_id);

CREATE INDEX IF NOT EXISTS idx_worm_facts_kind
    ON worm_facts (record_kind, seq_id);

CREATE TRIGGER IF NOT EXISTS worm_no_update
BEFORE UPDATE ON worm_facts
BEGIN
    SELECT RAISE(ABORT, 'WORM violation: UPDATE forbidden on worm_facts (FLA-POL-2026-ZA01)');
END;

CREATE TRIGGER IF NOT EXISTS worm_no_delete
BEFORE DELETE ON worm_facts
BEGIN
    SELECT RAISE(ABORT, 'WORM violation: DELETE forbidden on worm_facts (FLA-POL-2026-ZA01)');
END;

/*
-- Companion ClickHouse Analytical MergeTree DDL (Subsystem 5 Multi-PB Scale Reference):
CREATE TABLE IF NOT EXISTS reality_worm_lakehouse (
    seq_id            UInt64,
    cid_blake2b       String,
    sha256_hex        FixedString(64),
    h3_res9           UInt64,
    h3_res15          UInt64,
    s2_cell_id        UInt64,
    valid_time_start  DateTime64(9, 'UTC'),
    valid_time_end    DateTime64(9, 'UTC'),
    tx_time_start     DateTime64(9, 'UTC'),
    source_uri        LowCardinality(String),
    record_kind       LowCardinality(String),
    payload_jcs       String
)
ENGINE = MergeTree()
PARTITION BY toYYYYMM(valid_time_start)
ORDER BY (h3_res9, valid_time_start, seq_id);
*/

