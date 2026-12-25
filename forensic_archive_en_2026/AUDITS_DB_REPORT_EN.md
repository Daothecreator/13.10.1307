# AUDITS_DB.sqlite — WORM Verification & 9-View Reconciliation Report

- **Database SHA-256:** `44e9b382070d7cf97c2d422aaa250eee7edbe9a9fa39516c42c54ccea43cae81`
- **WORM UPDATE Trigger Test:** `PASS_BLOCKED: WORM_VIOLATION: 01_budget_treasury_tas is append-only under FLA-POL-2026-ZA01`
- **WORM DELETE Trigger Test:** `PASS_BLOCKED: WORM_VIOLATION: 01_budget_treasury_tas is append-only under FLA-POL-2026-ZA01`

## Table Row Counts
| Table | Rows |
|---|---|
| `01_budget_treasury_tas` | 15 |
| `02_icfr_material_weaknesses` | 4 |
| `03_tangible_assets_property` | 1 |
| `04_it_systems_ffmia_compliance` | 3 |
| `05_procurement_contracts_ai` | 4 |
| `06_off_balance_sheet_distortions` | 1 |
| `07_statutory_violations_oversight` | 3 |
| `08_journal_voucher_adjustments` | 1 |
| `09_component_audit_opinions` | 2 |
| `10_remediation_cap_milestones` | 1 |
| `11_causal_accountability_graph` | 3 |

## Executed Reconciliation Views
| View Name | Returned Rows |
|---|---|
| `vw_01_tas_budgetary_fbwt_variances` | 1 |
| `vw_02_zero_field_anomalies` | 12 |
| `vw_03_unsupported_journal_vouchers` | 1 |
| `vw_04_tangible_assets_property_gaps` | 1 |
| `vw_05_ffmia_systems_ai_audit_gaps` | 3 |
| `vw_06_procurement_obs_distortions` | 3 |
| `vw_07_statutory_compliance_crossover` | 3 |
| `vw_08_component_cap_lineage_discrepancies` | 2 |
| `vw_09_master_cross_table_reconciliation` | 26 |
