#!/usr/bin/env python3
"""Append-Only Bitemporal WORM Ledger & Retroactive Document Tampering Detector.

Backed by `storage/bitemporal_worm.sql` (SQLite WAL + `worm_no_update` / `worm_no_delete` triggers):
- Genesis chain anchor: `PROTOCOL_ID = "a8f3c9d2e1b40571"`
- Every appended fact is canonicalized via RFC 8785 JCS and Dual-Signed (`Ed25519` + `SPHINCS+-SHA3-256`)
- Retroactive Mutation Detection: If a `source_uri` re-emits a modified payload for an overlapping
  `[valid_time_start, valid_time_end]` window at a later `tx_time_start`, the prior WORM row remains
  untouched and an explicit `RETROACTIVE_MUTATION_DIFF` record is appended and cryptographically sealed.
"""

from __future__ import annotations

import hashlib
import json
import sqlite3
import threading
import time
from pathlib import Path
from typing import Any

from core.crypto.bica_seal import (
    PROTOCOL_ID,
    DualSigner,
    jcs_canonicalize,
    verify_dual_seal,
)
from core.spatiotemporal.chronometry import format_utc_iso_ns


def _compute_json_field_diff(old_obj: Any, new_obj: Any, prefix: str = "") -> list[dict[str, Any]]:
    diffs: list[dict[str, Any]] = []
    if isinstance(old_obj, dict) and isinstance(new_obj, dict):
        all_keys = sorted(set(old_obj.keys()) | set(new_obj.keys()))
        for k in all_keys:
            path = f"{prefix}.{k}" if prefix else str(k)
            if k not in old_obj:
                diffs.append({"field": path, "change": "ADDED", "old": None, "new": new_obj[k]})
            elif k not in new_obj:
                diffs.append({"field": path, "change": "REMOVED", "old": old_obj[k], "new": None})
            elif old_obj[k] != new_obj[k]:
                diffs.extend(_compute_json_field_diff(old_obj[k], new_obj[k], path))
        return diffs
    if old_obj != new_obj:
        diffs.append({"field": prefix or "$root", "change": "MODIFIED", "old": old_obj, "new": new_obj})
    return diffs


