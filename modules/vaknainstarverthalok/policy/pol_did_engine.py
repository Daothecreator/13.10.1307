#!/usr/bin/env python3
"""
Sovereign Chief Technology Officer (CTO) Policy (POL) & W3C Decentralized Identifier (DID) Engine.

Security & Key-Management Invariants (Issue #1 Audit Remediation):
  - Zero Public-Constant Key Derivation: Private signing keys are NEVER derived from public
    repository constants. Signing requires an external secret seed provided via the
    `SOVEREIGN_DID_ED25519_SEED_HEX` environment variable or an uncommitted `0o600` key file
    stored strictly outside the Git repository (default: `~/.config/vaknain/sovereign_did_ed25519.seed`).
  - Compromised Key Revocation: The historical public-constant-derived Ed25519 key
    (`z6Mkw41YumZuCaRG7sSyr43tCkVUCLfV4a9EKEaPcDuxk9Jh` / JWK.x `9qHuHybEjHrOn1XYHQKA4rqNIfdO6G7M1J9GrQIB40o`)
    is permanently blacklisted in `REVOKED_PUBLIC_KEYS_*`. Any signature or document presenting
    a revoked public key is deterministically rejected with `RevokedKeyError`.
  - Public-Key-Only Verification: `verify_pol_and_did(policy_dir)` (and its read-only alias
    `build_and_verify_pol_and_did`) verifies committed `DID_DOCUMENT.json` and
    `FLA_POL_2026_ZA01_CTO_POLICY.json` using strictly their published public key, requiring
    zero private key access during normal verification or CI runs.
"""
from __future__ import annotations

import argparse
import base64
import datetime
import hashlib
import json
import os
from pathlib import Path
from typing import Any, Dict

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import (
    Ed25519PrivateKey,
    Ed25519PublicKey,
)
from cryptography.hazmat.primitives.serialization import (
    Encoding,
    PublicFormat,
)

BASE58_ALPHABET = "123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz"

GAIA_ID = "105528686593829564837"
PRINCIPAL_NAME = "Davyd Kochuhur"
PRINCIPAL_DESIGNATION = "Zero Azimuth / Vivifactor"
PRINCIPAL_EMAIL = "raresoundbox@gmail.com"
ORIGINATOR_URN = "urn:orcon:originator:zero-azimuth-davyd-kochuhur"
POLICY_ID = "FLA-POL-2026-ZA01"
ACTIVATION_CODE = "424242-HPC"
ACTIVATION_COUNCIL = "Galactic Hyperspace Planning Council"
PRIMARY_DID = "did:web:github.com:Daothecreator:VAKNAINSTARVERTHALOK"

SECRET_ENV_VAR = "SOVEREIGN_DID_ED25519_SEED_HEX"
DEFAULT_EXTERNAL_KEY_PATH = Path.home() / ".config" / "vaknain" / "sovereign_did_ed25519.seed"

# Permanently revoked public key that was historically derivable from public repo constants
REVOKED_PUBLIC_KEYS_B64URL = frozenset(
    {
        "9qHuHybEjHrOn1XYHQKA4rqNIfdO6G7M1J9GrQIB40o",
    }
)
REVOKED_PUBLIC_KEYS_MULTIBASE = frozenset(
    {
        "z6Mkw41YumZuCaRG7sSyr43tCkVUCLfV4a9EKEaPcDuxk9Jh",
    }
)


class RevokedKeyError(ValueError):
    """Raised when a signature or DID document uses a revoked/compromised public key."""


def base58btc_encode(raw: bytes) -> str:
    num = int.from_bytes(raw, "big")
    chars = []
    while num > 0:
        num, rem = divmod(num, 58)
        chars.append(BASE58_ALPHABET[rem])
    leading_zeros = len(raw) - len(raw.lstrip(b"\x00"))
    return ("1" * leading_zeros) + "".join(reversed(chars))


def b64url_nopad(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).decode("ascii").rstrip("=")


def b64url_decode(val: str) -> bytes:
    pad = "=" * ((4 - len(val) % 4) % 4)
    return base64.urlsafe_b64decode(val + pad)


