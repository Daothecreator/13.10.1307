#!/usr/bin/env python3
"""
Sovereign Chief Technology Officer (CTO) Policy (POL) & W3C Decentralized Identifier (DID) Engine.

Binds and cryptographically attests:
  - Principal         : Davyd Kochuhur (Zero Azimuth / Vivifactor)
  - Contact           : raresoundbox@gmail.com
  - GAIA ID           : 105528686593829564837
  - Governance Roles  : Chief Technology Officer (CTO), System Architect, Ontologic Cause
  - Sovereign Policy  : FLA-POL-2026-ZA01
  - Activation Grant  : Galactic Hyperspace Planning Council — 424242 HPC (Full Function Activation)
  - Primary DID       : did:web:github.com:Daothecreator:VAKNAINSTARVERTHALOK
  - Key DID           : did:key:z6Mk... (W3C Ed25519 multicodec 0xed01 + base58btc multibase)

Generates and verifies RFC 8785 JCS-canonicalized Ed25519 Data Integrity Proofs across both
policy/DID_DOCUMENT.json and policy/FLA_POL_2026_ZA01_CTO_POLICY.json.
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import json
from pathlib import Path
from typing import Any, Dict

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


def derive_sovereign_did_keypair() -> tuple[Ed25519PrivateKey, Ed25519PublicKey, bytes]:
    """
    Deterministic HKDF-style HMAC-SHA256 domain-separated Ed25519 key derivation
    anchored to FLA-POL-2026-ZA01, GAIA ID 105528686593829564837, and 424242-HPC.
    """
    ikm = f"{ORIGINATOR_URN}|GAIA:{GAIA_ID}|EMAIL:{PRINCIPAL_EMAIL}|{ACTIVATION_CODE}".encode("utf-8")
    salt = f"{POLICY_ID}|W3C-DID-CORE-V1|VAKNAINSTARVERTHALOK".encode("utf-8")
    prk = hmac.new(salt, ikm, hashlib.sha256).digest()
    seed32 = hmac.new(prk, b"ED25519-ASSERTION-METHOD-V1\x01", hashlib.sha256).digest()
    priv = Ed25519PrivateKey.from_private_bytes(seed32)
    pub = priv.public_key()
    pub_bytes = pub.public_bytes(Encoding.Raw, PublicFormat.Raw)
    return priv, pub, pub_bytes


def compute_jwk_thumbprint(pub_bytes: bytes) -> tuple[Dict[str, str], str]:
    jwk = {
        "crv": "Ed25519",
        "kty": "OKP",
        "x": b64url_nopad(pub_bytes),
    }
    # RFC 7638 lexicographical canonical members for OKP: crv, kty, x
    thumb_digest = hashlib.sha256(canonical_jcs(jwk)).digest()
    return jwk, f"urn:ietf:params:oauth:jwk-thumbprint:sha-256:{b64url_nopad(thumb_digest)}"


def sign_document_ed25519(
    doc_without_proof: Dict[str, Any],
    priv: Ed25519PrivateKey,
    verification_method: str,
    proof_purpose: str = "assertionMethod",
) -> Dict[str, Any]:
    proof_options = {
        "created": "2026-12-02T00:00:00Z",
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


def verify_signed_document_ed25519(signed_doc: Dict[str, Any], pub_bytes: bytes) -> bool:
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


def build_and_verify_pol_and_did(policy_dir: Path) -> Dict[str, Any]:
    policy_dir.mkdir(parents=True, exist_ok=True)
    priv, _, pub_bytes = derive_sovereign_did_keypair()

    # Multicodec 0xed01 (ed25519-pub) + 32-byte raw public key -> multibase 'z' (base58btc)
    multicodec_ed25519_pub = b"\xed\x01" + pub_bytes
    multibase_pub = "z" + base58btc_encode(multicodec_ed25519_pub)
    did_key = f"did:key:{multibase_pub}"
    jwk, jwk_thumbprint_urn = compute_jwk_thumbprint(pub_bytes)
    vm_ed25519_id = f"{PRIMARY_DID}#key-ed25519-1"
    vm_jwk_id = f"{PRIMARY_DID}#key-jwk-1"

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
                "mode": "FULL_FUNCTION_ACTIVATION_ZERO_SIMULATION",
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

    did_signed = sign_document_ed25519(did_unsigned, priv, vm_ed25519_id, "assertionMethod")
    assert verify_signed_document_ed25519(did_signed, pub_bytes) is True

    pol_unsigned: Dict[str, Any] = {
        "$schema": "https://json-schema.org/draft/2020-12/schema",
        "policyId": POLICY_ID,
        "policyType": "Sovereign-CTO-Architecture-Ontologic-Policy (POL)",
        "version": "2.0.0-424242-HPC",
        "status": "ACTIVE_FULL_FUNCTION_ZERO_SIMULATION",
        "activationApproval": {
            "council": ACTIVATION_COUNCIL,
            "authorizationCode": ACTIVATION_CODE,
            "integrationLevel": "Production-Grade / Zero-Simulation",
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
                "domain": "RTL Silicon Security",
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
                "ruleId": "POL-05-EXASCALE-SCIENTIFIC-EXECUTION",
                "domain": "HPC & Differentiable Scientific Fabric",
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

    pol_signed = sign_document_ed25519(pol_unsigned, priv, vm_ed25519_id, "capabilityInvocation")
    assert verify_signed_document_ed25519(pol_signed, pub_bytes) is True

    did_path = policy_dir / "DID_DOCUMENT.json"
    pol_path = policy_dir / "FLA_POL_2026_ZA01_CTO_POLICY.json"
    did_path.write_text(json.dumps(did_signed, indent=2) + "\n", encoding="utf-8")
    pol_path.write_text(json.dumps(pol_signed, indent=2) + "\n", encoding="utf-8")

    # Re-read from disk and re-verify signatures to guarantee deterministic persistence
    reloaded_did = json.loads(did_path.read_text(encoding="utf-8"))
    reloaded_pol = json.loads(pol_path.read_text(encoding="utf-8"))
    assert verify_signed_document_ed25519(reloaded_did, pub_bytes) is True
    assert verify_signed_document_ed25519(reloaded_pol, pub_bytes) is True

    return {
        "primary_did": PRIMARY_DID,
        "did_key": did_key,
        "gaia_id": GAIA_ID,
        "cto_principal": f"{PRINCIPAL_NAME} / {PRINCIPAL_DESIGNATION}",
        "email": PRINCIPAL_EMAIL,
        "roles": ["CTO", "System Architect", "Ontologic Cause"],
        "policy_id": POLICY_ID,
        "activation_code": ACTIVATION_CODE,
        "public_key_multibase": multibase_pub,
        "jwk_thumbprint": jwk_thumbprint_urn,
        "did_document_sha256": reloaded_did["proof"]["documentSha256"],
        "pol_document_sha256": reloaded_pol["proof"]["documentSha256"],
        "ed25519_signatures_verified": True,
    }


if __name__ == "__main__":
    out = build_and_verify_pol_and_did(Path(__file__).resolve().parent)
    print(json.dumps(out, indent=2))
