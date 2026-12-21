#!/usr/bin/env python3
"""Global IPLD/SCITT Cross-Registry Graph Indexer HTTP & SCRAPI Daemon.

Exposes deterministic Read/Query (`GET`) and Precondition-Validated Action/Mutation (`POST`)
endpoints on unprivileged ports (`1024-65535`, default `8790`):
- `GET  /healthz`                -> Node telemetry, active RFC 9162 Merkle Tree Head, WORM tip
- `GET  /scitt/checkpoint`       -> TMIF Witness Quorum checkpoint (`tree_size`, `tree_head_hex`, cosignatures)
- `GET  /scitt/consistency`      -> RFC 9162 `SUBPROOF(first, second)` append-only consistency proof
- `GET  /scitt/entries/<index>`  -> RFC 9943 SCITT Transparent Statement (COSE_Sign1 or JSON receipt)
- `GET  /ipld/<cid>`             -> Raw `application/vnd.ipld.dag-cbor` block or DAG-JSON + DAG edges
- `GET  /graph/lineage/<cid>`    -> Multi-hop bidirectional IPLD causal attribution subgraph
- `GET  /stac/search`            -> Spatial bbox / DGGS cell / modality STAC catalog query
- `GET  /audit/verify`           -> Full genesis-to-tip WORM + IPLD + RFC 9162 + Witness Quorum verification
- `POST /streams/ingest`         -> Live multi-stream open telemetry ingestion (`sentinel5p`, `tanager`, `ais_sar`, `eia930`)
- `POST /declarations`           -> Register Signed Operational Declaration & issue PLANTS MTC
- `POST /reconcile`              -> Execute constrained Tarantola cross-modal solver & automated causal interlock
"""

from __future__ import annotations

import json
import traceback
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

from fabric import POLICY_ANCHOR, PROTOCOL_ID, __version__
from fabric.dggs_stac import DGGS_BACKEND
from fabric.ed25519_rfc8032 import ED25519_BACKEND, Ed25519KeyPair
from fabric.telemetry_sls import emit_sls_log, utc_now_iso
from fabric.worm_graph_store import GlobalIPLDSCITTGraphStore
from solver.causal_interlock import CausalLiabilityInterlockEngine, SignedOperationalDeclaration
from solver.tarantola_solver import OrthogonalObservationChannel, PhysicalConservationConstraint
from streams.ais_sar_stream import MaritimeAisSarStreamConnector
from streams.eia930_stream import Eia930StreamConnector
from streams.sentinel5p_stream import Sentinel5PStreamConnector
from streams.tanager_stream import TanagerStreamConnector


