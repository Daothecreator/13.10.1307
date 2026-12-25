#!/usr/bin/env python3
"""
load_and_audit_11_tables.py
Deterministic 11-table validator, Kahn's DAG acyclicity verifier, exact-Decimal
reconciler, and WORM loader for PostgreSQL (dow_fy2026_audit) and SQLite3 (AUDITS_DB.sqlite).
Policy: FLA-POL-2026-ZA01
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import os
import re
import sqlite3
import sys
from collections import defaultdict, deque
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from pathlib import Path
from typing import Any

try:
    import psycopg
    from psycopg import sql
except ImportError:
    psycopg = None  # Offline SQLite3 + pre-flight validation mode


TABLE_ORDER: list[str] = [
    "01_budget_treasury_tas",
    "02_icfr_material_weaknesses",
    "03_tangible_assets_property",
    "04_it_systems_ffmia_compliance",
    "05_procurement_contracts_ai",
    "06_off_balance_sheet_distortions",
    "07_statutory_violations_oversight",
    "08_journal_voucher_adjustments",
    "09_component_audit_opinions",
    "10_remediation_cap_milestones",
    "11_causal_accountability_graph",
]

PRIMARY_KEYS: dict[str, tuple[str, re.Pattern[str]]] = {
    "01_budget_treasury_tas": ("tas_id", re.compile(r"^TAS-2026-[0-9A-Z-]+$")),
    "02_icfr_material_weaknesses": ("mw_id", re.compile(r"^MW-2026-[0-9]{2,4}$")),
    "03_tangible_assets_property": ("asset_record_id", re.compile(r"^AST-2026-[0-9]{3,5}$")),
    "04_it_systems_ffmia_compliance": ("system_id", re.compile(r"^SYS-2026-[0-9]{3,5}$")),
    "05_procurement_contracts_ai": ("contract_audit_id", re.compile(r"^CNT-2026-[0-9]{3,5}$")),
    "06_off_balance_sheet_distortions": ("distortion_id", re.compile(r"^DST-2026-[0-9]{3,5}$")),
    "07_statutory_violations_oversight": ("violation_id", re.compile(r"^VIO-2026-[0-9]{2,4}$")),
    "08_journal_voucher_adjustments": ("jv_audit_id", re.compile(r"^JVA-2026-[0-9]{3,5}$")),
    "09_component_audit_opinions": ("component_opinion_id", re.compile(r"^CMP-2026-[0-9]{2,4}$")),
    "10_remediation_cap_milestones": ("cap_id", re.compile(r"^CAP-2026-[0-9]{3,5}$")),
    "11_causal_accountability_graph": ("edge_id", re.compile(r"^EDG-2026-[0-9]{3,5}$")),
}

# (fk_column, referenced_table, required)
FOREIGN_KEYS: dict[str, list[tuple[str, str, bool]]] = {
    "01_budget_treasury_tas": [],
    "02_icfr_material_weaknesses": [("tas_id", "01_budget_treasury_tas", True)],
    "03_tangible_assets_property": [
        ("tas_id", "01_budget_treasury_tas", True),
        ("mw_id", "02_icfr_material_weaknesses", True),
    ],
    "04_it_systems_ffmia_compliance": [
        ("tas_id", "01_budget_treasury_tas", True),
        ("mw_id", "02_icfr_material_weaknesses", True),
    ],
    "05_procurement_contracts_ai": [
        ("tas_id", "01_budget_treasury_tas", True),
        ("mw_id", "02_icfr_material_weaknesses", True),
        ("system_id", "04_it_systems_ffmia_compliance", True),
    ],
    "06_off_balance_sheet_distortions": [
        ("tas_id", "01_budget_treasury_tas", True),
        ("mw_id", "02_icfr_material_weaknesses", True),
    ],
    "07_statutory_violations_oversight": [
        ("tas_id", "01_budget_treasury_tas", True),
        ("mw_id", "02_icfr_material_weaknesses", True),
    ],
    "08_journal_voucher_adjustments": [
        ("tas_id", "01_budget_treasury_tas", True),
        ("mw_id", "02_icfr_material_weaknesses", True),
        ("system_id", "04_it_systems_ffmia_compliance", True),
    ],
    "09_component_audit_opinions": [
        ("tas_id", "01_budget_treasury_tas", True),
    ],
    "10_remediation_cap_milestones": [
        ("mw_id", "02_icfr_material_weaknesses", True),
        ("violation_id", "07_statutory_violations_oversight", True),
        ("component_opinion_id", "09_component_audit_opinions", True),
    ],
    "11_causal_accountability_graph": [],
}

DECIMAL_COLUMNS: dict[str, list[str]] = {
    "01_budget_treasury_tas": [
        "budgetary_resources_usd",
        "obligated_amount_usd",
        "fbwt_balance_usd",
        "gtas_discrepancy_usd",
    ],
    "02_icfr_material_weaknesses": [
        "reported_line_balance_usd",
        "affected_exposure_usd",
        "affected_exposure_pct",
    ],
    "03_tangible_assets_property": [
        "reported_balance_usd",
        "at_risk_balance_usd",
        "at_risk_pct",
    ],
    "04_it_systems_ffmia_compliance": [],
    "05_procurement_contracts_ai": ["obligated_or_lifecycle_usd"],
    "06_off_balance_sheet_distortions": ["quantified_amount_usd"],
    "07_statutory_violations_oversight": ["quantified_amount_usd"],
    "08_journal_voucher_adjustments": ["adjustment_amount_usd"],
    "09_component_audit_opinions": [],
    "10_remediation_cap_milestones": [],
    "11_causal_accountability_graph": ["quantified_impact_usd"],
}

INTEGER_COLUMNS: dict[str, list[str]] = {
    "02_icfr_material_weaknesses": ["mw_number"],
    "04_it_systems_ffmia_compliance": ["system_count_affected"],
    "05_procurement_contracts_ai": ["unlinked_award_count"],
    "07_statutory_violations_oversight": ["case_or_requirement_count"],
    "08_journal_voucher_adjustments": ["entry_count"],
}


def canonical_row_sha256(table_name: str, row: dict[str, str]) -> str:
    filtered = {k: row[k] for k in sorted(row.keys()) if k not in ("row_sha256", "ingested_utc")}
    payload = json.dumps({"table": table_name, "row": filtered}, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def parse_exact_decimal(value: str, table: str, row_idx: int, col: str) -> Decimal:
    try:
        dec = Decimal(value.strip())
    except InvalidOperation as exc:
        raise ValueError(f"[{table} row {row_idx}] Invalid Decimal in '{col}': {value!r}") from exc
    return dec.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def load_and_validate_csvs(data_dir: Path) -> tuple[dict[str, list[dict[str, Any]]], dict[str, set[str]], list[str]]:
    tables: dict[str, list[dict[str, Any]]] = {}
    pk_sets: dict[str, set[str]] = {}
    errors: list[str] = []
    now_utc = datetime.now(timezone.utc).isoformat()

    for table in TABLE_ORDER:
        csv_path = data_dir / f"{table}.csv"
        if not csv_path.is_file():
            errors.append(f"Missing required CSV file: {csv_path}")
            continue

        pk_col, pk_regex = PRIMARY_KEYS[table]
        dec_cols = set(DECIMAL_COLUMNS.get(table, []))
        int_cols = set(INTEGER_COLUMNS.get(table, []))
        seen_pks: set[str] = set()
        rows_out: list[dict[str, Any]] = []

        with csv_path.open("r", encoding="utf-8", newline="") as fh:
            reader = csv.DictReader(fh)
            if not reader.fieldnames or pk_col not in reader.fieldnames:
                errors.append(f"[{table}] Missing primary key column '{pk_col}'")
                continue

            for idx, raw_row in enumerate(reader, start=2):
                row = {k: (v.strip() if v is not None else "") for k, v in raw_row.items()}
                pk_val = row.get(pk_col, "")
                if not pk_regex.match(pk_val):
                    errors.append(f"[{table} row {idx}] Primary key '{pk_val}' violates pattern {pk_regex.pattern}")
                if pk_val in seen_pks:
                    errors.append(f"[{table} row {idx}] Duplicate primary key '{pk_val}'")
                seen_pks.add(pk_val)

                for col in dec_cols:
                    if col not in row:
                        errors.append(f"[{table} row {idx}] Missing Decimal column '{col}'")
                    else:
                        try:
                            row[col] = str(parse_exact_decimal(row[col], table, idx, col))
                        except ValueError as err:
                            errors.append(str(err))

                for col in int_cols:
                    if col not in row:
                        errors.append(f"[{table} row {idx}] Missing integer column '{col}'")
                    else:
                        try:
                            row[col] = int(row[col])
                        except ValueError:
                            errors.append(f"[{table} row {idx}] Invalid integer in '{col}': {row[col]!r}")

                row["row_sha256"] = canonical_row_sha256(table, {k: str(v) for k, v in row.items()})
                row["ingested_utc"] = now_utc
                rows_out.append(row)

        if not rows_out:
            errors.append(f"[{table}] CSV contains zero data rows")
        tables[table] = rows_out
        pk_sets[table] = seen_pks

    # Cross-table foreign key verification
    for table, fk_specs in FOREIGN_KEYS.items():
        for idx, row in enumerate(tables.get(table, []), start=2):
            for fk_col, ref_table, required in fk_specs:
                val = str(row.get(fk_col, "")).strip()
                if not val and required:
                    errors.append(f"[{table} row {idx}] Missing required FK '{fk_col}' -> {ref_table}")
                elif val and val not in pk_sets.get(ref_table, set()):
                    errors.append(f"[{table} row {idx}] Orphan FK {fk_col}='{val}' not found in {ref_table}")

    # Verify Table 11 DAG node references exist in declared source/target tables
    for idx, edge in enumerate(tables.get("11_causal_accountability_graph", []), start=2):
        s_tbl, s_node = edge["source_table"], edge["source_node_id"]
        t_tbl, t_node = edge["target_table"], edge["target_node_id"]
        if s_tbl not in pk_sets or s_node not in pk_sets[s_tbl]:
            errors.append(f"[11_causal_accountability_graph row {idx}] Unknown source node {s_tbl}:{s_node}")
        if t_tbl not in pk_sets or t_node not in pk_sets[t_tbl]:
            errors.append(f"[11_causal_accountability_graph row {idx}] Unknown target node {t_tbl}:{t_node}")
        if s_node == t_node:
            errors.append(f"[11_causal_accountability_graph row {idx}] Self-loop detected on {s_node}")

    return tables, pk_sets, errors


def verify_dag_acyclicity(edges: list[dict[str, Any]]) -> tuple[bool, list[str]]:
    """Kahn's algorithm topological sort proving 11_causal_accountability_graph is a strict DAG."""
    adj: dict[str, list[str]] = defaultdict(list)
    in_degree: dict[str, int] = defaultdict(int)
    nodes: set[str] = set()

    for edge in edges:
        src = edge["source_node_id"]
        dst = edge["target_node_id"]
        nodes.add(src)
        nodes.add(dst)
        adj[src].append(dst)
        in_degree[dst] += 1
        in_degree.setdefault(src, 0)

    queue: deque[str] = deque(sorted(n for n in nodes if in_degree[n] == 0))
    topo_order: list[str] = []

    while queue:
        curr = queue.popleft()
        topo_order.append(curr)
        for nxt in sorted(adj[curr]):
            in_degree[nxt] -= 1
            if in_degree[nxt] == 0:
                queue.append(nxt)

    return len(topo_order) == len(nodes), topo_order


