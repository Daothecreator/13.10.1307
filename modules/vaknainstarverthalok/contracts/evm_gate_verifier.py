#!/usr/bin/env python3
"""
Bit-exact Python mirror of AlphabetIGWELManifold.sol & STRAP1EnclaveNetwork.sol
with append-only SQLite3 WORM ledger enforcement (BEFORE UPDATE / BEFORE DELETE triggers).
"""
from __future__ import annotations

import datetime
import hashlib
import json
import sqlite3
import struct
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, Tuple


@dataclass(frozen=True)
class SecurityLabel:
    dv_cleared: bool
    compartment_mask: int
    strap_tier: int


def _addr_bytes(address: str) -> bytes:
    cleaned = address.lower().removeprefix("0x")
    if len(cleaned) != 40:
        raise ValueError(f"Invalid 20-byte EVM address: {address}")
    return bytes.fromhex(cleaned)


def _bytes32(hex_val: str) -> bytes:
    cleaned = hex_val.lower().removeprefix("0x")
    if len(cleaned) != 64:
        raise ValueError(f"Invalid 32-byte hash: {hex_val}")
    return bytes.fromhex(cleaned)


class AlphabetIGWELManifoldEVM:
    def __init__(self, strapso_authority: str, rli_ali_cds_guard: str) -> None:
        self.strapso_authority = strapso_authority.lower()
        self.rli_ali_cds_guard = rli_ali_cds_guard.lower()
        self._enclave_labels: Dict[str, SecurityLabel] = {}

    def register_enclave(
        self, caller: str, enclave: str, dv_cleared: bool, compartment_mask: int, strap_tier: int
    ) -> None:
        if caller.lower() != self.strapso_authority:
            raise PermissionError("UnauthorizedAuthority: STRAPSO only")
        if not (0 <= strap_tier <= 3):
            raise ValueError("InvalidStrapTier")
        self._enclave_labels[enclave.lower()] = SecurityLabel(
            dv_cleared=dv_cleared,
            compartment_mask=compartment_mask & 0xFFFFFFFF,
            strap_tier=strap_tier,
        )

    def enclave_labels(self, enclave: str) -> SecurityLabel:
        return self._enclave_labels.get(enclave.lower(), SecurityLabel(False, 0, 0))

    @staticmethod
    def check_mls_flow(s_lbl: SecurityLabel, t_lbl: SecurityLabel, strapso_cosigned: bool) -> bool:
        if strapso_cosigned:
            return True
        dv_dom = (not s_lbl.dv_cleared) or t_lbl.dv_cleared
        mask_sub = (s_lbl.compartment_mask & t_lbl.compartment_mask) == s_lbl.compartment_mask
        tier_dom = s_lbl.strap_tier <= t_lbl.strap_tier
        return dv_dom and mask_sub and tier_dom


class STRAP1EnclaveNetworkWORM:
    def __init__(self, manifold: AlphabetIGWELManifoldEVM, db_path: Path) -> None:
        self.manifold = manifold
        self.db_path = db_path
        self.route_count = 0
        self._init_worm_db()

    def _init_worm_db(self) -> None:
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        conn = sqlite3.connect(str(self.db_path))
        try:
            conn.execute("PRAGMA journal_mode=WAL;")
            conn.execute("PRAGMA synchronous=FULL;")
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS cross_domain_routes_worm (
                    route_id INTEGER PRIMARY KEY,
                    timestamp_utc TEXT NOT NULL,
                    subject TEXT NOT NULL,
                    target TEXT NOT NULL,
                    strapso_cosigned INTEGER NOT NULL,
                    s_mask INTEGER NOT NULL,
                    t_mask INTEGER NOT NULL,
                    payload_hash TEXT NOT NULL,
                    allowed INTEGER NOT NULL,
                    worm_receipt_hash TEXT NOT NULL UNIQUE
                );
                """
            )
            conn.execute(
                """
                CREATE TRIGGER IF NOT EXISTS trg_routes_no_update
                BEFORE UPDATE ON cross_domain_routes_worm
                BEGIN
                    SELECT RAISE(ABORT, 'WORM_VIOLATION: UPDATE FORBIDDEN');
                END;
                """
            )
            conn.execute(
                """
                CREATE TRIGGER IF NOT EXISTS trg_routes_no_delete
                BEFORE DELETE ON cross_domain_routes_worm
                BEGIN
                    SELECT RAISE(ABORT, 'WORM_VIOLATION: DELETE FORBIDDEN');
                END;
                """
            )
            row = conn.execute("SELECT COALESCE(MAX(route_id) + 1, 0) FROM cross_domain_routes_worm").fetchone()
            self.route_count = int(row[0])
            conn.commit()
        finally:
            conn.close()

    def route_cross_domain(
        self,
        caller: str,
        subject: str,
        target: str,
        strapso_cosigned: bool,
        payload_hash: str,
    ) -> Tuple[int, bool, str]:
        if caller.lower() != self.manifold.rli_ali_cds_guard:
            raise PermissionError("CDS: RLI/ALI Guard only")
        p_bytes = _bytes32(payload_hash)
        if p_bytes == b"\x00" * 32:
            raise ValueError("CDS: empty payload")

        s_lbl = self.manifold.enclave_labels(subject)
        t_lbl = self.manifold.enclave_labels(target)
        allowed = self.manifold.check_mls_flow(s_lbl, t_lbl, strapso_cosigned)

        # Exact Solidity abi.encodePacked(uint64 routeCount, address subject, address target,
        #                                 uint32 sMask, uint32 tMask, bool allowed, bytes32 payloadHash)
        packed = (
            struct.pack(">Q", self.route_count)
            + _addr_bytes(subject)
            + _addr_bytes(target)
            + struct.pack(">II", s_lbl.compartment_mask, t_lbl.compartment_mask)
            + struct.pack(">?", allowed)
            + p_bytes
        )
        receipt_hash = "0x" + hashlib.sha256(packed).hexdigest()
        rid = self.route_count
        ts = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

        conn = sqlite3.connect(str(self.db_path))
        try:
            conn.execute(
                """
                INSERT INTO cross_domain_routes_worm (
                    route_id, timestamp_utc, subject, target, strapso_cosigned,
                    s_mask, t_mask, payload_hash, allowed, worm_receipt_hash
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    rid,
                    ts,
                    subject.lower(),
                    target.lower(),
                    int(strapso_cosigned),
                    s_lbl.compartment_mask,
                    t_lbl.compartment_mask,
                    "0x" + p_bytes.hex(),
                    int(allowed),
                    receipt_hash,
                ),
            )
            conn.commit()
        finally:
            conn.close()

        self.route_count += 1
        return rid, allowed, receipt_hash

    def verify_worm_immutability(self) -> bool:
        conn = sqlite3.connect(str(self.db_path))
        update_blocked = False
        delete_blocked = False
        try:
            try:
                conn.execute("UPDATE cross_domain_routes_worm SET allowed = 0 WHERE route_id = 0")
            except sqlite3.IntegrityError as exc:
                update_blocked = "WORM_VIOLATION" in str(exc)
            try:
                conn.execute("DELETE FROM cross_domain_routes_worm WHERE route_id = 0")
            except sqlite3.IntegrityError as exc:
                delete_blocked = "WORM_VIOLATION" in str(exc)
        finally:
            conn.close()
        return update_blocked and delete_blocked
