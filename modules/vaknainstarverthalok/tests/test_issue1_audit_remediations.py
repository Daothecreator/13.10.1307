#!/usr/bin/env python3
"""Regression & Security Verification Suite for Issue #1 Audit Findings (`docs/issue-1-verification-audit.md`).

Proves:
1. Signatures and DID documents produced by the historical public-constant-derivable Ed25519 key
   (`z6Mkw41YumZuCaRG7sSyr43tCkVUCLfV4a9EKEaPcDuxk9Jh`) are deterministically REJECTED.
2. Private key files located inside the Git repository tree are rejected with `PermissionError`.
3. Committed `policy/DID_DOCUMENT.json` and `policy/FLA_POL_2026_ZA01_CTO_POLICY.json` verify
   cleanly using strictly their published non-revoked public key (zero private key needed).
4. `initialize_and_verify_expanded_issue_tracker()` refuses to unlink or overwrite any existing
   file (`FileExistsError`), preserving existing WORM/audit database bytes untouched.
5. `DualSigner()` in `reality-verification-engine` generates non-derivable CSPRNG keys when no
   seed file or secret env var is passed.
6. All L01–L10 taxonomy entries use truthful evidence-tiered statuses (`IMPLEMENTED_LOCALLY_VERIFIED`,
   `IMPLEMENTED_PARTIAL_VERIFIED`, `IMPLEMENTED`) with zero overclaimed `ACTIVE_VERIFIED` labels.
"""

from __future__ import annotations

import hashlib
import hmac
import json
from pathlib import Path
import sys
import tempfile
import unittest

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat

ROOT_DIR = Path(__file__).resolve().parent.parent
ENGINE_DIR = ROOT_DIR / "reality-verification-engine"
for _p in (ROOT_DIR, ENGINE_DIR):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

from core.crypto.bica_seal import DualSigner
from governance.issue_tracker import (
    EXPANDED_TAXONOMY_ISSUES,
    initialize_and_verify_expanded_issue_tracker,
)
from policy.pol_did_engine import (
    ACTIVATION_CODE,
    GAIA_ID,
    ORIGINATOR_URN,
    POLICY_ID,
    PRIMARY_DID,
    PRINCIPAL_EMAIL,
    RevokedKeyError,
    assert_pubkey_not_revoked,
    b64url_nopad,
    base58btc_encode,
    canonical_jcs,
    encode_multibase_ed25519_pub,
    load_or_provision_signing_keypair,
    sign_document_ed25519,
    verify_pol_and_did,
    verify_signed_document_ed25519,
)


def _reconstruct_compromised_legacy_key() -> tuple[Ed25519PrivateKey, bytes]:
    """Reconstruct the historical public-constant-derived key solely to test that it is blocked."""
    ikm = f"{ORIGINATOR_URN}|GAIA:{GAIA_ID}|EMAIL:{PRINCIPAL_EMAIL}|{ACTIVATION_CODE}".encode("utf-8")
    salt = f"{POLICY_ID}|W3C-DID-CORE-V1|VAKNAINSTARVERTHALOK".encode("utf-8")
    prk = hmac.new(salt, ikm, hashlib.sha256).digest()
    seed32 = hmac.new(prk, b"ED25519-ASSERTION-METHOD-V1\x01", hashlib.sha256).digest()
    priv = Ed25519PrivateKey.from_private_bytes(seed32)
    pub_bytes = priv.public_key().public_bytes(Encoding.Raw, PublicFormat.Raw)
    return priv, pub_bytes


