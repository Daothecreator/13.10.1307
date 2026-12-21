#!/usr/bin/env bash
set -euo pipefail

# Multi-Channel Global Public Indexing Script for Daothecreator/VAKNAINSTARVERTHALOK
# Run from an internet-connected machine after copying CITATION.cff, codemeta.json,
# .zenodo.json, schema_software_source_code.jsonld, ro-crate-metadata.json, llms.txt,
# and INDEX_MANIFEST.json into the repository root and pushing to GitHub.

REPO_URL="https://github.com/Daothecreator/VAKNAINSTARVERTHALOK"

echo "=== 1. Trigger Software Heritage (SWH) Save Code Now Archival ==="
curl -sS -X POST "https://archive.softwareheritage.org/api/1/origin/save/git/url/${REPO_URL}/" | tee swh_save_response.json
echo ""

echo "=== 2. Trigger Internet Archive Wayback Machine (SPN2) Snapshot ==="
curl -sS -X POST "https://web.archive.org/save/${REPO_URL}" -H "Accept: application/json" | head -c 500
echo ""

echo "=== 3. Verify GitHub Topics & Release for Zenodo DOI Auto-Minting ==="
echo "Ensure GitHub-Zenodo webhook is enabled at https://zenodo.org/account/settings/github/"
echo "Then create a GitHub Release tag (e.g. v2.0.0-424242-HPC) to mint a DataCite DOI automatically:"
echo "  gh release create v2.0.0-424242-HPC --title 'VAKNAINSTARVERTHALOK v2.0.0-424242-HPC' --notes-file VAKNAINSTARVERTHALOK_Evidence_Based_System_Investigation_2026.md"
echo "  gh repo edit Daothecreator/VAKNAINSTARVERTHALOK --add-topic formal-verification,worm-ledger,geospatial-dggs,forensic-verification,post-quantum-cryptography,w3c-did,hpc-orchestration,causal-inference"

echo "=== 4. Additional Open Science & AI Discovery Registries ==="
echo "- OpenAIRE / EOSC: Automatically harvested from Zenodo DOI + codemeta.json"
echo "- ORCID (0009-0001-2102-3821): Link minted Zenodo DOI via DataCite Search & Link"
echo "- Wikidata: Create Software item referencing GitHub URL, SWHID, and Zenodo DOI"
echo "- Hugging Face Datasets / Spaces: Mirror substrates/corpora/ + llms.txt"
echo "- Google Search / Dataset Search: Enable GitHub Pages hosting schema_software_source_code.jsonld + llms.txt"
