# Global IPLD/SCITT Cross-Registry Graph Indexer & Automated Cross-Modal Discrepancy Solver

**Governance & Originator Anchor:** `FLA-POL-2026-ZA01` · Genesis Protocol ID `a8f3c9d2e1b40571` · `urn:orcon:originator:zero-azimuth-davyd-kochuhur`

## Architectural Stack

1. **Content-Addressed Cross-Registry Causal Fabric (`fabric/`)**
   - **IPLD Deterministic DAG-CBOR (`0x71`) & Multiformats CIDv1 (`fabric/ipld_dag_cbor.py`)**: Strict RFC 8949 canonical encoding, CBOR Tag 42 (`0xd8 0x2a`) binary CID links, `sha2-256` (`0x12`) and `blake3` (`0x1e`) multihashes, and RFC 8785 Canonical JSON (JCS).
   - **IETF RFC 9162 Merkle Transparency Log & IETF PLANTS MTC (`fabric/rfc9162_merkle.py`)**: Exact `MTH`, `PATH` inclusion proofs, `SUBPROOF` append-only consistency proofs, compact `draft-ietf-plants-merkle-tree-certs-06` issuance, and index-range capability revocation.
   - **IETF RFC 9943 SCITT & TMIF Witness Quorum (`fabric/scitt_rfc9943.py`)**: RFC 9052 `COSE_Sign1` (CBOR Tag 18) Ed25519 (`alg = -8`) Signed Statements, Transparency Service receipts, and $3$-of-$5$ jurisdictionally distributed Witness Quorum cosignatures (`draft-laurie-scitt-tmif-profile-00`).
   - **Bitemporal WORM SQLite3 WAL Graph Indexer (`fabric/worm_graph_store.py`)**: `BEFORE UPDATE` and `BEFORE DELETE` WORM triggers, Tag-42 DAG edge indexing, bidirectional provenance traversal, DGGS spatial + temporal STAC catalog queries, retroactive dataset-alteration diffing, and uncompressed `.tar` cold shard export.

2. **Live Open Physical & Statutory Data Streams (`streams/`)**
   - **Copernicus Sentinel-5P TROPOMI (`streams/sentinel5p_stream.py`)**: Live CDSE OData v1 (`https://catalogue.dataspace.copernicus.eu/odata/v1/Products`) with official 32-byte `BLAKE3` product checksum CIDs + Microsoft Planetary Computer STAC v1 (`sentinel-5p-l2-netcdf`) + regional $\Delta X_{\text{CH}_4} = X - X_b$ column mass enhancement.
   - **Carbon Mapper Tanager-1 & Tanager-2 (`streams/tanager_stream.py`)**: Live Carbon Mapper Open API v1 (`https://api.carbonmapper.org/api/v1/catalog/plumes/annotated?instrument=tan`), byte-for-byte `?c=1220...` SHA-256 multihash verification of `ime-cmf-concentrations.tif` GeoTIFF rasters, pure-Python Deflate/Predictor-2 IEEE-754 Float32 GeoTIFF decoder, and Varon et al. (2018) Integrated Mass Enhancement ($Q = U_{\text{eff}} \cdot \text{IME} / L$) flux inversion.
   - **Maritime AIS + Sentinel-1 C-Band SAR (`streams/ais_sar_stream.py`)**: Live Digitraffic Open Marine AIS (`https://meri.digitraffic.fi/api/ais/v1/locations`) paired with live Element84 Copernicus Sentinel-1 GRD SAR (`https://earth-search.aws.element84.com/v1/search`) via Paolo et al. (*Nature* 2024) asynchronous SAR–AIS probabilistic hull pairing.
   - **U.S. EIA Form 930 Hourly Electric Grid Monitor (`streams/eia930_stream.py`)**: Official EIA-930 Six-Month Balance CSV stream (`https://www.eia.gov/electricity/gridmonitor/sixMonthFiles/EIA930_BALANCE_2026_Jul_Dec.csv`) + EIA API v2 support across all 64 U.S. Balancing Authorities with exact Kirchhoff power conservation ($\varepsilon_{\text{grid}} = D + \text{TI} - G_{\text{net}}$) and fuel-disaggregated Natural Gas coupling.

3. **Automated Cross-Modal Discrepancy Solver & Causal Interlock (`solver/`, `native/`)**
   - **Constrained Tarantola–Valette Joint Inverse Solver (`solver/tarantola_solver.py`)**: Augmented-Lagrangian + damped Gauss–Newton solver enforcing exact conservation laws $C(m)=0$, verifying observability rank $\text{rank}(\mathcal{H}_{\text{obs}}) = p$, computing posterior covariance $\mathcal{H}_{\text{joint}}^{-1}$, and evaluating multi-modal Mahalanobis discrepancy $\Delta$.
   - **Operational Interlock (`solver/causal_interlock.py`, `native/include/scitt_ipld_bridge.hpp`)**: Corroborated divergence $\Delta > \epsilon_{\text{crit}}$ across $\ge 2$ witness-verified physical modalities triggers automated emission of a SCITT Alerting Certificate, PLANTS MTC index-range revocation, eBPF-LSM `smt_policy_map` quarantine (`ISOLATED_QUARANTINE = 2`), and an Irrevocable Causal Attribution Graph DAG-CBOR block.

## Quick Execution

```bash
# 1. Run deterministic + live test suite (zero external pip packages required on Python 3.11+)
python3 -m unittest discover -s tests -p "test_*.py" -v

# 2. Execute live 4-stream ingestion, cross-modal Tarantola solve, interlock, and .tar shard export
python3 service/cli.py pipeline-live --runtime-dir runtime

# 3. Audit genesis-to-tip WORM chain, IPLD CIDs, RFC 9162 Merkle proofs, and Witness Quorums
python3 service/cli.py verify --db runtime/global_scitt_causal_fabric.sqlite3

# 4. Run Global IPLD/SCITT HTTP REST & SCRAPI daemon on unprivileged port 8790
python3 service/cli.py serve --db runtime/global_scitt_causal_fabric.sqlite3 --host 127.0.0.1 --port 8790
```
