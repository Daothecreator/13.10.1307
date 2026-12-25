# `dow_fy2026_audit` — Deterministic FY 2026 DoW Audit Ingestion, Verification & WORM Ledger

Policy: `FLA-POL-2026-ZA01` | Originator: `urn:orcon:originator:zero-azimuth-davyd-kochuhur`

## Overview

Complete, executable 11-table audit reconciliation and WORM persistence build for the U.S. Department of War (DoW / Agency `097`, per E.O. 14347) FY 2026 financial statement audit cycle. All figures are grounded directly in primary FY 2026 statutory filings and live federal APIs with exact `Decimal("0.01")` arithmetic, canonical SHA-256 row digests, Kahn topological DAG acyclicity proof, and PostgreSQL (`SQLSTATE 55000`) / SQLite3 WAL WORM immutability triggers.

## Primary Authoritative Sources

- **DoW FY 2026 Agency Financial Report (Nov 16, 2026)**: https://comptroller.war.gov/Portals/45/Documents/afr/fy2026/DoW_FY26_Agency_Financial_Report.pdf
- **DoW OIG Report No. DOWIG-2027-032 (Nov 16, 2026)**: https://media.defense.gov/2026/Nov/17/2004027998/-1/-1/1/INDEPENDENT%20AUDITOR%E2%80%99S%20REPORTS%20ON%20THE%20DOW%20FY%202026%20AND%20FY%202025%20FINANCIAL%20STATEMENTS%20(REPORT%20NO.%20DOWIG-2027-032).PDF
- **U.S. GAO Report GAO-27-108941 (Nov 30, 2026)**: https://www.gao.gov/assets/gao-27-108941.pdf
- **USAspending.gov v2 API (Agency 097)**: https://api.usaspending.gov/api/v2/reporting/agencies/097/overview/?fiscal_year=2026&fiscal_period=12
- **Treasury TFX FFMIA Compliance Determination Resource FY2027 (Nov 2026)**: https://tfx.treasury.gov/system/files/2026-11/FFMIA%20Compliance%20Determination%20Resource_Release%20FY2027.xlsx
- **ODCFO FIAR Plan Status Reports**: https://comptroller.war.gov/odcfo/FIARPlanStatusReport.aspx

## Execution

```bash
make all
```

To also load into PostgreSQL 16+ (`SERIALIZABLE` + WORM triggers):

```bash
export DOW_AUDIT_PG_DSN="postgresql://user:pass@localhost:5432/dow_fy2026_audit"
make validate
```
