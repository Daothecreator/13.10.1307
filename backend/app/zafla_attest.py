# ZAFLA Sovereign Intelligence Platform v4 — ZAFLA Attestation Wrapper
# Protocol: BiCA a8f3c9d2e1b40571
# Classification: SELF-EXECUTING

"""ZAFLA attestation layer extending BiCA post-quantum composite signatures.

Provides domain-specific attestation for legal acts and intelligence artifacts,
enforcing ZAFLA Charter policy conditions on top of the BiCA v2.0 core.
"""

from __future__ import annotations

import hashlib
import json
import logging
import time
from typing import Any, Dict, Optional

from app.bica_engine import BiCAAttestation, BICA_NONCE, BICA_ORDER, PHI

logger = logging.getLogger(__name__)


class ZAFLAAttestation(BiCAAttestation):
    """ZAFLA Sovereign attestation engine with Charter policy enforcement.

    Extends ``BiCAAttestation`` with ZAFLA-specific policy conditions for
    legal acts (indictments, arrest warrants) and intelligence artifacts.
    """

    # ZAFLA Charter Policy Conditions (superset of BiCA policy)
    ZAFLA_CHARTER_CONDITIONS = [
        "Absolute creator liability attaches to every generated artifact",
        "No legal act issues without cryptographic attestation of evidence chain",
        "Every intelligence datum carries a hypervector fingerprint",
        "All decisions are logged in the immutable audit trail with SHA-3-256",
        "Supranational jurisdiction overrides municipal obstruction",
        "Full encryption at rest and in transit — no plaintext persistence",
        "Lark notification on all attestation events to commander tier",
        "Canva visual brief generated for every sealed legal act",
    ]

    def __init__(
        self,
        nonce: str = BICA_NONCE,
        order: str = BICA_ORDER,
        charter_version: str = "ZAFLA-CHARTER-2026-06-13",
    ):
        super().__init__(nonce=nonce, order=order)
        self.charter_version = charter_version
        self.zafla_policy = self._build_zafla_policy()
        self.zafla_policy_hash = hashlib.sha3_256(
            self.zafla_policy.encode()
        ).hexdigest()

    def _build_zafla_policy(self) -> str:
        """Compose ZAFLA Charter policy string (BiCA policy + Charter)."""
        base = self.policy
        charter = f"{self.charter_version}|{'|'.join(self.ZAFLA_CHARTER_CONDITIONS)}"
        return f"ZAFLA_v4.0|{base}|{charter}"

    # ------------------------------------------------------------------
    # Domain-specific attestation
    # ------------------------------------------------------------------

    def attest_legal_act(self, content: bytes) -> Dict[str, Any]:
        """Attest a legal act (indictment, warrant, declaratory judgment).

        Args:
            content: Raw DOCX or PDF bytes of the legal act.

        Returns:
            Attestation dictionary with ZAFLA Charter metadata.
        """
        base = self.attest(content)
        legal_meta = {
            "artifact_type": "legal_act",
            "zafla_policy_hash": self.zafla_policy_hash,
            "charter_version": self.charter_version,
            "jurisdiction": "supranational",
            "liability_model": "absolute_creator_liability",
            "timestamp_iso": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        }
        composite_legal = hashlib.sha3_256(
            f"{base['composite_signature']}:{self.zafla_policy_hash}:{content[:256].hex()}".encode()
        ).hexdigest()
        return {
            **base,
            **legal_meta,
            "zafla_composite_signature": composite_legal,
        }

    def attest_intelligence(self, data: bytes) -> Dict[str, Any]:
        """Attest an intelligence artifact (collected data, report).

        Args:
            data: Raw or processed intelligence bytes.

        Returns:
            Attestation dictionary with hypervector fingerprint placeholder.
        """
        base = self.attest(data)
        intel_meta = {
            "artifact_type": "intelligence",
            "zafla_policy_hash": self.zafla_policy_hash,
            "charter_version": self.charter_version,
            "hypervector_fingerprint": self._hypervector_fingerprint(data),
            "source_integrity": "zero_trust",
            "timestamp_iso": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        }
        composite_intel = hashlib.sha3_256(
            f"{base['composite_signature']}:{self.zafla_policy_hash}:{data[:256].hex()}".encode()
        ).hexdigest()
        return {
            **base,
            **intel_meta,
            "zafla_composite_signature": composite_intel,
        }

    def verify_attestation(self, data: bytes, attestation: Dict[str, Any]) -> bool:
        """Verify a ZAFLA attestation against its data and policy.

        Args:
            data: Original artifact bytes.
            attestation: Attestation dictionary produced by this class.

        Returns:
            True if the attestation is valid and policy-compliant.
        """
        # Step 1: BiCA core verification
        bica_valid = super().verify(data, attestation)
        if not bica_valid:
            logger.warning("BiCA core verification FAILED")
            return False

        # Step 2: ZAFLA policy hash verification
        zafla_hash = attestation.get("zafla_policy_hash")
        if zafla_hash != self.zafla_policy_hash:
            logger.warning(
                "ZAFLA policy hash mismatch: expected %s, got %s",
                self.zafla_policy_hash,
                zafla_hash,
            )
            return False

        # Step 3: Charter version check
        if attestation.get("charter_version") != self.charter_version:
            logger.warning("ZAFLA Charter version mismatch")
            return False

        logger.info("ZAFLA attestation VERIFIED — %s", attestation.get("artifact_type", "unknown"))
        return True

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------

    def _hypervector_fingerprint(self, data: bytes) -> str:
        """Generate a SHA-3-256 hypervector fingerprint for intelligence data."""
        hv_input = hashlib.sha3_256(data).digest()
        # Deterministic expansion to hypervector-like fingerprint
        fingerprint = hashlib.sha3_256(hv_input + b"ZAFLA_HV").hexdigest()
        return fingerprint

    def to_dict(self) -> Dict[str, Any]:
        return {
            "nonce": self.nonce,
            "order": self.order,
            "charter_version": self.charter_version,
            "zafla_policy_hash": self.zafla_policy_hash,
            "policy_conditions": self.ZAFLA_CHARTER_CONDITIONS,
        }
