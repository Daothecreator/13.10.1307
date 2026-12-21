#!/usr/bin/env python3
"""Symmetric Audit & Hoare Precondition Gate (`READ = APPEND-ONLY WRITE`).

Enforces the architectural invariant (`FLA-POL-2026-ZA01`):
    { WORM_Receipt_Committed(actor_did, query_hash, cylinder, t_tai, sig_dual) }
        ExecuteQuery(Q)
    { Archive_Sealed(Q) }

Zero Stealth Queries: Every verification query commits a Dual-Signed `SYMMETRIC_ACCESS_RECEIPT`
into the append-only `WormLedger` BEFORE any external connector or local corpus lookup can execute.
"""

from __future__ import annotations

from typing import Any

from core.crypto.bica_seal import AUTHOR_DID, POLICY_ANCHOR, PROTOCOL_ID, sha256_hex, jcs_canonicalize
from core.spatiotemporal.chronometry import ChronometricStamp, format_utc_iso_ns
from core.spatiotemporal.cylinder_engine import SpatiotemporalCylinder
from storage.worm_ledger import WormLedger


class SymmetricAuditViolationError(RuntimeError):
    """Raised if a query attempts execution without a verified WORM access receipt."""


class SymmetricAccessGate:
    """Commits and verifies pre-execution WORM access receipts (`00_symmetric_access_receipt.json`)."""

    def __init__(self, worm_ledger: WormLedger):
        self.worm_ledger = worm_ledger

    def commit_pre_query_receipt(
        self,
        query_id: str,
        canonical_query: dict[str, Any],
        cylinder: SpatiotemporalCylinder,
        chronometry: ChronometricStamp,
        actor_context: str = "PUBLIC_SYMMETRIC_TERMINAL",
    ) -> dict[str, Any]:
        query_jcs = jcs_canonicalize(canonical_query)
        query_sha256 = sha256_hex(query_jcs)

        receipt_payload = {
            "receipt_schema": "BiCA-ABSOLUTE-v3.2-SymmetricAccessReceipt",
            "policy_anchor": POLICY_ANCHOR,
            "protocol_id": PROTOCOL_ID,
            "hoare_invariant": "READ_EQUALS_APPEND_ONLY_WORM_WRITE",
            "query_id": query_id,
            "query_jcs_sha256": query_sha256,
            "actor_context": actor_context,
            "node_anchor_did": AUTHOR_DID,
            "cylinder_id": cylinder.cylinder_id,
            "has_spatial_anchor": cylinder.has_spatial_anchor,
            "h3_res15_anchor_u64": cylinder.h3_res15_anchor_u64,
            "mgrs_anchor": cylinder.mgrs_anchor,
            "chronometry": {
                "utc_iso_ns": chronometry.utc_iso_ns,
                "tai_epoch_ns": chronometry.tai_epoch_ns,
                "gps_epoch_ns": chronometry.gps_epoch_ns,
                "kernel_boottime_ns": chronometry.kernel_boottime_ns,
                "uncertainty_ns": chronometry.uncertainty_ns,
            },
        }

        valid_start = format_utc_iso_ns(cylinder.t_start_utc_ns)
        valid_end = format_utc_iso_ns(cylinder.t_end_utc_ns)

        worm_commit = self.worm_ledger.append_fact(
            source_uri=f"symmetric-audit://query/{query_id}",
            payload_obj=receipt_payload,
            valid_time_start=valid_start,
            valid_time_end=valid_end,
            record_kind="SYMMETRIC_ACCESS_RECEIPT",
            h3_res15_u64=cylinder.h3_res15_anchor_u64,
            s2_cell_u64=cylinder.s2_level14_u64,
            tx_time_iso=chronometry.utc_iso_ns,
            detect_retroactive_mutation=False,
        )

        if not worm_commit.get("seq_id") or not worm_commit.get("seal_hash"):
            raise SymmetricAuditViolationError("WORM ledger failed to commit pre-query symmetric access receipt")

        return {
            "receipt_committed": True,
            "worm_seq_id": worm_commit["seq_id"],
            "worm_prev_seal_hash": worm_commit["prev_seal_hash"],
            "worm_seal_hash": worm_commit["seal_hash"],
            "worm_cid_blake2b": worm_commit["cid_blake2b"],
            "dual_seal": worm_commit["dual_seal"],
            "receipt_payload": receipt_payload,
        }

    @staticmethod
    def assert_receipt_valid(receipt: dict[str, Any] | None, expected_query_id: str) -> None:
        if not receipt or not receipt.get("receipt_committed"):
            raise SymmetricAuditViolationError("Execution halted: missing committed WORM symmetric access receipt")
        payload = receipt.get("receipt_payload") or {}
        if payload.get("query_id") != expected_query_id or not receipt.get("worm_seal_hash"):
            raise SymmetricAuditViolationError("Execution halted: symmetric access receipt query_id mismatch")

    def list_public_receipts(self, limit: int = 50) -> list[dict[str, Any]]:
        """Symmetric transparency endpoint allowing any observer to audit all executed queries."""
        return self.worm_ledger.query_by_kind("SYMMETRIC_ACCESS_RECEIPT", limit=limit)
