# Sovereign Institutional Archive — Complete 100% English Primary-Source Edition (2026)

- **Originator:** `urn:orcon:originator:zero-azimuth-davyd-kochuhur` (Davyd Kochuhur / Zero Azimuth)
- **Policy Protocol:** `FLA-POL-2026-ZA01`
- **Build Timestamp:** `2026-12-18T20:25:00-08:00`

## Exhaustive Coverage (Zero Selective Sampling)

- **383 / 383** consolidated records (covering all **406** raw table rows across `real1.pdf`–`real5.pdf`, 110 pages) translated into formal English and individually verified against live December 2026 primary institutional, government, legal, corporate, and academic sources.
- **231** verified 2026 updates, leadership shifts, statutory/judicial milestones, and bibliographic/OCR corrections logged relative to the source PDFs.
- **453** unique verified official identifiers (DOIs, arXiv IDs, CIKs, CUSIPs, U.S.C., CFR, EU Regulations, ISO/RFC standards, Public Laws, Court Dockets).
- **1081** unique primary-source URLs (613 embedded PDF links + live-verified 2026 official URLs).

## Archive Layout

- `database/archive_worm.sqlite3` — SQLite3 WAL/WORM database with `SQLSTATE 55000` immutability triggers and SHA-256 hash-chained `linear_event_journal` & `security_audit_worm_log`.
- `database/schema.sql` — Reproducible SQL DDL.
- `data/verified_english_complete_383.json` & `.csv` — All 383/383 verified English records.
- `data/raw_extracted_406.json` — Lossless raw extraction of all 406 source PDF rows.
- `data/urls_registry_complete.json` & `.csv` — All 1081 deduplicated URLs.
- `data/identifiers_registry_complete.json` & `.csv` — All 453 verified identifiers.
- `data/discrepancies_2026_complete.json` & `.csv` — All 231 discrepancies & 2026 updates.
- `data/causal_knowledge_graph.json` & `.graphml` — Directed causal/institutional graph (416 nodes, 727 edges).
- `reports/master_complete_english_dossier_2026.md` — Complete English dossier with every single one of the 383 records.
- `scripts/verify_archive.py` — Independent cryptographic, WORM-immutability, language-purity, and zero-placeholder verifier.
- `MANIFEST_SHA256.json` & `verification_receipt.json` — Content-addressed manifest and executed verification receipt.
