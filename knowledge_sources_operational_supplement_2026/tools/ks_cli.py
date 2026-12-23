#!/usr/bin/env python3
"""
ks_cli.py — Production CLI for querying, inspecting, exporting, and graph-tracing
the 1,369-item Knowledge Sources SQLite3 database and 1:1 Operational Matrix.
Pure Python 3 standard library (zero external dependencies).
"""

import argparse
import csv
import json
import sqlite3
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def find_db(explicit_db: str | None) -> Path:
    if explicit_db:
        p = Path(explicit_db)
        if not p.exists():
            sys.exit(f"Database not found: {p}")
        return p
    candidates = [
        ROOT / "database/knowledge_sources.sqlite",
        ROOT.parent / "database/knowledge_sources.sqlite",
        Path("database/knowledge_sources.sqlite"),
    ]
    for c in candidates:
        if c.exists():
            return c
    sys.exit("SQLite database not found. Pass --db /path/to/knowledge_sources.sqlite")


def load_op_matrix() -> dict[str, dict]:
    p = ROOT / "specs/item_operational_matrix.json"
    if not p.exists():
        return {}
    data = json.loads(p.read_text(encoding="utf-8"))
    return {row["item_id"]: row for row in data.get("items", [])}


def cmd_search(args):
    conn = sqlite3.connect(str(find_db(args.db)))
    conn.row_factory = sqlite3.Row
    cur = conn.cursor()
    sql = """
        SELECT i.item_id, i.section_code, i.subsection_code, i.entity_name,
               i.version_status_2026, i.primary_source_uri,
               snippet(items_fts, 3, '[', ']', '...', 18) AS match_snippet
        FROM items_fts
        JOIN items i ON i.global_seq = items_fts.rowid
        WHERE items_fts MATCH ?
    """
    params = [args.query]
    if args.section:
        sql += " AND i.section_code = ?"
        params.append(args.section)
    if args.subsection:
        sql += " AND i.subsection_code = ?"
        params.append(args.subsection)
    sql += " ORDER BY rank LIMIT ?"
    params.append(args.limit)

    rows = [dict(r) for r in cur.execute(sql, params).fetchall()]
    conn.close()

    if args.format == "json":
        print(json.dumps(rows, indent=2, ensure_ascii=False))
    elif args.format == "csv":
        if rows:
            w = csv.DictWriter(sys.stdout, fieldnames=list(rows[0].keys()))
            w.writeheader()
            w.writerows(rows)
    else:
        for r in rows:
            print(f"{r['item_id']} [{r['subsection_code']}] {r['entity_name']}")
            print(f"  Status:  {r['version_status_2026']}")
            print(f"  Snippet: {r['match_snippet']}")
            print(f"  URI:     {r['primary_source_uri']}")
        print(f"\nTotal matches returned: {len(rows)}")


def cmd_inspect(args):
    conn = sqlite3.connect(str(find_db(args.db)))
    conn.row_factory = sqlite3.Row
    row = conn.execute("SELECT * FROM items WHERE item_id = ?", (args.item_id,)).fetchone()
    conn.close()
    if not row:
        sys.exit(f"Item not found: {args.item_id}")
    rec = dict(row)
    op = load_op_matrix().get(args.item_id)
    if op:
        rec["operational_binding"] = op
    print(json.dumps(rec, indent=2, ensure_ascii=False))


