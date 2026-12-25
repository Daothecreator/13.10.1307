-- ============================================================================
-- dow_fy2026_audit_schema.sql
-- PostgreSQL 16+ SERIALIZABLE + WORM Schema for DoW FY 2026 Audit
-- Policy: FLA-POL-2026-ZA01 | Originator: urn:orcon:originator:zero-azimuth-davyd-kochuhur
-- Immutability: BEFORE UPDATE OR DELETE triggers raise SQLSTATE '55000'
-- ============================================================================

CREATE SCHEMA IF NOT EXISTS dow_fy2026_audit;
SET search_path TO dow_fy2026_audit, public;

CREATE OR REPLACE FUNCTION dow_fy2026_audit.enforce_worm_immutability()
RETURNS TRIGGER
LANGUAGE plpgsql
AS $$
BEGIN
    RAISE EXCEPTION 'WORM_VIOLATION: Table %.% is append-only under FLA-POL-2026-ZA01',
        TG_TABLE_SCHEMA, TG_TABLE_NAME
        USING ERRCODE = '55000';
END;
$$;

-- Table 01: Budget & Treasury Account Symbols (TAS)
CREATE TABLE IF NOT EXISTS "01_budget_treasury_tas" (
    tas_id TEXT PRIMARY KEY CHECK (tas_id ~ '^TAS-2026-[0-9A-Z-]+$'),
    agency_identifier TEXT NOT NULL CHECK (agency_identifier ~ '^[0-9]{3}$'),
    main_account_code TEXT NOT NULL CHECK (main_account_code ~ '^[0-9]{4}$'),
    sub_account_code TEXT NOT NULL DEFAULT '000' CHECK (sub_account_code ~ '^[0-9]{3}$'),
    account_title TEXT NOT NULL,
    appropriation_category TEXT NOT NULL,
    public_law_authority TEXT NOT NULL,
    budgetary_resources_usd NUMERIC(18, 2) NOT NULL,
    obligated_amount_usd NUMERIC(18, 2) NOT NULL,
    fbwt_balance_usd NUMERIC(18, 2) NOT NULL,
    gtas_discrepancy_usd NUMERIC(18, 2) NOT NULL DEFAULT 0.00,
    source_citation TEXT NOT NULL,
    source_url TEXT NOT NULL,
    row_sha256 TEXT NOT NULL CHECK (row_sha256 ~ '^[0-9a-f]{64}$'),
    ingested_utc TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- Table 02: ICFR Material Weaknesses (14 Consolidated FY 2026 MWs)
CREATE TABLE IF NOT EXISTS "02_icfr_material_weaknesses" (
    mw_id TEXT PRIMARY KEY CHECK (mw_id ~ '^MW-2026-[0-9]{2,4}$'),
    tas_id TEXT NOT NULL REFERENCES "01_budget_treasury_tas"(tas_id),
    mw_number INTEGER NOT NULL CHECK (mw_number BETWEEN 1 AND 14),
    mw_title TEXT NOT NULL,
    jtf_audit_alignment TEXT NOT NULL,
    reported_line_balance_usd NUMERIC(18, 2) NOT NULL DEFAULT 0.00,
    affected_exposure_usd NUMERIC(18, 2) NOT NULL DEFAULT 0.00,
    affected_exposure_pct NUMERIC(5, 2) NOT NULL DEFAULT 0.00,
    status_fy2026 TEXT NOT NULL CHECK (status_fy2026 IN ('OPEN_CONSOLIDATED', 'OPEN_REPEAT', 'NEW_FY2026')),
    affected_components TEXT NOT NULL,
    root_cause_summary TEXT NOT NULL,
    source_citation TEXT NOT NULL,
    source_url TEXT NOT NULL,
    row_sha256 TEXT NOT NULL CHECK (row_sha256 ~ '^[0-9a-f]{64}$'),
    ingested_utc TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- Table 03: Tangible Assets & Property (FBWT, Inventory, OM&S, General PP&E, GPIPC, F-35)
CREATE TABLE IF NOT EXISTS "03_tangible_assets_property" (
    asset_record_id TEXT PRIMARY KEY CHECK (asset_record_id ~ '^AST-2026-[0-9]{3,5}$'),
    tas_id TEXT NOT NULL REFERENCES "01_budget_treasury_tas"(tas_id),
    mw_id TEXT NOT NULL REFERENCES "02_icfr_material_weaknesses"(mw_id),
    asset_class TEXT NOT NULL,
    accounting_standard TEXT NOT NULL,
    reported_balance_usd NUMERIC(18, 2) NOT NULL,
    at_risk_balance_usd NUMERIC(18, 2) NOT NULL,
    at_risk_pct NUMERIC(5, 2) NOT NULL,
    valuation_status TEXT NOT NULL,
    custodian_components TEXT NOT NULL,
    source_citation TEXT NOT NULL,
    source_url TEXT NOT NULL,
    row_sha256 TEXT NOT NULL CHECK (row_sha256 ~ '^[0-9a-f]{64}$'),
    ingested_utc TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- Table 04: IT Systems & FFMIA Compliance
CREATE TABLE IF NOT EXISTS "04_it_systems_ffmia_compliance" (
    system_id TEXT PRIMARY KEY CHECK (system_id ~ '^SYS-2026-[0-9]{3,5}$'),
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
    row_sha256 TEXT NOT NULL CHECK (row_sha256 ~ '^[0-9a-f]{64}$'),
    ingested_utc TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- Table 05: Procurement, Contracts & AI/Automation Initiatives
CREATE TABLE IF NOT EXISTS "05_procurement_contracts_ai" (
    contract_audit_id TEXT PRIMARY KEY CHECK (contract_audit_id ~ '^CNT-2026-[0-9]{3,5}$'),
    tas_id TEXT NOT NULL REFERENCES "01_budget_treasury_tas"(tas_id),
    mw_id TEXT NOT NULL REFERENCES "02_icfr_material_weaknesses"(mw_id),
    system_id TEXT NOT NULL REFERENCES "04_it_systems_ffmia_compliance"(system_id),
    program_or_contract_name TEXT NOT NULL,
    contracting_entity TEXT NOT NULL,
    obligated_or_lifecycle_usd NUMERIC(18, 2) NOT NULL,
    unlinked_award_count INTEGER NOT NULL DEFAULT 0,
    ai_or_audit_scope TEXT NOT NULL,
    completion_horizon TEXT NOT NULL,
    source_citation TEXT NOT NULL,
    source_url TEXT NOT NULL,
    row_sha256 TEXT NOT NULL CHECK (row_sha256 ~ '^[0-9a-f]{64}$'),
    ingested_utc TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- Table 06: Off-Balance-Sheet & Financial Statement Distortions
CREATE TABLE IF NOT EXISTS "06_off_balance_sheet_distortions" (
    distortion_id TEXT PRIMARY KEY CHECK (distortion_id ~ '^DST-2026-[0-9]{3,5}$'),
    tas_id TEXT NOT NULL REFERENCES "01_budget_treasury_tas"(tas_id),
    mw_id TEXT NOT NULL REFERENCES "02_icfr_material_weaknesses"(mw_id),
    distortion_category TEXT NOT NULL,
    accounting_standard TEXT NOT NULL,
    quantified_amount_usd NUMERIC(18, 2) NOT NULL,
    direction_of_misstatement TEXT NOT NULL,
    affected_statement TEXT NOT NULL,
    description TEXT NOT NULL,
    source_citation TEXT NOT NULL,
    source_url TEXT NOT NULL,
    row_sha256 TEXT NOT NULL CHECK (row_sha256 ~ '^[0-9a-f]{64}$'),
    ingested_utc TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- Table 07: Statutory Violations & Congressional/GAO Oversight
CREATE TABLE IF NOT EXISTS "07_statutory_violations_oversight" (
    violation_id TEXT PRIMARY KEY CHECK (violation_id ~ '^VIO-2026-[0-9]{2,4}$'),
    tas_id TEXT NOT NULL REFERENCES "01_budget_treasury_tas"(tas_id),
    mw_id TEXT NOT NULL REFERENCES "02_icfr_material_weaknesses"(mw_id),
    statute_or_directive TEXT NOT NULL,
    public_law_ref TEXT NOT NULL,
    violation_type TEXT NOT NULL,
    quantified_amount_usd NUMERIC(18, 2) NOT NULL DEFAULT 0.00,
    case_or_requirement_count INTEGER NOT NULL DEFAULT 0,
    agency_response TEXT NOT NULL,
    oversight_body TEXT NOT NULL,
    source_citation TEXT NOT NULL,
    source_url TEXT NOT NULL,
    row_sha256 TEXT NOT NULL CHECK (row_sha256 ~ '^[0-9a-f]{64}$'),
    ingested_utc TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- Table 08: Journal Voucher & Unsupported Accounting Adjustments
CREATE TABLE IF NOT EXISTS "08_journal_voucher_adjustments" (
    jv_audit_id TEXT PRIMARY KEY CHECK (jv_audit_id ~ '^JVA-2026-[0-9]{3,5}$'),
    tas_id TEXT NOT NULL REFERENCES "01_budget_treasury_tas"(tas_id),
    mw_id TEXT NOT NULL REFERENCES "02_icfr_material_weaknesses"(mw_id),
    system_id TEXT NOT NULL REFERENCES "04_it_systems_ffmia_compliance"(system_id),
    adjustment_category TEXT NOT NULL,
    fiscal_quarter TEXT NOT NULL,
    entry_count INTEGER NOT NULL DEFAULT 0,
    adjustment_amount_usd NUMERIC(18, 2) NOT NULL,
    indicator_or_feeder_code TEXT NOT NULL,
    responsible_entity TEXT NOT NULL,
    source_citation TEXT NOT NULL,
    source_url TEXT NOT NULL,
    row_sha256 TEXT NOT NULL CHECK (row_sha256 ~ '^[0-9a-f]{64}$'),
    ingested_utc TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- Table 09: Component Audit Opinions (FY 2026 Cycle)
CREATE TABLE IF NOT EXISTS "09_component_audit_opinions" (
    component_opinion_id TEXT PRIMARY KEY CHECK (component_opinion_id ~ '^CMP-2026-[0-9]{2,4}$'),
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
    row_sha256 TEXT NOT NULL CHECK (row_sha256 ~ '^[0-9a-f]{64}$'),
    ingested_utc TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- Table 10: Remediation CAP Milestones (2026–2032 Horizon)
CREATE TABLE IF NOT EXISTS "10_remediation_cap_milestones" (
    cap_id TEXT PRIMARY KEY CHECK (cap_id ~ '^CAP-2026-[0-9]{3,5}$'),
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
    row_sha256 TEXT NOT NULL CHECK (row_sha256 ~ '^[0-9a-f]{64}$'),
    ingested_utc TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- Table 11: Causal Accountability Graph (Verified Acyclic DAG)
CREATE TABLE IF NOT EXISTS "11_causal_accountability_graph" (
    edge_id TEXT PRIMARY KEY CHECK (edge_id ~ '^EDG-2026-[0-9]{3,5}$'),
    source_node_id TEXT NOT NULL,
    source_table TEXT NOT NULL,
    target_node_id TEXT NOT NULL,
    target_table TEXT NOT NULL,
    causal_relation TEXT NOT NULL,
    quantified_impact_usd NUMERIC(18, 2) NOT NULL DEFAULT 0.00,
    evidence_citation TEXT NOT NULL,
    source_url TEXT NOT NULL,
    row_sha256 TEXT NOT NULL CHECK (row_sha256 ~ '^[0-9a-f]{64}$'),
    ingested_utc TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CHECK (source_node_id <> target_node_id)
);

-- Audit Ingest Manifest (WORM Custody Log)
CREATE TABLE IF NOT EXISTS audit_ingest_manifest (
    ingest_id SERIAL PRIMARY KEY,
    policy_id TEXT NOT NULL DEFAULT 'FLA-POL-2026-ZA01',
    executed_utc TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    dag_acyclic_verified BOOLEAN NOT NULL,
    total_rows_loaded INTEGER NOT NULL,
    manifest_sha256 TEXT NOT NULL CHECK (manifest_sha256 ~ '^[0-9a-f]{64}$')
);

-- Attach WORM triggers to all 11 tables + manifest
DO $$
DECLARE
    tbl TEXT;
BEGIN
    FOREACH tbl IN ARRAY ARRAY[
        '01_budget_treasury_tas',
        '02_icfr_material_weaknesses',
        '03_tangible_assets_property',
        '04_it_systems_ffmia_compliance',
        '05_procurement_contracts_ai',
        '06_off_balance_sheet_distortions',
        '07_statutory_violations_oversight',
        '08_journal_voucher_adjustments',
        '09_component_audit_opinions',
        '10_remediation_cap_milestones',
        '11_causal_accountability_graph',
        'audit_ingest_manifest'
    ]
    LOOP
        EXECUTE format(
            'DROP TRIGGER IF EXISTS trg_worm_%I ON dow_fy2026_audit.%I;
             CREATE TRIGGER trg_worm_%I
             BEFORE UPDATE OR DELETE ON dow_fy2026_audit.%I
             FOR EACH ROW EXECUTE FUNCTION dow_fy2026_audit.enforce_worm_immutability();',
            tbl, tbl, tbl, tbl
        );
    END LOOP;
END;
$$;

-- Reconciled Master Cross-Table View
CREATE OR REPLACE VIEW vw_09_master_cross_table_reconciliation AS
SELECT
    c.component_opinion_id,
    c.component_name,
    c.fy2026_opinion_status,
    t.tas_id,
    t.agency_identifier || '-' || t.main_account_code || '-' || t.sub_account_code AS tas_symbol,
    t.budgetary_resources_usd,
    t.obligated_amount_usd,
    t.fbwt_balance_usd,
    COUNT(DISTINCT mw.mw_id) AS linked_mw_count,
    COALESCE(SUM(DISTINCT ast.at_risk_balance_usd), 0.00) AS total_asset_at_risk_usd,
    COALESCE(SUM(DISTINCT jv.adjustment_amount_usd), 0.00) AS total_unsupported_jv_usd,
    COALESCE(SUM(DISTINCT dst.quantified_amount_usd), 0.00) AS total_distortion_usd,
    COUNT(DISTINCT cap.cap_id) AS active_cap_milestones
FROM "09_component_audit_opinions" c
JOIN "01_budget_treasury_tas" t ON c.tas_id = t.tas_id
LEFT JOIN "02_icfr_material_weaknesses" mw ON mw.tas_id = t.tas_id
LEFT JOIN "03_tangible_assets_property" ast ON ast.tas_id = t.tas_id
LEFT JOIN "08_journal_voucher_adjustments" jv ON jv.tas_id = t.tas_id
LEFT JOIN "06_off_balance_sheet_distortions" dst ON dst.tas_id = t.tas_id
LEFT JOIN "10_remediation_cap_milestones" cap ON cap.component_opinion_id = c.component_opinion_id
GROUP BY
    c.component_opinion_id,
    c.component_name,
    c.fy2026_opinion_status,
    t.tas_id,
    t.agency_identifier,
    t.main_account_code,
    t.sub_account_code,
    t.budgetary_resources_usd,
    t.obligated_amount_usd,
    t.fbwt_balance_usd
ORDER BY c.component_opinion_id;
