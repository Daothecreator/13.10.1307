PRAGMA foreign_keys = ON;
PRAGMA journal_mode = WAL;

CREATE TABLE legal_records (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    citation_id TEXT NOT NULL,
    official_title TEXT NOT NULL,
    status_or_date TEXT NOT NULL,
    domain_category TEXT NOT NULL,
    key_provisions_scope TEXT NOT NULL,
    source_url TEXT NOT NULL
);

CREATE TABLE statistical_indicators (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    source_portal TEXT NOT NULL,
    table_or_indicator_id TEXT NOT NULL,
    indicator_name TEXT NOT NULL,
    entity_or_canton TEXT NOT NULL,
    value TEXT NOT NULL,
    unit_and_context TEXT NOT NULL,
    reference_year TEXT NOT NULL,
    domain TEXT NOT NULL,
    source_url TEXT NOT NULL
);

CREATE TABLE geospatial_catalog (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    portal_agency TEXT NOT NULL,
    dataset_title_id TEXT NOT NULL,
    formats TEXT NOT NULL,
    crs TEXT NOT NULL,
    domain_tag TEXT NOT NULL,
    description TEXT NOT NULL,
    source_url TEXT NOT NULL
);

CREATE TABLE institutional_coordinates (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    institution TEXT NOT NULL,
    domain_tag TEXT NOT NULL,
    canton TEXT NOT NULL,
    address_and_grid TEXT NOT NULL,
    latitude_wgs84 REAL NOT NULL,
    longitude_wgs84 REAL NOT NULL,
    crs_origin TEXT NOT NULL,
    source_url TEXT NOT NULL
);

CREATE TABLE archival_chronology (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    date_iso TEXT NOT NULL,
    source_institution TEXT NOT NULL,
    entry_id TEXT NOT NULL,
    event_title TEXT NOT NULL,
    verified_details TEXT NOT NULL,
    source_url TEXT NOT NULL
);

CREATE TABLE termdat_rumantsch (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    source_institution TEXT NOT NULL,
    entry_id TEXT NOT NULL,
    concept_or_work TEXT NOT NULL,
    multilingual_equivalents TEXT NOT NULL,
    verified_notes TEXT NOT NULL,
    source_url TEXT NOT NULL
);

CREATE TABLE global_nexus_entities (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    entity_name TEXT NOT NULL,
    swiss_domicile TEXT NOT NULL,
    domain TEXT NOT NULL,
    legal_basis_or_id TEXT NOT NULL,
    verified_scale_and_role TEXT NOT NULL,
    source_url TEXT NOT NULL
);

CREATE TABLE domain_taxonomy_matrix (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    domain_cluster TEXT NOT NULL,
    user_prompt_topics_mapped TEXT NOT NULL,
    swiss_primary_sources TEXT NOT NULL,
    verified_key_findings TEXT NOT NULL,
    primary_url TEXT NOT NULL
);

CREATE TABLE worm_provenance_ledger (
    seq_id INTEGER PRIMARY KEY AUTOINCREMENT,
    table_name TEXT NOT NULL,
    record_pk INTEGER NOT NULL,
    payload_sha256 TEXT NOT NULL,
    prev_chain_hash TEXT NOT NULL,
    chain_hash TEXT NOT NULL,
    ingested_at_utc TEXT NOT NULL
);

CREATE TRIGGER worm_ledger_no_update BEFORE UPDATE ON worm_provenance_ledger
BEGIN
    SELECT RAISE(ABORT, 'WORM violation: UPDATE forbidden on worm_provenance_ledger');
END;

CREATE TRIGGER worm_ledger_no_delete BEFORE DELETE ON worm_provenance_ledger
BEGIN
    SELECT RAISE(ABORT, 'WORM violation: DELETE forbidden on worm_provenance_ledger');
END;

CREATE INDEX idx_legal_domain ON legal_records(domain_category);
CREATE INDEX idx_stat_canton ON statistical_indicators(entity_or_canton);
CREATE INDEX idx_geo_domain ON geospatial_catalog(domain_tag);
CREATE INDEX idx_arch_date ON archival_chronology(date_iso);
CREATE INDEX idx_nexus_domain ON global_nexus_entities(domain);

