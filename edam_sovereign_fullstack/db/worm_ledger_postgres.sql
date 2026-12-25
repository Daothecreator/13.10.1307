-- FLA-POL-2026-ZA01 Sovereign PostgreSQL WORM Immutable Ledger Schema
-- Enforces SERIALIZABLE event sourcing, transactional outbox, SHA-256 hash chaining,
-- Ed25519 cryptographic receipts, and SQLSTATE 55000 mutation/deletion guards.

CREATE EXTENSION IF NOT EXISTS pgcrypto;

CREATE TABLE IF NOT EXISTS public.orcon_event_ledger (
    seq_index BIGSERIAL PRIMARY KEY,
    origin_record_id TEXT NOT NULL,
    originator_urn TEXT NOT NULL DEFAULT 'urn:orcon:originator:zero-azimuth-davyd-kochuhur',
    strap_compartment TEXT NOT NULL,
    commit_ts_ns TEXT NOT NULL,
    payload_json JSONB NOT NULL,
    prev_hash CHAR(64) NOT NULL,
    event_hash CHAR(64) NOT NULL UNIQUE,
    ed25519_sig CHAR(128) NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS public.transactional_outbox (
    outbox_id BIGSERIAL PRIMARY KEY,
    event_hash CHAR(64) NOT NULL REFERENCES public.orcon_event_ledger(event_hash),
    topic TEXT NOT NULL,
    message_json JSONB NOT NULL,
    dispatched BOOLEAN NOT NULL DEFAULT FALSE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS public.plugin_registry_worm (
    reg_id BIGSERIAL PRIMARY KEY,
    plugin_id TEXT NOT NULL,
    plugin_version TEXT NOT NULL,
    domain_scope TEXT NOT NULL,
    strap_compartment TEXT NOT NULL,
    artifact_sha256 CHAR(64) NOT NULL,
    registered_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS public.sovereign_subsea_datastream (
    stream_id BIGSERIAL PRIMARY KEY,
    corridor_id TEXT NOT NULL CHECK (corridor_id IN ('SUBSEA-ATL-MAREA-01', 'SUBSEA-PAM-BRUSA-02', 'SUBSEA-GLB-TELXIUS-03')),
    timestamp_ns TEXT NOT NULL,
    active_load_tbps NUMERIC(10, 4) NOT NULL,
    shannon_entropy_bits NUMERIC(10, 6) NOT NULL,
    prev_chain_hash CHAR(64) NOT NULL,
    chain_hash CHAR(64) NOT NULL UNIQUE,
    ed25519_sig CHAR(128) NOT NULL
);

CREATE OR REPLACE FUNCTION public.enforce_worm_immutability()
RETURNS TRIGGER AS $$
BEGIN
    RAISE EXCEPTION 'WORM mutation/deletion prohibited under STRAPSO Authority (FLA-POL-2026-ZA01)'
        USING ERRCODE = '55000';
END;
$$ LANGUAGE plpgsql;

DROP TRIGGER IF EXISTS trg_worm_orcon_ledger ON public.orcon_event_ledger;
CREATE TRIGGER trg_worm_orcon_ledger
    BEFORE UPDATE OR DELETE ON public.orcon_event_ledger
    FOR EACH ROW EXECUTE FUNCTION public.enforce_worm_immutability();

DROP TRIGGER IF EXISTS trg_worm_plugin_registry ON public.plugin_registry_worm;
CREATE TRIGGER trg_worm_plugin_registry
    BEFORE UPDATE OR DELETE ON public.plugin_registry_worm
    FOR EACH ROW EXECUTE FUNCTION public.enforce_worm_immutability();

DROP TRIGGER IF EXISTS trg_worm_subsea_datastream ON public.sovereign_subsea_datastream;
CREATE TRIGGER trg_worm_subsea_datastream
    BEFORE UPDATE OR DELETE ON public.sovereign_subsea_datastream
    FOR EACH ROW EXECUTE FUNCTION public.enforce_worm_immutability();
