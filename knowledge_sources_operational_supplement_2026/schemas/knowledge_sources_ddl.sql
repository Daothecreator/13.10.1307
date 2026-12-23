-- Knowledge Sources Normalized Schema + WORM Audit Ledger (SQLite3 & PostgreSQL-aligned)
CREATE TABLE IF NOT EXISTS domains (
    section_code TEXT PRIMARY KEY,
    section_num TEXT NOT NULL UNIQUE,
    section_title TEXT NOT NULL,
    item_count INTEGER NOT NULL CHECK (item_count > 0)
);

CREATE TABLE IF NOT EXISTS items (
    item_id TEXT PRIMARY KEY,
    global_seq INTEGER NOT NULL UNIQUE CHECK (global_seq > 0),
    section_code TEXT NOT NULL REFERENCES domains(section_code),
    subsection_code TEXT NOT NULL,
    subsection_title TEXT NOT NULL,
    entity_name TEXT NOT NULL,
    source_verbatim TEXT NOT NULL,
    classification_and_custodian TEXT NOT NULL,
    version_status_2026 TEXT NOT NULL,
    technical_specifications TEXT NOT NULL,
    protocols_apis_formats TEXT NOT NULL,
    governing_standards TEXT NOT NULL,
    access_and_licensing TEXT NOT NULL,
    practical_operational_use TEXT NOT NULL,
    limitations_and_failure_modes TEXT NOT NULL,
    verification_method TEXT NOT NULL,
    primary_source_uri TEXT NOT NULL CHECK (primary_source_uri LIKE 'http%')
);

CREATE TABLE IF NOT EXISTS item_operational_bindings (
    item_id TEXT PRIMARY KEY REFERENCES items(item_id),
    execution_module TEXT NOT NULL,
    config_or_schema_path TEXT NOT NULL,
    runnable_command TEXT NOT NULL,
    wire_protocol TEXT NOT NULL,
    operational_tier TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS worm_audit_log (
    seq INTEGER PRIMARY KEY AUTOINCREMENT,
    event_utc TEXT NOT NULL,
    actor TEXT NOT NULL,
    action TEXT NOT NULL,
    record_count INTEGER NOT NULL,
    prev_hash TEXT NOT NULL,
    entry_hash TEXT NOT NULL UNIQUE
);

CREATE TRIGGER IF NOT EXISTS trg_worm_no_update
BEFORE UPDATE ON worm_audit_log
BEGIN
    SELECT RAISE(ABORT, 'WORM_VIOLATION: UPDATE forbidden on worm_audit_log');
END;

CREATE TRIGGER IF NOT EXISTS trg_worm_no_delete
BEFORE DELETE ON worm_audit_log
BEGIN
    SELECT RAISE(ABORT, 'WORM_VIOLATION: DELETE forbidden on worm_audit_log');
END;
