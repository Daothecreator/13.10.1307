.PHONY: all extract build validate clean

PYTHON := python3
RAW_DIR := dow_fy2026_raw_sources
STAGING_DIR := dow_fy2026_parsed_staging
DATA_DIR := data
OUT_DIR := reconciled_output
SQLITE_DB := AUDITS_DB.sqlite

all: extract build validate

extract:
	$(PYTHON) extract_dow_fy2026_sources.py --raw-dir $(RAW_DIR) --out-dir $(STAGING_DIR)

build:
	$(PYTHON) build_11_tables_from_primary_sources.py

validate:
	$(PYTHON) load_and_audit_11_tables.py \
		--data-dir $(DATA_DIR) \
		--sqlite-db $(SQLITE_DB) \
		--sqlite-schema dow_fy2026_audit_sqlite_schema.sql \
		--pg-schema dow_fy2026_audit_schema.sql \
		--out-dir $(OUT_DIR)

clean:
	rm -rf $(STAGING_DIR) $(OUT_DIR) $(SQLITE_DB) $(SQLITE_DB)-wal $(SQLITE_DB)-shm
