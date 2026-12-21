#!/usr/bin/env python3
"""
IGWEL DV/STRAP1 Hardened EDAM Studio Loopback HTTP Bridge (127.0.0.1:5055).
Enforces:
  1. Constant-time HMAC-SHA256 verification on X-Edam-Signature.
  2. Canonical JSON + Ed25519 verification on X-IGWEL-STRAPSO-Grant.
  3. Two-Person Integrity (TPI) dual Ed25519 verification for HIGHNOTE_CNE / COPPERHEAD_CNE.
  4. Native C++20 RLI/ALI CDS Guard execution + SQLite3 WAL WORM persistence.
  5. Response headers: X-IGWEL-WORM-Chain-Hash & X-IGWEL-Ed25519-Receipt.
"""
import datetime
import hashlib
import hmac
import json
import os
import re
import subprocess
from http.server import BaseHTTPRequestHandler, HTTPServer
from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

TPI_ENCLAVES = {"HIGHNOTE_CNE", "COPPERHEAD_CNE"}
VALID_MODEL_RE = re.compile(r"^[A-Za-z0-9_-]{1,64}$")


def canonical_grant_bytes(grant: dict) -> bytes:
    signing_view = {
        "grant_id": grant["grant_id"],
        "source_enclave": grant["source_enclave"],
        "target_enclave": grant["target_enclave"],
        "source_tier": int(grant["source_tier"]),
        "target_tier": int(grant["target_tier"]),
        "strapso_key_id": grant["strapso_key_id"],
        "expires_at_utc": grant["expires_at_utc"],
        "payload_sha256": grant["payload_sha256"],
    }
    return json.dumps(signing_view, sort_keys=True, separators=(",", ":")).encode("utf-8")


def verify_ed25519_hex(pub_hex: str, sig_hex: str, msg: bytes) -> bool:
    try:
        pub = Ed25519PublicKey.from_public_bytes(bytes.fromhex(pub_hex))
        pub.verify(bytes.fromhex(sig_hex), msg)
        return True
    except (ValueError, InvalidSignature):
        return False


class IgwelEdamServer(HTTPServer):
    def __init__(self, server_address, handler_cls, config: dict):
        super().__init__(server_address, handler_cls)
        self.config = config


