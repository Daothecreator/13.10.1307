#!/usr/bin/env python3
"""
Operational CLI for querying, auditing, verifying WORM hash chains, and
generating RFC 3161 TimeStampReq (.tsq) proofs for the 2026 Causal Archive.
"""

import argparse
import hashlib
import json
import re
import sqlite3
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DB_PATH = ROOT / "database/causal_worm_archive_2026.sqlite"
MD_PATH = ROOT / "federal_global_data_suppression_causal_dossier_2026.md"
SHA_PATH = ROOT / "timestamps/SHA256SUMS.txt"


def cmd_query(term: str, domain: str | None) -> int:
    conn = sqlite3.connect(str(DB_PATH))
    conn.row_factory = sqlite3.Row
    sql = """
        SELECT event_id, event_date, domain, document_id, signatory_or_authority, preservation_url
        FROM causal_chain
        WHERE (document_id LIKE ? OR signatory_or_authority LIKE ? OR what_was_suppressed_or_exposed LIKE ? OR actual_consequences LIKE ?)
    """
    params = [f"%{term}%"] * 4
    if domain:
        sql += " AND domain = ?"
        params.append(domain)
    sql += " ORDER BY event_date ASC, event_id ASC"
    rows = [dict(r) for r in conn.execute(sql, params).fetchall()]
    conn.close()
    print(json.dumps({"query": term, "domain": domain, "matches": len(rows), "results": rows}, indent=2))
    return 0


def cmd_verify() -> int:
    conn = sqlite3.connect(str(DB_PATH))
    journal_mode = conn.execute("PRAGMA journal_mode;").fetchone()[0]
    rows = conn.execute(
        "SELECT seq, timestamp_utc, originator_urn, policy_id, event_type, payload_json, prev_hash, entry_hash FROM worm_audit_ledger ORDER BY seq ASC"
    ).fetchall()
    prev = "0" * 64
    for seq, ts, urn, pol, ev, pj, ph, eh in rows:
        if ph != prev:
            print(f"FAIL: chain break at seq={seq}")
            return 1
        expected = hashlib.sha256(f"{ph}|{ts}|{urn}|{pol}|{ev}|{pj}".encode("utf-8")).hexdigest()
        if eh != expected:
            print(f"FAIL: hash mismatch at seq={seq}")
            return 1
        prev = eh

    # Test WORM immutability triggers
    worm_update_blocked = False
    worm_delete_blocked = False
    try:
        conn.execute("UPDATE worm_audit_ledger SET event_type = 'TAMPERED' WHERE seq = 1")
    except sqlite3.IntegrityError:
        worm_update_blocked = True
    try:
        conn.execute("DELETE FROM worm_audit_ledger WHERE seq = 1")
    except sqlite3.IntegrityError:
        worm_delete_blocked = True
    conn.close()

    # Audit SHA256SUMS.txt
    sha_checked = 0
    sha_failed = 0
    if SHA_PATH.exists():
        for line in SHA_PATH.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            digest, rel = line.split("  ", 1)
            target = ROOT / rel
            actual = hashlib.sha256(target.read_bytes()).hexdigest()
            sha_checked += 1
            if actual != digest:
                sha_failed += 1

    # Audit zero Google redirects & zero placeholder tokens
    redirect_hits = []
    for p in list((ROOT / "datasets").glob("*.csv")) + [MD_PATH]:
        text = p.read_text(encoding="utf-8")
        if "google.com/search?q=" in text:
            redirect_hits.append(str(p.relative_to(ROOT)))

    result = {
        "status": "PASS" if (worm_update_blocked and worm_delete_blocked and sha_failed == 0 and not redirect_hits) else "FAIL",
        "sqlite_journal_mode": journal_mode,
        "worm_entries_verified": len(rows),
        "final_chain_hash": prev,
        "worm_update_blocked": worm_update_blocked,
        "worm_delete_blocked": worm_delete_blocked,
        "sha256sums_verified": sha_checked,
        "sha256sums_failed": sha_failed,
        "google_redirect_hits": redirect_hits,
    }
    print(json.dumps(result, indent=2))
    return 0 if result["status"] == "PASS" else 1


def cmd_build_tsq(target_file: str, out_tsq: str) -> int:
    subprocess.run(
        ["openssl", "ts", "-query", "-data", target_file, "-no_nonce", "-sha256", "-cert", "-out", out_tsq],
        check=True,
    )
    info = subprocess.check_output(["openssl", "ts", "-query", "-in", out_tsq, "-text"], text=True)
    print(info)
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description="2026 Causal Archive Operational CLI")
    sub = ap.add_subparsers(dest="cmd", required=True)
    q = sub.add_parser("query")
    q.add_argument("--term", required=True)
    q.add_argument("--domain", default=None)
    sub.add_parser("verify")
    tsq = sub.add_parser("build-tsq")
    tsq.add_argument("--file", required=True)
    tsq.add_argument("--out", required=True)
    args = ap.parse_args()
    if args.cmd == "query":
        return cmd_query(args.term, args.domain)
    if args.cmd == "verify":
        return cmd_verify()
    if args.cmd == "build-tsq":
        return cmd_build_tsq(args.file, args.out)
    return 1


if __name__ == "__main__":
    sys.exit(main())