class SCITTGraphIndexerApp:
    """Thread-safe application controller backing both the HTTP daemon and CLI."""

    def __init__(self, db_path: Path, critical_epsilon_sigma: float = 3.0, min_modalities: int = 2):
        self.store = GlobalIPLDSCITTGraphStore(db_path=db_path)
        self.interlock = CausalLiabilityInterlockEngine(
            scitt_service=self.store.scitt,
            critical_epsilon_sigma=critical_epsilon_sigma,
            min_orthogonal_modalities=min_modalities,
        )
        self._declarations_cache: dict[str, SignedOperationalDeclaration] = {}

    def ingest_live_open_streams(
        self,
        permian_bbox: list[float] | None = None,
        maritime_bbox: list[float] | None = None,
        balancing_authority: str = "ERCO",
        limit_per_stream: int = 3,
    ) -> dict[str, Any]:
        """Fetch live open telemetry across Sentinel-5P, Tanager-1/2, AIS/Sentinel-1 SAR, and EIA-930."""
        p_bbox = permian_bbox or [-104.5, 30.8, -101.0, 32.8]
        m_bbox = maritime_bbox or [22.0, 59.0, 26.5, 60.6]

        committed_items: list[dict[str, Any]] = []
        http_receipts: list[dict[str, Any]] = []

        # 1. Sentinel-5P TROPOMI L2__CH4___
        s5p_items, s5p_rcpts = Sentinel5PStreamConnector.fetch_live_stac_items(
            bbox=p_bbox, lookback_days=12, limit=limit_per_stream
        )
        http_receipts.extend(r.to_dict() for r in s5p_rcpts)
        for cid, cbor_b, doc in s5p_items:
            committed_items.append(self.store.index_stac_item(cid, cbor_b, doc))

        # 2. Carbon Mapper Tanager-1 & Tanager-2 Hyperspectral SWIR + Raw GeoTIFF Varon IME
        tan_items, tan_rcpts = TanagerStreamConnector.fetch_live_stac_items(
            bbox=p_bbox, limit=limit_per_stream, verify_and_invert_first_geotiff=True
        )
        http_receipts.extend(r.to_dict() for r in tan_rcpts)
        for cid, cbor_b, doc in tan_items:
            committed_items.append(self.store.index_stac_item(cid, cbor_b, doc))

        # 3. Maritime AIS + Copernicus Sentinel-1 C-Band SAR
        ais_items, ais_rcpts, ais_pings = MaritimeAisSarStreamConnector.fetch_live_stac_items(
            bbox=m_bbox, max_vessels=20, max_sar_scenes=2
        )
        http_receipts.extend(r.to_dict() for r in ais_rcpts)
        for cid, cbor_b, doc in ais_items:
            committed_items.append(self.store.index_stac_item(cid, cbor_b, doc))

        # 4. U.S. EIA Form 930 Hourly Electric Grid Monitor
        eia_items, eia_rcpts, eia_balances = Eia930StreamConnector.fetch_live_stac_items(
            balancing_authority=balancing_authority, latest_hours=limit_per_stream
        )
        http_receipts.extend(r.to_dict() for r in eia_rcpts)
        for cid, cbor_b, doc in eia_items:
            committed_items.append(self.store.index_stac_item(cid, cbor_b, doc))

        emit_sls_log(
            "INFO",
            "service.graph_indexer",
            "Completed live 4-stream open telemetry ingestion and SCITT witnessing",
            {
                "committed_stac_count": len(committed_items),
                "merkle_tree_size": self.store.scitt.merkle_log.tree_size,
                "merkle_tree_head": self.store.scitt.merkle_log.root_hash_hex(),
            },
        )
        return {
            "validation_result": "VALID_COMMITTED",
            "committed_count": len(committed_items),
            "committed_items": committed_items,
            "http_capture_receipts": http_receipts,
            "live_ais_ping_count": len(ais_pings),
            "live_eia930_hours": len(eia_balances),
            "merkle_tree_size": self.store.scitt.merkle_log.tree_size,
            "merkle_tree_head": self.store.scitt.merkle_log.root_hash_hex(),
            "worm_tip_hash": self.store.worm_tip_hash(),
        }

    def create_declaration(self, payload: dict[str, Any]) -> dict[str, Any]:
        decl_id = str(payload["declaration_id"])
        operator_did = str(payload["operator_did"])
        operator_uid = int(payload.get("operator_uid", 1000))
        domain_scope = str(payload["domain_scope"])
        param_names = [str(x) for x in payload["parameter_names"]]
        declared_env = [float(x) for x in payload["declared_envelope"]]
        prior_sigmas = [float(x) for x in payload["prior_uncertainties"]]
        valid_from = str(payload.get("valid_from_utc") or utc_now_iso())
        valid_until = str(payload.get("valid_until_utc") or "2027-12-31T23:59:59Z")

        op_key = Ed25519KeyPair.from_domain_label(operator_did, f"{POLICY_ANCHOR}:OP:{operator_did}")
        decl, mtc, decl_cbor, trans_stmt = self.interlock.register_operational_declaration(
            declaration_id=decl_id,
            operator_key=op_key,
            operator_did=operator_did,
            operator_uid=operator_uid,
            domain_scope=domain_scope,
            parameter_names=param_names,
            declared_envelope=declared_env,
            prior_uncertainties=prior_sigmas,
            valid_from_utc=valid_from,
            valid_until_utc=valid_until,
        )
        commit_res = self.store.persist_declaration(decl, decl_cbor, trans_stmt)
        self._declarations_cache[decl_id] = decl
        return {
            "validation_result": "VALID_COMMITTED",
            "declaration": decl.to_dict(),
            "mtc_certificate": mtc.to_dict(),
            "edits": {"table": "operational_declarations", "primary_key": decl_id},
            "audit_hash": commit_res["audit_hash"],
        }

    def execute_reconciliation(self, payload: dict[str, Any]) -> dict[str, Any]:
        rec_id = str(payload["reconciliation_id"])
        decl_id = str(payload["declaration_id"])
        decl = self._declarations_cache.get(decl_id)
        if decl is None:
            raise KeyError(f"Declaration '{decl_id}' not found in active registry")

        channels: list[OrthogonalObservationChannel] = []
        for ch_spec in payload["channels"]:
            channels.append(
                OrthogonalObservationChannel(
                    modality_id=str(ch_spec["modality_id"]),
                    stac_item_cid=str(ch_spec["stac_item_cid"]),
                    observed_vector=[float(x) for x in ch_spec["observed_vector"]],
                    sigma_diag=[float(x) for x in ch_spec["sigma_diag"]],
                    witness_quorum_verified=bool(ch_spec.get("witness_quorum_verified", True)),
                    linear_operator=[[float(v) for v in row] for row in ch_spec["linear_operator"]],
                )
            )

        constraints: list[PhysicalConservationConstraint] = []
        for c_spec in payload.get("constraints") or []:
            constraints.append(
                PhysicalConservationConstraint(
                    constraint_id=str(c_spec["constraint_id"]),
                    stiffness_weight=float(c_spec.get("stiffness_weight", 1e4)),
                    linear_matrix=[[float(v) for v in row] for row in c_spec["linear_matrix"]],
                    rhs_target=[float(x) for x in c_spec["rhs_target"]],
                )
            )

        verdict, gen_blocks = self.interlock.evaluate_and_enforce(
            reconciliation_id=rec_id,
            declaration=decl,
            channels=channels,
            constraints=constraints,
            worm_head_hash_hex=self.store.worm_tip_hash(),
        )
        commit_res = self.store.persist_reconciliation_verdict(verdict, gen_blocks)

        emit_sls_log(
            "WARN" if verdict.divergence_interlock_triggered else "INFO",
            "solver.causal_interlock",
            "Evaluated cross-modal physical reconciliation gate",
            {
                "reconciliation_id": rec_id,
                "mahalanobis_delta": verdict.mahalanobis_delta,
                "interlock_triggered": verdict.divergence_interlock_triggered,
                "causal_attribution_graph_cid": verdict.causal_attribution_graph_cid,
            },
        )
        return {
            "validation_result": "VALID_COMMITTED",
            "verdict": verdict.to_dict(),
            "edits": {
                "table": "reconciliation_verdicts",
                "primary_key": rec_id,
                "ipld_blocks_written": [b[0] for b in gen_blocks],
            },
            "audit_hash": commit_res["audit_hash"],
        }


