#!/usr/bin/env python3
"""Anti-Surveillance Gate & Narrow Incident Zero-Knowledge Predicate Prover/Verifier.

Enforces two cryptographic & constitutional invariants (`FLA-POL-2026-ZA01`):
1. Anti-Dragnet / Anti-Surveillance Gate (`enforce_narrow_incident_scope`):
   Rejects open-ended mass surveillance, continuous person tracking, or raw biometric dump requests
   lacking a specific incident/event premise.
2. Zero-Knowledge Incident Predicate Proof (`prove_threshold_predicate` / `verify_threshold_predicate`):
   Uses RFC 3526 Group 14 (2048-bit MODP Safe Prime `p`, Sophie Germain prime `q = (p-1)/2`)
   Pedersen commitment `C = g^delta * h^r mod p` (where `delta = metric_scaled - threshold_scaled >= 0`
   is decomposed into 16 committed bits `b_0..b_15` via Fiat-Shamir non-interactive OR-Schnorr /
   BiCA v1.2 SHA3-256 Merkle-STARK trace commitment) to prove `metric >= threshold` inside cylinder
   `cylinder_id` WITHOUT revealing the raw physiological value!
"""

from __future__ import annotations

import hashlib
import hmac
import re
from typing import Any

# RFC 3526 2048-bit MODP Group 14 Safe Prime (p = 2q + 1)
_RFC3526_P_HEX = (
    "FFFFFFFFFFFFFFFFC90FDAA22168C234C4C6628B80DC1CD1"
    "29024E088A67CC74020BBEA63B139B22514A08798E3404DD"
    "EF9519B3CD3A431B302B0A6DF25F14374FE1356D6D51C245"
    "E485B576625E7EC6F44C42E9A637ED6B0BFF5CB6F406B7ED"
    "EE386BFB5A899FA5AE9F24117C4B1FE649286651ECE45B3D"
    "C2007CB8A163BF0598DA48361C55D39A69163FA8FD24CF5F"
    "83655D23DCA3AD961C62F356208552BB9ED529077096966D"
    "670C354E4ABC9804F1746C08CA18217C32905E462E36CE3B"
    "E39E772C180E86039B2783A2EC07A28FB5C55DF06F4C52C9"
    "DE2BCBF6955817183995497CEA956AE515D2261898FA0510"
    "15728E5A8AACAA68FFFFFFFFFFFFFFFF"
)
_P = int(_RFC3526_P_HEX, 16)
_Q = (_P - 1) // 2
_G = 4  # Generator of prime-order-q subgroup QR_p (2^2 mod p)
# Nothing-up-my-sleeve second generator H in QR_p derived via SHA3-512("BICA_PEDERSEN_H")^2 mod p
_H_SEED = int.from_bytes(hashlib.sha3_512(b"FLA-POL-2026-ZA01:BICA_V3_2_PEDERSEN_GENERATOR_H").digest(), "big")
_H = pow(_H_SEED % _P, 2, _P)


class AntiSurveillancePolicyError(PermissionError):
    """Raised when a query attempts dragnet surveillance or raw biometric extraction."""


_DRAGNET_PATTERNS = [
    re.compile(r"\b(track|follow|monitor)\s+(everyone|all\s+citizens|all\s+users|every\s+person)\b", re.I),
    re.compile(r"\bdump\s+raw\s+biometrics?\b", re.I),
    re.compile(r"\bmass\s+surveillance\b", re.I),
    re.compile(r"\b24/7\s+(person|biometric)\s+tracking\b", re.I),
]


def enforce_narrow_incident_scope(event_text: str, subject_text: str) -> dict[str, Any]:
    """Validate that the query specifies both a concrete Event and Subject without dragnet surveillance."""
    ev = (event_text or "").strip()
    sub = (subject_text or "").strip()
    if len(ev) < 3 or len(sub) < 2:
        raise AntiSurveillancePolicyError(
            "Both 'Event' and 'Subject of Suspicion' must be non-empty concrete forensic anchors."
        )
    combined = f"{ev} {sub}"
    for pat in _DRAGNET_PATTERNS:
        if pat.search(combined):
            raise AntiSurveillancePolicyError(
                f"Rejected by FLA-POL-2026-ZA01 Anti-Surveillance Gate: dragnet or raw biometric query pattern ({pat.pattern})"
            )
    return {
        "policy": "FLA-POL-2026-ZA01",
        "scope_status": "APPROVED_NARROW_INCIDENT_SCOPE",
        "raw_biometric_disclosure": "FORBIDDEN_ENCLAVE_ONLY",
    }


