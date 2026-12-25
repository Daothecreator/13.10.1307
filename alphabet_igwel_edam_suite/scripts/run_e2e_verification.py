#!/usr/bin/env python3
"""End-to-end live verification for Alphabet Control Manifold x IGWEL DV/STRAP1 x EDAM Studio."""
import hashlib
import hmac
import json
import os
import secrets
import sqlite3
import subprocess
import sys
import tempfile
import threading
import urllib.error
import urllib.request

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey, Ed25519PublicKey
from cryptography.hazmat.primitives.serialization import Encoding, NoEncryption, PrivateFormat, PublicFormat

ROOT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT_DIR, "bridge"))
from igwel_edam_bridge import IgwelEdamHandler, IgwelEdamServer, canonical_grant_bytes


def gen_ed25519():
    priv = Ed25519PrivateKey.generate()
    priv_hex = priv.private_bytes(Encoding.Raw, PrivateFormat.Raw, NoEncryption()).hex()
    pub_hex = priv.public_key().public_bytes(Encoding.Raw, PublicFormat.Raw).hex()
    return priv, priv_hex, pub_hex


def post_json(url: str, body_bytes: bytes, headers: dict):
    req = urllib.request.Request(url, data=body_bytes, headers=headers, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            return resp.status, dict(resp.headers.items()), json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as err:
        return err.code, dict(err.headers.items()), json.loads(err.read().decode("utf-8"))


def main():
    build_dir = os.path.join(ROOT_DIR, "build")

    # 1. Run C11 Release & Sanitizer binaries
    for bin_name in ["alphabet_control_manifold", "alphabet_control_manifold_san"]:
        proc = subprocess.run([os.path.join(build_dir, bin_name)], capture_output=True, text=True, check=True)
        assert "ALPHABET_CONTROL_MANIFOLD_C11_IGWEL_VERIFIED" in proc.stdout, proc.stdout

    # 2. Run C++20 CDS Guard Release & Sanitizer self-tests
    for bin_name in ["igwel_strap1_cds_guard", "igwel_strap1_cds_guard_san"]:
        proc = subprocess.run([os.path.join(build_dir, bin_name), "--self-test", ":memory:"], capture_output=True, text=True, check=True)
        data = json.loads(proc.stdout.strip())
        assert data["status"] == "OK" and data["worm_update_blocked"] and data["worm_delete_blocked"], data

    # 3. Spin up live IGWEL-EDAM HTTP Bridge on ephemeral loopback port
    with tempfile.TemporaryDirectory() as tmpdir:
        worm_db = os.path.join(tmpdir, "live_worm.sqlite3")
        models_dir = os.path.join(tmpdir, "models")
        hmac_secret = secrets.token_hex(32)
        gw_priv, gw_priv_hex, gw_pub_hex = gen_ed25519()
        strapso_priv, _, strapso_pub_hex = gen_ed25519()
        op_priv, _, op_pub_hex = gen_ed25519()
        gw_pub = Ed25519PublicKey.from_public_bytes(bytes.fromhex(gw_pub_hex))

        cfg = {
            "host": "127.0.0.1",
            "port": 0,
            "hmac_secret": hmac_secret,
            "cds_guard_bin": os.path.join(build_dir, "igwel_strap1_cds_guard"),
            "worm_db_path": worm_db,
            "gateway_ed25519_priv_hex": gw_priv_hex,
            "strapso_ed25519_pub_hex": strapso_pub_hex,
            "operator_ed25519_pub_hex": op_pub_hex,
            "models_dir": models_dir,
            "edam_auto_bin": "/bin/true",
            "dry_run": True,
            "verbose": False,
        }
        server = IgwelEdamServer(("127.0.0.1", 0), IgwelEdamHandler, cfg)
        port = server.server_address[1]
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        url = f"http://127.0.0.1:{port}/synth"

        with open(os.path.join(ROOT_DIR, "edam", "alphabet_igwel_manifold.edam"), "r", encoding="utf-8") as fh:
            spec_text = fh.read()

        payload_bytes = json.dumps({"name": "alphabet_igwel_manifold", "spec": spec_text, "profile": "fast"}).encode("utf-8")
        payload_sha = hashlib.sha256(payload_bytes).hexdigest()
        valid_hmac = hmac.new(hmac_secret.encode("utf-8"), payload_bytes, hashlib.sha256).hexdigest()

        # Test A: Invalid HMAC rejected with 403
        st_a, _, _ = post_json(url, payload_bytes, {"Content-Type": "application/json", "X-Edam-Signature": "00" * 32})
        assert st_a == 403, f"Expected 403 for bad HMAC, got {st_a}"

        # Test B: Valid STRAP1 flow (GCHQ_ANALYST -> DIFG_SII_SY)
        grant_b = {
            "grant_id": "grant-001",
            "source_enclave": "GCHQ_ANALYST",
            "target_enclave": "DIFG_SII_SY",
            "source_tier": 2,
            "target_tier": 1,
            "strapso_key_id": "STRAPSO-ROOT-01",
            "expires_at_utc": "2026-11-21T00:00:00Z",
            "payload_sha256": payload_sha,
        }
        grant_b["strapso_sig"] = strapso_priv.sign(canonical_grant_bytes(grant_b)).hex()
        st_b, hdr_b, body_b = post_json(
            url,
            payload_bytes,
            {
                "Content-Type": "application/json",
                "X-Edam-Signature": valid_hmac,
                "X-IGWEL-STRAPSO-Grant": json.dumps(grant_b),
            },
        )
        assert st_b == 200, f"Expected 200 for GCHQ->DIFG, got {st_b}: {body_b}"
        chain_b = hdr_b["X-IGWEL-WORM-Chain-Hash"]
        receipt_b = hdr_b["X-IGWEL-Ed25519-Receipt"]
        gw_pub.verify(bytes.fromhex(receipt_b), chain_b.encode("utf-8"))

        # Test C: Single-signature HIGHNOTE_CNE (missing TPI operator signature) -> 403 + WORM logged
        grant_c = {
            "grant_id": "grant-002",
            "source_enclave": "GCHQ_ANALYST",
            "target_enclave": "HIGHNOTE_CNE",
            "source_tier": 2,
            "target_tier": 1,
            "strapso_key_id": "STRAPSO-ROOT-01",
            "expires_at_utc": "2026-11-21T00:00:00Z",
            "payload_sha256": payload_sha,
        }
        grant_c["strapso_sig"] = strapso_priv.sign(canonical_grant_bytes(grant_c)).hex()
        st_c, hdr_c, body_c = post_json(
            url,
            payload_bytes,
            {
                "Content-Type": "application/json",
                "X-Edam-Signature": valid_hmac,
                "X-IGWEL-STRAPSO-Grant": json.dumps(grant_c),
            },
        )
        assert st_c == 403, f"Expected 403 for single-sig HIGHNOTE_CNE, got {st_c}"
        chain_c = hdr_c["X-IGWEL-WORM-Chain-Hash"]
        gw_pub.verify(bytes.fromhex(hdr_c["X-IGWEL-Ed25519-Receipt"]), chain_c.encode("utf-8"))

        # Test D: Dual-signature TPI HIGHNOTE_CNE -> 200 + WORM hash chain continuity
        grant_d = dict(grant_c)
        grant_d["grant_id"] = "grant-003"
        grant_d_bytes = canonical_grant_bytes(grant_d)
        grant_d["strapso_sig"] = strapso_priv.sign(grant_d_bytes).hex()
        grant_d["operator_sig"] = op_priv.sign(grant_d_bytes).hex()
        st_d, hdr_d, body_d = post_json(
            url,
            payload_bytes,
            {
                "Content-Type": "application/json",
                "X-Edam-Signature": valid_hmac,
                "X-IGWEL-STRAPSO-Grant": json.dumps(grant_d),
            },
        )
        assert st_d == 200, f"Expected 200 for dual-sig TPI HIGHNOTE_CNE, got {st_d}: {body_d}"
        chain_d = hdr_d["X-IGWEL-WORM-Chain-Hash"]
        gw_pub.verify(bytes.fromhex(hdr_d["X-IGWEL-Ed25519-Receipt"]), chain_d.encode("utf-8"))

        # Test E: Verify SQLite3 WORM chain links & SQLSTATE 55000 trigger enforcement
        conn = sqlite3.connect(worm_db)
        rows = conn.execute(
            "SELECT seq_id, source_enclave, target_enclave, status_code, prev_chain_hash, chain_hash "
            "FROM igwel_dv_strap1_worm_ledger ORDER BY seq_id ASC"
        ).fetchall()
        assert len(rows) == 3, f"Expected 3 WORM records, got {len(rows)}"
        assert rows[0][4] == "0" * 64 and rows[0][5] == chain_b
        assert rows[1][4] == chain_b and rows[1][5] == chain_c and rows[1][3] == 403
        assert rows[2][4] == chain_c and rows[2][5] == chain_d and rows[2][3] == 200

        for stmt in [
            "UPDATE igwel_dv_strap1_worm_ledger SET status_code = 200 WHERE seq_id = 2",
            "DELETE FROM igwel_dv_strap1_worm_ledger WHERE seq_id = 1",
        ]:
            try:
                conn.execute(stmt)
                raise AssertionError(f"WORM trigger failed to block: {stmt}")
            except sqlite3.IntegrityError as exc:
                assert "SQLSTATE 55000" in str(exc), str(exc)

        conn.close()
        server.shutdown()

        print(json.dumps({
            "c11_release_and_san": "PASS",
            "cpp20_cds_guard_release_and_san": "PASS",
            "live_http_bad_hmac_403": "PASS",
            "live_http_gchq_to_difg_200": "PASS",
            "live_http_highnote_single_sig_403_worm_logged": "PASS",
            "live_http_highnote_tpi_dual_sig_200": "PASS",
            "sqlite3_worm_hash_chain_continuity": "PASS",
            "sqlite3_worm_sqlstate_55000_triggers": "PASS",
            "final_worm_chain_hash": chain_d,
        }, indent=2))


if __name__ == "__main__":
    main()
