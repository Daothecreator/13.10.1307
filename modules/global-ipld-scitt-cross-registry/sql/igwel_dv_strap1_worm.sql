-- IGWEL DV / STRAP Tier 1 Multi-Enclave WORM Audit Schema (PostgreSQL 16+ SERIALIZABLE)
-- Enforces STRAPSO Authority immutability with SQLSTATE '55000' abort triggers.

BEGIN TRANSACTION ISOLATION LEVEL SERIALIZABLE;

CREATE TABLE IF NOT EXISTS igwel_strapso_grants (
    grant_id           UUID PRIMARY KEY,
    issued_at_utc      TIMESTAMPTZ NOT NULL DEFAULT now(),
    expires_at_utc     TIMESTAMPTZ NOT NULL,
    strapso_key_id     TEXT NOT NULL,
    operator_key_id    TEXT,
    source_enclave     TEXT NOT NULL CHECK (source_enclave IN (
        'STRAPSO_AUTH', 'RLI_ALI_CDS', 'DIFG_SII_SY', 'GCHQ_ANALYST',
        'JTRIG_DESKTOP', 'HIGHNOTE_CNE', 'COPPERHEAD_CNE', 'MI5_NEXUS_BSS', 'MI6_CADDIS_SIS'
    )),
    target_enclave     TEXT NOT NULL CHECK (target_enclave IN (
        'STRAPSO_AUTH', 'RLI_ALI_CDS', 'DIFG_SII_SY', 'GCHQ_ANALYST',
        'JTRIG_DESKTOP', 'HIGHNOTE_CNE', 'COPPERHEAD_CNE', 'MI5_NEXUS_BSS', 'MI6_CADDIS_SIS'
    )),
    compartment_mask   INTEGER NOT NULL CHECK ((compartment_mask & 1) = 1),
    tpi_required       BOOLEAN NOT NULL DEFAULT FALSE,
    strapso_ed25519    TEXT NOT NULL CHECK (length(strapso_ed25519) = 128),
    operator_ed25519   TEXT CHECK (operator_ed25519 IS NULL OR length(operator_ed25519) = 128),
    CHECK (expires_at_utc > issued_at_utc),
    CHECK (NOT tpi_required OR (operator_key_id IS NOT NULL AND operator_ed25519 IS NOT NULL))
);

CREATE TABLE IF NOT EXISTS igwel_dv_strap1_worm_ledger (
    seq_id             BIGSERIAL PRIMARY KEY,
    utc_timestamp      TIMESTAMPTZ NOT NULL DEFAULT now(),
    grant_id           UUID REFERENCES igwel_strapso_grants(grant_id),
    source_enclave     TEXT NOT NULL,
    target_enclave     TEXT NOT NULL,
    compartment_mask   INTEGER NOT NULL CHECK ((compartment_mask & 1) = 1),
    strapso_cosigned   BOOLEAN NOT NULL,
    payload_sha256     CHAR(64) NOT NULL CHECK (payload_sha256 ~ '^[0-9a-f]{64}$'),
    prev_chain_hash    CHAR(64) NOT NULL CHECK (prev_chain_hash ~ '^[0-9a-f]{64}$'),
    chain_hash         CHAR(64) NOT NULL UNIQUE CHECK (chain_hash ~ '^[0-9a-f]{64}$'),
    status_code        SMALLINT NOT NULL,
    ed25519_signature  CHAR(128) NOT NULL CHECK (ed25519_signature ~ '^[0-9a-f]{128}$')
);

CREATE INDEX IF NOT EXISTS idx_igwel_worm_enclaves
    ON igwel_dv_strap1_worm_ledger (source_enclave, target_enclave, utc_timestamp DESC);

CREATE TABLE IF NOT EXISTS igwel_edam_synthesis_runs (
    run_id             BIGSERIAL PRIMARY KEY,
    worm_seq_id        BIGINT NOT NULL REFERENCES igwel_dv_strap1_worm_ledger(seq_id),
    model_name         TEXT NOT NULL,
    edam_mode          SMALLINT NOT NULL CHECK (edam_mode IN (3, 4)),
    profile            TEXT NOT NULL CHECK (profile IN ('fast', 'full')),
    spec_sha256        CHAR(64) NOT NULL,
    exit_code          INTEGER NOT NULL,
    artifact_zip_name  TEXT,
    created_at_utc     TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE OR REPLACE FUNCTION igwel_abort_worm_mutation()
RETURNS TRIGGER
LANGUAGE plpgsql
AS $$
BEGIN
    RAISE EXCEPTION 'SQLSTATE 55000: WORM ledger mutation/deletion prohibited under STRAPSO Authority'
        USING ERRCODE = '55000';
END;
$$;

DROP TRIGGER IF EXISTS prevent_worm_update ON igwel_dv_strap1_worm_ledger;
CREATE TRIGGER prevent_worm_update
    BEFORE UPDATE ON igwel_dv_strap1_worm_ledger
    FOR EACH ROW EXECUTE FUNCTION igwel_abort_worm_mutation();

DROP TRIGGER IF EXISTS prevent_worm_delete ON igwel_dv_strap1_worm_ledger;
CREATE TRIGGER prevent_worm_delete
    BEFORE DELETE ON igwel_dv_strap1_worm_ledger
    FOR EACH ROW EXECUTE FUNCTION igwel_abort_worm_mutation();

DROP TRIGGER IF EXISTS prevent_worm_truncate ON igwel_dv_strap1_worm_ledger;
CREATE TRIGGER prevent_worm_truncate
    BEFORE TRUNCATE ON igwel_dv_strap1_worm_ledger
    FOR EACH STATEMENT EXECUTE FUNCTION igwel_abort_worm_mutation();

CREATE OR REPLACE VIEW v_igwel_worm_chain_audit AS
SELECT
    seq_id,
    utc_timestamp,
    source_enclave,
    target_enclave,
    status_code,
    prev_chain_hash,
    chain_hash,
    LAG(chain_hash, 1, repeat('0', 64)) OVER (ORDER BY seq_id) = prev_chain_hash AS chain_link_valid
FROM igwel_dv_strap1_worm_ledger;

COMMIT;