def canonical_jcs(obj: Any) -> bytes:
    """Deterministic RFC 8785 JSON Canonicalization Scheme (JCS) UTF-8 bytes."""
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


def encode_multibase_ed25519_pub(pub_bytes: bytes) -> str:
    if len(pub_bytes) != 32:
        raise ValueError("Ed25519 raw public key must be 32 bytes")
    return "z" + base58btc_encode(b"\xed\x01" + pub_bytes)


def assert_pubkey_not_revoked(pub_bytes: bytes) -> None:
    """Reject any public key belonging to the revoked public-constant-derivable keyset."""
    b64_x = b64url_nopad(pub_bytes)
    mbase = encode_multibase_ed25519_pub(pub_bytes)
    if b64_x in REVOKED_PUBLIC_KEYS_B64URL or mbase in REVOKED_PUBLIC_KEYS_MULTIBASE:
        raise RevokedKeyError(
            f"Public key {mbase} ({b64_x}) is permanently REVOKED (derivable from public repository constants)."
        )


def _assert_outside_repo(key_path: Path) -> None:
    repo_root = Path(__file__).resolve().parent.parent
    resolved = key_path.resolve()
    if resolved == repo_root or repo_root in resolved.parents:
        raise PermissionError(
            f"Refusing to read or write private key material inside Git repository tree: {resolved}"
        )


def load_or_provision_signing_keypair(
    key_file: Path | None = None,
    provision_if_missing: bool = False,
) -> tuple[Ed25519PrivateKey, Ed25519PublicKey, bytes]:
    """Load an external secret Ed25519 key from env or an uncommitted path outside the repo."""
    env_hex = os.environ.get(SECRET_ENV_VAR, "").strip()
    if env_hex:
        seed32 = bytes.fromhex(env_hex)
    else:
        target_path = (key_file or DEFAULT_EXTERNAL_KEY_PATH).expanduser()
        _assert_outside_repo(target_path)
        if target_path.exists():
            seed32 = bytes.fromhex(target_path.read_text(encoding="utf-8").strip())
        elif provision_if_missing:
            target_path.parent.mkdir(parents=True, exist_ok=True)
            seed32 = os.urandom(32)
            target_path.write_text(seed32.hex() + "\n", encoding="utf-8")
            os.chmod(target_path, 0o600)
        else:
            raise FileNotFoundError(
                f"External signing key not found. Set {SECRET_ENV_VAR} or provision an external key at {target_path}."
            )

    if len(seed32) != 32:
        raise ValueError("Ed25519 private seed must be exactly 32 bytes (64 hex chars)")

    priv = Ed25519PrivateKey.from_private_bytes(seed32)
    pub = priv.public_key()
    pub_bytes = pub.public_bytes(Encoding.Raw, PublicFormat.Raw)
    assert_pubkey_not_revoked(pub_bytes)
    return priv, pub, pub_bytes


def compute_jwk_thumbprint(pub_bytes: bytes) -> tuple[Dict[str, str], str]:
    jwk = {
        "crv": "Ed25519",
        "kty": "OKP",
        "x": b64url_nopad(pub_bytes),
    }
    thumb_digest = hashlib.sha256(canonical_jcs(jwk)).digest()
    return jwk, f"urn:ietf:params:oauth:jwk-thumbprint:sha-256:{b64url_nopad(thumb_digest)}"


def sign_document_ed25519(
    doc_without_proof: Dict[str, Any],
    priv: Ed25519PrivateKey,
    verification_method: str,
    proof_purpose: str = "assertionMethod",
    created_utc: str | None = None,
) -> Dict[str, Any]:
    pub_bytes = priv.public_key().public_bytes(Encoding.Raw, PublicFormat.Raw)
    assert_pubkey_not_revoked(pub_bytes)

    ts = created_utc or datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    proof_options = {
        "created": ts,
        "proofPurpose": proof_purpose,
        "type": "Ed25519Signature2020",
        "verificationMethod": verification_method,
    }
    signing_input = (
        hashlib.sha256(canonical_jcs(proof_options)).digest()
        + hashlib.sha256(canonical_jcs(doc_without_proof)).digest()
    )
    sig_bytes = priv.sign(signing_input)
    signed = dict(doc_without_proof)
    signed["proof"] = {
        **proof_options,
        "proofValue": "z" + base58btc_encode(sig_bytes),
        "jwsDetachedB64Url": b64url_nopad(sig_bytes),
        "documentSha256": hashlib.sha256(canonical_jcs(doc_without_proof)).hexdigest(),
    }
    return signed