def cmd_lineage(args):
    conn = sqlite3.connect(str(find_db(args.db)))
    conn.row_factory = sqlite3.Row
    sql = "SELECT * FROM provenance_lineage WHERE 1=1"
    params = []
    if args.jurisdiction:
        sql += " AND UPPER(jurisdiction) LIKE ?"
        params.append(f"%{args.jurisdiction.upper()}%")
    if args.actor:
        sql += " AND (LOWER(subject_actor) LIKE ? OR LOWER(object_source) LIKE ?)"
        params.extend([f"%{args.actor.lower()}%", f"%{args.actor.lower()}%"])
    rows = [dict(r) for r in conn.execute(sql, params).fetchall()]
    conn.close()

    if args.export == "dot":
        print("digraph ProvenanceLineage {")
        print('  rankdir=LR; node [shape=box, fontname="Helvetica", fontsize=10];')
        for r in rows:
            s = r["subject_actor"].replace('"', '\\"')
            o = r["object_source"].replace('"', '\\"')
            lbl = r["lineage_id"]
            print(f'  "{s}" -> "{o}" [label="{lbl}"];')
        print("}")
    elif args.export == "csv":
        if rows:
            w = csv.DictWriter(sys.stdout, fieldnames=list(rows[0].keys()))
            w.writeheader()
            w.writerows(rows)
    else:
        print(json.dumps(rows, indent=2, ensure_ascii=False))


def cmd_stats(args):
    conn = sqlite3.connect(str(find_db(args.db)))
    rows = conn.execute("SELECT * FROM v_section_summary;").fetchall()
    total = conn.execute("SELECT COUNT(*) FROM items;").fetchone()[0]
    conn.close()
    for sc, title, cnt, subs, uris in rows:
        print(f"{sc:>4} | {cnt:>4} items | {subs:>2} subsections | {uris:>3} URIs | {title}")
    print(f"TOTAL: {total} items")


def cmd_op_lookup(args):
    op_map = load_op_matrix()
    if args.item_id:
        rec = op_map.get(args.item_id)
        if not rec:
            sys.exit(f"Operational binding not found: {args.item_id}")
        print(json.dumps(rec, indent=2, ensure_ascii=False))
    else:
        matches = [
            v for v in op_map.values()
            if (not args.section or v["section_code"] == args.section)
            and (not args.subsystem or args.subsystem.lower() in v["execution_module"].lower())
        ]
        print(json.dumps(matches[:args.limit], indent=2, ensure_ascii=False))


def main():
    p = argparse.ArgumentParser(description="Knowledge Sources Operational CLI (2026)")
    p.add_argument("--db", help="Path to knowledge_sources.sqlite")
    sub = p.add_subparsers(dest="cmd", required=True)

    s = sub.add_parser("search", help="Full-text FTS5 search across 1,369 items")
    s.add_argument("query", help="FTS5 query string (e.g. 'INTERLIS OR REFPROP')")
    s.add_argument("--section", help="Filter by Roman section code (I..XI)")
    s.add_argument("--subsection", help="Filter by subsection code (e.g. II.5)")
    s.add_argument("--limit", type=int, default=20)
    s.add_argument("--format", choices=("table", "json", "csv"), default="table")
    s.set_defaults(func=cmd_search)

    ins = sub.add_parser("inspect", help="Inspect full technical + operational record by item_id")
    ins.add_argument("item_id", help="e.g. KS-09-02-001")
    ins.set_defaults(func=cmd_inspect)

    lin = sub.add_parser("lineage", help="Query provenance lineage graph (Sections IX-X)")
    lin.add_argument("--jurisdiction", help="Filter by jurisdiction (e.g. CH-GR, VA, LI, AT)")
    lin.add_argument("--actor", help="Substring match on actor/source (e.g. Garampi, Terris)")
    lin.add_argument("--export", choices=("json", "dot", "csv"), default="json")
    lin.set_defaults(func=cmd_lineage)

    st = sub.add_parser("stats", help="Print section summary from SQLite v_section_summary")
    st.set_defaults(func=cmd_stats)

    op = sub.add_parser("op", help="Inspect 1:1 operational bindings without needing SQLite")
    op.add_argument("--item-id", help="Exact item ID (e.g. KS-01-03-031)")
    op.add_argument("--section", help="Filter by section code")
    op.add_argument("--subsystem", help="Filter by execution module substring")
    op.add_argument("--limit", type=int, default=25)
    op.set_defaults(func=cmd_op_lookup)

    args = p.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