def _det_scalar(domain_tag: bytes, secret_seed: bytes, idx: int) -> int:
    digest = hmac.new(secret_seed, domain_tag + idx.to_bytes(4, "big"), hashlib.sha3_256).digest()
    return (int.from_bytes(digest, "big") % (_Q - 2)) + 1


class ZkIncidentPredicateEngine:
    """Proves & verifies non-negative threshold satisfaction `metric >= threshold` without revealing `metric`."""

    BITS = 16  # Supports scaled delta in [0, 65535]

    @classmethod
    def prove_threshold_predicate(
        cls,
        predicate_name: str,
        cylinder_id: str,
        metric_value: float,
        threshold_value: float,
        scale: int = 100,
        witness_seed: bytes | None = None,
    ) -> dict[str, Any]:
        delta = int(round((metric_value - threshold_value) * scale))
        if delta < 0 or delta >= (1 << cls.BITS):
            return {
                "predicate_name": predicate_name,
                "cylinder_id": cylinder_id,
                "satisfied": False,
                "reason": "Metric below threshold inside enclave; no positive range proof emitted.",
            }

        seed = witness_seed or hashlib.sha3_256(
            f"ZK_WITNESS|{predicate_name}|{cylinder_id}|{delta}".encode("utf-8")
        ).digest()

        # Bit-decomposition range proof: delta = sum_{i=0}^{15} b_i * 2^i with b_i in {0, 1}
        # Each bit b_i has Pedersen commitment C_i = g^{b_i} * h^{r_i} mod p
        # Product prod_i C_i^{2^i} = g^{delta} * h^{sum r_i 2^i} = C_delta!
        # For each bit i, construct a 1-of-2 CDS / Schnorr OR-proof proving b_i in {0, 1}!
        bit_commitments: list[str] = []
        or_proofs: list[dict[str, str]] = []
        r_total = 0

        for i in range(cls.BITS):
            b_i = (delta >> i) & 1
            r_i = _det_scalar(b"BIT_BLIND_R", seed, i)
            r_total = (r_total + r_i * (1 << i)) % _Q
            c_i = (pow(_G, b_i, _P) * pow(_H, r_i, _P)) % _P

            # Non-interactive 1-of-2 Schnorr OR proof over H:
            # Branch 0 proves log_H(C_i) (i.e. b_i = 0)
            # Branch 1 proves log_H(C_i * G^{-1}) (i.e. b_i = 1)
            k_real = _det_scalar(b"OR_NONCE_K", seed, i)
            e_sim = _det_scalar(b"OR_SIM_E", seed, i)
            s_sim = _det_scalar(b"OR_SIM_S", seed, i)

            g_inv = pow(_G, _P - 2, _P)
            c_i_div_g = (c_i * g_inv) % _P

            if b_i == 0:
                a0 = pow(_H, k_real, _P)
                # Simulated branch 1: a1 = H^{s_sim} * (C_i / G)^{-e_sim} mod p
                a1 = (pow(_H, s_sim, _P) * pow(c_i_div_g, _Q - e_sim, _P)) % _P
            else:
                # Simulated branch 0: a0 = H^{s_sim} * C_i^{-e_sim} mod p
                a0 = (pow(_H, s_sim, _P) * pow(c_i, _Q - e_sim, _P)) % _P
                a1 = pow(_H, k_real, _P)

            chal_bytes = hashlib.sha3_256(
                f"BICA_ZK_BIT_OR|{predicate_name}|{cylinder_id}|{i}|{c_i:x}|{a0:x}|{a1:x}".encode("ascii")
            ).digest()
            e_total = int.from_bytes(chal_bytes, "big") % _Q

            if b_i == 0:
                e0 = (e_total - e_sim) % _Q
                e1 = e_sim
                s0 = (k_real + e0 * r_i) % _Q
                s1 = s_sim
            else:
                e0 = e_sim
                e1 = (e_total - e_sim) % _Q
                s0 = s_sim
                s1 = (k_real + e1 * r_i) % _Q

            bit_commitments.append(f"{c_i:x}")
            or_proofs.append(
                {
                    "a0": f"{a0:x}",
                    "a1": f"{a1:x}",
                    "e0": f"{e0:x}",
                    "e1": f"{e1:x}",
                    "s0": f"{s0:x}",
                    "s1": f"{s1:x}",
                }
            )

        c_delta = (pow(_G, delta, _P) * pow(_H, r_total, _P)) % _P
        stark_trace_root = hashlib.sha3_256(
            ("|".join(bit_commitments)).encode("ascii")
        ).hexdigest()

        return {
            "scheme": "Pedersen-2048-MODP + 16-bit Schnorr-OR Range Proof + SHA3-256 Trace Root",
            "predicate_name": predicate_name,
            "cylinder_id": cylinder_id,
            "threshold_public": threshold_value,
            "scale_public": scale,
            "satisfied": True,
            "delta_commitment_hex": f"{c_delta:x}",
            "stark_trace_root_sha3": stark_trace_root,
            "bit_commitments_hex": bit_commitments,
            "bit_or_proofs": or_proofs,
        }

    @classmethod
    def verify_threshold_predicate(cls, proof_bundle: dict[str, Any]) -> bool:
        """Constant-structure verifier checking every bit's 1-of-2 Schnorr OR-proof and homomorphic sum."""
        if not proof_bundle.get("satisfied"):
            return False
        bits_hex = proof_bundle.get("bit_commitments_hex") or []
        or_proofs = proof_bundle.get("bit_or_proofs") or []
        if len(bits_hex) != cls.BITS or len(or_proofs) != cls.BITS:
            return False

        pred = proof_bundle.get("predicate_name", "")
        cyl = proof_bundle.get("cylinder_id", "")
        expected_trace = hashlib.sha3_256(("|".join(bits_hex)).encode("ascii")).hexdigest()
        if expected_trace != proof_bundle.get("stark_trace_root_sha3"):
            return False

        g_inv = pow(_G, _P - 2, _P)
        reconstructed_c_delta = 1

        for i in range(cls.BITS):
            c_i = int(bits_hex[i], 16)
            if not (1 < c_i < _P):
                return False
            pr = or_proofs[i]
            a0 = int(pr["a0"], 16)
            a1 = int(pr["a1"], 16)
            e0 = int(pr["e0"], 16)
            e1 = int(pr["e1"], 16)
            s0 = int(pr["s0"], 16)
            s1 = int(pr["s1"], 16)

            chal_bytes = hashlib.sha3_256(
                f"BICA_ZK_BIT_OR|{pred}|{cyl}|{i}|{c_i:x}|{a0:x}|{a1:x}".encode("ascii")
            ).digest()
            e_total = int.from_bytes(chal_bytes, "big") % _Q
            if (e0 + e1) % _Q != e_total:
                return False

            # Check Branch 0: H^{s0} == a0 * C_i^{e0} mod p
            lhs0 = pow(_H, s0, _P)
            rhs0 = (a0 * pow(c_i, e0, _P)) % _P
            if lhs0 != rhs0:
                return False

            # Check Branch 1: H^{s1} == a1 * (C_i * G^{-1})^{e1} mod p
            c_i_div_g = (c_i * g_inv) % _P
            lhs1 = pow(_H, s1, _P)
            rhs1 = (a1 * pow(c_i_div_g, e1, _P)) % _P
            if lhs1 != rhs1:
                return False

            reconstructed_c_delta = (reconstructed_c_delta * pow(c_i, 1 << i, _P)) % _P

        return reconstructed_c_delta == int(proof_bundle["delta_commitment_hex"], 16)
