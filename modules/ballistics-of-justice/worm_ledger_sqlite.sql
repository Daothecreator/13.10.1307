-- TITAN-HOL Deterministic GEOINT Fusion & Deontic Merkle-DAG WORM Ledger
-- Target: SQLite3 >= 3.37 (STRICT tables, WAL mode, WORM immutability triggers)

PRAGMA journal_mode = WAL;
PRAGMA synchronous = FULL;
PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS merkle_dag_nodes (
    seq_id              INTEGER PRIMARY KEY AUTOINCREMENT,
    cid                 TEXT NOT NULL UNIQUE CHECK (length(cid) = 68 AND substr(cid, 1, 4) = 'cid1'),
    node_type           TEXT NOT NULL CHECK (node_type IN ('SENSOR_FRAME', 'FUSED_TRACK', 'HOL_PROOF', 'DEONTIC_VERDICT', 'CAUSAL_SCM', 'HPC_DISPATCH')),
    parent_cids_json    TEXT NOT NULL CHECK (json_valid(parent_cids_json)),
    lamport_ts          INTEGER NOT NULL CHECK (lamport_ts >= 0),
    vector_clock_json   TEXT NOT NULL CHECK (json_valid(vector_clock_json)),
    canonical_payload   TEXT NOT NULL CHECK (json_valid(canonical_payload)),
    prev_chain_hash     TEXT NOT NULL CHECK (length(prev_chain_hash) = 64),
    chain_hash          TEXT NOT NULL UNIQUE CHECK (length(chain_hash) = 64),
    ed25519_pubkey_hex  TEXT NOT NULL CHECK (length(ed25519_pubkey_hex) = 64),
    ed25519_sig_hex     TEXT NOT NULL CHECK (length(ed25519_sig_hex) = 128),
    created_utc         TEXT NOT NULL
) STRICT;

CREATE TABLE IF NOT EXISTS deontic_verdicts (
    verdict_id          INTEGER PRIMARY KEY AUTOINCREMENT,
    node_cid            TEXT NOT NULL UNIQUE REFERENCES merkle_dag_nodes(cid),
    track_id            TEXT NOT NULL,
    modality_count      INTEGER NOT NULL CHECK (modality_count >= 1),
    fused_confidence    REAL NOT NULL CHECK (fused_confidence >= 0.0 AND fused_confidence <= 1.0),
    interval_radius_m   REAL NOT NULL CHECK (interval_radius_m >= 0.0),
    deontic_status      TEXT NOT NULL CHECK (deontic_status IN ('PERMITTED', 'OBLIGATED_REVIEW', 'PROHIBITED')),
    hol_type_verified   INTEGER NOT NULL CHECK (hol_type_verified IN (0, 1)),
    violated_axioms     TEXT NOT NULL CHECK (json_valid(violated_axioms)),
    recorded_utc        TEXT NOT NULL
) STRICT;

CREATE INDEX IF NOT EXISTS idx_merkle_node_type ON merkle_dag_nodes(node_type, lamport_ts);
CREATE INDEX IF NOT EXISTS idx_deontic_track ON deontic_verdicts(track_id, deontic_status);

-- WORM Immutability Triggers (SQLSTATE 55000: Object Not In Prerequisite State)
CREATE TRIGGER IF NOT EXISTS trg_merkle_no_update
BEFORE UPDATE ON merkle_dag_nodes
BEGIN
    SELECT RAISE(ABORT, 'SQLSTATE 55000: WORM_IMMUTABILITY_VIOLATION on merkle_dag_nodes UPDATE');
END;

CREATE TRIGGER IF NOT EXISTS trg_merkle_no_delete
BEFORE DELETE ON merkle_dag_nodes
BEGIN
    SELECT RAISE(ABORT, 'SQLSTATE 55000: WORM_IMMUTABILITY_VIOLATION on merkle_dag_nodes DELETE');
END;

CREATE TRIGGER IF NOT EXISTS trg_verdicts_no_update
BEFORE UPDATE ON deontic_verdicts
BEGIN
    SELECT RAISE(ABORT, 'SQLSTATE 55000: WORM_IMMUTABILITY_VIOLATION on deontic_verdicts UPDATE');
END;

CREATE TRIGGER IF NOT EXISTS trg_verdicts_no_delete
BEFORE DELETE ON deontic_verdicts
BEGIN
    SELECT RAISE(ABORT, 'SQLSTATE 55000: WORM_IMMUTABILITY_VIOLATION on deontic_verdicts DELETE');
END;
