-- ============================================================================
-- dow_fy2026_audit_sqlite_schema.sql
-- SQLite3 WAL + WORM Schema for AUDITS_DB.sqlite (DoW FY 2026 Audit)
-- Policy: FLA-POL-2026-ZA01 | Originator: urn:orcon:originator:zero-azimuth-davyd-kochuhur
-- ============================================================================

PRAGMA journal_mode = WAL;
PRAGMA foreign_keys = ON;
PRAGMA synchronous = FULL;

CREATE TABLE IF NOT EXISTS "01_budget_treasury_tas" (
    tas_id TEXT PRIMARY KEY,
    agency_identifier TEXT NOT NULL,
    main_account_code TEXT NOT NULL,
    sub_account_code TEXT NOT NULL DEFAULT '000',
    account_title TEXT NOT NULL,
    appropriation_category TEXT NOT NULL,
    public_law_authority TEXT NOT NULL,
    budgetary_resources_usd TEXT NOT NULL,
    obligated_amount_usd TEXT NOT NULL,
    fbwt_balance_usd TEXT NOT NULL,
    gtas_discrepancy_usd TEXT NOT NULL DEFAULT '0.00',
    source_citation TEXT NOT NULL,
    source_url TEXT NOT NULL,
    row_sha256 TEXT NOT NULL,
    ingested_utc TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS "02_icfr_material_weaknesses" (
    mw_id TEXT PRIMARY KEY,
    tas_id TEXT NOT NULL REFERENCES "01_budget_treasury_tas"(tas_id),
    mw_number INTEGER NOT NULL CHECK (mw_number BETWEEN 1 AND 14),
    mw_title TEXT NOT NULL,
    jtf_audit_alignment TEXT NOT NULL,
    reported_line_balance_usd TEXT NOT NULL DEFAULT '0.00',
    affected_exposure_usd TEXT NOT NULL DEFAULT '0.00',
    affected_exposure_pct TEXT NOT NULL DEFAULT '0.00',
    status_fy2026 TEXT NOT NULL CHECK (status_fy2026 IN ('OPEN_CONSOLIDATED', 'OPEN_REPEAT', 'NEW_FY2026')),
    affected_components TEXT NOT NULL,
    root_cause_summary TEXT NOT NULL,
    source_citation TEXT NOT NULL,
    source_url TEXT NOT NULL,
    row_sha256 TEXT NOT NULL,
    ingested_utc TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS "03_tangible_assets_property" (
    asset_record_id TEXT PRIMARY KEY,
    tas_id TEXT NOT NULL REFERENCES "01_budget_treasury_tas"(tas_id),
    mw_id TEXT NOT NULL REFERENCES "02_icfr_material_weaknesses"(mw_id),
    asset_class TEXT NOT NULL,
    accounting_standard TEXT NOT NULL,
    reported_balance_usd TEXT NOT NULL,
    at_risk_balance_usd TEXT NOT NULL,
    at_risk_pct TEXT NOT NULL,
    valuation_status TEXT NOT NULL,
    custodian_components TEXT NOT NULL,
    source_citation TEXT NOT NULL,
    source_url TEXT NOT NULL,
    row_sha256 TEXT NOT NULL,
    ingested_utc TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS "04_it_systems_ffmia_compliance" (
    system_id TEXT PRIMARY KEY,
    tas_id TEXT NOT NULL REFERENCES "01_budget_treasury_tas"(tas_id),
    mw_id TEXT NOT NULL REFERENCES "02_icfr_material_weaknesses"(mw_id),
    system_name TEXT NOT NULL,
    ffmia_status TEXT NOT NULL CHECK (ffmia_status IN ('NONCOMPLIANT', 'UNDETERMINED', 'PARTIALLY_COMPLIANT', 'MODERNIZATION_TARGET')),
    ffmia_indicator_ref TEXT NOT NULL,
    fmcf_bie_rule TEXT NOT NULL,
    nist_sp800_53_gap TEXT NOT NULL,
    system_count_affected INTEGER NOT NULL CHECK (system_count_affected >= 1),
    remediation_owner TEXT NOT NULL,
    source_citation TEXT NOT NULL,
    source_url TEXT NOT NULL,
    row_sha256 TEXT NOT NULL,
    ingested_utc TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS "05_procurement_contracts_ai" (
    contract_audit_id TEXT PRIMARY KEY,
    tas_id TEXT NOT NULL REFERENCES "01_budget_treasury_tas"(tas_id),
    mw_id TEXT NOT NULL REFERENCES "02_icfr_material_weaknesses"(mw_id),
    system_id TEXT NOT NULL REFERENCES "04_it_systems_ffmia_compliance"(system_id),
    program_or_contract_name TEXT NOT NULL,
    contracting_entity TEXT NOT NULL,
    obligated_or_lifecycle_usd TEXT NOT NULL,
    unlinked_award_count INTEGER NOT NULL DEFAULT 0,
    ai_or_audit_scope TEXT NOT NULL,
    completion_horizon TEXT NOT NULL,
    source_citation TEXT NOT NULL,
    source_url TEXT NOT NULL,
    row_sha256 TEXT NOT NULL,
    ingested_utc TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS "06_off_balance_sheet_distortions" (
    distortion_id TEXT PRIMARY KEY,
    tas_id TEXT NOT NULL REFERENCES "01_budget_treasury_tas"(tas_id),
    mw_id TEXT NOT NULL REFERENCES "02_icfr_material_weaknesses"(mw_id),
    distortion_category TEXT NOT NULL,
    accounting_standard TEXT NOT NULL,
    quantified_amount_usd TEXT NOT NULL,
    direction_of_misstatement TEXT NOT NULL,
    affected_statement TEXT NOT NULL,
    description TEXT NOT NULL,
    source_citation TEXT NOT NULL,
    source_url TEXT NOT NULL,
    row_sha256 TEXT NOT NULL,
    ingested_utc TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS "07_statutory_violations_oversight" (
    violation_id TEXT PRIMARY KEY,
    tas_id TEXT NOT NULL REFERENCES "01_budget_treasury_tas"(tas_id),
    mw_id TEXT NOT NULL REFERENCES "02_icfr_material_weaknesses"(mw_id),
    statute_or_directive TEXT NOT NULL,
    public_law_ref TEXT NOT NULL,
    violation_type TEXT NOT NULL,
    quantified_amount_usd TEXT NOT NULL DEFAULT '0.00',
    case_or_requirement_count INTEGER NOT NULL DEFAULT 0,
    agency_response TEXT NOT NULL,
    oversight_body TEXT NOT NULL,
    source_citation TEXT NOT NULL,
    source_url TEXT NOT NULL,
    row_sha256 TEXT NOT NULL,
    ingested_utc TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS "08_journal_voucher_adjustments" (
    jv_audit_id TEXT PRIMARY KEY,
    tas_id TEXT NOT NULL REFERENCES "01_budget_treasury_tas"(tas_id),
    mw_id TEXT NOT NULL REFERENCES "02_icfr_material_weaknesses"(mw_id),
    system_id TEXT NOT NULL REFERENCES "04_it_systems_ffmia_compliance"(system_id),
    adjustment_category TEXT NOT NULL,
    fiscal_quarter TEXT NOT NULL,
    entry_count INTEGER NOT NULL DEFAULT 0,
    adjustment_amount_usd TEXT NOT NULL,
    indicator_or_feeder_code TEXT NOT NULL,
    responsible_entity TEXT NOT NULL,
    source_citation TEXT NOT NULL,
    source_url TEXT NOT NULL,
    row_sha256 TEXT NOT NULL,
    ingested_utc TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS "09_component_audit_opinions" (
    component_opinion_id TEXT PRIMARY KEY,
    tas_id TEXT NOT NULL REFERENCES "01_budget_treasury_tas"(tas_id),
    component_name TEXT NOT NULL,
    reporting_tier TEXT NOT NULL,
    fy2026_opinion_status TEXT NOT NULL CHECK (
        fy2026_opinion_status IN (
            'UNMODIFIED',
            'QUALIFIED',
            'DISCLAIMER',
            'DEFERRED_EXTENSION',
            'REMOVED_STANDALONE_AFR',
            'TWO_YEAR_CYCLE_YEAR1'
        )
    ),
    expected_issuance_date TEXT NOT NULL,
    reported_scope_note TEXT NOT NULL,
    source_citation TEXT NOT NULL,
    source_url TEXT NOT NULL,
    row_sha256 TEXT NOT NULL,
    ingested_utc TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS "10_remediation_cap_milestones" (
    cap_id TEXT PRIMARY KEY,
    mw_id TEXT NOT NULL REFERENCES "02_icfr_material_weaknesses"(mw_id),
    violation_id TEXT NOT NULL REFERENCES "07_statutory_violations_oversight"(violation_id),
    component_opinion_id TEXT NOT NULL REFERENCES "09_component_audit_opinions"(component_opinion_id),
    milestone_title TEXT NOT NULL,
    lead_authority TEXT NOT NULL,
    target_date TEXT NOT NULL,
    current_status TEXT NOT NULL CHECK (current_status IN ('COMPLETED', 'IN_PROGRESS', 'OVERDUE', 'SCHEDULED')),
    verification_criterion TEXT NOT NULL,
    source_citation TEXT NOT NULL,
    source_url TEXT NOT NULL,
    row_sha256 TEXT NOT NULL,
    ingested_utc TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS "11_causal_accountability_graph" (
    edge_id TEXT PRIMARY KEY,
    source_node_id TEXT NOT NULL,
    source_table TEXT NOT NULL,
    target_node_id TEXT NOT NULL,
    target_table TEXT NOT NULL,
    causal_relation TEXT NOT NULL,
    quantified_impact_usd TEXT NOT NULL DEFAULT '0.00',
    evidence_citation TEXT NOT NULL,
    source_url TEXT NOT NULL,
    row_sha256 TEXT NOT NULL,
    ingested_utc TEXT NOT NULL,
    CHECK (source_node_id <> target_node_id)
);

CREATE TABLE IF NOT EXISTS audit_ingest_manifest (
    ingest_id INTEGER PRIMARY KEY AUTOINCREMENT,
    policy_id TEXT NOT NULL DEFAULT 'FLA-POL-2026-ZA01',
    executed_utc TEXT NOT NULL,
    dag_acyclic_verified INTEGER NOT NULL CHECK (dag_acyclic_verified IN (0, 1)),
    total_rows_loaded INTEGER NOT NULL,
    manifest_sha256 TEXT NOT NULL
);

-- WORM Triggers (BEFORE UPDATE / BEFORE DELETE) across all 11 tables + manifest
CREATE TRIGGER IF NOT EXISTS trg_worm_upd_01 BEFORE UPDATE ON "01_budget_treasury_tas" BEGIN SELECT RAISE(ABORT, 'WORM_VIOLATION_SQLSTATE_55000'); END;
CREATE TRIGGER IF NOT EXISTS trg_worm_del_01 BEFORE DELETE ON "01_budget_treasury_tas" BEGIN SELECT RAISE(ABORT, 'WORM_VIOLATION_SQLSTATE_55000'); END;
CREATE TRIGGER IF NOT EXISTS trg_worm_upd_02 BEFORE UPDATE ON "02_icfr_material_weaknesses" BEGIN SELECT RAISE(ABORT, 'WORM_VIOLATION_SQLSTATE_55000'); END;
CREATE TRIGGER IF NOT EXISTS trg_worm_del_02 BEFORE DELETE ON "02_icfr_material_weaknesses" BEGIN SELECT RAISE(ABORT, 'WORM_VIOLATION_SQLSTATE_55000'); END;
CREATE TRIGGER IF NOT EXISTS trg_worm_upd_03 BEFORE UPDATE ON "03_tangible_assets_property" BEGIN SELECT RAISE(ABORT, 'WORM_VIOLATION_SQLSTATE_55000'); END;
CREATE TRIGGER IF NOT EXISTS trg_worm_del_03 BEFORE DELETE ON "03_tangible_assets_property" BEGIN SELECT RAISE(ABORT, 'WORM_VIOLATION_SQLSTATE_55000'); END;
CREATE TRIGGER IF NOT EXISTS trg_worm_upd_04 BEFORE UPDATE ON "04_it_systems_ffmia_compliance" BEGIN SELECT RAISE(ABORT, 'WORM_VIOLATION_SQLSTATE_55000'); END;
CREATE TRIGGER IF NOT EXISTS trg_worm_del_04 BEFORE DELETE ON "04_it_systems_ffmia_compliance" BEGIN SELECT RAISE(ABORT, 'WORM_VIOLATION_SQLSTATE_55000'); END;
CREATE TRIGGER IF NOT EXISTS trg_worm_upd_05 BEFORE UPDATE ON "05_procurement_contracts_ai" BEGIN SELECT RAISE(ABORT, 'WORM_VIOLATION_SQLSTATE_55000'); END;
CREATE TRIGGER IF NOT EXISTS trg_worm_del_05 BEFORE DELETE ON "05_procurement_contracts_ai" BEGIN SELECT RAISE(ABORT, 'WORM_VIOLATION_SQLSTATE_55000'); END;
CREATE TRIGGER IF NOT EXISTS trg_worm_upd_06 BEFORE UPDATE ON "06_off_balance_sheet_distortions" BEGIN SELECT RAISE(ABORT, 'WORM_VIOLATION_SQLSTATE_55000'); END;
CREATE TRIGGER IF NOT EXISTS trg_worm_del_06 BEFORE DELETE ON "06_off_balance_sheet_distortions" BEGIN SELECT RAISE(ABORT, 'WORM_VIOLATION_SQLSTATE_55000'); END;
CREATE TRIGGER IF NOT EXISTS trg_worm_upd_07 BEFORE UPDATE ON "07_statutory_violations_oversight" BEGIN SELECT RAISE(ABORT, 'WORM_VIOLATION_SQLSTATE_55000'); END;
CREATE TRIGGER IF NOT EXISTS trg_worm_del_07 BEFORE DELETE ON "07_statutory_violations_oversight" BEGIN SELECT RAISE(ABORT, 'WORM_VIOLATION_SQLSTATE_55000'); END;
CREATE TRIGGER IF NOT EXISTS trg_worm_upd_08 BEFORE UPDATE ON "08_journal_voucher_adjustments" BEGIN SELECT RAISE(ABORT, 'WORM_VIOLATION_SQLSTATE_55000'); END;
CREATE TRIGGER IF NOT EXISTS trg_worm_del_08 BEFORE DELETE ON "08_journal_voucher_adjustments" BEGIN SELECT RAISE(ABORT, 'WORM_VIOLATION_SQLSTATE_55000'); END;
CREATE TRIGGER IF NOT EXISTS trg_worm_upd_09 BEFORE UPDATE ON "09_component_audit_opinions" BEGIN SELECT RAISE(ABORT, 'WORM_VIOLATION_SQLSTATE_55000'); END;
CREATE TRIGGER IF NOT EXISTS trg_worm_del_09 BEFORE DELETE ON "09_component_audit_opinions" BEGIN SELECT RAISE(ABORT, 'WORM_VIOLATION_SQLSTATE_55000'); END;
CREATE TRIGGER IF NOT EXISTS trg_worm_upd_10 BEFORE UPDATE ON "10_remediation_cap_milestones" BEGIN SELECT RAISE(ABORT, 'WORM_VIOLATION_SQLSTATE_55000'); END;
CREATE TRIGGER IF NOT EXISTS trg_worm_del_10 BEFORE DELETE ON "10_remediation_cap_milestones" BEGIN SELECT RAISE(ABORT, 'WORM_VIOLATION_SQLSTATE_55000'); END;
CREATE TRIGGER IF NOT EXISTS trg_worm_upd_11 BEFORE UPDATE ON "11_causal_accountability_graph" BEGIN SELECT RAISE(ABORT, 'WORM_VIOLATION_SQLSTATE_55000'); END;
CREATE TRIGGER IF NOT EXISTS trg_worm_del_11 BEFORE DELETE ON "11_causal_accountability_graph" BEGIN SELECT RAISE(ABORT, 'WORM_VIOLATION_SQLSTATE_55000'); END;
CREATE TRIGGER IF NOT EXISTS trg_worm_upd_manifest BEFORE UPDATE ON audit_ingest_manifest BEGIN SELECT RAISE(ABORT, 'WORM_VIOLATION_SQLSTATE_55000'); END;
CREATE TRIGGER IF NOT EXISTS trg_worm_del_manifest BEFORE DELETE ON audit_ingest_manifest BEGIN SELECT RAISE(ABORT, 'WORM_VIOLATION_SQLSTATE_55000'); END;

CREATE VIEW IF NOT EXISTS vw_09_master_cross_table_reconciliation AS
SELECT
    c.component_opinion_id,
    c.component_name,
    c.fy2026_opinion_status,
    t.tas_id,
    t.agency_identifier || '-' || t.main_account_code || '-' || t.sub_account_code AS tas_symbol,
    t.budgetary_resources_usd,
    t.obligated_amount_usd,
    t.fbwt_balance_usd,
    (SELECT COUNT(*) FROM "02_icfr_material_weaknesses" mw WHERE mw.tas_id = t.tas_id) AS linked_mw_count,
    (SELECT COUNT(*) FROM "03_tangible_assets_property" ast WHERE ast.tas_id = t.tas_id) AS linked_asset_records,
    (SELECT COUNT(*) FROM "08_journal_voucher_adjustments" jv WHERE jv.tas_id = t.tas_id) AS linked_jv_records,
    (SELECT COUNT(*) FROM "06_off_balance_sheet_distortions" dst WHERE dst.tas_id = t.tas_id) AS linked_distortion_records,
    (SELECT COUNT(*) FROM "10_remediation_cap_milestones" cap WHERE cap.component_opinion_id = c.component_opinion_id) AS active_cap_milestones
FROM "09_component_audit_opinions" c
JOIN "01_budget_treasury_tas" t ON c.tas_id = t.tas_id
ORDER BY c.component_opinion_id;