def load_sqlite_worm(
    db_path: Path,
    schema_sql_path: Path,
    tables: dict[str, list[dict[str, Any]]],
    dag_ok: bool,
    manifest_sha256: str,
) -> dict[str, Any]:
    if db_path.exists():
        db_path.unlink()

    conn = sqlite3.connect(str(db_path))
    try:
        conn.executescript(schema_sql_path.read_text(encoding="utf-8"))
        total_rows = 0
        with conn:
            for table in TABLE_ORDER:
                rows = tables[table]
                cols = list(rows[0].keys())
                placeholders = ", ".join("?" for _ in cols)
                col_list = ", ".join(f'"{c}"' for c in cols)
                insert_sql = f'INSERT INTO "{table}" ({col_list}) VALUES ({placeholders})'
                conn.executemany(insert_sql, [[r[c] for c in cols] for r in rows])
                total_rows += len(rows)

            conn.execute(
                "INSERT INTO audit_ingest_manifest (policy_id, executed_utc, dag_acyclic_verified, total_rows_loaded, manifest_sha256) "
                "VALUES (?, ?, ?, ?, ?)",
                (
                    "FLA-POL-2026-ZA01",
                    datetime.now(timezone.utc).isoformat(),
                    1 if dag_ok else 0,
                    total_rows,
                    manifest_sha256,
                ),
            )

        # WORM immutability verification gate
        worm_update_blocked = False
        worm_delete_blocked = False
        try:
            conn.execute('UPDATE "01_budget_treasury_tas" SET account_title = "TAMPER"')
        except sqlite3.IntegrityError as exc:
            if "WORM_VIOLATION_SQLSTATE_55000" in str(exc):
                worm_update_blocked = True
        try:
            conn.execute('DELETE FROM "01_budget_treasury_tas"')
        except sqlite3.IntegrityError as exc:
            if "WORM_VIOLATION_SQLSTATE_55000" in str(exc):
                worm_delete_blocked = True

        if not (worm_update_blocked and worm_delete_blocked):
            raise RuntimeError("WORM immutability trigger verification failed on SQLite3!")

        cur = conn.execute("SELECT * FROM vw_09_master_cross_table_reconciliation")
        view_cols = [d[0] for d in cur.description]
        view_rows = [dict(zip(view_cols, r)) for r in cur.fetchall()]
    finally:
        conn.close()

    return {
        "db_path": str(db_path),
        "total_rows_loaded": total_rows,
        "worm_update_blocked": worm_update_blocked,
        "worm_delete_blocked": worm_delete_blocked,
        "reconciliation_view_rows": view_rows,
    }


