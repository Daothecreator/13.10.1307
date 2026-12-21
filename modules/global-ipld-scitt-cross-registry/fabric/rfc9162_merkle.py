#!/usr/bin/env python3
"""IETF RFC 9162 (Certificate Transparency v2.0) Merkle Log & IETF PLANTS Merkle Tree Certificates.

Implements:
- Exact RFC 9162 Section 2.1 Merkle Tree Hash (`MTH`), Audit Path (`PATH` inclusion proof),
  and Consistency Proof (`SUBPROOF` append-only log proof), with bitwise RFC 9162 verifiers.
- IETF PLANTS Merkle Tree Certificates (`draft-ietf-plants-merkle-tree-certs-06`):
  compact `ceil(log2(n))`-hash inclusion certificates binding operator/sensor keys and capability
  ranges without multi-kilobyte PQC X.509 chains.
- MTC Index-Range Capability Revocation Registry for deterministic operational interlocks.
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass, asdict
from typing import Any

from fabric.ipld_dag_cbor import encode_ipld_block


def _largest_power_of_two_less_than(n: int) -> int:
    if n <= 1:
        raise ValueError("n must be > 1")
    return 1 << ((n - 1).bit_length() - 1)


def rfc9162_leaf_hash(leaf_bytes: bytes) -> bytes:
    """RFC 9162 Section 2.1.1: `MTH({d[0]}) = SHA-256(0x00 || d[0])`."""
    return hashlib.sha256(b"\x00" + leaf_bytes).digest()


def rfc9162_node_hash(left_32b: bytes, right_32b: bytes) -> bytes:
    """RFC 9162 Section 2.1.1: `SHA-256(0x01 || left || right)`."""
    return hashlib.sha256(b"\x01" + left_32b + right_32b).digest()


def _mth_from_leaf_hashes(leaf_hashes: list[bytes]) -> bytes:
    n = len(leaf_hashes)
    if n == 0:
        return hashlib.sha256(b"").digest()
    if n == 1:
        return leaf_hashes[0]
    k = _largest_power_of_two_less_than(n)
    left = _mth_from_leaf_hashes(leaf_hashes[:k])
    right = _mth_from_leaf_hashes(leaf_hashes[k:])
    return rfc9162_node_hash(left, right)


def compute_rfc9162_tree_head(leaves: list[bytes]) -> bytes:
    """Compute 32-byte RFC 9162 Merkle Tree Hash `MTH(D_n)` over raw leaf entries."""
    leaf_hashes = [rfc9162_leaf_hash(x) for x in leaves]
    return _mth_from_leaf_hashes(leaf_hashes)


def _path_from_leaf_hashes(m: int, leaf_hashes: list[bytes]) -> list[bytes]:
    n = len(leaf_hashes)
    if not (0 <= m < n):
        raise IndexError(f"Leaf index {m} out of range for tree_size {n}")
    if n == 1:
        return []
    k = _largest_power_of_two_less_than(n)
    if m < k:
        return _path_from_leaf_hashes(m, leaf_hashes[:k]) + [_mth_from_leaf_hashes(leaf_hashes[k:])]
    return _path_from_leaf_hashes(m - k, leaf_hashes[k:]) + [_mth_from_leaf_hashes(leaf_hashes[:k])]


def build_rfc9162_inclusion_proof(leaves: list[bytes], leaf_index: int) -> list[bytes]:
    """RFC 9162 Section 2.1.3: Compute `PATH(m, D_n)` inclusion proof hashes."""
    leaf_hashes = [rfc9162_leaf_hash(x) for x in leaves]
    return _path_from_leaf_hashes(leaf_index, leaf_hashes)


def verify_rfc9162_inclusion_proof(
    leaf_bytes: bytes,
    leaf_index: int,
    tree_size: int,
    inclusion_path: list[bytes],
    expected_root_32b: bytes,
) -> bool:
    """RFC 9162 Section 2.1.3.2: Exact bitwise Merkle inclusion proof verification."""
    if leaf_index < 0 or tree_size <= 0 or leaf_index >= tree_size:
        return False
    if len(expected_root_32b) != 32:
        return False
    if tree_size == 1:
        return len(inclusion_path) == 0 and rfc9162_leaf_hash(leaf_bytes) == expected_root_32b

    fn = leaf_index
    sn = tree_size - 1
    r = rfc9162_leaf_hash(leaf_bytes)

    for p in inclusion_path:
        if len(p) != 32 or sn == 0:
            return False
        if (fn & 1) == 1 or fn == sn:
            r = rfc9162_node_hash(p, r)
            while (fn & 1) == 0:
                fn >>= 1
                sn >>= 1
        else:
            r = rfc9162_node_hash(r, p)
        fn >>= 1
        sn >>= 1

    return sn == 0 and r == expected_root_32b


def _subproof_from_leaf_hashes(m: int, leaf_hashes: list[bytes], start_from_old_root: bool) -> list[bytes]:
    n = len(leaf_hashes)
    if not (0 < m <= n):
        raise ValueError(f"Invalid consistency sizes: m={m}, n={n}")
    if m == n:
        return [] if start_from_old_root else [_mth_from_leaf_hashes(leaf_hashes)]
    k = _largest_power_of_two_less_than(n)
    if m <= k:
        return _subproof_from_leaf_hashes(m, leaf_hashes[:k], start_from_old_root) + [
            _mth_from_leaf_hashes(leaf_hashes[k:])
        ]
    return _subproof_from_leaf_hashes(m - k, leaf_hashes[k:], False) + [
        _mth_from_leaf_hashes(leaf_hashes[:k])
    ]


def build_rfc9162_consistency_proof(leaves: list[bytes], first_tree_size: int) -> list[bytes]:
    """RFC 9162 Section 2.1.4: Compute `PROOF(m, D_n) = SUBPROOF(m, D_n, true)`."""
    n = len(leaves)
    if first_tree_size == 0 or n == 0:
        return []
    leaf_hashes = [rfc9162_leaf_hash(x) for x in leaves]
    return _subproof_from_leaf_hashes(first_tree_size, leaf_hashes, True)


def verify_rfc9162_consistency_proof(
    first_size: int,
    second_size: int,
    first_root_32b: bytes,
    second_root_32b: bytes,
    consistency_path: list[bytes],
) -> bool:
    """RFC 9162 Section 2.1.4.2: Verify append-only consistency between two tree heads."""
    if first_size < 0 or second_size < 0 or first_size > second_size:
        return False
    if first_size == 0:
        return len(consistency_path) == 0
    if first_size == second_size:
        return len(consistency_path) == 0 and first_root_32b == second_root_32b
    if not consistency_path:
        return False

    # If first_size is an exact power of 2, prepend first_root_32b to path
    if (first_size & (first_size - 1)) == 0:
        path = [first_root_32b] + list(consistency_path)
    else:
        path = list(consistency_path)

    fn = first_size - 1
    sn = second_size - 1
    while (fn & 1) == 1:
        fn >>= 1
        sn >>= 1

    fr = path[0]
    sr = path[0]
    if len(fr) != 32:
        return False

    for c in path[1:]:
        if len(c) != 32 or sn == 0:
            return False
        if (fn & 1) == 1 or fn == sn:
            fr = rfc9162_node_hash(c, fr)
            sr = rfc9162_node_hash(c, sr)
            while (fn & 1) == 0 and fn != 0:
                fn >>= 1
                sn >>= 1
        else:
            sr = rfc9162_node_hash(sr, c)
        fn >>= 1
        sn >>= 1

    return sn == 0 and fr == first_root_32b and sr == second_root_32b


# ---------------------------------------------------------------------------
# IETF PLANTS Merkle Tree Certificates (draft-ietf-plants-merkle-tree-certs-06)
# & Index-Range Capability Revocation
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class MerkleTreeCertificate:
    """Compact Merkle Tree Certificate (MTC) replacing multi-kilobyte PQC X.509 chains."""

    subject_id: str
    subject_pubkey_hex: str
    capability_scope: str
    leaf_index: int
    tree_size: int
    tree_head_hex: str
    inclusion_path_hex: list[str]
    issued_at_utc: str
    expires_at_utc: str
    cert_cid: str

    def leaf_preimage(self) -> bytes:
        canonical = (
            f"MTC-PLANTS-06|{self.subject_id}|{self.subject_pubkey_hex}|"
            f"{self.capability_scope}|{self.issued_at_utc}|{self.expires_at_utc}"
        )
        return canonical.encode("utf-8")

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    def approx_wire_bytes(self) -> int:
        # 32-byte subject key + 32-byte root + 32 * len(inclusion_path) + metadata ~ 384-736 B
        return 64 + 32 * len(self.inclusion_path_hex) + len(self.subject_id) + len(self.capability_scope) + 48


@dataclass(frozen=True)
class MTCRevocationRange:
    """Index-range capability revocation entry emitted by Operational Interlock."""

    start_index: int
    end_index: int
    subject_id: str
    reason_code: str
    evidence_cid: str
    revoked_at_utc: str


class RFC9162TransparencyLog:
    """In-memory / SQLite-hydratable RFC 9162 append-only Merkle Transparency Log & MTC CA."""

    def __init__(self, initial_leaves: list[bytes] | None = None):
        self._leaves: list[bytes] = list(initial_leaves or [])
        self._leaf_hashes: list[bytes] = [rfc9162_leaf_hash(x) for x in self._leaves]
        self._revoked_ranges: list[MTCRevocationRange] = []

    @property
    def tree_size(self) -> int:
        return len(self._leaves)

    def root_hash(self) -> bytes:
        return _mth_from_leaf_hashes(self._leaf_hashes)

    def root_hash_hex(self) -> str:
        return self.root_hash().hex()

    def append_leaf(self, leaf_bytes: bytes) -> tuple[int, int, bytes, list[bytes]]:
        """Append raw leaf entry and return `(leaf_index, tree_size, root_hash, inclusion_path)`."""
        idx = len(self._leaves)
        self._leaves.append(leaf_bytes)
        self._leaf_hashes.append(rfc9162_leaf_hash(leaf_bytes))
        size = len(self._leaves)
        root = _mth_from_leaf_hashes(self._leaf_hashes)
        path = _path_from_leaf_hashes(idx, self._leaf_hashes)
        return idx, size, root, path

    def inclusion_proof(self, leaf_index: int, tree_size: int | None = None) -> list[bytes]:
        size = self.tree_size if tree_size is None else tree_size
        if not (0 < size <= self.tree_size):
            raise ValueError(f"Requested tree_size {size} invalid for current size {self.tree_size}")
        return _path_from_leaf_hashes(leaf_index, self._leaf_hashes[:size])

    def consistency_proof(self, first_size: int, second_size: int | None = None) -> list[bytes]:
        size2 = self.tree_size if second_size is None else second_size
        if not (0 <= first_size <= size2 <= self.tree_size):
            raise ValueError("Invalid consistency tree sizes")
        if first_size == 0 or size2 == 0:
            return []
        return _subproof_from_leaf_hashes(first_size, self._leaf_hashes[:size2], True)

    def issue_mtc(
        self,
        subject_id: str,
        subject_pubkey_hex: str,
        capability_scope: str,
        issued_at_utc: str,
        expires_at_utc: str,
    ) -> MerkleTreeCertificate:
        """Log and issue a PLANTS Merkle Tree Certificate whose public logging is prerequisite of issuance."""
        preimage = (
            f"MTC-PLANTS-06|{subject_id}|{subject_pubkey_hex}|"
            f"{capability_scope}|{issued_at_utc}|{expires_at_utc}"
        ).encode("utf-8")
        idx, size, root, path = self.append_leaf(preimage)
        path_hex = [p.hex() for p in path]
        ipld_doc = {
            "schema": "ietf-plants-mtc-06",
            "subject_id": subject_id,
            "subject_pubkey_hex": subject_pubkey_hex,
            "capability_scope": capability_scope,
            "leaf_index": idx,
            "tree_size": size,
            "tree_head_hex": root.hex(),
            "inclusion_path_hex": path_hex,
            "issued_at_utc": issued_at_utc,
            "expires_at_utc": expires_at_utc,
        }
        cert_cid, _, _ = encode_ipld_block(ipld_doc)
        return MerkleTreeCertificate(
            subject_id=subject_id,
            subject_pubkey_hex=subject_pubkey_hex,
            capability_scope=capability_scope,
            leaf_index=idx,
            tree_size=size,
            tree_head_hex=root.hex(),
            inclusion_path_hex=path_hex,
            issued_at_utc=issued_at_utc,
            expires_at_utc=expires_at_utc,
            cert_cid=cert_cid,
        )

    def revoke_mtc_range(
        self,
        start_index: int,
        end_index: int,
        subject_id: str,
        reason_code: str,
        evidence_cid: str,
        revoked_at_utc: str,
    ) -> MTCRevocationRange:
        if start_index < 0 or end_index < start_index:
            raise ValueError("Invalid MTC revocation index range")
        entry = MTCRevocationRange(
            start_index=start_index,
            end_index=end_index,
            subject_id=subject_id,
            reason_code=reason_code,
            evidence_cid=evidence_cid,
            revoked_at_utc=revoked_at_utc,
        )
        self._revoked_ranges.append(entry)
        return entry

    def is_index_revoked(self, leaf_index: int) -> tuple[bool, MTCRevocationRange | None]:
        for rng in self._revoked_ranges:
            if rng.start_index <= leaf_index <= rng.end_index:
                return True, rng
        return False, None

    def verify_mtc(self, cert: MerkleTreeCertificate) -> dict[str, Any]:
        path_bytes = [bytes.fromhex(h) for h in cert.inclusion_path_hex]
        inclusion_ok = verify_rfc9162_inclusion_proof(
            leaf_bytes=cert.leaf_preimage(),
            leaf_index=cert.leaf_index,
            tree_size=cert.tree_size,
            inclusion_path=path_bytes,
            expected_root_32b=bytes.fromhex(cert.tree_head_hex),
        )
        revoked, rev_entry = self.is_index_revoked(cert.leaf_index)
        return {
            "valid": bool(inclusion_ok and not revoked),
            "inclusion_verified": inclusion_ok,
            "revoked": revoked,
            "revocation_detail": asdict(rev_entry) if rev_entry else None,
            "wire_footprint_bytes": cert.approx_wire_bytes(),
        }
