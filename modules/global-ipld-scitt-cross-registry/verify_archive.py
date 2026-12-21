#!/usr/bin/env python3
"""Independent cryptographic, WORM-immutability, 100% English purity, and zero-placeholder verifier."""
import hashlib
import json
import os
import re
import sqlite3
import sys
import xml.etree.ElementTree as ET
from datetime import datetime, timezone

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FORBIDDEN_PATTERNS = [
    re.compile(r"\bTODO\b"),
    re.compile(r"\bFIXME\b"),
    re.compile(r"\bTBD\b"),
    re.compile(r"\[Insert\s+[^\]]+\]", re.IGNORECASE),
]


def sha256_file(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def sha256_bytes(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def main():
    checks = []
    failed = False

    def record(name: str, passed: bool, detail: str):
        nonlocal failed
        if not passed:
            failed = True
        checks.append({"check": name, "passed": passed, "detail": detail})

    # 1. Verify MANIFEST_SHA256.json
    with open(os.path.join(BASE, "MANIFEST_SHA256.json"), "r", encoding="utf-8") as f:
        manifest = json.load(f)
    mismatches = []
    for rel, expected in manifest["files"].items():
        fp = os.path.join(BASE, rel)
        if not os.path.exists(fp) or sha256_file(fp) != expected["sha256"]:
            mismatches.append(rel)
    record("manifest_sha256_integrity", len(mismatches) == 0, f"Verified {len(manifest['files'])} files; mismatches={len(mismatches)}")

    # 2. Verify SQLite3 WAL/WORM DB completeness, hash chains & triggers
    conn = sqlite3.connect(os.path.join(BASE, "database/archive_worm.sqlite3"))
    cur = conn.cursor()
    ver_cnt = cur.execute("SELECT COUNT(*) FROM verified_english_records").fetchone()[0]
    raw_cnt = cur.execute("SELECT COUNT(*) FROM raw_extracted_rows").fetchone()[0]
    url_cnt = cur.execute("SELECT COUNT(*) FROM urls_registry").fetchone()[0]
    id_cnt = cur.execute("SELECT COUNT(*) FROM identifiers_registry").fetchone()[0]
    disc_cnt = cur.execute("SELECT COUNT(*) FROM discrepancies_2026").fetchone()[0]
    edge_cnt = cur.execute("SELECT COUNT(*) FROM causal_edges").fetchone()[0]
    record("sqlite_100pct_completeness", ver_cnt == 383 and raw_cnt == 406 and url_cnt >= 1000,
           f"verified_english={ver_cnt}/383, raw_rows={raw_cnt}/406, urls={url_cnt}, identifiers={id_cnt}, discrepancies={disc_cnt}, edges={edge_cnt}")

    # Verify English language purity (0 Cyrillic in verified_english_records and master dossier)
    with open(os.path.join(BASE, "data/verified_english_complete_383.json"), "r", encoding="utf-8") as f:
        ver_text = f.read()
    with open(os.path.join(BASE, "reports/master_complete_english_dossier_2026.md"), "r", encoding="utf-8") as f:
        md_text = f.read()
    cyr_json = len(re.findall(r"[А-Яа-яЁё]", ver_text))
    cyr_md = len(re.findall(r"[А-Яа-яЁё]", md_text))
    record("english_language_purity", cyr_json == 0 and cyr_md == 0, f"Cyrillic chars in verified JSON={cyr_json}, Master Dossier={cyr_md}")

    # Verify hash chains
    prev = "0" * 64
    ev_rows = cur.execute("SELECT event_ts, event_type, originator, payload_json, prev_hash, event_hash FROM linear_event_journal ORDER BY seq_id").fetchall()
    ev_ok = len(ev_rows) > 0
    for ts, etype, orig, pjson, ph, eh in ev_rows:
        calc = sha256_bytes(f"{prev}|{ts}|{etype}|{orig}|{pjson}".encode("utf-8"))
        if ph != prev or eh != calc:
            ev_ok = False
            break
        prev = eh
    record("worm_linear_event_journal_chain", ev_ok, f"Verified {len(ev_rows)} chained events; head={prev[:16]}...")

    prev_a = "0" * 64
    au_rows = cur.execute("SELECT audit_ts, policy_id, originator, action, digest_sha256, prev_hash, chain_hash FROM security_audit_worm_log ORDER BY audit_id").fetchall()
    au_ok = len(au_rows) > 0
    for ts, pol, orig, act, dig, ph, ch in au_rows:
        calc = sha256_bytes(f"{prev_a}|{ts}|{pol}|{orig}|{act}|{dig}".encode("utf-8"))
        if ph != prev_a or ch != calc:
            au_ok = False
            break
        prev_a = ch
    record("worm_security_audit_chain", au_ok, f"Verified {len(au_rows)} chained audit records; head={prev_a[:16]}...")

    # Test WORM SQLSTATE 55000 triggers
    trigger_tests = []
    for stmt in [
        "UPDATE linear_event_journal SET event_type='TAMPER' WHERE seq_id=1",
        "DELETE FROM linear_event_journal WHERE seq_id=1",
        "UPDATE security_audit_worm_log SET action='TAMPER' WHERE audit_id=1",
        "DELETE FROM security_audit_worm_log WHERE audit_id=1",
    ]:
        try:
            cur.execute(stmt)
            trigger_tests.append(False)
        except sqlite3.DatabaseError as exc:
            trigger_tests.append("SQLSTATE 55000" in str(exc))
    conn.rollback()
    conn.close()
    record("worm_sqlstate_55000_triggers", all(trigger_tests) and len(trigger_tests) == 4, f"4/4 tamper ops blocked={all(trigger_tests)}")

    # GraphML XML check
    tree = ET.parse(os.path.join(BASE, "data/causal_knowledge_graph.graphml"))
    record("graphml_xml_validity", tree.getroot().tag.endswith("graphml"), f"Root={tree.getroot().tag}")

    # Zero placeholder gate
    hits = []
    for root_dir, _, files in os.walk(BASE):
        for fn in files:
            if fn in ("verify_archive.py", "verification_receipt.json", "archive_worm.sqlite3", "raw_extracted_406.json"):
                continue
            if not fn.endswith((".json", ".csv", ".md", ".sql", ".graphml")):
                continue
            with open(os.path.join(root_dir, fn), "r", encoding="utf-8", errors="ignore") as f:
                c = f.read()
            for pat in FORBIDDEN_PATTERNS:
                if pat.search(c):
                    hits.append(f"{fn}:{pat.pattern}")
    record("zero_placeholder_gate", len(hits) == 0, f"Forbidden placeholder hits={len(hits)}")

    receipt = {
        "verified_at": datetime.now(timezone.utc).isoformat(),
        "overall_status": "PASS" if not failed else "FAIL",
        "checks_passed": sum(1 for c in checks if c["passed"]),
        "checks_total": len(checks),
        "checks": checks,
    }
    with open(os.path.join(BASE, "verification_receipt.json"), "w", encoding="utf-8") as f:
        json.dump(receipt, f, indent=2)

    print(json.dumps(receipt, indent=2))
    sys.exit(0 if not failed else 1)


if __name__ == "__main__":
    main()