class WormLedger:
    """Thread-safe Bitemporal WORM SQLite Ledger with Dual-Signature chain verification."""

    def __init__(self, db_path: Path, signer: DualSigner | None = None):
        self.db_path = db_path
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self.signer = signer or DualSigner()
        self._lock = threading.Lock()
        self._sql_schema_path = Path(__file__).resolve().parent / "bitemporal_worm.sql"
        self._init_db()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(str(self.db_path), timeout=15.0, isolation_level="IMMEDIATE")
        conn.row_factory = sqlite3.Row
        return conn

    def _init_db(self) -> None:
        ddl = self._sql_schema_path.read_text(encoding="utf-8")
        with self._lock:
            conn = self._connect()
            try:
                conn.executescript(ddl)
                conn.commit()
            finally:
                conn.close()

    @staticmethod
    def _to_signed_i64(u64_val: int | None) -> int | None:
        if u64_val is None:
            return None
        v = int(u64_val) & 0xFFFFFFFFFFFFFFFF
        return v - (1 << 64) if v >= (1 << 63) else v

    def append_fact(
        self,
        source_uri: str,
        payload_obj: dict[str, Any],
        valid_time_start: str,
        valid_time_end: str,
        record_kind: str = "EVIDENCE_FACT",
        h3_res15_u64: int | None = None,
        s2_cell_u64: int | None = None,
        tx_time_iso: str | None = None,
        detect_retroactive_mutation: bool = True,
    ) -> dict[str, Any]:
        """Append a Dual-Signed bitemporal fact and automatically detect retroactive history edits."""
        tx_now = tx_time_iso or format_utc_iso_ns(time.time_ns())
        jcs_bytes, seal = self.signer.sign_jcs(payload_obj)
        jcs_text = jcs_bytes.decode("utf-8")

        mutation_diff_receipt: dict[str, Any] | None = None

        with self._lock:
            conn = self._connect()
            try:
                prior_overlap = None
                if detect_retroactive_mutation and record_kind != "RETROACTIVE_MUTATION_DIFF":
                    cur_ov = conn.execute(
                        """
                        SELECT seq_id, sha256_hex, tx_time_start, valid_time_start, valid_time_end, payload_jcs
                        FROM worm_facts
                        WHERE source_uri = ?
                          AND record_kind = ?
                          AND valid_time_start <= ?
                          AND valid_time_end >= ?
                        ORDER BY seq_id DESC
                        LIMIT 1
                        """,
                        (source_uri, record_kind, valid_time_end, valid_time_start),
                    )
                    prior_overlap = cur_ov.fetchone()

                row_rec = self._insert_row_locked(
                    conn=conn,
                    seal=seal,
                    jcs_text=jcs_text,
                    h3_i64=self._to_signed_i64(h3_res15_u64),
                    s2_i64=self._to_signed_i64(s2_cell_u64),
                    valid_start=valid_time_start,
                    valid_end=valid_time_end,
                    tx_start=tx_now,
                    source_uri=source_uri,
                    record_kind=record_kind,
                )

                if prior_overlap is not None and prior_overlap["sha256_hex"] != seal.sha256:
                    old_payload = json.loads(prior_overlap["payload_jcs"])
                    field_diffs = _compute_json_field_diff(old_payload, payload_obj)
                    diff_doc = {
                        "alert": "RETROACTIVE_DOCUMENT_OR_REGISTRY_MUTATION",
                        "source_uri": source_uri,
                        "prior_seq_id": prior_overlap["seq_id"],
                        "prior_sha256": prior_overlap["sha256_hex"],
                        "prior_tx_time": prior_overlap["tx_time_start"],
                        "new_seq_id": row_rec["seq_id"],
                        "new_sha256": seal.sha256,
                        "new_tx_time": tx_now,
                        "overlapping_valid_window": [valid_time_start, valid_time_end],
                        "field_diffs": field_diffs,
                    }
                    diff_bytes, diff_seal = self.signer.sign_jcs(diff_doc)
                    mutation_diff_receipt = self._insert_row_locked(
                        conn=conn,
                        seal=diff_seal,
                        jcs_text=diff_bytes.decode("utf-8"),
                        h3_i64=self._to_signed_i64(h3_res15_u64),
                        s2_i64=self._to_signed_i64(s2_cell_u64),
                        valid_start=valid_time_start,
                        valid_end=valid_time_end,
                        tx_start=tx_now,
                        source_uri=f"worm://diff/{source_uri}",
                        record_kind="RETROACTIVE_MUTATION_DIFF",
                    )
                    mutation_diff_receipt["diff_details"] = diff_doc

                conn.commit()
            finally:
                conn.close()

        row_rec["retroactive_mutation_diff"] = mutation_diff_receipt
        return row_rec

    @staticmethod
    def _insert_row_locked(
        conn: sqlite3.Connection,
        seal: Any,
        jcs_text: str,
        h3_i64: int | None,
        s2_i64: int | None,
        valid_start: str,
        valid_end: str,
        tx_start: str,
        source_uri: str,
        record_kind: str,
    ) -> dict[str, Any]:
        tip_row = conn.execute("SELECT seq_id, seal_hash FROM worm_facts ORDER BY seq_id DESC LIMIT 1").fetchone()
        prev_seal = tip_row["seal_hash"] if tip_row is not None else PROTOCOL_ID

        chain_preimage = (
            f"{prev_seal}|{seal.cid_blake2b}|{seal.sha256}|{seal.sha3_256}|"
            f"{valid_start}|{valid_end}|{tx_start}|{source_uri}|{record_kind}"
        ).encode("utf-8")
        seal_hash = hashlib.sha256(chain_preimage).hexdigest()

        cur = conn.execute(
            """
            INSERT INTO worm_facts (
                cid_blake2b, sha256_hex, sha3_256_hex, prev_seal_hash, seal_hash,
                ed25519_pubkey, ed25519_sig, sphincs_pubkey, sphincs_sig,
                h3_res15, s2_cell_id, valid_time_start, valid_time_end,
                tx_time_start, source_uri, record_kind, payload_jcs
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                seal.cid_blake2b,
                seal.sha256,
                seal.sha3_256,
                prev_seal,
                seal_hash,
                seal.ed25519_pubkey_hex,
                seal.ed25519_sig_hex,
                seal.sphincs_pubkey_hex,
                seal.sphincs_sig_hex,
                h3_i64,
                s2_i64,
                valid_start,
                valid_end,
                tx_start,
                source_uri,
                record_kind,
                jcs_text,
            ),
        )
        return {
            "seq_id": int(cur.lastrowid),
            "cid_blake2b": seal.cid_blake2b,
            "sha256_hex": seal.sha256,
            "sha3_256_hex": seal.sha3_256,
            "prev_seal_hash": prev_seal,
            "seal_hash": seal_hash,
            "tx_time_start": tx_start,
            "valid_time_start": valid_start,
            "valid_time_end": valid_end,
            "source_uri": source_uri,
            "record_kind": record_kind,
            "dual_seal": seal.to_dict(),
        }

    def verify_chain(self) -> dict[str, Any]:
        """Cryptographically verify the entire WORM hash chain + Dual-Signatures from genesis."""
        conn = self._connect()
        try:
            rows = conn.execute("SELECT * FROM worm_facts ORDER BY seq_id ASC").fetchall()
        finally:
            conn.close()

        expected_prev = PROTOCOL_ID
        for row in rows:
            seq_id = row["seq_id"]
            if row["prev_seal_hash"] != expected_prev:
                return {"verified": False, "failed_seq_id": seq_id, "reason": "prev_seal_hash chain break"}

            chain_preimage = (
                f"{row['prev_seal_hash']}|{row['cid_blake2b']}|{row['sha256_hex']}|{row['sha3_256_hex']}|"
                f"{row['valid_time_start']}|{row['valid_time_end']}|{row['tx_time_start']}|"
                f"{row['source_uri']}|{row['record_kind']}"
            ).encode("utf-8")
            if hashlib.sha256(chain_preimage).hexdigest() != row["seal_hash"]:
                return {"verified": False, "failed_seq_id": seq_id, "reason": "seal_hash mismatch"}

            payload_bytes = row["payload_jcs"].encode("utf-8")
            seal_dict = {
                "protocol_id": PROTOCOL_ID,
                "policy_anchor": "FLA-POL-2026-ZA01",
                "sha256": row["sha256_hex"],
                "sha3_256": row["sha3_256_hex"],
                "blake2b_256": hashlib.blake2b(payload_bytes, digest_size=32).hexdigest(),
                "cid_blake2b": row["cid_blake2b"],
                "ed25519_pubkey_hex": row["ed25519_pubkey"],
                "ed25519_sig_hex": row["ed25519_sig"],
                "sphincs_pubkey_hex": row["sphincs_pubkey"],
                "sphincs_sig_hex": row["sphincs_sig"],
            }
            v = verify_dual_seal(payload_bytes, seal_dict)
            if not v["verified"]:
                return {"verified": False, "failed_seq_id": seq_id, "reason": "Dual-signature verification failed", "detail": v}

            expected_prev = row["seal_hash"]

        return {
            "verified": True,
            "genesis_anchor": PROTOCOL_ID,
            "total_records": len(rows),
            "head_seal_hash": expected_prev,
        }

    def query_by_kind(self, record_kind: str, limit: int = 50) -> list[dict[str, Any]]:
        conn = self._connect()
        try:
            rows = conn.execute(
                """
                SELECT seq_id, cid_blake2b, sha256_hex, prev_seal_hash, seal_hash,
                       valid_time_start, valid_time_end, tx_time_start, source_uri, record_kind, payload_jcs
                FROM worm_facts
                WHERE record_kind = ?
                ORDER BY seq_id DESC
                LIMIT ?
                """,
                (record_kind, limit),
            ).fetchall()
            return [
                {
                    **{k: row[k] for k in row.keys() if k != "payload_jcs"},
                    "payload": json.loads(row["payload_jcs"]),
                }
                for row in rows
            ]
        finally:
            conn.close()
