#!/usr/bin/env python3
"""Verified Domain Execution Bundle Loader (`VAKNAINSTARVERTHALOK-1.0.zip`).

Packages (deterministically from repo sources if not yet built) and dynamically mounts
`bundles/VAKNAINSTARVERTHALOK-1.0.zip` only after verifying `SHA-256`, `SHA3-256`, and
`BLAKE2b-256` (`CIDv1`) of every extracted file against the Dual-Signed bundle manifest
and sealing the mount receipt into the WORM ledger.
"""

from __future__ import annotations

import json
import zipfile
from pathlib import Path
from typing import Any

from core.crypto.bica_seal import (
    DualSigner,
    cidv1_blake2b_256,
    jcs_canonicalize,
    sha256_hex,
    sha3_256_hex,
    verify_dual_seal,
)
from core.spatiotemporal.chronometry import format_utc_iso_ns
from storage.worm_ledger import WormLedger


class BundleVerificationError(RuntimeError):
    """Raised if any file inside `VAKNAINSTARVERTHALOK-1.0.zip` fails SHA3-256 / BLAKE2b-256 verification."""


class VaknainBundleBridge:
    """Deterministic builder & verified manifest loader for `VAKNAINSTARVERTHALOK-1.0.zip`."""

    CURATED_DOMAIN_PATHS = [
        "policy/pol_did_engine.py",
        "governance/issue_tracker.py",
        "contracts/STRAP1EnclaveNetwork.sol",
        "formal/UniversalFormalSpec.lean",
        "substrates/corpora/zafla_wp_2026_1130_rev1_272.json",
    ]

    def __init__(self, engine_root: Path, signer: DualSigner | None = None):
        self.engine_root = engine_root
        self.repo_root = engine_root.parent
        self.bundle_zip_path = engine_root / "bundles" / "VAKNAINSTARVERTHALOK-1.0.zip"
        self.mount_dir = engine_root / "runtime" / "mounted_vaknain_1_0"
        self.signer = signer or DualSigner()

    def ensure_deterministic_bundle(self) -> Path:
        """Build `bundles/VAKNAINSTARVERTHALOK-1.0.zip` deterministically from active repo sources if missing."""
        if self.bundle_zip_path.exists():
            return self.bundle_zip_path

        self.bundle_zip_path.parent.mkdir(parents=True, exist_ok=True)
        files_manifest: list[dict[str, Any]] = []
        payload_blobs: list[tuple[str, bytes]] = []

        for rel_str in self.CURATED_DOMAIN_PATHS:
            src_path = self.repo_root / rel_str
            if not src_path.exists():
                continue
            raw = src_path.read_bytes()
            payload_blobs.append((rel_str, raw))
            files_manifest.append(
                {
                    "path": rel_str,
                    "size_bytes": len(raw),
                    "sha256": sha256_hex(raw),
                    "sha3_256": sha3_256_hex(raw),
                    "cid_blake2b": cidv1_blake2b_256(raw),
                }
            )

        manifest_body = {
            "bundle_name": "VAKNAINSTARVERTHALOK-1.0",
            "policy_anchor": "FLA-POL-2026-ZA01",
            "files": files_manifest,
        }
        _, dual_seal = self.signer.sign_jcs(manifest_body)
        signed_manifest = {
            "manifest_body": manifest_body,
            "dual_seal": dual_seal.to_dict(),
        }

        det_dt = (2026, 1, 1, 0, 0, 0)
        with zipfile.ZipFile(self.bundle_zip_path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
            for rel_str, raw in payload_blobs:
                zi = zipfile.ZipInfo(filename=rel_str, date_time=det_dt)
                zi.external_attr = 0o644 << 16
                zf.writestr(zi, raw)
            m_zi = zipfile.ZipInfo(filename="BUNDLE_MANIFEST.json", date_time=det_dt)
            m_zi.external_attr = 0o644 << 16
            zf.writestr(m_zi, json.dumps(signed_manifest, indent=2, sort_keys=True).encode("utf-8"))

        return self.bundle_zip_path

    def verify_and_mount(self, worm_ledger: WormLedger | None = None, tx_utc_ns: int = 0) -> dict[str, Any]:
        """Extract `VAKNAINSTARVERTHALOK-1.0.zip` and verify every file's SHA3-256 & BLAKE2b-256 CID."""
        bundle_path = self.ensure_deterministic_bundle()
        self.mount_dir.mkdir(parents=True, exist_ok=True)

        with zipfile.ZipFile(bundle_path, "r") as zf:
            if "BUNDLE_MANIFEST.json" not in zf.namelist():
                raise BundleVerificationError("Missing BUNDLE_MANIFEST.json in VAKNAINSTARVERTHALOK-1.0.zip")
            signed_manifest = json.loads(zf.read("BUNDLE_MANIFEST.json").decode("utf-8"))
            manifest_body = signed_manifest["manifest_body"]
            dual_seal = signed_manifest["dual_seal"]

            seal_check = verify_dual_seal(jcs_canonicalize(manifest_body), dual_seal)
            if not seal_check["verified"]:
                raise BundleVerificationError(f"Bundle Dual-Signature verification failed: {seal_check}")

            verified_files: list[dict[str, Any]] = []
            for entry in manifest_body.get("files", []):
                rel = entry["path"]
                # Prevent ZipSlip path traversal
                dest = (self.mount_dir / rel).resolve()
                if not str(dest).startswith(str(self.mount_dir.resolve())):
                    raise BundleVerificationError(f"Unsafe path in bundle: {rel}")
                raw = zf.read(rel)
                s256 = sha256_hex(raw)
                s3 = sha3_256_hex(raw)
                cid = cidv1_blake2b_256(raw)
                if s256 != entry["sha256"] or s3 != entry["sha3_256"] or cid != entry["cid_blake2b"]:
                    raise BundleVerificationError(f"Cryptographic hash mismatch on bundle file {rel}")
                dest.parent.mkdir(parents=True, exist_ok=True)
                dest.write_bytes(raw)
                verified_files.append({"path": rel, "sha3_256": s3, "cid_blake2b": cid, "size_bytes": len(raw)})

        bundle_bytes = bundle_path.read_bytes()
        report: dict[str, Any] = {
            "bundle_name": "VAKNAINSTARVERTHALOK-1.0.zip",
            "bundle_sha3_256": sha3_256_hex(bundle_bytes),
            "bundle_cid_blake2b": cidv1_blake2b_256(bundle_bytes),
            "dual_signature_verified": True,
            "verified_file_count": len(verified_files),
            "verified_files": verified_files,
        }

        if worm_ledger is not None:
            iso = format_utc_iso_ns(tx_utc_ns) if tx_utc_ns else "2026-01-01T00:00:00.000000000Z"
            worm_rec = worm_ledger.append_fact(
                source_uri="bundle://VAKNAINSTARVERTHALOK-1.0.zip",
                payload_obj=report,
                valid_time_start=iso,
                valid_time_end=iso,
                record_kind="VERIFIED_BUNDLE_MOUNT",
                tx_time_iso=iso,
                detect_retroactive_mutation=False,
            )
            report["worm_mount_seq_id"] = worm_rec["seq_id"]
            report["worm_mount_seal_hash"] = worm_rec["seal_hash"]

        return report
