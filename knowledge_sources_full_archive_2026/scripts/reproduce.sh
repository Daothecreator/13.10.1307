#!/usr/bin/env sh
set -eu

echo "=== 1. Verifying Local Archive Integrity (SHA-256) ==="
sha256sum -c SHA256SUMS.txt

echo "=== 2. Running Programmatic SQLite, CSV, JSON & WORM Trigger Verification ==="
python3 scripts/verify_archive.py

echo "=== 3. Sample Provenance Lineage Queries ==="
grep -i 'Garampi' data/lineage.csv || true
grep -i 'Terris' data/lineage.csv || true

echo "=== 4. Optional Live Primary Scientific File Verification (BSRN PAY.tab & CERN CMS.json) ==="
echo "Run with --fetch-live to download and verify live upstream PANGAEA.992975 and CERN 1002 files:"
if [ "${1:-}" = "--fetch-live" ]; then
  curl -fsSL 'https://doi.pangaea.de/10.1594/PANGAEA.992975?format=textfile' -o PAY.tab
  curl -fsSL 'https://opendata.cern.ch/record/1002/files/Cert_190456-208686_8TeV_22Jan2013ReReco_Collisions12_JSON.txt' -o CMS.json
  printf '4fc667ba009a2c17f78fba21a75d4219d143d0f5a2e3ab5a40067025251166fe  PAY.tab
04edd6088eddc56cdaf3de335af636f988ec1e177512dd60312dcf55453719cc  CMS.json
' | sha256sum -c -
fi