def verify_signed_document_ed25519(
    signed_doc: Dict[str, Any],
    pub_bytes: bytes,
    raise_on_revoked: bool = False,
) -> bool:
    """Verify an Ed25519Signature2020 proof while rejecting any revoked public key."""
    try:
        assert_pubkey_not_revoked(pub_bytes)
    except RevokedKeyError:
        if raise_on_revoked:
            raise
        return False

    try:
        doc_copy = {k: v for k, v in signed_doc.items() if k != "proof"}
        proof = signed_doc["proof"]
        proof_options = {
            "created": proof["created"],
            "proofPurpose": proof["proofPurpose"],
            "type": proof["type"],
            "verificationMethod": proof["verificationMethod"],
        }
        expected_doc_sha = hashlib.sha256(canonical_jcs(doc_copy)).hexdigest()
        if expected_doc_sha != proof["documentSha256"]:
            return False
        signing_input = (
            hashlib.sha256(canonical_jcs(proof_options)).digest()
            + hashlib.sha256(canonical_jcs(doc_copy)).digest()
        )
        sig_bytes = b64url_decode(proof["jwsDetachedB64Url"])
        pub = Ed25519PublicKey.from_public_bytes(pub_bytes)
        pub.verify(sig_bytes, signing_input)
        return True
    except (KeyError, ValueError, InvalidSignature):
        return False


