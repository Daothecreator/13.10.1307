#!/usr/bin/env python3
import hashlib, json, os, re, sqlite3, sys
from datetime import datetime, timezone

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FORBIDDEN = [re.compile(r"\bTODO\b"), re.compile(r"\bFIXME\b"), re.compile(r"\bTBD\b"), re.compile(r"\bN/A\b")]

def sha256_file(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for c in iter(lambda: f.read(65536), b""):
            h.update(c)
    return h.hexdigest()

def main():
    checks, failed = [], False
    def rec(name, ok, detail):
        nonlocal failed
        if not ok:
            failed = True
        checks.append({"check": name, "passed": ok, "detail": detail})

    with open(os.path.join(BASE, "MANIFEST_SHA256.json"), "r", encoding="utf-8") as f:
        man = json.load(f)
    mism = [r for r, e in man["files"].items() if sha256_file(os.path.join(BASE, r)) != e["sha256"]]
    rec("manifest_sha256", len(mism) == 0, f"Verified {len(man['files'])} files; mismatches={len(mism)}")

    conn = sqlite3.connect(os.path.join(BASE, "database/causal_dossier_1504_worm.sqlite3"))
    cur = conn.cursor()
    cnt = cur.execute("SELECT COUNT(*) FROM dossier_entities_1504").fetchone()[0]
    rec("sqlite_1504_entities", cnt == 1504, f"dossier_entities_1504={cnt}/1504")

    trigs = []
    for stmt in [
        "UPDATE linear_event_journal SET event_type='X' WHERE seq_id=1",
        "DELETE FROM linear_event_journal WHERE seq_id=1",
        "UPDATE security_audit_worm_log SET action='X' WHERE audit_id=1",
        "DELETE FROM security_audit_worm_log WHERE audit_id=1",
    ]:
        try:
            cur.execute(stmt)
            trigs.append(False)
        except sqlite3.DatabaseError as e:
            trigs.append("SQLSTATE 55000" in str(e))
    conn.rollback()
    conn.close()
    rec("worm_sqlstate_55000", all(trigs) and len(trigs) == 4, f"4/4 blocked={all(trigs)}")

    with open(os.path.join(BASE, "reports/sovereign_full_causal_dossier_1504_entities_2026.md"), "r", encoding="utf-8") as f:
        md = f.read()
    cyr = len(re.findall(r"[А-Яа-яЁё]", md))
    rec("english_purity", cyr == 0, f"Cyrillic chars={cyr}")

    ph_hits = [p.pattern for p in FORBIDDEN if p.search(md)]
    rec("zero_placeholder_and_na_gate", len(ph_hits) == 0, f"Hits={ph_hits}")

    ent_ids_in_md = len(re.findall(r"`ENT-\d{4}`", md))
    rec("markdown_1504_entity_parity", ent_ids_in_md == 1504, f"Indexed ENT tags in MD={ent_ids_in_md}/1504")

    out = {
        "verified_at": datetime.now(timezone.utc).isoformat(),
        "overall_status": "PASS" if not failed else "FAIL",
        "checks_passed": sum(1 for c in checks if c["passed"]),
        "checks_total": len(checks),
        "checks": checks,
    }
    with open(os.path.join(BASE, "verification_receipt.json"), "w", encoding="utf-8") as f:
        json.dump(out, f, indent=2)
    print(json.dumps(out, indent=2))
    sys.exit(0 if not failed else 1)

if __name__ == "__main__":
    main()