def make_http_handler(app: SCITTGraphIndexerApp) -> type[BaseHTTPRequestHandler]:
    class GraphIndexerRequestHandler(BaseHTTPRequestHandler):
        server_version = f"ZeroAzimuth-IPLD-SCITT/{__version__}"

        def log_message(self, fmt: str, *args: Any) -> None:
            emit_sls_log(
                "INFO",
                "http.access",
                fmt % args,
                {"client": self.client_address[0], "path": self.path, "method": self.command},
            )

        def _send_json(self, status: int, body: dict[str, Any]) -> None:
            raw = json.dumps(body, sort_keys=True, separators=(",", ":")).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(raw)))
            self.send_header("X-SCITT-Tree-Head", app.store.scitt.merkle_log.root_hash_hex())
            self.send_header("X-WORM-Tip-Hash", app.store.worm_tip_hash())
            self.end_headers()
            self.wfile.write(raw)

        def _send_bytes(self, status: int, content_type: str, raw: bytes) -> None:
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)

        def _send_error_schema(self, status: int, code: str, name: str, params: dict[str, Any]) -> None:
            self._send_json(
                status,
                {
                    "errorCode": code,
                    "errorName": name,
                    "errorInstanceId": f"err-{utc_now_iso()}",
                    "parameters": params,
                },
            )

        def do_GET(self) -> None:
            parsed = urllib.parse.urlparse(self.path)
            path = parsed.path.rstrip("/") or "/"
            qs = urllib.parse.parse_qs(parsed.query)

            try:
                if path == "/healthz":
                    self._send_json(
                        200,
                        {
                            "status": "HEALTHY",
                            "version": __version__,
                            "policy_anchor": POLICY_ANCHOR,
                            "genesis_protocol_id": PROTOCOL_ID,
                            "ed25519_backend": ED25519_BACKEND,
                            "dggs_backend": DGGS_BACKEND,
                            "scitt_log_id": app.store.scitt.log_id,
                            "merkle_tree_size": app.store.scitt.merkle_log.tree_size,
                            "merkle_tree_head_hex": app.store.scitt.merkle_log.root_hash_hex(),
                            "worm_tip_hash": app.store.worm_tip_hash(),
                        },
                    )
                    return

                if path == "/scitt/checkpoint":
                    sz = app.store.scitt.merkle_log.tree_size
                    th = app.store.scitt.merkle_log.root_hash_hex()
                    cosigs = app.store.scitt.witness_pool.cosign_checkpoint(app.store.scitt.log_id, sz, th)
                    self._send_json(
                        200,
                        {
                            "log_id": app.store.scitt.log_id,
                            "tree_size": sz,
                            "tree_head_hex": th,
                            "quorum_k": app.store.scitt.witness_pool.quorum_k,
                            "witness_cosignatures": [
                                {
                                    "witness_id": c.witness_id,
                                    "jurisdiction": c.jurisdiction,
                                    "pubkey_hex": c.pubkey_hex,
                                    "timestamp_utc": c.timestamp_utc,
                                    "signature_hex": c.signature_hex,
                                }
                                for c in cosigs
                            ],
                        },
                    )
                    return

                if path == "/scitt/consistency":
                    first = int((qs.get("first") or ["0"])[0])
                    second = int((qs.get("second") or [str(app.store.scitt.merkle_log.tree_size)])[0])
                    proof = app.store.scitt.merkle_log.consistency_proof(first, second)
                    self._send_json(
                        200,
                        {
                            "first_size": first,
                            "second_size": second,
                            "consistency_path_hex": [p.hex() for p in proof],
                        },
                    )
                    return

                if path.startswith("/scitt/entries/"):
                    idx = int(path.split("/scitt/entries/")[1])
                    entry = app.store.get_scitt_entry(idx)
                    if entry is None:
                        self._send_error_schema(404, "NOT_FOUND", "ScittEntryNotFound", {"leaf_index": idx})
                        return
                    accept = (self.headers.get("Accept") or "").lower()
                    if "application/scitt-statement+cose" in accept or "application/cose" in accept:
                        self._send_bytes(200, "application/scitt-statement+cose", entry["transparent_cose_bytes"])
                        return
                    out = {k: v for k, v in entry.items() if k != "transparent_cose_bytes"}
                    out["transparent_cose_hex"] = entry["transparent_cose_bytes"].hex()
                    self._send_json(200, out)
                    return

                if path.startswith("/ipld/"):
                    cid = path.split("/ipld/")[1]
                    blk = app.store.get_ipld_block(cid)
                    if blk is None:
                        self._send_error_schema(404, "NOT_FOUND", "IpldBlockNotFound", {"cid": cid})
                        return
                    accept = (self.headers.get("Accept") or "").lower()
                    if "application/vnd.ipld.dag-cbor" in accept:
                        self._send_bytes(200, "application/vnd.ipld.dag-cbor", blk["dag_cbor"])
                        return
                    out = {k: v for k, v in blk.items() if k != "dag_cbor"}
                    self._send_json(200, out)
                    return

                if path.startswith("/graph/lineage/"):
                    cid = path.split("/graph/lineage/")[1]
                    depth = int((qs.get("max_depth") or ["5"])[0])
                    self._send_json(200, app.store.traverse_causal_lineage(cid, max_depth=depth))
                    return

                if path == "/stac/search":
                    bbox_param = (qs.get("bbox") or [None])[0]
                    bbox = [float(x) for x in bbox_param.split(",")] if bbox_param else None
                    modality = (qs.get("modality") or [None])[0]
                    collection = (qs.get("collection") or [None])[0]
                    dggs = (qs.get("dggs") or [None])[0]
                    limit = int((qs.get("limit") or ["25"])[0])
                    features = app.store.search_stac_items(
                        bbox=bbox, modality=modality, collection=collection, dggs_cell=dggs, limit=limit
                    )
                    self._send_json(200, {"type": "FeatureCollection", "count": len(features), "features": features})
                    return

                if path == "/audit/verify":
                    report = app.store.verify_full_integrity()
                    self._send_json(200 if report["verified"] else 500, report)
                    return

                self._send_error_schema(404, "NOT_FOUND", "RouteNotFound", {"path": path})
            except Exception as exc:
                self._send_error_schema(
                    400, "INVALID_ARGUMENT", type(exc).__name__, {"detail": str(exc)}
                )

        def do_POST(self) -> None:
            parsed = urllib.parse.urlparse(self.path)
            path = parsed.path.rstrip("/") or "/"
            length = int(self.headers.get("Content-Length") or "0")
            raw_body = self.rfile.read(length) if length > 0 else b"{}"

            try:
                body = json.loads(raw_body.decode("utf-8")) if raw_body else {}
                if path == "/streams/ingest":
                    res = app.ingest_live_open_streams(
                        permian_bbox=body.get("permian_bbox"),
                        maritime_bbox=body.get("maritime_bbox"),
                        balancing_authority=str(body.get("balancing_authority", "ERCO")),
                        limit_per_stream=int(body.get("limit_per_stream", 3)),
                    )
                    self._send_json(201, res)
                    return

                if path == "/declarations":
                    res = app.create_declaration(body)
                    self._send_json(201, res)
                    return

                if path == "/reconcile":
                    res = app.execute_reconciliation(body)
                    self._send_json(201, res)
                    return

                self._send_error_schema(404, "NOT_FOUND", "ActionRouteNotFound", {"path": path})
            except KeyError as exc:
                self._send_error_schema(404, "NOT_FOUND", "MissingEntity", {"detail": str(exc)})
            except Exception as exc:
                emit_sls_log(
                    "ERROR",
                    "http.action_error",
                    str(exc),
                    {"path": path, "trace": traceback.format_exc()[-500:]},
                )
                self._send_error_schema(400, "ACTION_VALIDATION_FAILED", type(exc).__name__, {"detail": str(exc)})

    return GraphIndexerRequestHandler


def run_http_daemon(db_path: Path, host: str = "127.0.0.1", port: int = 8790) -> None:
    if not (1024 <= port <= 65535):
        raise ValueError(f"Zero-trust discipline requires unprivileged port in 1024..65535, got {port}")
    app = SCITTGraphIndexerApp(db_path=db_path)
    server = ThreadingHTTPServer((host, port), make_http_handler(app))
    emit_sls_log(
        "INFO",
        "service.daemon",
        "Global IPLD/SCITT Cross-Registry Graph Indexer listening",
        {"host": host, "port": port, "db_path": str(db_path)},
    )
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