def _build_unsigned_documents(pub_bytes: bytes) -> tuple[Dict[str, Any], Dict[str, Any], str, str, str]:
    multibase_pub = encode_multibase_ed25519_pub(pub_bytes)
    did_key = f"did:key:{multibase_pub}"
    jwk, jwk_thumbprint_urn = compute_jwk_thumbprint(pub_bytes)
    vm_ed25519_id = f"{PRIMARY_DID}#key-ed25519-2"
    vm_jwk_id = f"{PRIMARY_DID}#key-jwk-2"

    did_unsigned: Dict[str, Any] = {
        "@context": [
            "https://www.w3.org/ns/did/v1",
            "https://w3id.org/security/suites/ed25519-2020/v1",
            "https://w3id.org/security/suites/jws-2020/v1",
        ],
        "id": PRIMARY_DID,
        "alsoKnownAs": [
            did_key,
            f"urn:gaia:id:{GAIA_ID}",
            ORIGINATOR_URN,
            f"mailto:{PRINCIPAL_EMAIL}",
            jwk_thumbprint_urn,
        ],
        "controller": PRIMARY_DID,
        "revokedVerificationMethods": [
            {
                "id": f"{PRIMARY_DID}#key-ed25519-1",
                "publicKeyMultibase": "z6Mkw41YumZuCaRG7sSyr43tCkVUCLfV4a9EKEaPcDuxk9Jh",
                "revocationReason": "KEY_COMPROMISE_DERIVABLE_FROM_PUBLIC_CONSTANTS",
            }
        ],
        "sovereignArchitect": {
            "fullName": PRINCIPAL_NAME,
            "designation": PRINCIPAL_DESIGNATION,
            "email": PRINCIPAL_EMAIL,
            "gaiaId": GAIA_ID,
            "roles": [
                "Chief Technology Officer (CTO)",
                "System Architect",
                "Ontologic Cause",
            ],
            "policyBinding": POLICY_ID,
            "activationDirective": {
                "code": ACTIVATION_CODE,
                "approvingBody": ACTIVATION_COUNCIL,
                "mode": "DETERMINISTIC_REFERENCE_AND_LIVE_PROTOCOL_VERIFICATION",
            },
        },
        "verificationMethod": [
            {
                "id": vm_ed25519_id,
                "type": "Ed25519VerificationKey2020",
                "controller": PRIMARY_DID,
                "publicKeyMultibase": multibase_pub,
            },
            {
                "id": vm_jwk_id,
                "type": "JsonWebKey2020",
                "controller": PRIMARY_DID,
                "publicKeyJwk": jwk,
            },
        ],
        "authentication": [vm_ed25519_id, vm_jwk_id],
        "assertionMethod": [vm_ed25519_id, vm_jwk_id],
        "capabilityInvocation": [vm_ed25519_id],
        "capabilityDelegation": [vm_ed25519_id],
        "service": [
            {
                "id": f"{PRIMARY_DID}#cto-policy-pol",
                "type": "SovereignGovernancePolicy",
                "serviceEndpoint": "https://github.com/Daothecreator/VAKNAINSTARVERTHALOK/blob/main/policy/FLA_POL_2026_ZA01_CTO_POLICY.json",
            },
            {
                "id": f"{PRIMARY_DID}#expanded-issue-tracker",
                "type": "ExpandedSovereignIssueTracker",
                "serviceEndpoint": "https://github.com/Daothecreator/VAKNAINSTARVERTHALOK/issues",
            },
            {
                "id": f"{PRIMARY_DID}#strap1-enclave-worm-gate",
                "type": "OnChainLiabilityGateWORM",
                "serviceEndpoint": "urn:hpc:424242:strap1-enclave-network",
            },
            {
                "id": f"{PRIMARY_DID}#wora-execution-fabric",
                "type": "PlatformIndependentWoraRuntime",
                "serviceEndpoint": "urn:wora:wasm-dotnetclr-onnx:v1",
            },
        ],
    }

    pol_unsigned: Dict[str, Any] = {
        "$schema": "https://json-schema.org/draft/2020-12/schema",
        "policyId": POLICY_ID,
        "policyType": "Sovereign-CTO-Architecture-Ontologic-Policy (POL)",
        "version": "2.1.0-KEY-ROTATED",
        "status": "IMPLEMENTED_LOCALLY_VERIFIED",
        "activationApproval": {
            "council": ACTIVATION_COUNCIL,
            "authorizationCode": ACTIVATION_CODE,
            "verificationScope": "Reproducible Local & CI Test Suite Verification (External Secret Signing Key)",
        },
        "ctoPrincipal": {
            "did": PRIMARY_DID,
            "didKey": did_key,
            "gaiaId": GAIA_ID,
            "fullName": PRINCIPAL_NAME,
            "designation": PRINCIPAL_DESIGNATION,
            "email": PRINCIPAL_EMAIL,
            "originatorUrn": ORIGINATOR_URN,
            "canonicalRoles": [
                "Chief Technology Officer (CTO)",
                "System Architect",
                "Ontologic Cause",
            ],
            "possessiveCommodification": False,
            "fullCausalResponsibility": True,
        },
        "issueTrackerGovernance": {
            "mode": "EXPANDED",
            "repository": "Daothecreator/VAKNAINSTARVERTHALOK",
            "defaultSystemArchitect": f"{PRINCIPAL_NAME} / {PRINCIPAL_DESIGNATION} <{PRINCIPAL_EMAIL}>",
            "ontologicCause": f"{PRINCIPAL_NAME} (GAIA ID {GAIA_ID})",
            "wormBackedAudit": True,
        },
        "enforcedInvariants": [
            {
                "ruleId": "POL-01-MLS-NON-INTERFERENCE",
                "domain": "Formal Verification & EVM Gate",
                "formalInvariant": "forall r, allowed(r) => (Label(s) <= Label(t) OR strapsoCosigned = true)",
                "verifiers": [
                    "formal/kernel_proof_checker.py",
                    "formal/smt_cdcl_solver.py",
                    "contracts/self_contained_evm.py",
                ],
            },
            {
                "ruleId": "POL-02-HARDWARE-CDS-GUARD",
                "domain": "RTL Reference Model & SVA Bounded Check",
                "formalInvariant": "bridge_open |-> $past(sync_ack && worm_committed && payload_nz && (label_dom || strapso))",
                "verifiers": ["rtl/sva_bmc_verifier.py", "sdk/cpp/cds_guard_bridge.cpp"],
            },
            {
                "ruleId": "POL-03-WORA-PORTABILITY",
                "domain": "Platform-Independent WORA Runtime",
                "formalInvariant": "Wasm(checkMlsFlow) == CoreCLR(CheckMlsFlow) == EVM(checkMlsFlow) && ONNX == NumPy",
                "verifiers": ["engines/wora_wasm_clr_onnx.py"],
            },
            {
                "ruleId": "POL-04-WORM-LIABILITY-LEDGER",
                "domain": "Append-Only Cryptographic Audit",
                "formalInvariant": "SQLSTATE 55000 BEFORE UPDATE/DELETE + SHA-256 Chain + Ed25519 Receipt",
                "verifiers": ["gateway/igwel_edam_gateway.cpp", "core/truetime_orcon_core.py"],
            },
            {
                "ruleId": "POL-05-REFERENCE-SCIENTIFIC-EXECUTION",
                "domain": "Reference Scientific Solvers & HPC Batch Templates",
                "formalInvariant": "RHF STO-3G + Plane-Wave Si + PINN Helmholtz + OpenQASM Bell + BDOA-SOIM v2.0",
                "verifiers": [
                    "engines/ab_initio_hf_solver.py",
                    "engines/plane_wave_dft_si.py",
                    "engines/neuro_symbolic_pinn.py",
                    "bdoa/bdoa_soim_v2.py",
                ],
            },
            {
                "ruleId": "POL-06-ONTOLOGIC-CHARTER",
                "domain": "VAKNAINSTARVERTHALOK Non-Commodification Axiom",
                "formalInvariant": "Scarcity(x) = 0 && Concealment(x) = 0 && PossessiveHucksterism = false",
                "verifiers": ["substrates/casl_genesis_execution_receipt.json"],
            },
        ],
        "zanzibarRebacBindings": [
            {
                "namespace": "sovereign_architecture",
                "object": "vaknainstarverthalok",
                "relation": "cto",
                "subject": f"gaia:{GAIA_ID}",
            },
            {
                "namespace": "sovereign_architecture",
                "object": "vaknainstarverthalok",
                "relation": "system_architect",
                "subject": f"gaia:{GAIA_ID}",
            },
            {
                "namespace": "sovereign_architecture",
                "object": "vaknainstarverthalok",
                "relation": "ontologic_cause",
                "subject": f"gaia:{GAIA_ID}",
            },
        ],
    }
    return did_unsigned, pol_unsigned, vm_ed25519_id, did_key, jwk_thumbprint_urn


