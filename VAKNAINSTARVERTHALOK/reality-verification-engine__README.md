# Reality Verification Engine (`BiCA-ABSOLUTE v3.2`)

**Governance & Identity Anchor:** `FLA-POL-2026-ZA01` · Protocol ID `a8f3c9d2e1b40571`  
**Author / Developer:** Davyd Kochuhur (Zero Azimuth) · `raresoundbox@gmail.com`  
**Execution Invariant:** Zero Simulation · Zero Random/Mock Generation · 100% Real Protocol Execution · Deterministic Verifiable Evidence Archive Output

## Integrated Subsystems

1. **7-Domain Global Primary Archive, SIGINT Facility & Scientific Repository Catalog (`data/global_archive_catalog.json` & `ingest/registries/global_archives_connector.py`)**:
   - **136 indexed repositories & facilities** across all 7 institutional domains (**130 geolocated installations**, **214 DGGS-indexed WGS84 coordinate anchors** with native Uber `H3 res15/res9`, Google `S2`, 1m `MGRS`, and 11-char `Plus Code`).
   - **Strict Runtime Boundary Honesty**: Sovereign air-gapped networks (`NSANet`/`JWICS`/`STRAP`/`Pine Gap`/`Utah Data Center`/`Cheyenne Mountain`/`K20`/`Trementina`) emit `BOUNDARY_AIR_GAPPED_OR_PHYSICAL` with zero network probing or simulation; credentialed APIs emit `AUTH_REQUIRED`; public REST/OData/OGC/Entrez/SDMX/Blockchain endpoints execute live HTTP captures with X.509 certificate pinning.
2. **Sovereign 7-Fabric HPC Dispatch, Palantir Foundry/AIP OSv2 & ZAFLA Liability Gate (`hpc/`)**:
   - Deterministic batch templates across **Sferical One / Gefion / BerzeLiUs (`DGX GB300`)**, **Isambard-AI (`GH200`)**, **LUMI (`MI250X`)**, **JUPITER (`GH200 psslurm`)**, **El Capitan (`MI300A Flux + Rabbit`)**, **Frontier (`MI250X Slurm + Orion`)**, and **Aurora (`PVC 1550 PBS + DAOS`)**.
   - **Palantir Foundry / AIP OSv2 Ontology** (`hpc/generated/foundry_aip/foundry_osv2_ontology.json`) & **ZAFLA Full-Liability SQLite3 WORM Gate** (`hpc/zafla_liability_gate.py`).
3. **Dual Deployment Modes**:
   - **Mode A (Zero External Dependencies)**: `python3 -I reality_terminal.py --host 127.0.0.1 --port 8080` (pure Python 3 stdlib).
   - **Mode B (Full Production Lakehouse & Kernel Stack)**: `pip install -r requirements.txt && make build-bpf && docker compose up -d --build` (`h3`, `s2sphere`, `duckdb`, `pyarrow`, `argon2-cffi`, `cryptography`, PostgreSQL 16 WORM, ClickHouse `MergeTree` telemetry).

## Automated Verification
```bash
python3 tests/test_suite.py
python3 -I tests/test_suite.py
```

