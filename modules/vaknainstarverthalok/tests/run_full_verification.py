#!/usr/bin/env python3
"""End-to-End Sovereign Full-Stack Verification Harness."""
from __future__ import annotations

import hashlib
import hmac
import json
import os
import sqlite3
import subprocess
import sys
import tempfile
import threading
import urllib.error
import urllib.request
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from bridge.edam_sovereign_server import create_sovereign_server
from core.truetime_orcon_core import (
    IborDiamondLedger,
    LinearizableCoordinator,
    OrconStrapWormLedger,
    TTInterval,
    TrueTimeOracle,
    marzullo_intersect,
)


def _post_json(url: str, payload: dict, secret: str, scope: str = "EDAM_Synthesis,RealWorldAPIs,Connectivity") -> tuple[int, dict, dict]:
    body = json.dumps(payload).encode("utf-8")
    sig = hmac.new(secret.encode("utf-8"), body, hashlib.sha256).hexdigest()
    req = urllib.request.Request(
        url,
        data=body,
        method="POST",
        headers={
            "Content-Type": "application/json",
            "X-Edam-Signature": sig,
            "X-IGWEL-Domain-Scope": scope,
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=10) as resp:
            return resp.status, dict(resp.headers), json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as err:
        return err.code, dict(err.headers), json.loads(err.read().decode("utf-8"))


def main() -> int:
    with tempfile.TemporaryDirectory() as tmp:
        # 1. Verify C++20 IGWEL-STRAP1 Gateway binary
        cpp_bin = ROOT_DIR / "build" / "igwel_edam_gateway"
        cpp_db = os.path.join(tmp, "cpp_worm.db")
        res = subprocess.run([str(cpp_bin), "--self-test", cpp_db], capture_output=True, text=True, check=True)
        assert "[PASS] IGWEL C++20 Gateway Self-Test OK" in res.stdout, res.stdout
        print("[1/6] C++20 IGWEL-STRAP1 Gateway & SQLSTATE 55000 WORM: PASS")

        # 2. Verify TrueTime Marzullo Quorum Intersection & 2PC Commit-Wait External Consistency
        quorum_iv = marzullo_intersect(
            [
                TTInterval(1000, 1020),
                TTInterval(1005, 1025),
                TTInterval(1008, 1018),
                TTInterval(9000, 9050),  # faulty outlier
            ],
            max_faults=1,
        )
        assert quorum_iv == TTInterval(1008, 1018), f"Unexpected quorum: {quorum_iv}"
        try:
            marzullo_intersect([TTInterval(100, 110), TTInterval(105, 115)], max_faults=1)
            raise AssertionError("Expected N <= 2*f ValueError")
        except ValueError:
            pass

        oracle = TrueTimeOracle(epsilon_ns=100_000)
        coord = LinearizableCoordinator(oracle)
        p1 = coord.prepare("tx-1", ["shard_a", "shard_b"], {"op": "deploy_edam"})
        # Lock-free t_safe must stay strictly below uncommitted prepare timestamp
        assert coord.safe_read_timestamp(p1.max_prepare_ts + 500) < p1.max_prepare_ts
        c1 = coord.execute_commit_wait(coord.assign_commit_timestamp(p1))
        assert c1.observed_after_earliest_ns > c1.commit_ts_ns

        p2 = coord.prepare("tx-2", ["shard_a"], {"op": "verify_edam"})
        c2 = coord.execute_commit_wait(coord.assign_commit_timestamp(p2))
        assert c1.commit_ts_ns < c2.commit_ts_ns, "External consistency s1 < s2 violated"
        print("[2/6] TrueTime Marzullo Quorum & 2PC Commit-Wait Linearizability: PASS")

        # 3. Verify Exact Rational IBOR Diamond-Confluent Ledger (Zero IEEE-754 Drift)
        ibor = IborDiamondLedger()
        ibor.post_entry("treasury:edam", "escrow:z3", "1/3")
        ibor.post_entry("treasury:edam", "escrow:z3", "1/3")
        ibor.post_entry("treasury:edam", "escrow:z3", "1/3")
        assert ibor.is_balanced()
        assert str(ibor.balances["treasury:edam"]) == "1"
        assert len(ibor.state_root()) == 64
        print(f"[3/6] Exact Rational IBOR Diamond Ledger (root={ibor.state_root()[:16]}...): PASS")

        # 4. Spin up Live Sovereign MCP + Workspace Bridge Server with Automatic Plugin Loading
        secret = "a1b2c3d4e5f60718293a4b5c6d7e8f90a1b2c3d4e5f60718293a4b5c6d7e8f90"
        py_db = os.path.join(tmp, "py_worm.db")
        models_dir = os.path.join(tmp, "models")
        srv = create_sovereign_server(
            host="127.0.0.1",
            port=0,  # ephemeral free loopback port
            secret=secret,
            db_path=py_db,
            models_dir=models_dir,
        )
        port = srv.server_address[1]
        t = threading.Thread(target=srv.serve_forever, daemon=True)
        t.start()
        try:
            base = f"http://127.0.0.1:{port}"

            # 4a. Reject bad HMAC signature with 403
            st_bad, _, _ = _post_json(f"{base}/mcp", {"jsonrpc": "2.0", "id": 1, "method": "tools/list"}, "wrong-secret")
            assert st_bad == 403, f"Expected 403 on bad HMAC, got {st_bad}"

            # 4b. Auto-loaded tools/list across all 3 plugins
            st_list, hdr_list, body_list = _post_json(f"{base}/mcp", {"jsonrpc": "2.0", "id": 2, "method": "tools/list"}, secret)
            assert st_list == 200
            tool_names = {item["name"] for item in body_list["result"]["tools"]}
            assert {"edam_synth", "edam_verify", "realworld_api_catalog", "zafla_subsea_telemetry"}.issubset(tool_names)
            assert len(hdr_list["X-Worm-Chain-Hash"]) == 64
            assert len(hdr_list["X-FLA-Ed25519-Signature"]) == 128
            print(f"[4/6] Auto-Plugin Discovery & MCP tools/list ({len(tool_names)} tools): PASS")

            # 5. Invoke tools across all 3 plugins + verify 403 domain isolation
            st_rw, _, rw_out = _post_json(
                f"{base}/mcp",
                {"jsonrpc": "2.0", "id": 3, "method": "tools/call", "params": {"name": "realworld_api_catalog", "arguments": {"category": "Geospatial"}}},
                secret,
                scope="RealWorldAPIs",
            )
            assert st_rw == 200 and rw_out["result"]["result"]["total_matches"] == 2

            st_sub, _, sub_out = _post_json(
                f"{base}/mcp",
                {"jsonrpc": "2.0", "id": 4, "method": "tools/call", "params": {"name": "zafla_subsea_telemetry", "arguments": {"corridor": "ALL"}}},
                secret,
                scope="Connectivity",
            )
            assert st_sub == 200 and "MAREA" in sub_out["result"]["result"]["corridors"]

            st_forbid, _, _ = _post_json(
                f"{base}/mcp",
                {"jsonrpc": "2.0", "id": 5, "method": "tools/call", "params": {"name": "zafla_subsea_telemetry", "arguments": {}}},
                secret,
                scope="EDAM_Synthesis",
            )
            assert st_forbid == 403, f"Expected 403 on out-of-scope tool, got {st_forbid}"

            st_sec, _, sec_out = _post_json(
                f"{base}/mcp",
                {"jsonrpc": "2.0", "id": 6, "method": "tools/call", "params": {"name": "sovereign_pol_did_attest", "arguments": {"scope": "424242-HPC"}}},
                secret,
                scope="Security",
            )
            assert st_sec == 200 and sec_out["result"]["result"]["gaia_id"] == "105528686593829564837"
            assert sec_out["result"]["result"]["ed25519_signatures_verified"] is True

            # 5b. Google Workspace /edam/synth endpoint
            st_edam, hdr_edam, edam_out = _post_json(
                f"{base}/edam/synth",
                {"name": "sovereign_vault", "spec": "edam SovereignVault { state init; }", "profile": "fast", "execute": False},
                secret,
            )
            assert st_edam == 200 and edam_out["exit_code"] == 0
            assert os.path.exists(os.path.join(models_dir, "sovereign_vault.edam"))
            assert len(hdr_edam["X-Worm-Chain-Hash"]) == 64
            print("[5/6] Live MCP Plugin Calls (incl. POL/DID 424242-HPC), 403 Domain Isolation & /edam/synth: PASS")

            # 6. Verify ORCON WORM Hash Chain + Ed25519 Signatures + SQLSTATE 55000 Trigger
            ok_chain, count = srv.worm_ledger.verify_chain()  # type: ignore[attr-defined]
            assert ok_chain and count >= 6
            try:
                srv.worm_ledger.conn.execute("DELETE FROM orcon_event_ledger WHERE seq_index = 1")  # type: ignore[attr-defined]
                raise AssertionError("WORM delete trigger did not fire")
            except sqlite3.IntegrityError as exc:
                assert "SQLSTATE 55000" in str(exc)
            print(f"[6/6] ORCON WORM Ledger Chain ({count} verified Ed25519 records) & SQLSTATE 55000 Guard: PASS")
        finally:
            srv.shutdown()
            srv.server_close()

    print("\nALL 6 SOVEREIGN FULL-STACK VERIFICATION STAGES PASSED.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