class TestIssue1AuditRemediations(unittest.TestCase):
    def test_compromised_derivable_key_is_permanently_rejected(self) -> None:
        legacy_priv, legacy_pub = _reconstruct_compromised_legacy_key()
        self.assertEqual(
            encode_multibase_ed25519_pub(legacy_pub),
            "z6Mkw41YumZuCaRG7sSyr43tCkVUCLfV4a9EKEaPcDuxk9Jh",
        )

        # 1. Revocation guard blocks the public key directly
        with self.assertRaises(RevokedKeyError):
            assert_pubkey_not_revoked(legacy_pub)

        # 2. Signing helper refuses to sign with the revoked private key
        sample_doc = {"id": PRIMARY_DID, "test": "revoked-key-attempt"}
        with self.assertRaises(RevokedKeyError):
            sign_document_ed25519(sample_doc, legacy_priv, f"{PRIMARY_DID}#key-ed25519-1")

        # 3. Even if an attacker manually crafts a mathematically valid Ed25519 signature
        #    using the compromised key, `verify_signed_document_ed25519` and `verify_pol_and_did` REJECT it!
        proof_opts = {
            "created": "2026-12-05T00:00:00Z",
            "proofPurpose": "assertionMethod",
            "type": "Ed25519Signature2020",
            "verificationMethod": f"{PRIMARY_DID}#key-ed25519-1",
        }
        forged_doc = {
            "id": PRIMARY_DID,
            "verificationMethod": [
                {
                    "id": f"{PRIMARY_DID}#key-ed25519-1",
                    "type": "Ed25519VerificationKey2020",
                    "controller": PRIMARY_DID,
                    "publicKeyMultibase": encode_multibase_ed25519_pub(legacy_pub),
                },
                {
                    "id": f"{PRIMARY_DID}#key-jwk-1",
                    "type": "JsonWebKey2020",
                    "controller": PRIMARY_DID,
                    "publicKeyJwk": {"crv": "Ed25519", "kty": "OKP", "x": b64url_nopad(legacy_pub)},
                },
            ],
        }
        sig_input = (
            hashlib.sha256(canonical_jcs(proof_opts)).digest()
            + hashlib.sha256(canonical_jcs(forged_doc)).digest()
        )
        sig_bytes = legacy_priv.sign(sig_input)
        forged_signed = {
            **forged_doc,
            "proof": {
                **proof_opts,
                "proofValue": "z" + base58btc_encode(sig_bytes),
                "jwsDetachedB64Url": b64url_nopad(sig_bytes),
                "documentSha256": hashlib.sha256(canonical_jcs(forged_doc)).hexdigest(),
            },
        }

        self.assertFalse(verify_signed_document_ed25519(forged_signed, legacy_pub))
        with self.assertRaises(RevokedKeyError):
            verify_signed_document_ed25519(forged_signed, legacy_pub, raise_on_revoked=True)

        with tempfile.TemporaryDirectory() as tmp:
            tdir = Path(tmp)
            (tdir / "DID_DOCUMENT.json").write_text(json.dumps(forged_signed), encoding="utf-8")
            (tdir / "FLA_POL_2026_ZA01_CTO_POLICY.json").write_text(json.dumps(forged_signed), encoding="utf-8")
            with self.assertRaises(RevokedKeyError):
                verify_pol_and_did(tdir)

    def test_committed_did_and_policy_verify_without_private_key_and_forbid_in_repo_secrets(self) -> None:
        # Must refuse storing or reading private key files inside the repository tree
        with self.assertRaises(PermissionError):
            load_or_provision_signing_keypair(key_file=ROOT_DIR / "policy" / "forbidden_in_repo.seed", provision_if_missing=True)

        # Public-key-only verification of committed policy artifacts succeeds
        res = verify_pol_and_did(ROOT_DIR / "policy")
        self.assertTrue(res["ed25519_signatures_verified"])
        self.assertTrue(res["revoked_derivable_key_blocked"])
        self.assertNotEqual(
            res["public_key_multibase"],
            "z6Mkw41YumZuCaRG7sSyr43tCkVUCLfV4a9EKEaPcDuxk9Jh",
        )

    def test_issue_tracker_never_deletes_existing_database(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            existing_db = Path(tmp) / "precious_worm_audit.db"
            sentinel_bytes = b"IMMUTABLE_EXISTING_WORM_DATABASE_PAYLOAD_DO_NOT_DELETE"
            existing_db.write_bytes(sentinel_bytes)

            with self.assertRaises(FileExistsError):
                initialize_and_verify_expanded_issue_tracker(existing_db)

            # Every single byte of the existing file MUST remain intact!
            self.assertTrue(existing_db.exists())
            self.assertEqual(existing_db.read_bytes(), sentinel_bytes)

            # Initializing a genuinely non-existent path succeeds cleanly
            fresh_db = Path(tmp) / "fresh_tracker.db"
            summary = initialize_and_verify_expanded_issue_tracker(fresh_db)
            self.assertTrue(summary["all_ed25519_receipts_valid"])
            self.assertTrue(summary["worm_sqlstate_55000_verified"])

    def test_dual_signer_uses_csprng_and_taxonomy_uses_truthful_statuses(self) -> None:
        s1 = DualSigner()
        s2 = DualSigner()
        self.assertNotEqual(s1.ed25519_pubkey_hex, s2.ed25519_pubkey_hex)
        self.assertNotEqual(s1.sphincs_pubkey_hex, s2.sphincs_pubkey_hex)

        allowed_statuses = {
            "IMPLEMENTED_LOCALLY_VERIFIED",
            "IMPLEMENTED_PARTIAL_VERIFIED",
            "IMPLEMENTED",
        }
        for item in EXPANDED_TAXONOMY_ISSUES:
            self.assertIn(
                item["status"],
                allowed_statuses,
                f"Layer {item['layer']} has unsubstantiated status {item['status']}",
            )


if __name__ == "__main__":
    unittest.main(verbosity=2)