def load_postgres_worm(
    pg_dsn: str,
    schema_sql_path: Path,
    tables: dict[str, list[dict[str, Any]]],
    dag_ok: bool,
    manifest_sha256: str,
) -> dict[str, Any]:
    if psycopg is None:
        raise RuntimeError("psycopg is not installed; install psycopg[binary] for PostgreSQL loading.")
    total_rows = 0
    with psycopg.connect(pg_dsn) as conn:
        with conn.cursor() as cur:
            cur.execute(schema_sql_path.read_text(encoding="utf-8"))
            cur.execute("SET TRANSACTION ISOLATION LEVEL SERIALIZABLE")
            for table in TABLE_ORDER:
                rows = tables[table]
                cols = list(rows[0].keys())
                stmt = sql.SQL("INSERT INTO dow_fy2026_audit.{tbl} ({cols}) VALUES ({vals}) ON CONFLICT DO NOTHING").format(
                    tbl=sql.Identifier(table),
                    cols=sql.SQL(", ").join(sql.Identifier(c) for c in cols),
                    vals=sql.SQL(", ").join(sql.Placeholder() for _ in cols),
                )
                cur.executemany(stmt, [[r[c] for c in cols] for r in rows])
                total_rows += len(rows)
            cur.execute(
                "INSERT INTO dow_fy2026_audit.audit_ingest_manifest "
                "(policy_id, dag_acyclic_verified, total_rows_loaded, manifest_sha256) VALUES (%s, %s, %s, %s)",
                ("FLA-POL-2026-ZA01", dag_ok, total_rows, manifest_sha256),
            )
        conn.commit()
    return {"pg_dsn_redacted": True, "total_rows_loaded": total_rows}


