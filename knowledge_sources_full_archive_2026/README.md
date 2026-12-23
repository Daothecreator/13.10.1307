# Knowledge Sources Full Technical & Practical Data Archive (2026)

**Compiled:** 2026-12-23  
**Coverage:** 1,369 / 1,369 items (100% 1:1 parity across all 11 sections and 49 subsections)  
**Fields per Item:** 16 structured technical, architectural, regulatory, verification, and operational attributes

## Archive Directory Structure

- `master_compendium/` — 11 deep 8-column English Markdown specification books (`01_information_access.md` through `11_verified_measurements_checksums_commands_filters_artifacts.md`) + `00_MASTER_INDEX.md` + full unified `knowledge_sources_master_specification.md`.
- `data/knowledge_sources_full.csv` — Complete 1,369 × 16 RFC 4180 UTF-8 tabular dataset.
- `data/knowledge_sources_full.tsv` — Complete 1,369 × 16 tab-separated dataset.
- `data/knowledge_sources_full.json` — Complete structured JSON export.
- `data/knowledge_sources_full.jsonl` — Streaming NDJSON export (1 record per line).
- `data/lineage.csv` — 78 structured archival, cadastral, scientific, and Davos provenance edges (queryable via `grep -i 'Garampi' data/lineage.csv` and `grep -i 'Terris' data/lineage.csv`).
- `data/sources.csv` — 302 deduplicated primary-source endpoints, protocols, and access scopes.
- `database/knowledge_sources.sqlite` — Self-contained SQLite3 database with normalized tables (`domains`, `items`, `provenance_lineage`, `primary_sources`, `worm_audit_log`), **FTS5 full-text search**, `v_section_summary` view, and **append-only WORM immutability triggers**.
- `scripts/verify_archive.py` — Automated programmatic integrity, FTS5, placeholder, and WORM trigger verification suite.
- `scripts/reproduce.sh` — Single-command reproducible verification script (`sh scripts/reproduce.sh` or `sh scripts/reproduce.sh --fetch-live`).
- `SHA256SUMS.txt` & `MANIFEST.json` — Complete FIPS 180-4 SHA-256 cryptographic manifest covering every file in the archive.

## Quick Verification

```sh
sh scripts/reproduce.sh
python3 scripts/verify_archive.py
```