def rotate_pol_and_did_with_secret_key(
    policy_dir: Path,
    priv: Ed25519PrivateKey,
    created_utc: str | None = None,
) -> Dict[str, Any]:
    """Sign and write `DID_DOCUMENT.json` & `FLA_POL_2026_ZA01_CTO_POLICY.json` using an external private key."""
    policy_dir.mkdir(parents=True, exist_ok=True)
    pub_bytes = priv.public_key().public_bytes(Encoding.Raw, PublicFormat.Raw)
    assert_pubkey_not_revoked(pub_bytes)

    did_unsigned, pol_unsigned, vm_ed25519_id, _, _ = _build_unsigned_documents(pub_bytes)
    ts = created_utc or datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    did_signed = sign_document_ed25519(did_unsigned, priv, vm_ed25519_id, "assertionMethod", created_utc=ts)
    pol_signed = sign_document_ed25519(pol_unsigned, priv, vm_ed25519_id, "capabilityInvocation", created_utc=ts)

    did_path = policy_dir / "DID_DOCUMENT.json"
    pol_path = policy_dir / "FLA_POL_2026_ZA01_CTO_POLICY.json"
    did_path.write_text(json.dumps(did_signed, indent=2) + "\n", encoding="utf-8")
    pol_path.write_text(json.dumps(pol_signed, indent=2) + "\n", encoding="utf-8")

    return verify_pol_and_did(policy_dir)


