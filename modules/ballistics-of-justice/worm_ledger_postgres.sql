-- TITAN-HOL Deterministic GEOINT Fusion & Deontic Merkle-DAG WORM Ledger
-- Target: PostgreSQL 16+ (SERIALIZABLE isolation, WORM immutability triggers)

BEGIN TRANSACTION ISOLATION LEVEL SERIALIZABLE;

CREATE TABLE IF NOT EXISTS merkle_dag_nodes (
    seq_id              BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    cid                 CHAR(68) NOT NULL UNIQUE CHECK (left(cid, 4) = 'cid1'),
    node_type           TEXT NOT NULL CHECK (node_type IN ('SENSOR_FRAME', 'FUSED_TRACK', 'HOL_PROOF', 'DEONTIC_VERDICT', 'CAUSAL_SCM', 'HPC_DISPATCH')),
    parent_cids_json    JSONB NOT NULL,
    lamport_ts          BIGINT NOT NULL CHECK (lamport_ts >= 0),
    vector_clock_json   JSONB NOT NULL,
    canonical_payload   JSONB NOT NULL,
    prev_chain_hash     CHAR(64) NOT NULL,
    chain_hash          CHAR(64) NOT NULL UNIQUE,
    ed25519_pubkey_hex  CHAR(64) NOT NULL,
    ed25519_sig_hex     CHAR(128) NOT NULL,
    created_utc         TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS deontic_verdicts (
    verdict_id          BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    node_cid            CHAR(68) NOT NULL UNIQUE REFERENCES merkle_dag_nodes(cid) ON DELETE RESTRICT ON UPDATE RESTRICT,
    track_id            TEXT NOT NULL,
    modality_count      INTEGER NOT NULL CHECK (modality_count >= 1),
    fused_confidence    DOUBLE PRECISION NOT NULL CHECK (fused_confidence >= 0.0 AND fused_confidence <= 1.0),
    interval_radius_m   DOUBLE PRECISION NOT NULL CHECK (interval_radius_m >= 0.0),
    deontic_status      TEXT NOT NULL CHECK (deontic_status IN ('PERMITTED', 'OBLIGATED_REVIEW', 'PROHIBITED')),
    hol_type_verified   BOOLEAN NOT NULL,
    violated_axioms     JSONB NOT NULL,
    recorded_utc        TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS idx_pg_merkle_node_type ON merkle_dag_nodes(node_type, lamport_ts);
CREATE INDEX IF NOT EXISTS idx_pg_deontic_track ON deontic_verdicts(track_id, deontic_status);
CREATE INDEX IF NOT EXISTS idx_pg_merkle_payload_gin ON merkle_dag_nodes USING GIN (canonical_payload);

CREATE OR REPLACE FUNCTION enforce_worm_immutability()
RETURNS TRIGGER
LANGUAGE plpgsql
AS $$
BEGIN
    RAISE EXCEPTION 'WORM_IMMUTABILITY_VIOLATION: % on % is forbidden', TG_OP, TG_TABLE_NAME
        USING ERRCODE = '55000';
END;
$$;

DROP TRIGGER IF EXISTS trg_pg_merkle_worm ON merkle_dag_nodes;
CREATE TRIGGER trg_pg_merkle_worm
BEFORE UPDATE OR DELETE ON merkle_dag_nodes
FOR EACH ROW EXECUTE FUNCTION enforce_worm_immutability();

DROP TRIGGER IF EXISTS trg_pg_verdicts_worm ON deontic_verdicts;
CREATE TRIGGER trg_pg_verdicts_worm
BEFORE UPDATE OR DELETE ON deontic_verdicts
FOR EACH ROW EXECUTE FUNCTION enforce_worm_immutability();

COMMIT;
