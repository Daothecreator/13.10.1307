# Reality Verification Engine (`BiCA-ABSOLUTE v3.2`)

**Governance & Identity Anchor:** `FLA-POL-2026-ZA01` · Protocol ID `a8f3c9d2e1b40571`  
**Author / Developer:** Davyd Kochuhur (Zero Azimuth) · `raresoundbox@gmail.com`  
**Execution Invariant:** Zero Simulation · Zero Random/Mock Generation · 100% Real Protocol Execution · Deterministic Verifiable Evidence Archive Output

## Dual Deployment Modes

### Mode A: Standalone Local Node (Zero External Dependencies)
```bash
python3 reality_terminal.py --host 127.0.0.1 --port 8080
```
Runs on pure Python 3.11+ standard library (`http.server`, `sqlite3`, `urllib`, `hashlib`, `zipfile`, `json`) with deterministic pure-Python DGGS (`H3`/`S2`/`MGRS`/`OLC`), SQLite3 bitemporal WORM Merkle ledger, RFC 8032 Ed25519 + NIST FIPS 205 SPHINCS+-SHA3-256 Dual-Signature sealing, Symmetric Access Receipts (`00_symmetric_access_receipt.json`), and downloadable `.zip` + `.tar.gz` Evidence Archives with embedded zero-dependency `verify_archive.py`.

### Mode B: Full Production Lakehouse & Kernel Stack
```bash
pip install -r requirements.txt
make build-bpf
docker compose up -d --build
```
Activates native `h3`, `s2sphere`, `duckdb`, `pyarrow`, `argon2-cffi`, `cryptography`, PostgreSQL 16 bitemporal WORM, ClickHouse streaming telemetry (`storage/clickhouse_telemetry.sql`), and CO-RE eBPF/LSM/XDP bytecode builds (`edge/bpf/*.bpf.c`).

## Automated Acceptance Verification
```bash
python3 -m unittest tests/test_suite.py -v
```
