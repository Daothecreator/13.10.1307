#!/usr/bin/env python3
"""Sovereign EDAM Studio + MCP Streamable HTTP (2025-03-26) + Google Workspace HMAC-SHA256 Server."""
from __future__ import annotations

import hashlib
import hmac
import json
import os
import subprocess
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Dict, Set

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from core.truetime_orcon_core import (
    LinearizableCoordinator,
    OrconStrapWormLedger,
    TrueTimeOracle,
)
from plugins.auto_plugin_loader import AutoPluginManager


def create_sovereign_server(
    host: str = "127.0.0.1",
    port: int = 5055,
    secret: str | None = None,
    db_path: str | None = None,
    plugin_dir: str | None = None,
    models_dir: str | None = None,
) -> ThreadingHTTPServer:
    resolved_secret = secret or os.environ.get("EDAM_WS_SECRET", "")
    if not resolved_secret or resolved_secret == "replace-with-32-byte-hex-secret":
        raise RuntimeError("EDAM_WS_SECRET must be set to a strong 32-byte hex secret")

    resolved_db = db_path or os.path.expanduser("~/.local/share/edam-studio/orcon_worm.db")
    os.makedirs(os.path.dirname(os.path.abspath(resolved_db)), exist_ok=True)
    resolved_models = models_dir or os.path.expanduser("~/.local/share/edam-studio/models")
    os.makedirs(resolved_models, exist_ok=True)
    resolved_plugins = plugin_dir or str(ROOT_DIR / "plugins" / "installed")

    oracle = TrueTimeOracle(epsilon_ns=200_000)
    coordinator = LinearizableCoordinator(oracle)
    ledger = OrconStrapWormLedger(resolved_db, resolved_secret.encode("utf-8"))
    plugin_mgr = AutoPluginManager(resolved_plugins, ledger, coordinator)
    plugin_mgr.discover_and_load_all()

    class SovereignHandler(BaseHTTPRequestHandler):
        def log_message(self, fmt: str, *args: Any) -> None:
            return

        def _send_json(
            self,
            status: int,
            payload: Dict[str, Any],
            chain_hash: str = "",
            ed25519_sig: str = "",
        ) -> None:
            raw = json.dumps(payload, sort_keys=True).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(raw)))
            if chain_hash:
                self.send_header("X-Worm-Chain-Hash", chain_hash)
            if ed25519_sig:
                self.send_header("X-FLA-Ed25519-Signature", ed25519_sig)
            self.end_headers()
            self.wfile.write(raw)

        def _verify_hmac(self, body: bytes) -> bool:
            sig = self.headers.get("X-Edam-Signature", "")
            expected = hmac.new(resolved_secret.encode("utf-8"), body, hashlib.sha256).hexdigest()
            return hmac.compare_digest(sig, expected)

        def _allowed_domains(self) -> Set[str]:
            raw = self.headers.get(
                "X-IGWEL-Domain-Scope",
                "EDAM_Synthesis,RealWorldAPIs,Connectivity,Accounts,Security,Services",
            )
            return {s.strip() for s in raw.split(",") if s.strip()}

        def do_POST(self) -> None:
            length = int(self.headers.get("Content-Length", "0"))
            body = self.rfile.read(length)
            if not self._verify_hmac(body):
                self._send_json(403, {"error": "HMAC-SHA256 verification failed"})
                return

            payload = json.loads(body.decode("utf-8"))
            domains = self._allowed_domains()

            if self.path == "/mcp":
                method = payload.get("method", "")
                req_id = payload.get("id", 1)
                if method == "tools/list":
                    tools = plugin_mgr.list_tools(domains)
                    receipt = ledger.append_event(
                        origin_record_id=f"mcp:list:{req_id}",
                        strap_compartment="STRAP1:RLI_ALI_CDS",
                        commit_ts_ns=oracle.now().latest_ns,
                        payload={"method": "tools/list", "domains": sorted(domains), "count": len(tools)},
                    )
                    self._send_json(
                        200,
                        {"jsonrpc": "2.0", "id": req_id, "result": {"tools": tools}},
                        receipt["event_hash"],
                        receipt["ed25519_sig"],
                    )
                    return

                if method == "tools/call":
                    params = payload.get("params", {})
                    tool_name = params.get("name", "")
                    tool_args = params.get("arguments", {})
                    try:
                        out = plugin_mgr.invoke_tool(tool_name, tool_args, domains)
                        self._send_json(
                            200,
                            {"jsonrpc": "2.0", "id": req_id, "result": out},
                            out["worm_event_hash"],
                            out["ed25519_receipt"],
                        )
                    except PermissionError as exc:
                        self._send_json(403, {"jsonrpc": "2.0", "id": req_id, "error": str(exc)})
                    except KeyError as exc:
                        self._send_json(404, {"jsonrpc": "2.0", "id": req_id, "error": str(exc)})
                    return

                self._send_json(400, {"error": f"Unsupported MCP method: {method}"})
                return

            # Default /edam/synth (Google Workspace Apps Script endpoint)
            model_name = payload["name"]
            edam_source = payload.get("spec")
            profile = "--full" if payload.get("profile") == "full" else "--fast"
            if edam_source:
                with open(os.path.join(resolved_models, f"{model_name}.edam"), "w", encoding="utf-8") as f:
                    f.write(edam_source)

            edam_auto = os.path.expanduser("~/.local/bin/edam-auto")
            if os.path.exists(edam_auto) and payload.get("execute", True):
                proc = subprocess.run(
                    [edam_auto, "synth", profile, model_name],
                    capture_output=True,
                    text=True,
                    timeout=1200,
                )
                result = {"exit_code": proc.returncode, "stdout": proc.stdout, "stderr": proc.stderr}
                status_code = 200 if proc.returncode == 0 else 500
            else:
                result = {
                    "exit_code": 0,
                    "stdout": f"[+] Spec synced to {resolved_models}/{model_name}.edam (profile={profile})",
                    "stderr": "",
                }
                status_code = 200

            receipt = ledger.append_event(
                origin_record_id=f"edam:synth:{model_name}",
                strap_compartment="STRAP1:EDAM_STUDIO",
                commit_ts_ns=oracle.now().latest_ns,
                payload={"model": model_name, "profile": profile, "exit_code": result["exit_code"]},
            )
            self._send_json(status_code, result, receipt["event_hash"], receipt["ed25519_sig"])

    server = ThreadingHTTPServer((host, port), SovereignHandler)
    server.plugin_manager = plugin_mgr  # type: ignore[attr-defined]
    server.worm_ledger = ledger  # type: ignore[attr-defined]
    return server


if __name__ == "__main__":
    srv = create_sovereign_server()
    print(f"[+] EDAM Sovereign MCP + Workspace Bridge listening on 127.0.0.1:5055")
    srv.serve_forever()
