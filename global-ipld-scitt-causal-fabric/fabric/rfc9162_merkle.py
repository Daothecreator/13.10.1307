#!/usr/bin/env python3
"""IETF RFC 9162 (Certificate Transparency v2.0) Merkle Log & IETF PLANTS Merkle Tree Certificates (-09).

Implements:
- Exact RFC 9162 Section 2.1 Merkle Tree Hash (`MTH`), Audit Path (`PATH` inclusion proof),
  and Consistency Proof (`SUBPROOF` append-only log proof), with bitwise RFC 9162 verifiers.
- IETF PLANTS Merkle Tree Certificates (`draft-ietf-plants-merkle-tree-certs-09`, Dec 2, 2026 WGLC):
  * Official OIDs (`1.3.6.1.5.5.7.1.36` / `1.3.6.1.4.1.44363.47.9`)
  * Breaking 24-bit big-endian length prefixes (`uint24`, up to 16,777,215 bytes) supporting
    SLH-DSA / SPHINCS+ post-quantum co-signatures without `uint16` overflow
  * Implicit root-hash wire encoding (`encode_mtc_v09_wire` / `decode_and_verify_mtc_v09_wire`),
    reconstructing the root hash directly from `(leaf_preimage, leaf_index, tree_size, inclusion_path)`
    and matching against the trusted checkpoint (~384-736 B wire footprint for classical/compact proofs)
- Backward-compatible verification for `-06` and `-09` leaf preimages.
- MTC Index-Range Capability Revocation Registry for deterministic operational interlocks.
"""

from __future__ import annotations

import hashlib
import hmac
import struct
from dataclasses import dataclass, asdict
from typing import Any

from fabric.ipld_dag_cbor import encode_ipld_block

PLANTS_MTC_DRAFT_VERSION = "draft-ietf-plants-merkle-tree-certs-09"
OID_PLANTS_MERKLE_TREE_CERT = "1.3.6.1.5.5.7.1.36"
OID_PLANTS_MTC_V09_PROFILE = "1.3.6.1.4.1.44363.47.9"
MTC_V09_WIRE_MAGIC = b"MTC9"


def encode_uint24(length: int) -> bytes:
    """Encode an unsigned 24-bit big-endian integer (`draft-ietf-plants-merkle-tree-certs-09`)."""
    if not (0 <= length <= 0xFFFFFF):
        raise ValueError(f"uint24 length {length} out of range [0, 16777215]")
    return bytes([(length >> 16) & 0xFF, (length >> 8) & 0xFF, length & 0xFF])


def decode_uint24(buf: bytes, offset: int = 0) -> tuple[int, int]:
    """Decode an unsigned 24-bit big-endian integer returning `(value, next_offset)`."""
    if offset < 0 or offset + 3 > len(buf):
        raise ValueError("Truncated uint24 field in PLANTS MTC-09 wire buffer")
    val = (buf[offset] << 16) | (buf[offset + 1] << 8) | buf[offset + 2]
    return val, offset + 3


def encode_uint24_prefixed(data: bytes) -> bytes:
    return encode_uint24(len(data)) + data


def decode_uint24_prefixed(buf: bytes, offset: int = 0) -> tuple[bytes, int]:
    length, pos = decode_uint24(buf, offset)
    if pos + length > len(buf):
        raise ValueError(f"Truncated uint24 payload: expected {length} bytes at offset {pos}, buf={len(buf)}")
    return buf[pos : pos + length], pos + length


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


def compute_implicit_rfc9162_root(
    leaf_bytes: bytes,
    leaf_index: int,
    tree_size: int,
    inclusion_path: list[bytes],
) -> bytes | None:
    """Reconstruct implicit 32-byte Merkle Tree Head (`draft-ietf-plants-merkle-tree-certs-09`)."""
    if leaf_index < 0 or tree_size <= 0 or leaf_index >= tree_size:
        return None
    if tree_size == 1:
        return rfc9162_leaf_hash(leaf_bytes) if len(inclusion_path) == 0 else None

    fn = leaf_index
    sn = tree_size - 1
    r = rfc9162_leaf_hash(leaf_bytes)

    for p in inclusion_path:
        if len(p) != 32 or sn == 0:
            return None
        if (fn & 1) == 1 or fn == sn:
            r = rfc9162_node_hash(p, r)
            while (fn & 1) == 0:
                fn >>= 1
                sn >>= 1
        else:
            r = rfc9162_node_hash(r, p)
        fn >>= 1
        sn >>= 1

    return r if sn == 0 else None