CREATE VIRTUAL TABLE unified_fts USING fts5(
    source_table,
    title_or_id,
    body_text,
    source_url
);


CREATE TABLE events_2024_2026_swiss_federal_cantonal (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    date_iso TEXT NOT NULL,
    institution TEXT NOT NULL,
    named_actors TEXT NOT NULL,
    event_title TEXT NOT NULL,
    verified_outcome TEXT NOT NULL,
    source_url TEXT NOT NULL
);

CREATE TABLE events_2024_2026_finance_geneva_wef_commodities (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    date_iso TEXT NOT NULL,
    institution TEXT NOT NULL,
    named_actors TEXT NOT NULL,
    event_title TEXT NOT NULL,
    verified_outcome TEXT NOT NULL,
    source_url TEXT NOT NULL
);

CREATE TABLE events_2024_2026_global_forums_blocs_foundations (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    date_iso TEXT NOT NULL,
    organization TEXT NOT NULL,
    named_leaders TEXT NOT NULL,
    event_title TEXT NOT NULL,
    verified_outcome TEXT NOT NULL,
    source_url TEXT NOT NULL
);

CREATE TABLE events_2024_2026_assets_intel_ai_pqc_rails (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    date_iso TEXT NOT NULL,
    organization_cluster TEXT NOT NULL,
    named_leaders TEXT NOT NULL,
    milestone_title TEXT NOT NULL,
    verified_outcome TEXT NOT NULL,
    source_url TEXT NOT NULL
);

CREATE TABLE leadership_registry_2026 (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    person_name TEXT NOT NULL,
    role_title TEXT NOT NULL,
    organization TEXT NOT NULL,
    tenure_or_effective_date TEXT NOT NULL,
    source_url TEXT NOT NULL
);

CREATE INDEX idx_ev_ch_date ON events_2024_2026_swiss_federal_cantonal(date_iso);
CREATE INDEX idx_ev_fin_date ON events_2024_2026_finance_geneva_wef_commodities(date_iso);
CREATE INDEX idx_ev_glob_date ON events_2024_2026_global_forums_blocs_foundations(date_iso);
CREATE INDEX idx_ev_tech_date ON events_2024_2026_assets_intel_ai_pqc_rails(date_iso);
CREATE INDEX idx_lead_org ON leadership_registry_2026(organization);

CREATE VIEW v_table_counts AS
SELECT 'legal_records' AS table_name, COUNT(*) AS row_count FROM legal_records
UNION ALL SELECT 'statistical_indicators', COUNT(*) FROM statistical_indicators
UNION ALL SELECT 'geospatial_catalog', COUNT(*) FROM geospatial_catalog
UNION ALL SELECT 'institutional_coordinates', COUNT(*) FROM institutional_coordinates
UNION ALL SELECT 'archival_chronology', COUNT(*) FROM archival_chronology
UNION ALL SELECT 'termdat_rumantsch', COUNT(*) FROM termdat_rumantsch
UNION ALL SELECT 'global_nexus_entities', COUNT(*) FROM global_nexus_entities
UNION ALL SELECT 'domain_taxonomy_matrix', COUNT(*) FROM domain_taxonomy_matrix
UNION ALL SELECT 'events_2024_2026_swiss_federal_cantonal', COUNT(*) FROM events_2024_2026_swiss_federal_cantonal
UNION ALL SELECT 'events_2024_2026_finance_geneva_wef_commodities', COUNT(*) FROM events_2024_2026_finance_geneva_wef_commodities
UNION ALL SELECT 'events_2024_2026_global_forums_blocs_foundations', COUNT(*) FROM events_2024_2026_global_forums_blocs_foundations
UNION ALL SELECT 'events_2024_2026_assets_intel_ai_pqc_rails', COUNT(*) FROM events_2024_2026_assets_intel_ai_pqc_rails
UNION ALL SELECT 'leadership_registry_2026', COUNT(*) FROM leadership_registry_2026;
