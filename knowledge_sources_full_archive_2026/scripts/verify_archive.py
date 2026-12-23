#!/usr/bin/env python3
import csv, json, re, sqlite3, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

# 1. CSV check
with open(ROOT / "data/knowledge_sources_full.csv", "r", encoding="utf-8") as f:
    csv_rows = list(csv.DictReader(f))
assert len(csv_rows) == 1369, f"CSV row count mismatch: {len(csv_rows)}"

# 2. JSON check
with open(ROOT / "data/knowledge_sources_full.json", "r", encoding="utf-8") as f:
    jdata = json.load(f)
assert jdata["total_items"] == 1369 and len(jdata["items"]) == 1369

# 3. Forbidden placeholder scan across CSV & Markdown books
for p in list((ROOT / "data").glob("*.csv")) + list((ROOT / "master_compendium").glob("*.md")):
    txt = p.read_text(encoding="utf-8")
    for bad in ("N/A", "TBD", "TODO", "FIXME"):
        assert not re.search(r'\b' + re.escape(bad) + r'\b', txt), f"Forbidden token {bad} found in {p.name}"

# 4. SQLite integrity, FTS5 search, and WORM immutability trigger proof
conn = sqlite3.connect(str(ROOT / "database/knowledge_sources.sqlite"))
cur = conn.cursor()
assert cur.execute("PRAGMA integrity_check;").fetchone()[0] == "ok"
assert cur.execute("SELECT COUNT(*) FROM items;").fetchone()[0] == 1369
fts_hits = cur.execute("SELECT COUNT(*) FROM items_fts WHERE items_fts MATCH 'INTERLIS OR REFPROP OR Garampi';").fetchone()[0]
assert fts_hits >= 5, f"FTS5 search unexpectedly low: {fts_hits}"

# Verify WORM trigger blocks UPDATE and DELETE
worm_blocked_update = False
try:
    cur.execute("UPDATE worm_audit_log SET action = 'TAMPERED' WHERE seq = 1;")
except sqlite3.IntegrityError as e:
    worm_blocked_update = "WORM_VIOLATION" in str(e)
assert worm_blocked_update, "WORM UPDATE trigger failed to block mutation!"

worm_blocked_delete = False
try:
    cur.execute("DELETE FROM worm_audit_log WHERE seq = 1;")
except sqlite3.IntegrityError as e:
    worm_blocked_delete = "WORM_VIOLATION" in str(e)
assert worm_blocked_delete, "WORM DELETE trigger failed to block deletion!"
# 5. Assert zero Google redirect wrapper URLs anywhere in archive data or markdown
for p in list((ROOT / "data").glob("*")) + list((ROOT / "master_compendium").glob("*.md")):
    txt = p.read_text(encoding="utf-8")
    assert "google.com/search?q=" not in txt, f"Google search redirect URL found in {p.name}"

summary_rows = cur.execute("SELECT section_code, section_title, verified_items, subsections, distinct_uris FROM v_section_summary;").fetchall()
conn.close()

print(f"VERIFICATION PASSED: 1369/1369 items | FTS5 hits={fts_hits} | WORM triggers=ENFORCED | 0 placeholders | 0 redirect URLs")
for sc, st, cnt, subs, uris in summary_rows:
    print(f"  {sc:>4} | {cnt:>4} items | {subs:>2} subsections | {uris:>3} URIs | {st}")
