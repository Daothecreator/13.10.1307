#!/usr/bin/env python3
"""Standalone Reality Verification Engine HTTP & CLI Entry Point (`127.0.0.1:8080`).

Governance & Identity Anchor: FLA-POL-2026-ZA01 · BiCA-ABSOLUTE v3.2 (Protocol ID: a8f3c9d2e1b40571)
Execution Invariant: Zero Simulation · Zero Random/Mock Generation · 100% Real Protocol Execution
"""

from __future__ import annotations

import argparse
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import sys
import urllib.parse
from typing import Any

ENGINE_ROOT = Path(__file__).resolve().parent
if str(ENGINE_ROOT) not in sys.path:
    sys.path.insert(0, str(ENGINE_ROOT))

from core.crypto.bica_seal import BICA_VERSION, POLICY_ANCHOR, PROTOCOL_ID
from edge.zk_predicate import AntiSurveillancePolicyError
from orchestrator.query_pipeline import RealityVerificationPipeline
from ui.terminal_assets import TERMINAL_HTML


def create_request_handler(pipeline: RealityVerificationPipeline) -> type[BaseHTTPRequestHandler]:
    class VerificationHTTPHandler(BaseHTTPRequestHandler):
        server_version = "RealityVerificationEngine/3.2"

        def log_message(self, fmt: str, *args: Any) -> None:
            sys.stderr.write(f"[reality-verification-engine] {self.address_string()} - {fmt % args}\n")

        def _send_json(self, status: int, obj: Any) -> None:
            raw = json.dumps(obj, ensure_ascii=False, indent=2).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(raw)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Policy-Anchor", POLICY_ANCHOR)
            self.send_header("X-Protocol-Id", PROTOCOL_ID)
            self.end_headers()
            self.wfile.write(raw)

        def do_GET(self) -> None:
            parsed = urllib.parse.urlsplit(self.path)
            route = parsed.path
            qs = urllib.parse.parse_qs(parsed.query)

            if route in ("/", "/index.html"):
                body = TERMINAL_HTML.encode("utf-8")
                self.send_response(HTTPStatus.OK)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(body)))
                self.send_header("X-Policy-Anchor", POLICY_ANCHOR)
                self.end_headers()
                self.wfile.write(body)
                return

            if route in ("/api/status", "/api/health"):
                chain_status = pipeline.worm_ledger.verify_chain()
                pipeline.corpus_bridge.ensure_loaded()
                cat = pipeline.global_archives.load_catalog()
                self._send_json(
                    HTTPStatus.OK,
                    {
                        "status": "READY",
                        "policy_anchor": POLICY_ANCHOR,
                        "bica_version": BICA_VERSION,
                        "protocol_id": PROTOCOL_ID,
                        "ed25519_node_pubkey": pipeline.signer.ed25519_pubkey_hex,
                        "sphincs_sha3_256_node_pubkey": pipeline.signer.sphincs_pubkey_hex,
                        "worm_chain": chain_status,
                        "zafla_liability_gate": pipeline.zafla_gate_status,
                        "global_archive_catalog": {
                            "total_categories": cat["total_categories"],
                            "total_entries": cat["total_entries"],
                            "geolocated_facility_count": cat["geolocated_facility_count"],
                            "total_coordinate_anchors": cat.get("total_coordinate_anchors", 0),
                            "boundary_summary": cat["boundary_summary"],
                            "catalog_sha256": cat["catalog_sha256"],
                        },
                        "hpc_fabrics_ready": pipeline.hpc_export_summary["hpc_fabric_count"],
                        "vaknain_bundle_mount": pipeline.vaknain_mount_status,
                        "kernel_posture": pipeline.ebpf_tpm_bridge.inspect_host_kernel_posture(),
                    },
                )
                return

            if route == "/api/catalog":
                cat = pipeline.global_archives.load_catalog()
                cat_filter = qs.get("category", [""])[0].strip()
                q_filter = qs.get("q", [""])[0].strip().lower()
                entries = cat["entries"]
                if cat_filter.isdigit():
                    entries = [e for e in entries if e["category_id"] == int(cat_filter)]
                if q_filter:
                    entries = [
                        e
                        for e in entries
                        if q_filter in (
                            f"{e['source_name']} {e['physical_facility']} {e['category_name']} {e['technical_architecture']}"
                        ).lower()
                    ]
                self._send_json(
                    HTTPStatus.OK,
                    {
                        "policy_anchor": POLICY_ANCHOR,
                        "catalog_sha256": cat["catalog_sha256"],
                        "catalog_cid_blake2b": cat["catalog_cid_blake2b"],
                        "total_entries": cat["total_entries"],
                        "geolocated_facility_count": cat["geolocated_facility_count"],
                        "total_coordinate_anchors": cat.get("total_coordinate_anchors", 0),
                        "boundary_summary": cat["boundary_summary"],
                        "returned_count": len(entries),
                        "entries": entries,
                    },
                )
                return

            if route == "/api/hpc":
                self._send_json(HTTPStatus.OK, pipeline.get_hpc_and_foundry_overview())
                return

            if route == "/api/audit/receipts":
                receipts = pipeline.symmetric_gate.list_public_receipts(limit=50)
                chain_status = pipeline.worm_ledger.verify_chain()
                self._send_json(
                    HTTPStatus.OK,
                    {
                        "policy_anchor": POLICY_ANCHOR,
                        "chain_verification": chain_status,
                        "receipts": receipts,
                    },
                )
                return

            if route.startswith("/api/archive/"):
                fname = Path(urllib.parse.unquote(route[len("/api/archive/") :])).name
                if not (fname.startswith("evidence_archive_") and (fname.endswith(".zip") or fname.endswith(".tar.gz"))):
                    self._send_json(HTTPStatus.BAD_REQUEST, {"error": "Invalid archive filename"})
                    return
                fpath = (pipeline.archive_builder.archives_dir / fname).resolve()
                if not fpath.exists() or fpath.parent != pipeline.archive_builder.archives_dir.resolve():
                    self._send_json(HTTPStatus.NOT_FOUND, {"error": "Archive not found"})
                    return
                raw = fpath.read_bytes()
                ctype = "application/zip" if fname.endswith(".zip") else "application/gzip"
                self.send_response(HTTPStatus.OK)
                self.send_header("Content-Type", ctype)
                self.send_header("Content-Length", str(len(raw)))
                self.send_header("Content-Disposition", f'attachment; filename="{fname}"')
                self.end_headers()
                self.wfile.write(raw)
                return

            self._send_json(HTTPStatus.NOT_FOUND, {"error": f"Unknown route: {route}"})

        def do_POST(self) -> None:
            parsed = urllib.parse.urlsplit(self.path)
            if parsed.path != "/api/verify":
                self._send_json(HTTPStatus.NOT_FOUND, {"error": f"Unknown POST route: {parsed.path}"})
                return

            try:
                content_len = int(self.headers.get("Content-Length", "0"))
                if content_len <= 0 or content_len > 2 * 1024 * 1024:
                    self._send_json(HTTPStatus.BAD_REQUEST, {"error": "Invalid request payload size"})
                    return
                body = json.loads(self.rfile.read(content_len).decode("utf-8"))
                result = pipeline.execute_query(
                    event=str(body.get("event", "")),
                    subject=str(body.get("subject", "")),
                    location=str(body.get("location", "")),
                    time_window=str(body.get("time_window", "")),
                    identifiers=str(body.get("identifiers", "")),
                    enclave_telemetry=body.get("enclave_telemetry"),
                )
                self._send_json(HTTPStatus.OK, result)
            except AntiSurveillancePolicyError as pol_err:
                self._send_json(HTTPStatus.FORBIDDEN, {"error": str(pol_err), "policy_anchor": POLICY_ANCHOR})
            except Exception as exc:
                self._send_json(HTTPStatus.INTERNAL_SERVER_ERROR, {"error": f"{type(exc).__name__}: {exc}"})

    return VerificationHTTPHandler


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="BiCA-ABSOLUTE v3.2 Spatiotemporal, Physical & Causal Verification Terminal")
    parser.add_argument("--host", default="127.0.0.1", help="Bind address (default: 127.0.0.1)")
    parser.add_argument("--port", type=int, default=8080, help="Bind TCP port (default: 8080)")
    parser.add_argument("--cli-event", default="", help="Execute a single CLI verification query (Event) and exit")
    parser.add_argument("--cli-subject", default="", help="Subject of Suspicion for CLI verification query")
    parser.add_argument("--cli-location", default="", help="Optional location/coordinates for CLI query")
    parser.add_argument("--cli-identifiers", default="", help="Optional identifiers for CLI query")
    args = parser.parse_args(argv)

    pipeline = RealityVerificationPipeline(engine_root=ENGINE_ROOT)

    if args.cli_event:
        res = pipeline.execute_query(
            event=args.cli_event,
            subject=args.cli_subject,
            location=args.cli_location,
            identifiers=args.cli_identifiers,
            actor_context="HEADLESS_CLI_EXECUTION",
        )
        print(json.dumps(res, indent=2, ensure_ascii=False))
        return 0

    handler_cls = create_request_handler(pipeline)
    httpd = ThreadingHTTPServer((args.host, args.port), handler_cls)
    sys.stderr.write(
        f"[BiCA-ABSOLUTE v3.2] Reality Verification Engine listening on http://{args.host}:{args.port} "
        f"(Policy: {POLICY_ANCHOR}, Genesis: {PROTOCOL_ID})\n"
    )
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        httpd.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