def verify_rfc9162_inclusion_proof(
    leaf_bytes: bytes,
    leaf_index: int,
    tree_size: int,
    inclusion_path: list[bytes],
    expected_root_32b: bytes,
) -> bool:
    """RFC 9162 Section 2.1.3.2: Exact bitwise Merkle inclusion proof verification."""
    if len(expected_root_32b) != 32:
        return False
    implicit_root = compute_implicit_rfc9162_root(leaf_bytes, leaf_index, tree_size, inclusion_path)
    if implicit_root is None:
        return False
    return hmac.compare_digest(implicit_root, expected_root_32b)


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
# IETF PLANTS Merkle Tree Certificates (draft-ietf-plants-merkle-tree-certs-09)
# & Index-Range Capability Revocation
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class MerkleTreeCertificate:
    """Compact Merkle Tree Certificate (MTC-09) replacing multi-kilobyte PQC X.509 chains."""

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
    draft_profile: str = PLANTS_MTC_DRAFT_VERSION
    oid: str = OID_PLANTS_MERKLE_TREE_CERT

    def leaf_preimage(self) -> bytes:
        tag = "MTC-PLANTS-06" if self.draft_profile.endswith("-06") else f"MTC-PLANTS-09|{self.oid}"
        canonical = (
            f"{tag}|{self.subject_id}|{self.subject_pubkey_hex}|"
            f"{self.capability_scope}|{self.issued_at_utc}|{self.expires_at_utc}"
        )
        return canonical.encode("utf-8")

    def encode_mtc_v09_wire(self, pq_cosignature: bytes = b"") -> bytes:
        """Encode binary `draft-ietf-plants-merkle-tree-certs-09` wire frame.

        Uses 24-bit big-endian length prefixes (`uint24`) for variable-length fields and omits the
        explicit 32-byte root hash on the wire (implicit hash encoding reconstructed at verification).
        Layout:
          magic(4="MTC9") || oid(uint24) || leaf_index(uint64) || tree_size(uint64) ||
          subject_id(uint24) || subject_pubkey(uint24) || capability_scope(uint24) ||
          issued_at(uint24) || expires_at(uint24) || inclusion_hashes(uint24 of concatenated 32B hashes) ||
          pq_cosignature(uint24, supports 7,856-49,856 B SLH-DSA / SPHINCS+ co-signatures)
        """
        path_concat = b"".join(bytes.fromhex(h) for h in self.inclusion_path_hex)
        pubkey_raw = bytes.fromhex(self.subject_pubkey_hex)
        parts = [
            MTC_V09_WIRE_MAGIC,
            encode_uint24_prefixed(self.oid.encode("ascii")),
            struct.pack(">QQ", int(self.leaf_index), int(self.tree_size)),
            encode_uint24_prefixed(self.subject_id.encode("utf-8")),
            encode_uint24_prefixed(pubkey_raw),
            encode_uint24_prefixed(self.capability_scope.encode("utf-8")),
            encode_uint24_prefixed(self.issued_at_utc.encode("ascii")),
            encode_uint24_prefixed(self.expires_at_utc.encode("ascii")),
            encode_uint24_prefixed(path_concat),
            encode_uint24_prefixed(pq_cosignature),
        ]
        return b"".join(parts)

    @staticmethod
    def decode_and_verify_mtc_v09_wire(
        wire_bytes: bytes,
        trusted_tree_head_32b: bytes,
    ) -> dict[str, Any]:
        """Decode `MTC-09` 24-bit-prefixed wire frame and verify implicit Merkle root against `trusted_tree_head_32b`."""
        if len(wire_bytes) < 28 or wire_bytes[:4] != MTC_V09_WIRE_MAGIC:
            raise ValueError("Invalid PLANTS MTC-09 wire magic")
        pos = 4
        oid_b, pos = decode_uint24_prefixed(wire_bytes, pos)
        if pos + 16 > len(wire_bytes):
            raise ValueError("Truncated MTC-09 leaf_index/tree_size")
        leaf_idx, tree_sz = struct.unpack(">QQ", wire_bytes[pos : pos + 16])
        pos += 16
        subj_b, pos = decode_uint24_prefixed(wire_bytes, pos)
        pub_b, pos = decode_uint24_prefixed(wire_bytes, pos)
        scope_b, pos = decode_uint24_prefixed(wire_bytes, pos)
        iat_b, pos = decode_uint24_prefixed(wire_bytes, pos)
        exp_b, pos = decode_uint24_prefixed(wire_bytes, pos)
        path_b, pos = decode_uint24_prefixed(wire_bytes, pos)
        pq_cosig_b, pos = decode_uint24_prefixed(wire_bytes, pos)
        if pos != len(wire_bytes) or (len(path_b) % 32) != 0:
            raise ValueError("Malformed trailing bytes or non-32B inclusion path in MTC-09 frame")

        oid_str = oid_b.decode("ascii")
        subj_str = subj_b.decode("utf-8")
        pub_hex = pub_b.hex()
        scope_str = scope_b.decode("utf-8")
        iat_str = iat_b.decode("ascii")
        exp_str = exp_b.decode("ascii")
        inc_hashes = [path_b[i : i + 32] for i in range(0, len(path_b), 32)]

        preimage = (
            f"MTC-PLANTS-09|{oid_str}|{subj_str}|{pub_hex}|{scope_str}|{iat_str}|{exp_str}"
        ).encode("utf-8")
        implicit_root = compute_implicit_rfc9162_root(preimage, leaf_idx, tree_sz, inc_hashes)
        verified = implicit_root is not None and hmac.compare_digest(implicit_root, trusted_tree_head_32b)
        return {
            "verified": verified,
            "draft_profile": PLANTS_MTC_DRAFT_VERSION,
            "oid": oid_str,
            "subject_id": subj_str,
            "subject_pubkey_hex": pub_hex,
            "capability_scope": scope_str,
            "leaf_index": leaf_idx,
            "tree_size": tree_sz,
            "implicit_root_hex": implicit_root.hex() if implicit_root else None,
            "trusted_root_hex": trusted_tree_head_32b.hex(),
            "wire_bytes_len": len(wire_bytes),
            "pq_cosignature_len": len(pq_cosig_b),
            "pq_cosignature": pq_cosig_b,
        }

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    def approx_wire_bytes(self) -> int:
        return len(self.encode_mtc_v09_wire())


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
    """In-memory / SQLite-hydratable RFC 9162 append-only Merkle Transparency Log & PLANTS MTC-09 CA."""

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
        oid: str = OID_PLANTS_MERKLE_TREE_CERT,
    ) -> MerkleTreeCertificate:
        """Log and issue a PLANTS-09 Merkle Tree Certificate whose public logging is prerequisite of issuance."""
        preimage = (
            f"MTC-PLANTS-09|{oid}|{subject_id}|{subject_pubkey_hex}|"
            f"{capability_scope}|{issued_at_utc}|{expires_at_utc}"
        ).encode("utf-8")
        idx, size, root, path = self.append_leaf(preimage)
        path_hex = [p.hex() for p in path]
        ipld_doc = {
            "schema": "ietf-plants-mtc-09",
            "oid": oid,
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
            draft_profile=PLANTS_MTC_DRAFT_VERSION,
            oid=oid,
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
        wire = cert.encode_mtc_v09_wire()
        wire_check = MerkleTreeCertificate.decode_and_verify_mtc_v09_wire(
            wire,
            bytes.fromhex(cert.tree_head_hex),
        ) if cert.draft_profile.endswith("-09") else {"verified": inclusion_ok}
        revoked, rev_entry = self.is_index_revoked(cert.leaf_index)
        return {
            "valid": bool(inclusion_ok and wire_check["verified"] and not revoked),
            "inclusion_verified": inclusion_ok,
            "mtc_v09_implicit_wire_verified": bool(wire_check["verified"]),
            "draft_profile": cert.draft_profile,
            "oid": cert.oid,
            "revoked": revoked,
            "revocation_detail": asdict(rev_entry) if rev_entry else None,
            "wire_footprint_bytes": len(wire),
        }
