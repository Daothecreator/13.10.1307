-- Sovereign Full Causal Dossier (1,504 Entities) SQLite3 WAL/WORM Schema
PRAGMA journal_mode = WAL;
PRAGMA foreign_keys = ON;
PRAGMA synchronous = FULL;

CREATE TABLE dossier_entities_1504 (
    entity_id TEXT PRIMARY KEY,
    entity_name TEXT NOT NULL UNIQUE,
    domain TEXT NOT NULL,
    linked_archive_rec_ids_json TEXT NOT NULL,
    source_files_json TEXT NOT NULL,
    identifiers_json TEXT NOT NULL,
    verified_2026_dossier_entry TEXT NOT NULL,
    primary_source_urls_json TEXT NOT NULL,
    entity_sha256 TEXT NOT NULL
);

CREATE TABLE linear_event_journal (
    seq_id INTEGER PRIMARY KEY AUTOINCREMENT,
    event_ts TEXT NOT NULL,
    event_type TEXT NOT NULL,
    originator TEXT NOT NULL,
    payload_json TEXT NOT NULL,
    prev_hash TEXT NOT NULL,
    event_hash TEXT NOT NULL UNIQUE
);

CREATE TABLE security_audit_worm_log (
    audit_id INTEGER PRIMARY KEY AUTOINCREMENT,
    audit_ts TEXT NOT NULL,
    policy_id TEXT NOT NULL,
    originator TEXT NOT NULL,
    action TEXT NOT NULL,
    digest_sha256 TEXT NOT NULL,
    prev_hash TEXT NOT NULL,
    chain_hash TEXT NOT NULL UNIQUE
);

CREATE TRIGGER trg_linear_event_journal_no_update BEFORE UPDATE ON linear_event_journal
BEGIN SELECT RAISE(ABORT, 'SQLSTATE 55000: WORM_IMMUTABILITY_VIOLATION'); END;
CREATE TRIGGER trg_linear_event_journal_no_delete BEFORE DELETE ON linear_event_journal
BEGIN SELECT RAISE(ABORT, 'SQLSTATE 55000: WORM_IMMUTABILITY_VIOLATION'); END;
CREATE TRIGGER trg_security_audit_worm_no_update BEFORE UPDATE ON security_audit_worm_log
BEGIN SELECT RAISE(ABORT, 'SQLSTATE 55000: WORM_IMMUTABILITY_VIOLATION'); END;
CREATE TRIGGER trg_security_audit_worm_no_delete BEFORE DELETE ON security_audit_worm_log
BEGIN SELECT RAISE(ABORT, 'SQLSTATE 55000: WORM_IMMUTABILITY_VIOLATION'); END;

CREATE INDEX idx_ent_domain ON dossier_entities_1504(domain);