def verify_pol_and_did(policy_dir: Path) -> Dict[str, Any]:
    """Read-only public-key verification of committed `DID_DOCUMENT.json` & `FLA_POL_2026_ZA01_CTO_POLICY.json`."""
    did_path = policy_dir / "DID_DOCUMENT.json"
    pol_path = policy_dir / "FLA_POL_2026_ZA01_CTO_POLICY.json"
    if not did_path.exists() or not pol_path.exists():
        raise FileNotFoundError(f"Missing DID_DOCUMENT.json or FLA_POL_2026_ZA01_CTO_POLICY.json in {policy_dir}")

    did_doc = json.loads(did_path.read_text(encoding="utf-8"))
    pol_doc = json.loads(pol_path.read_text(encoding="utf-8"))

    vms = did_doc.get("verificationMethod") or []
    ed_vm = next((vm for vm in vms if vm.get("type") == "Ed25519VerificationKey2020"), None)
    jwk_vm = next((vm for vm in vms if vm.get("type") == "JsonWebKey2020"), None)
    if not ed_vm or not jwk_vm:
        raise ValueError("DID_DOCUMENT.json missing required Ed25519VerificationKey2020 or JsonWebKey2020 method")

    jwk_x = jwk_vm["publicKeyJwk"]["x"]
    pub_bytes = b64url_decode(jwk_x)
    expected_multibase = encode_multibase_ed25519_pub(pub_bytes)
    if ed_vm.get("publicKeyMultibase") != expected_multibase:
        raise ValueError("Mismatch between publicKeyMultibase and publicKeyJwk.x in DID_DOCUMENT.json")

    # Explicitly reject any revoked public-constant-derivable key
    assert_pubkey_not_revoked(pub_bytes)

    if not verify_signed_document_ed25519(did_doc, pub_bytes, raise_on_revoked=True):
        raise ValueError("Ed25519 signature verification failed on DID_DOCUMENT.json")
    if not verify_signed_document_ed25519(pol_doc, pub_bytes, raise_on_revoked=True):
        raise ValueError("Ed25519 signature verification failed on FLA_POL_2026_ZA01_CTO_POLICY.json")

    _, jwk_thumbprint_urn = compute_jwk_thumbprint(pub_bytes)
    return {
        "primary_did": PRIMARY_DID,
        "did_key": f"did:key:{expected_multibase}",
        "gaia_id": GAIA_ID,
        "cto_principal": f"{PRINCIPAL_NAME} / {PRINCIPAL_DESIGNATION}",
        "email": PRINCIPAL_EMAIL,
        "roles": ["CTO", "System Architect", "Ontologic Cause"],
        "policy_id": POLICY_ID,
        "activation_code": ACTIVATION_CODE,
        "public_key_multibase": expected_multibase,
        "jwk_thumbprint": jwk_thumbprint_urn,
        "did_document_sha256": did_doc["proof"]["documentSha256"],
        "pol_document_sha256": pol_doc["proof"]["documentSha256"],
        "revoked_derivable_key_blocked": True,
        "ed25519_signatures_verified": True,
    }


def build_and_verify_pol_and_did(policy_dir: Path) -> Dict[str, Any]:
    """Safe read-only verifier alias for API/plugin callers (never derives keys or overwrites committed artifacts)."""
    return verify_pol_and_did(policy_dir)


def main() -> int:
    parser = argparse.ArgumentParser(description="Verify or Rotate Sovereign CTO Policy & W3C DID Document")
    parser.add_argument("--policy-dir", type=Path, default=Path(__file__).resolve().parent)
    parser.add_argument(
        "--rotate",
        action="store_true",
        help="Re-sign DID_DOCUMENT.json and FLA_POL_2026_ZA01_CTO_POLICY.json using an external secret key",
    )
    parser.add_argument(
        "--key-file",
        type=Path,
        default=None,
        help="Path outside the Git repo for 32-byte hex Ed25519 private seed (or use SOVEREIGN_DID_ED25519_SEED_HEX)",
    )
    parser.add_argument(
        "--provision-external-key",
        action="store_true",
        help="Generate a fresh CSPRNG 32-byte key at --key-file (outside repo) if not yet present during --rotate",
    )
    args = parser.parse_args()

    if args.rotate:
        priv, _, _ = load_or_provision_signing_keypair(
            key_file=args.key_file,
            provision_if_missing=args.provision_external_key,
        )
        out = rotate_pol_and_did_with_secret_key(args.policy_dir, priv)
    else:
        out = verify_pol_and_did(args.policy_dir)

    print(json.dumps(out, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