class IgwelEdamHandler(BaseHTTPRequestHandler):
    def log_message(self, format, *args):
        if self.server.config.get("verbose", False):
            super().log_message(format, *args)

    def _send_json(self, status: int, body: dict, extra_headers: dict | None = None):
        raw = json.dumps(body, sort_keys=True).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(raw)))
        if extra_headers:
            for k, v in extra_headers.items():
                self.send_header(k, v)
        self.end_headers()
        self.wfile.write(raw)

    def _run_cds_guard(
        self,
        src_enclave: str,
        dst_enclave: str,
        src_tier: int,
        dst_tier: int,
        strapso_cosigned: bool,
        strapso_key_id: str,
        payload_sha256: str,
    ) -> dict:
        cfg = self.server.config
        utc_ts = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        cmd = [
            cfg["cds_guard_bin"],
            "--evaluate",
            cfg["worm_db_path"],
            cfg["gateway_ed25519_priv_hex"],
            utc_ts,
            src_enclave,
            dst_enclave,
            str(src_tier),
            str(dst_tier),
            "1" if strapso_cosigned else "0",
            strapso_key_id,
            payload_sha256,
        ]
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=30)
        if not proc.stdout.strip():
            raise RuntimeError(f"CDS guard failure: {proc.stderr.strip()}")
        return json.loads(proc.stdout.strip())

    def do_POST(self):
        cfg = self.server.config
        length = int(self.headers.get("Content-Length", "0"))
        if length <= 0 or length > 2 * 1024 * 1024:
            self._send_json(400, {"error": "Invalid Content-Length"})
            return

        raw_body = self.rfile.read(length)
        sig_header = self.headers.get("X-Edam-Signature", "")
        expected_hmac = hmac.new(cfg["hmac_secret"].encode("utf-8"), raw_body, hashlib.sha256).hexdigest()

        if not hmac.compare_digest(sig_header, expected_hmac):
            self._send_json(403, {"error": "Invalid X-Edam-Signature"})
            return

        payload_sha256 = hashlib.sha256(raw_body).hexdigest()

        try:
            payload = json.loads(raw_body.decode("utf-8"))
        except Exception:
            self._send_json(400, {"error": "Malformed JSON payload"})
            return

        model_name = payload.get("name", "")
        if not VALID_MODEL_RE.match(model_name):
            self._send_json(400, {"error": "Invalid model name"})
            return

        grant_header = self.headers.get("X-IGWEL-STRAPSO-Grant", "")
        if not grant_header:
            self._send_json(403, {"error": "Missing X-IGWEL-STRAPSO-Grant header"})
            return

        try:
            grant = json.loads(grant_header)
            grant_bytes = canonical_grant_bytes(grant)
        except Exception:
            self._send_json(403, {"error": "Malformed X-IGWEL-STRAPSO-Grant"})
            return

        if not hmac.compare_digest(grant.get("payload_sha256", ""), payload_sha256):
            self._send_json(403, {"error": "Grant payload_sha256 mismatch"})
            return

        src_enclave = grant["source_enclave"]
        dst_enclave = grant["target_enclave"]
        src_tier = int(grant["source_tier"])
        dst_tier = int(grant["target_tier"])
        strapso_key_id = grant["strapso_key_id"]

        strapso_ok = verify_ed25519_hex(
            cfg["strapso_ed25519_pub_hex"], grant.get("strapso_sig", ""), grant_bytes
        )

        requires_tpi = dst_enclave in TPI_ENCLAVES
        tpi_ok = True
        if requires_tpi:
            op_sig = grant.get("operator_sig", "")
            op_pub = cfg["operator_ed25519_pub_hex"]
            distinct_keys = not hmac.compare_digest(op_pub.lower(), cfg["strapso_ed25519_pub_hex"].lower())
            tpi_ok = (
                bool(op_sig)
                and distinct_keys
                and verify_ed25519_hex(op_pub, op_sig, grant_bytes)
            )

        effective_cosigned = strapso_ok and tpi_ok
        cds_result = self._run_cds_guard(
            src_enclave,
            dst_enclave,
            src_tier,
            dst_tier,
            effective_cosigned,
            strapso_key_id,
            payload_sha256,
        )

        worm_headers = {
            "X-IGWEL-WORM-Chain-Hash": cds_result["chain_hash"],
            "X-IGWEL-Ed25519-Receipt": cds_result["ed25519_receipt"],
        }

        if not effective_cosigned or not cds_result.get("mls_allowed", False):
            self._send_json(
                403,
                {
                    "error": "IGWEL MLS/TPI policy violation logged to WORM ledger",
                    "requires_tpi": requires_tpi,
                    "strapso_verified": strapso_ok,
                    "tpi_verified": tpi_ok,
                    "worm_seq_id": cds_result["worm_seq_id"],
                    "chain_hash": cds_result["chain_hash"],
                },
                extra_headers=worm_headers,
            )
            return

        edam_source = payload.get("spec")
        models_dir = cfg["models_dir"]
        os.makedirs(models_dir, exist_ok=True)
        model_path = os.path.join(models_dir, f"{model_name}.edam")
        if edam_source:
            with open(model_path, "w", encoding="utf-8") as fh:
                fh.write(edam_source)

        profile = "--full" if payload.get("profile") == "full" else "--fast"
        if cfg.get("dry_run", False):
            synth_out = {
                "exit_code": 0,
                "stdout": f"[DRY-RUN] Verified EDAM spec saved at {model_path} (profile={profile})",
                "stderr": "",
                "worm_seq_id": cds_result["worm_seq_id"],
                "chain_hash": cds_result["chain_hash"],
                "ed25519_receipt": cds_result["ed25519_receipt"],
            }
            self._send_json(200, synth_out, extra_headers=worm_headers)
            return

        proc = subprocess.run(
            [cfg["edam_auto_bin"], "synth", profile, model_name],
            capture_output=True,
            text=True,
            timeout=1200,
        )
        self._send_json(
            200 if proc.returncode == 0 else 500,
            {
                "exit_code": proc.returncode,
                "stdout": proc.stdout,
                "stderr": proc.stderr,
                "worm_seq_id": cds_result["worm_seq_id"],
                "chain_hash": cds_result["chain_hash"],
                "ed25519_receipt": cds_result["ed25519_receipt"],
            },
            extra_headers=worm_headers,
        )


def load_config_from_env() -> dict:
    secret = os.environ.get("EDAM_WS_SECRET", "")
    if len(secret) < 32:
        raise RuntimeError("EDAM_WS_SECRET must be set to a >=32-char hex secret")
    return {
        "host": os.environ.get("IGWEL_BRIDGE_HOST", "127.0.0.1"),
        "port": int(os.environ.get("IGWEL_BRIDGE_PORT", "5055")),
        "hmac_secret": secret,
        "cds_guard_bin": os.environ.get("IGWEL_CDS_GUARD_BIN", "./build/igwel_strap1_cds_guard"),
        "worm_db_path": os.environ.get("IGWEL_WORM_DB", "./build/igwel_worm.sqlite3"),
        "gateway_ed25519_priv_hex": os.environ["IGWEL_GATEWAY_ED25519_PRIV_HEX"],
        "strapso_ed25519_pub_hex": os.environ["IGWEL_STRAPSO_ED25519_PUB_HEX"],
        "operator_ed25519_pub_hex": os.environ["IGWEL_OPERATOR_ED25519_PUB_HEX"],
        "models_dir": os.path.expanduser(os.environ.get("EDAM_MODELS_DIR", "~/.local/share/edam-studio/models")),
        "edam_auto_bin": os.path.expanduser(os.environ.get("EDAM_AUTO_BIN", "~/.local/bin/edam-auto")),
        "dry_run": os.environ.get("EDAM_SYNTH_DRY_RUN", "0") == "1",
        "verbose": os.environ.get("IGWEL_BRIDGE_VERBOSE", "0") == "1",
    }


if __name__ == "__main__":
    config = load_config_from_env()
    server = IgwelEdamServer((config["host"], config["port"]), IgwelEdamHandler, config)
    server.serve_forever()