def compute_exact_decimal_reconciliation(tables: dict[str, list[dict[str, Any]]]) -> dict[str, Any]:
    """Exact Decimal('0.01') cross-table reconciliation with zero floating-point drift."""
    tas_by_id = {r["tas_id"]: r for r in tables["01_budget_treasury_tas"]}
    tot_budgetary = sum((Decimal(r["budgetary_resources_usd"]) for r in tables["01_budget_treasury_tas"]), Decimal("0.00"))
    tot_obligated = sum((Decimal(r["obligated_amount_usd"]) for r in tables["01_budget_treasury_tas"]), Decimal("0.00"))
    tot_fbwt_reported = sum((Decimal(r["fbwt_balance_usd"]) for r in tables["01_budget_treasury_tas"]), Decimal("0.00"))
    tot_asset_at_risk = sum((Decimal(r["at_risk_balance_usd"]) for r in tables["03_tangible_assets_property"]), Decimal("0.00"))
    tot_jv_unsupported = sum((Decimal(r["adjustment_amount_usd"]) for r in tables["08_journal_voucher_adjustments"]), Decimal("0.00"))
    tot_distortions = sum((Decimal(r["quantified_amount_usd"]) for r in tables["06_off_balance_sheet_distortions"]), Decimal("0.00"))
    tot_ada_confirmed = sum(
        (Decimal(r["quantified_amount_usd"]) for r in tables["07_statutory_violations_oversight"] if "Antideficiency" in r["statute_or_directive"]),
        Decimal("0.00"),
    )

    opinion_counts: dict[str, int] = defaultdict(int)
    for r in tables["09_component_audit_opinions"]:
        opinion_counts[r["fy2026_opinion_status"]] += 1

    component_rows: list[dict[str, str]] = []
    for c in tables["09_component_audit_opinions"]:
        t = tas_by_id[c["tas_id"]]
        linked_mws = [m for m in tables["02_icfr_material_weaknesses"] if m["tas_id"] == c["tas_id"]]
        linked_assets = [a for a in tables["03_tangible_assets_property"] if a["tas_id"] == c["tas_id"]]
        linked_jvs = [j for j in tables["08_journal_voucher_adjustments"] if j["tas_id"] == c["tas_id"]]
        linked_dsts = [d for d in tables["06_off_balance_sheet_distortions"] if d["tas_id"] == c["tas_id"]]
        linked_caps = [p for p in tables["10_remediation_cap_milestones"] if p["component_opinion_id"] == c["component_opinion_id"]]
        component_rows.append(
            {
                "component_opinion_id": c["component_opinion_id"],
                "component_name": c["component_name"],
                "fy2026_opinion_status": c["fy2026_opinion_status"],
                "tas_id": c["tas_id"],
                "tas_symbol": f"{t['agency_identifier']}-{t['main_account_code']}-{t['sub_account_code']}",
                "budgetary_resources_usd": t["budgetary_resources_usd"],
                "obligated_amount_usd": t["obligated_amount_usd"],
                "fbwt_balance_usd": t["fbwt_balance_usd"],
                "linked_mw_count": str(len(linked_mws)),
                "total_asset_at_risk_usd": str(sum((Decimal(a["at_risk_balance_usd"]) for a in linked_assets), Decimal("0.00"))),
                "total_unsupported_jv_usd": str(sum((Decimal(j["adjustment_amount_usd"]) for j in linked_jvs), Decimal("0.00"))),
                "total_distortion_usd": str(sum((Decimal(d["quantified_amount_usd"]) for d in linked_dsts), Decimal("0.00"))),
                "active_cap_milestones": str(len(linked_caps)),
            }
        )

    return {
        "totals_usd": {
            "sum_table01_budgetary_resources_usd": str(tot_budgetary),
            "sum_table01_obligated_amount_usd": str(tot_obligated),
            "sum_table01_fbwt_balance_usd": str(tot_fbwt_reported),
            "sum_table03_tangible_assets_at_risk_usd": str(tot_asset_at_risk),
            "sum_table06_quantified_distortions_usd": str(tot_distortions),
            "sum_table07_ada_confirmed_violations_usd": str(tot_ada_confirmed),
            "sum_table08_unsupported_jv_adjustments_usd": str(tot_jv_unsupported),
        },
        "table_row_counts": {t: len(tables[t]) for t in TABLE_ORDER},
        "component_opinion_distribution": dict(sorted(opinion_counts.items())),
        "reconciled_component_matrix": component_rows,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Validate, verify DAG, and WORM-load 11-table DoW FY 2026 Audit.")
    parser.add_argument("--data-dir", default="data", help="Directory containing 01..11 CSV files")
    parser.add_argument("--sqlite-db", default="AUDITS_DB.sqlite", help="Output SQLite3 WORM database path")
    parser.add_argument("--sqlite-schema", default="dow_fy2026_audit_sqlite_schema.sql", help="SQLite3 DDL file")
    parser.add_argument("--pg-schema", default="dow_fy2026_audit_schema.sql", help="PostgreSQL DDL file")
    parser.add_argument("--pg-dsn", default=os.environ.get("DOW_AUDIT_PG_DSN", ""), help="Optional PostgreSQL DSN")
    parser.add_argument("--out-dir", default="reconciled_output", help="Directory for reconciled CSV/JSON exports")
    args = parser.parse_args()

    data_dir = Path(args.data_dir)
    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    tables, _, errors = load_and_validate_csvs(data_dir)
    if errors:
        print(json.dumps({"status": "VALIDATION_FAILED", "error_count": len(errors), "errors": errors}, indent=2), file=sys.stderr)
        return 1

    dag_ok, topo_order = verify_dag_acyclicity(tables["11_causal_accountability_graph"])
    if not dag_ok:
        print(json.dumps({"status": "DAG_CYCLE_DETECTED", "edges": len(tables["11_causal_accountability_graph"])}, indent=2), file=sys.stderr)
        return 2

    all_hashes = [r["row_sha256"] for t in TABLE_ORDER for r in tables[t]]
    manifest_sha256 = hashlib.sha256("\n".join(all_hashes).encode("utf-8")).hexdigest()

    sqlite_res = load_sqlite_worm(
        Path(args.sqlite_db), Path(args.sqlite_schema), tables, dag_ok, manifest_sha256
    )

    pg_res: dict[str, Any] = {"skipped": True, "reason": "No DOW_AUDIT_PG_DSN configured"}
    if args.pg_dsn:
        pg_res = load_postgres_worm(args.pg_dsn, Path(args.pg_schema), tables, dag_ok, manifest_sha256)

    recon = compute_exact_decimal_reconciliation(tables)

    recon_csv_path = out_dir / "vw_09_master_cross_table_reconciliation.csv"
    matrix = recon["reconciled_component_matrix"]
    with recon_csv_path.open("w", encoding="utf-8", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=list(matrix[0].keys()))
        writer.writeheader()
        writer.writerows(matrix)

    summary = {
        "status": "VERIFIED_PASS",
        "policy_id": "FLA-POL-2026-ZA01",
        "executed_utc": datetime.now(timezone.utc).isoformat(),
        "dag_verification": {
            "acyclic": dag_ok,
            "edge_count": len(tables["11_causal_accountability_graph"]),
            "topological_node_count": len(topo_order),
            "topological_order": topo_order,
        },
        "manifest_sha256": manifest_sha256,
        "sqlite_worm": {
            "db_path": sqlite_res["db_path"],
            "total_rows_loaded": sqlite_res["total_rows_loaded"],
            "worm_update_blocked": sqlite_res["worm_update_blocked"],
            "worm_delete_blocked": sqlite_res["worm_delete_blocked"],
            "view_row_count": len(sqlite_res["reconciliation_view_rows"]),
        },
        "postgres_worm": pg_res,
        "exact_decimal_reconciliation": recon["totals_usd"],
        "table_row_counts": recon["table_row_counts"],
        "component_opinion_distribution": recon["component_opinion_distribution"],
    }
    (out_dir / "reconciliation_summary.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(summary, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
