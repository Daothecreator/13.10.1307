-- Sovereign Institutional Archive — Complete 100% English Edition (v2.0)
-- Originator: urn:orcon:originator:zero-azimuth-davyd-kochuhur
-- Policy: FLA-POL-2026-ZA01

PRAGMA journal_mode = WAL;
PRAGMA foreign_keys = ON;
PRAGMA synchronous = FULL;

CREATE TABLE source_documents (
    doc_id TEXT PRIMARY KEY,
    filename TEXT NOT NULL UNIQUE,
    sha256 TEXT NOT NULL,
    size_bytes INTEGER NOT NULL,
    num_pages INTEGER NOT NULL,
    raw_rows INTEGER NOT NULL,
    consolidated_records INTEGER NOT NULL,
    unique_pdf_urls INTEGER NOT NULL,
    source_language TEXT NOT NULL
);

CREATE TABLE verified_english_records (
    rec_id TEXT PRIMARY KEY,
    doc_id TEXT NOT NULL REFERENCES source_documents(doc_id),
    source_pages_json TEXT NOT NULL,
    source_raw_row_ids_json TEXT NOT NULL,
    section_english TEXT NOT NULL,
    osv2_type TEXT NOT NULL,
    english_canonical_name TEXT NOT NULL,
    verified_leadership_2026 TEXT NOT NULL,
    verified_systems_tools_processes_reports TEXT NOT NULL,
    identifiers_json TEXT NOT NULL,
    verified_2026_status_and_updates TEXT NOT NULL,
    discrepancy_vs_pdf TEXT,
    verification_status TEXT NOT NULL,
    all_urls_json TEXT NOT NULL,
    record_sha256 TEXT NOT NULL
);

CREATE TABLE raw_extracted_rows (
    row_id TEXT PRIMARY KEY,
    doc_id TEXT NOT NULL REFERENCES source_documents(doc_id),
    pages_json TEXT NOT NULL,
    section_raw TEXT NOT NULL,
    cells_json TEXT NOT NULL,
    urls_json TEXT NOT NULL
);

CREATE TABLE urls_registry (
    url_id TEXT PRIMARY KEY,
    url TEXT NOT NULL UNIQUE,
    domain TEXT NOT NULL,
    scheme TEXT NOT NULL,
    in_source_pdfs INTEGER NOT NULL,
    in_live_2026_verification INTEGER NOT NULL,
    source_files_json TEXT NOT NULL,
    linked_rec_ids_json TEXT NOT NULL,
    url_sha256 TEXT NOT NULL
);

CREATE TABLE identifiers_registry (
    identifier_id TEXT PRIMARY KEY,
    identifier_value TEXT NOT NULL UNIQUE,
    record_count INTEGER NOT NULL,
    linked_rec_ids_json TEXT NOT NULL
);

CREATE TABLE discrepancies_2026 (
    discrepancy_id TEXT PRIMARY KEY,
    rec_id TEXT NOT NULL REFERENCES verified_english_records(rec_id),
    source_file TEXT NOT NULL,
    entity_name TEXT NOT NULL,
    discrepancy_detail TEXT NOT NULL,
    verified_2026_state TEXT NOT NULL,
    primary_source_urls_json TEXT NOT NULL
);

CREATE TABLE causal_edges (
    edge_id TEXT PRIMARY KEY,
    source_node TEXT NOT NULL,
    target_node TEXT NOT NULL,
    relation TEXT NOT NULL,
    weight REAL NOT NULL,
    evidence TEXT NOT NULL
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

CREATE TRIGGER trg_linear_event_journal_no_update
BEFORE UPDATE ON linear_event_journal
BEGIN
    SELECT RAISE(ABORT, 'SQLSTATE 55000: WORM_IMMUTABILITY_VIOLATION on linear_event_journal');
END;

CREATE TRIGGER trg_linear_event_journal_no_delete
BEFORE DELETE ON linear_event_journal
BEGIN
    SELECT RAISE(ABORT, 'SQLSTATE 55000: WORM_IMMUTABILITY_VIOLATION on linear_event_journal');
END;

CREATE TRIGGER trg_security_audit_worm_no_update
BEFORE UPDATE ON security_audit_worm_log
BEGIN
    SELECT RAISE(ABORT, 'SQLSTATE 55000: WORM_IMMUTABILITY_VIOLATION on security_audit_worm_log');
END;

CREATE TRIGGER trg_security_audit_worm_no_delete
BEFORE DELETE ON security_audit_worm_log
BEGIN
    SELECT RAISE(ABORT, 'SQLSTATE 55000: WORM_IMMUTABILITY_VIOLATION on security_audit_worm_log');
END;

CREATE INDEX idx_ver_doc ON verified_english_records(doc_id);
CREATE INDEX idx_ver_type ON verified_english_records(osv2_type);
CREATE INDEX idx_ver_status ON verified_english_records(verification_status);
CREATE INDEX idx_urls_domain ON urls_registry(domain);
CREATE INDEX idx_disc_rec ON discrepancies_2026(rec_id);
