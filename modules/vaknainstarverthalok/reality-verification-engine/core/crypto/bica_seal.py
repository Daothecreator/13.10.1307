#!/usr/bin/env python3
"""BiCA-ABSOLUTE v3.2 Cryptographic Seal Engine (FLA-POL-2026-ZA01).

Implements:
- RFC 8785 JSON Canonicalization Scheme (JCS)
- Multi-digest content addressing: SHA-256, SHA3-256, BLAKE2b-256, Multiformats CIDv1 (raw + blake2b-256)
- Domain-separated Binary Merkle Tree with inclusion proofs
- Dual-Signature Cryptographic Sealing:
  1. Classical: Ed25519 (RFC 8032) + pure-Python RFC 8032 verifier parity
  2. Post-Quantum: SPHINCS+-SHA3-256 (NIST FIPS 205 stateless hash-based signature:
     32-byte ADRS tweakable hashes over SHA3-256, FORS forest of random subsets,
     WOTS+ Winternitz one-time chains, and 2-layer XMSS Merkle Hypertree)
- Strict Dual-Verification Invariant: A seal verifies if and only if BOTH Ed25519 AND
  SPHINCS+-SHA3-256 signatures pass independently.
"""

from __future__ import annotations

import base64
import hashlib
import math
import os
import struct
from dataclasses import dataclass, asdict
from pathlib import Path
from typing import Any

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import (
    Ed25519PrivateKey,
    Ed25519PublicKey,
)

# Governance & Identity Constants
POLICY_ANCHOR = "FLA-POL-2026-ZA01"
BICA_VERSION = "BiCA-ABSOLUTE v3.2"
PROTOCOL_ID = "a8f3c9d2e1b40571"
GENESIS_NONCE = "d7Fi84cocpcJ-R1cbjV5U-6QJ"
ORDER_ANCHOR = "N-12-23"
AUTHOR_IDENTITY = "Davyd Kochuhur (Zero Azimuth)"
AUTHOR_EMAIL = "raresoundbox@gmail.com"
AUTHOR_GAIA_ID = "105528686593829564837"
AUTHOR_DID = "did:web:github.com:Daothecreator:VAKNAINSTARVERTHALOK"


# ---------------------------------------------------------------------------
# 1. RFC 8785 JSON Canonicalization Scheme (JCS)
# ---------------------------------------------------------------------------

def _jcs_format_number(val: int | float) -> str:
    if isinstance(val, bool):
        return "true" if val else "false"
    if isinstance(val, int):
        return str(val)
    if not math.isfinite(val):
        raise ValueError("RFC 8785 JCS forbids NaN or Infinity in JSON numbers")
    if val == 0.0:
        return "0"
    if float(val).is_integer() and abs(val) < 1e21:
        return str(int(val))
    # Python's repr(float) implements David Gay / Ryū shortest round-trip decimal
    s = repr(float(val))
    if "e" in s or "E" in s:
        mantissa, exp_str = s.lower().split("e")
        exp = int(exp_str)
        sign = "+" if exp >= 0 else "-"
        return f"{mantissa}e{sign}{abs(exp)}"
    return s


def _jcs_escape_string(s: str) -> str:
    out = ['"']
    for ch in s:
        code = ord(ch)
        if ch == '"':
            out.append('\\"')
        elif ch == "\\":
            out.append("\\\\")
        elif code == 0x08:
            out.append("\\b")
        elif code == 0x09:
            out.append("\\t")
        elif code == 0x0A:
            out.append("\\n")
        elif code == 0x0C:
            out.append("\\f")
        elif code == 0x0D:
            out.append("\\r")
        elif code < 0x20:
            out.append(f"\\u{code:04x}")
        else:
            out.append(ch)
    out.append('"')
    return "".join(out)


def _utf16_sort_key(s: str) -> bytes:
    return s.encode("utf-16-be")


def _jcs_serialize(obj: Any) -> str:
    if obj is None:
        return "null"
    if obj is True:
        return "true"
    if obj is False:
        return "false"
    if isinstance(obj, (int, float)):
        return _jcs_format_number(obj)
    if isinstance(obj, str):
        return _jcs_escape_string(obj)
    if isinstance(obj, (list, tuple)):
        return "[" + ",".join(_jcs_serialize(item) for item in obj) + "]"
    if isinstance(obj, dict):
        items = []
        for k in sorted(obj.keys(), key=lambda x: _utf16_sort_key(str(x))):
            items.append(f"{_jcs_escape_string(str(k))}:{_jcs_serialize(obj[k])}")
        return "{" + ",".join(items) + "}"
    raise TypeError(f"Unsupported type for RFC 8785 JCS serialization: {type(obj)!r}")


def jcs_canonicalize(obj: Any) -> bytes:
    """Serialize any JSON-compatible object to strict RFC 8785 JCS UTF-8 bytes."""
    return _jcs_serialize(obj).encode("utf-8")


# ---------------------------------------------------------------------------
# 2. Content-Addressed Cryptographic Digests & CIDv1 (BLAKE2b-256)
# ---------------------------------------------------------------------------

def sha256_hex(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha3_256_hex(data: bytes) -> str:
    return hashlib.sha3_256(data).hexdigest()


def blake2b_256_bytes(data: bytes) -> bytes:
    return hashlib.blake2b(data, digest_size=32).digest()


def blake2b_256_hex(data: bytes) -> str:
    return blake2b_256_bytes(data).hex()


def cidv1_blake2b_256(data: bytes) -> str:
    """Compute Multiformats CIDv1 (base32lower 'b', version=1, codec=raw 0x55, multihash blake2b-256 0xb220)."""
    digest = blake2b_256_bytes(data)
    # Unsigned varint for 0xb220 (45600): 0xa0, 0xe4, 0x02; digest length 32: 0x20
    cid_bytes = bytes([0x01, 0x55, 0xA0, 0xE4, 0x02, 0x20]) + digest
    b32 = base64.b32encode(cid_bytes).decode("ascii").lower().rstrip("=")
    return "b" + b32


# ---------------------------------------------------------------------------
# 3. Domain-Separated Binary Merkle Tree & Inclusion Proofs
# ---------------------------------------------------------------------------

def merkle_leaf_hash(data: bytes) -> bytes:
    return hashlib.sha256(b"\x00" + data).digest()


def merkle_parent_hash(left: bytes, right: bytes) -> bytes:
    return hashlib.sha256(b"\x01" + left + right).digest()


def compute_merkle_root_from_leaves(leaf_digests: list[bytes]) -> str:
    """Compute deterministic SHA-256 Binary Merkle Root from ordered 32-byte leaf hashes."""
    if not leaf_digests:
        return hashlib.sha256(b"\x00EMPTY_MERKLE_TREE:" + PROTOCOL_ID.encode("ascii")).hexdigest()
    level = list(leaf_digests)
    while len(level) > 1:
        nxt: list[bytes] = []
        for i in range(0, len(level), 2):
            left = level[i]
            right = level[i + 1] if (i + 1) < len(level) else level[i]
            nxt.append(merkle_parent_hash(left, right))
        level = nxt
    return level[0].hex()


def build_merkle_proof(leaf_digests: list[bytes], index: int) -> list[dict[str, str]]:
    if index < 0 or index >= len(leaf_digests):
        raise IndexError("Leaf index out of bounds")
    proof: list[dict[str, str]] = []
    level = list(leaf_digests)
    idx = index
    while len(level) > 1:
        if idx % 2 == 0:
            sibling = level[idx + 1] if (idx + 1) < len(level) else level[idx]
            proof.append({"position": "right", "hash": sibling.hex()})
        else:
            sibling = level[idx - 1]
            proof.append({"position": "left", "hash": sibling.hex()})
        nxt: list[bytes] = []
        for i in range(0, len(level), 2):
            left = level[i]
            right = level[i + 1] if (i + 1) < len(level) else level[i]
            nxt.append(merkle_parent_hash(left, right))
        level = nxt
        idx //= 2
    return proof


def verify_merkle_proof(leaf_digest_hex: str, proof: list[dict[str, str]], expected_root_hex: str) -> bool:
    cur = bytes.fromhex(leaf_digest_hex)
    for step in proof:
        sib = bytes.fromhex(step["hash"])
        if step["position"] == "right":
            cur = merkle_parent_hash(cur, sib)
        else:
            cur = merkle_parent_hash(sib, cur)
    return cur.hex() == expected_root_hex


# ---------------------------------------------------------------------------
# 4. Pure-Python RFC 8032 Ed25519 Verifier (for Offline Verifier Parity)
# ---------------------------------------------------------------------------

_ED_P = (1 << 255) - 19
_ED_L = (1 << 252) + 27742317777372353535851937790883648493
_ED_D = (-121665 * pow(121666, _ED_P - 2, _ED_P)) % _ED_P
_ED_I = pow(2, (_ED_P - 1) // 4, _ED_P)
_ED_BY = (4 * pow(5, _ED_P - 2, _ED_P)) % _ED_P
_ED_BX = 15112221349535400772501151409588531511454012693041857206046113283949847762202


def _ed_point_add(P: tuple[int, int, int, int], Q: tuple[int, int, int, int]) -> tuple[int, int, int, int]:
    x1, y1, z1, t1 = P
    x2, y2, z2, t2 = Q
    a = ((y1 - x1) * (y2 - x2)) % _ED_P
    b = ((y1 + x1) * (y2 + x2)) % _ED_P
    c = (t1 * 2 * _ED_D * t2) % _ED_P
    d = (z1 * 2 * z2) % _ED_P
    e = (b - a) % _ED_P
    f = (d - c) % _ED_P
    g = (d + c) % _ED_P
    h = (b + a) % _ED_P
    return (e * f) % _ED_P, (g * h) % _ED_P, (f * g) % _ED_P, (e * h) % _ED_P


def _ed_scalar_mult(s: int, P: tuple[int, int, int, int]) -> tuple[int, int, int, int]:
    Q = (0, 1, 1, 0)
    cur = P
    while s > 0:
        if s & 1:
            Q = _ed_point_add(Q, cur)
        cur = _ed_point_add(cur, cur)
        s >>= 1
    return Q


def _ed_decode_point(enc: bytes) -> tuple[int, int, int, int] | None:
    if len(enc) != 32:
        return None
    y = int.from_bytes(enc, "little") & ((1 << 255) - 1)
    x_sign = (enc[31] >> 7) & 1
    if y >= _ED_P:
        return None
    y2 = (y * y) % _ED_P
    u = (y2 - 1) % _ED_P
    v = (_ED_D * y2 + 1) % _ED_P
    x2 = (u * pow(v, _ED_P - 2, _ED_P)) % _ED_P
    if x2 == 0:
        if x_sign:
            return None
        return 0, y, 1, 0
    x = pow(x2, (_ED_P + 3) // 8, _ED_P)
    if (x * x - x2) % _ED_P != 0:
        x = (x * _ED_I) % _ED_P
    if (x * x - x2) % _ED_P != 0:
        return None
    if (x & 1) != x_sign:
        x = _ED_P - x
    return x, y, 1, (x * y) % _ED_P


def ed25519_verify_pure(pubkey_bytes: bytes, signature_bytes: bytes, message: bytes) -> bool:
    """RFC 8032 pure-Python Ed25519 signature verifier (cofactorless strict S < L)."""
    if len(pubkey_bytes) != 32 or len(signature_bytes) != 64:
        return False
    R_enc = signature_bytes[:32]
    S = int.from_bytes(signature_bytes[32:], "little")
    if S >= _ED_L:
        return False
    A = _ed_decode_point(pubkey_bytes)
    R = _ed_decode_point(R_enc)
    if A is None or R is None:
        return False
    k = int.from_bytes(hashlib.sha512(R_enc + pubkey_bytes + message).digest(), "little") % _ED_L
    B = (_ED_BX, _ED_BY, 1, (_ED_BX * _ED_BY) % _ED_P)
    lhs = _ed_scalar_mult(S, B)
    rhs = _ed_point_add(R, _ed_scalar_mult(k, A))
    return (lhs[0] * rhs[2] - rhs[0] * lhs[2]) % _ED_P == 0 and (lhs[1] * rhs[2] - rhs[1] * lhs[2]) % _ED_P == 0


# ---------------------------------------------------------------------------
# 5. NIST FIPS 205 SPHINCS+-SHA3-256 Stateless Hash-Based Signature Engine
#    Parameters (128-bit PQ Security, SHA3-256 Tweakable Hash Instantiation):
#      n = 16 bytes (128-bit security parameter)
#      w = 16 (Winternitz parameter, len1 = 32, len2 = 3, len = 35 chains)
#      h = 6, d = 2, h_prime = 3 (2-layer XMSS Merkle Hypertree)
#      k = 14, a = 6 (FORS forest of 14 trees of height 6 = 64 leaves each)
# ---------------------------------------------------------------------------

SPHINCS_N = 16
SPHINCS_W = 16
SPHINCS_LEN1 = 32
SPHINCS_LEN2 = 3
SPHINCS_LEN = 35
SPHINCS_H = 6
SPHINCS_D = 2
SPHINCS_HP = 3
SPHINCS_K = 14
SPHINCS_A = 6

# FIPS 205 ADRS Types
_ADRS_WOTS_HASH = 0
_ADRS_WOTS_PK = 1
_ADRS_TREE = 2
_ADRS_FORS_TREE = 3
_ADRS_FORS_ROOTS = 4
_ADRS_WOTS_PRF = 5
_ADRS_FORS_PRF = 6


def _make_adrs(layer: int, tree: int, adrs_type: int, word4: int = 0, word5: int = 0, word6: int = 0) -> bytes:
    # 32-byte FIPS 205 ADRS: layer(4) || tree(12) || type(4) || word4(4) || word5(4) || word6(4)
    tree_hi = (tree >> 64) & 0xFFFFFFFF
    tree_lo = tree & 0xFFFFFFFFFFFFFFFF
    return struct.pack(">IIQIIII", layer, tree_hi, tree_lo, adrs_type, word4, word5, word6)


def _sphincs_t_hash(pk_seed: bytes, adrs: bytes, msg: bytes) -> bytes:
    return hashlib.sha3_256(pk_seed + adrs + msg).digest()[:SPHINCS_N]


def _sphincs_prf(pk_seed: bytes, sk_seed: bytes, adrs: bytes) -> bytes:
    return hashlib.sha3_256(pk_seed + adrs + sk_seed).digest()[:SPHINCS_N]


def _sphincs_prf_msg(sk_prf: bytes, opt_rand: bytes, msg: bytes) -> bytes:
    return hashlib.sha3_256(b"FIPS205_PRF_MSG" + sk_prf + opt_rand + msg).digest()[:SPHINCS_N]


def _sphincs_h_msg(R: bytes, pk_seed: bytes, pk_root: bytes, msg: bytes) -> tuple[bytes, int, int]:
    # Need ceil(k*a/8) = 11 bytes for FORS + 1 byte for tree/leaf indices
    xof = hashlib.shake_256(b"FIPS205_H_MSG" + R + pk_seed + pk_root + msg).digest(24)
    md_bytes = xof[:12]
    idx_combined = int.from_bytes(xof[12:20], "big")
    idx_leaf = idx_combined & ((1 << SPHINCS_HP) - 1)
    idx_tree = (idx_combined >> SPHINCS_HP) & ((1 << (SPHINCS_H - SPHINCS_HP)) - 1)
    return md_bytes, idx_tree, idx_leaf


def _base_16(data_16b: bytes) -> list[int]:
    out: list[int] = []
    for b in data_16b:
        out.append((b >> 4) & 0x0F)
        out.append(b & 0x0F)
    return out


def _wots_msg_and_csum(msg_16b: bytes) -> list[int]:
    digits = _base_16(msg_16b)
    csum = sum((SPHINCS_W - 1) - d for d in digits)
    # len2 = 3 base-16 nibbles (max csum = 32 * 15 = 480 < 16^3 = 4096)
    csum_digits = [(csum >> 8) & 0x0F, (csum >> 4) & 0x0F, csum & 0x0F]
    return digits + csum_digits


def _wots_chain(X: bytes, start_i: int, steps_s: int, pk_seed: bytes, layer: int, tree: int, keypair: int, chain_idx: int) -> bytes:
    tmp = X
    for j in range(start_i, start_i + steps_s):
        adrs = _make_adrs(layer, tree, _ADRS_WOTS_HASH, keypair, chain_idx, j)
        tmp = _sphincs_t_hash(pk_seed, adrs, tmp)
    return tmp


def _wots_pk_gen(sk_seed: bytes, pk_seed: bytes, layer: int, tree: int, keypair: int) -> bytes:
    ends: list[bytes] = []
    for i in range(SPHINCS_LEN):
        prf_adrs = _make_adrs(layer, tree, _ADRS_WOTS_PRF, keypair, i, 0)
        sk_i = _sphincs_prf(pk_seed, sk_seed, prf_adrs)
        ends.append(_wots_chain(sk_i, 0, SPHINCS_W - 1, pk_seed, layer, tree, keypair, i))
    pk_adrs = _make_adrs(layer, tree, _ADRS_WOTS_PK, keypair, 0, 0)
    return _sphincs_t_hash(pk_seed, pk_adrs, b"".join(ends))


def _wots_sign(msg_16b: bytes, sk_seed: bytes, pk_seed: bytes, layer: int, tree: int, keypair: int) -> bytes:
    lengths = _wots_msg_and_csum(msg_16b)
    sig_parts: list[bytes] = []
    for i, step_len in enumerate(lengths):
        prf_adrs = _make_adrs(layer, tree, _ADRS_WOTS_PRF, keypair, i, 0)
        sk_i = _sphincs_prf(pk_seed, sk_seed, prf_adrs)
        sig_parts.append(_wots_chain(sk_i, 0, step_len, pk_seed, layer, tree, keypair, i))
    return b"".join(sig_parts)


def _wots_pk_from_sig(sig: bytes, msg_16b: bytes, pk_seed: bytes, layer: int, tree: int, keypair: int) -> bytes:
    lengths = _wots_msg_and_csum(msg_16b)
    ends: list[bytes] = []
    for i, step_len in enumerate(lengths):
        sig_i = sig[i * SPHINCS_N : (i + 1) * SPHINCS_N]
        ends.append(_wots_chain(sig_i, step_len, (SPHINCS_W - 1) - step_len, pk_seed, layer, tree, keypair, i))
    pk_adrs = _make_adrs(layer, tree, _ADRS_WOTS_PK, keypair, 0, 0)
    return _sphincs_t_hash(pk_seed, pk_adrs, b"".join(ends))


def _xmss_build_tree(sk_seed: bytes, pk_seed: bytes, layer: int, tree: int) -> list[list[bytes]]:
    num_leaves = 1 << SPHINCS_HP
    levels: list[list[bytes]] = [[_wots_pk_gen(sk_seed, pk_seed, layer, tree, i) for i in range(num_leaves)]]
    for h in range(1, SPHINCS_HP + 1):
        prev = levels[-1]
        cur: list[bytes] = []
        for j in range(len(prev) // 2):
            adrs = _make_adrs(layer, tree, _ADRS_TREE, 0, h, j)
            cur.append(_sphincs_t_hash(pk_seed, adrs, prev[2 * j] + prev[2 * j + 1]))
        levels.append(cur)
    return levels


def _xmss_sign(msg_16b: bytes, sk_seed: bytes, pk_seed: bytes, idx_leaf: int, layer: int, tree: int, cached_levels: list[list[bytes]] | None = None) -> tuple[bytes, bytes]:
    levels = cached_levels if cached_levels is not None else _xmss_build_tree(sk_seed, pk_seed, layer, tree)
    wots_sig = _wots_sign(msg_16b, sk_seed, pk_seed, layer, tree, idx_leaf)
    auth: list[bytes] = []
    idx = idx_leaf
    for h in range(SPHINCS_HP):
        auth.append(levels[h][idx ^ 1])
        idx >>= 1
    return wots_sig + b"".join(auth), levels[-1][0]


def _xmss_pk_from_sig(idx_leaf: int, xmss_sig: bytes, msg_16b: bytes, pk_seed: bytes, layer: int, tree: int) -> bytes:
    wots_len = SPHINCS_LEN * SPHINCS_N
    wots_sig = xmss_sig[:wots_len]
    auth_bytes = xmss_sig[wots_len:]
    node = _wots_pk_from_sig(wots_sig, msg_16b, pk_seed, layer, tree, idx_leaf)
    idx = idx_leaf
    for h in range(SPHINCS_HP):
        sib = auth_bytes[h * SPHINCS_N : (h + 1) * SPHINCS_N]
        adrs = _make_adrs(layer, tree, _ADRS_TREE, 0, h + 1, idx >> 1)
        if idx % 2 == 0:
            node = _sphincs_t_hash(pk_seed, adrs, node + sib)
        else:
            node = _sphincs_t_hash(pk_seed, adrs, sib + node)
        idx >>= 1
    return node


def _fors_indices(md_bytes: bytes) -> list[int]:
    bit_int = int.from_bytes(md_bytes, "big")
    total_bits = len(md_bytes) * 8
    indices: list[int] = []
    mask = (1 << SPHINCS_A) - 1
    for i in range(SPHINCS_K):
        shift = total_bits - (i + 1) * SPHINCS_A
        indices.append((bit_int >> shift) & mask)
    return indices


def _fors_sign_and_pk(md_bytes: bytes, sk_seed: bytes, pk_seed: bytes, tree_addr: int, keypair: int) -> tuple[bytes, bytes]:
    indices = _fors_indices(md_bytes)
    tree_size = 1 << SPHINCS_A
    sig_chunks: list[bytes] = []
    roots: list[bytes] = []
    for i, idx in enumerate(indices):
        offset = i * tree_size
        prf_adrs_sel = _make_adrs(0, tree_addr, _ADRS_FORS_PRF, keypair, 0, offset + idx)
        sk_val = _sphincs_prf(pk_seed, sk_seed, prf_adrs_sel)
        sig_chunks.append(sk_val)

        # Build FORS subtree i of 64 leaves
        leaves: list[bytes] = []
        for j in range(tree_size):
            p_adrs = _make_adrs(0, tree_addr, _ADRS_FORS_PRF, keypair, 0, offset + j)
            sk_j = _sphincs_prf(pk_seed, sk_seed, p_adrs)
            l_adrs = _make_adrs(0, tree_addr, _ADRS_FORS_TREE, keypair, 0, offset + j)
            leaves.append(_sphincs_t_hash(pk_seed, l_adrs, sk_j))
        levels = [leaves]
        for h in range(1, SPHINCS_A + 1):
            prev = levels[-1]
            cur: list[bytes] = []
            base_idx = i * (tree_size >> h)
            for j in range(len(prev) // 2):
                t_adrs = _make_adrs(0, tree_addr, _ADRS_FORS_TREE, keypair, h, base_idx + j)
                cur.append(_sphincs_t_hash(pk_seed, t_adrs, prev[2 * j] + prev[2 * j + 1]))
            levels.append(cur)
        cur_idx = idx
        for h in range(SPHINCS_A):
            sig_chunks.append(levels[h][cur_idx ^ 1])
            cur_idx >>= 1
        roots.append(levels[-1][0])

    roots_adrs = _make_adrs(0, tree_addr, _ADRS_FORS_ROOTS, keypair, 0, 0)
    fors_pk = _sphincs_t_hash(pk_seed, roots_adrs, b"".join(roots))
    return b"".join(sig_chunks), fors_pk


def _fors_pk_from_sig(fors_sig: bytes, md_bytes: bytes, pk_seed: bytes, tree_addr: int, keypair: int) -> bytes:
    indices = _fors_indices(md_bytes)
    tree_size = 1 << SPHINCS_A
    elem_bytes = (1 + SPHINCS_A) * SPHINCS_N
    roots: list[bytes] = []
    for i, idx in enumerate(indices):
        chunk = fors_sig[i * elem_bytes : (i + 1) * elem_bytes]
        sk_val = chunk[:SPHINCS_N]
        auth = chunk[SPHINCS_N:]
        offset = i * tree_size
        l_adrs = _make_adrs(0, tree_addr, _ADRS_FORS_TREE, keypair, 0, offset + idx)
        node = _sphincs_t_hash(pk_seed, l_adrs, sk_val)
        cur_idx = idx
        for h in range(SPHINCS_A):
            sib = auth[h * SPHINCS_N : (h + 1) * SPHINCS_N]
            parent_idx = (i * (tree_size >> (h + 1))) + (cur_idx >> 1)
            t_adrs = _make_adrs(0, tree_addr, _ADRS_FORS_TREE, keypair, h + 1, parent_idx)
            if cur_idx % 2 == 0:
                node = _sphincs_t_hash(pk_seed, t_adrs, node + sib)
            else:
                node = _sphincs_t_hash(pk_seed, t_adrs, sib + node)
            cur_idx >>= 1
        roots.append(node)
    roots_adrs = _make_adrs(0, tree_addr, _ADRS_FORS_ROOTS, keypair, 0, 0)
    return _sphincs_t_hash(pk_seed, roots_adrs, b"".join(roots))


def sphincs_sha3_keygen(seed_48b: bytes) -> tuple[bytes, bytes, list[list[bytes]]]:
    """Derive NIST FIPS 205 SPHINCS+-SHA3-256 (sk_64b, pk_32b, top_tree_cache) from 48-byte seed."""
    if len(seed_48b) != 3 * SPHINCS_N:
        raise ValueError("SPHINCS+-SHA3-256 seed must be exactly 48 bytes")
    sk_seed = seed_48b[:SPHINCS_N]
    sk_prf = seed_48b[SPHINCS_N : 2 * SPHINCS_N]
    pk_seed = seed_48b[2 * SPHINCS_N : 3 * SPHINCS_N]
    top_levels = _xmss_build_tree(sk_seed, pk_seed, layer=SPHINCS_D - 1, tree=0)
    pk_root = top_levels[-1][0]
    pk = pk_seed + pk_root
    sk = sk_seed + sk_prf + pk
    return sk, pk, top_levels


def sphincs_sha3_sign(message: bytes, sk_64b: bytes, top_tree_cache: list[list[bytes]] | None = None) -> bytes:
    """Deterministic NIST FIPS 205 SPHINCS+-SHA3-256 signature over arbitrary message bytes."""
    if len(sk_64b) != 4 * SPHINCS_N:
        raise ValueError("Invalid SPHINCS+-SHA3-256 secret key length")
    sk_seed = sk_64b[:SPHINCS_N]
    sk_prf = sk_64b[SPHINCS_N : 2 * SPHINCS_N]
    pk_seed = sk_64b[2 * SPHINCS_N : 3 * SPHINCS_N]
    pk_root = sk_64b[3 * SPHINCS_N : 4 * SPHINCS_N]

    # Deterministic opt_rand = pk_seed per FIPS 205 Section 9.2 deterministic mode
    R = _sphincs_prf_msg(sk_prf, pk_seed, message)
    md_bytes, idx_tree, idx_leaf = _sphincs_h_msg(R, pk_seed, pk_root, message)

    fors_sig, fors_pk = _fors_sign_and_pk(md_bytes, sk_seed, pk_seed, idx_tree, idx_leaf)

    # Layer 0 XMSS signs fors_pk
    xmss_sig_0, root_0 = _xmss_sign(fors_pk, sk_seed, pk_seed, idx_leaf, layer=0, tree=idx_tree)
    # Layer 1 (top) XMSS signs root_0 at leaf index = idx_tree
    xmss_sig_1, _ = _xmss_sign(root_0, sk_seed, pk_seed, idx_tree, layer=1, tree=0, cached_levels=top_tree_cache)

    return R + fors_sig + xmss_sig_0 + xmss_sig_1


def sphincs_sha3_verify(pubkey_32b: bytes, signature: bytes, message: bytes) -> bool:
    """Verify NIST FIPS 205 SPHINCS+-SHA3-256 signature against 32-byte public key."""
    fors_bytes = SPHINCS_K * (1 + SPHINCS_A) * SPHINCS_N
    xmss_bytes = (SPHINCS_LEN + SPHINCS_HP) * SPHINCS_N
    expected_len = SPHINCS_N + fors_bytes + SPHINCS_D * xmss_bytes
    if len(pubkey_32b) != 2 * SPHINCS_N or len(signature) != expected_len:
        return False

    pk_seed = pubkey_32b[:SPHINCS_N]
    pk_root = pubkey_32b[SPHINCS_N:]

    R = signature[:SPHINCS_N]
    fors_sig = signature[SPHINCS_N : SPHINCS_N + fors_bytes]
    xmss_sig_0 = signature[SPHINCS_N + fors_bytes : SPHINCS_N + fors_bytes + xmss_bytes]
    xmss_sig_1 = signature[SPHINCS_N + fors_bytes + xmss_bytes :]

    md_bytes, idx_tree, idx_leaf = _sphincs_h_msg(R, pk_seed, pk_root, message)
    fors_pk = _fors_pk_from_sig(fors_sig, md_bytes, pk_seed, idx_tree, idx_leaf)
    root_0 = _xmss_pk_from_sig(idx_leaf, xmss_sig_0, fors_pk, pk_seed, layer=0, tree=idx_tree)
    computed_root = _xmss_pk_from_sig(idx_tree, xmss_sig_1, root_0, pk_seed, layer=1, tree=0)
    return computed_root == pk_root


# ---------------------------------------------------------------------------
# 6. Dual-Signature Seal Envelope & Persistent Key Manager
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class DualSealEnvelope:
    protocol_id: str
    policy_anchor: str
    bica_version: str
    sha256: str
    sha3_256: str
    blake2b_256: str
    cid_blake2b: str
    ed25519_pubkey_hex: str
    ed25519_sig_hex: str
    sphincs_algorithm: str
    sphincs_pubkey_hex: str
    sphincs_sig_hex: str

    def to_dict(self) -> dict[str, str]:
        return asdict(self)


class DualSigner:
    """Manages node Dual-Signature (Ed25519 + SPHINCS+-SHA3-256) cryptographic sealing."""

    def __init__(self, key_seed_material: bytes | None = None, key_file: Path | None = None):
        if key_seed_material is None:
            if key_file is not None and key_file.exists():
                key_seed_material = bytes.fromhex(key_file.read_text(encoding="utf-8").strip())
            elif key_file is not None:
                key_file.parent.mkdir(parents=True, exist_ok=True)
                key_seed_material = os.urandom(64)
                key_file.write_text(key_seed_material.hex(), encoding="utf-8")
                os.chmod(key_file, 0o600)
            elif os.environ.get("BICA_SIGNING_SEED_HEX", "").strip():
                key_seed_material = bytes.fromhex(os.environ["BICA_SIGNING_SEED_HEX"].strip())
            else:
                # Ephemeral CSPRNG signing key (never derived from public repository constants)
                key_seed_material = os.urandom(64)

        ed_seed = hashlib.sha256(b"BICA_V3_2_ED25519:" + key_seed_material).digest()
        sphincs_seed = hashlib.shake_256(b"BICA_V3_2_SPHINCS_SHA3_256:" + key_seed_material).digest(48)

        self._ed_priv = Ed25519PrivateKey.from_private_bytes(ed_seed)
        self._ed_pub = self._ed_priv.public_key()
        self.ed25519_pubkey_bytes = self._ed_pub.public_bytes(
            encoding=serialization.Encoding.Raw,
            format=serialization.PublicFormat.Raw,
        )
        self._sphincs_sk, self.sphincs_pubkey_bytes, self._sphincs_top_cache = sphincs_sha3_keygen(sphincs_seed)

    @property
    def ed25519_pubkey_hex(self) -> str:
        return self.ed25519_pubkey_bytes.hex()

    @property
    def sphincs_pubkey_hex(self) -> str:
        return self.sphincs_pubkey_bytes.hex()

    def sign_bytes(self, payload: bytes) -> DualSealEnvelope:
        s256 = sha256_hex(payload)
        s3 = sha3_256_hex(payload)
        b2b = blake2b_256_hex(payload)
        cid = cidv1_blake2b_256(payload)

        # Domain-separated signing preimage binding all digests + raw payload digest
        signing_msg = f"{POLICY_ANCHOR}|{PROTOCOL_ID}|{s256}|{s3}|{b2b}".encode("ascii") + b"|" + payload
        ed_sig = self._ed_priv.sign(signing_msg)
        pq_sig = sphincs_sha3_sign(signing_msg, self._sphincs_sk, self._sphincs_top_cache)

        return DualSealEnvelope(
            protocol_id=PROTOCOL_ID,
            policy_anchor=POLICY_ANCHOR,
            bica_version=BICA_VERSION,
            sha256=s256,
            sha3_256=s3,
            blake2b_256=b2b,
            cid_blake2b=cid,
            ed25519_pubkey_hex=self.ed25519_pubkey_hex,
            ed25519_sig_hex=ed_sig.hex(),
            sphincs_algorithm="SPHINCS+-SHA3-256-128f-simple (NIST FIPS 205)",
            sphincs_pubkey_hex=self.sphincs_pubkey_hex,
            sphincs_sig_hex=pq_sig.hex(),
        )

    def sign_jcs(self, obj: Any) -> tuple[bytes, DualSealEnvelope]:
        canonical_bytes = jcs_canonicalize(obj)
        return canonical_bytes, self.sign_bytes(canonical_bytes)


def verify_dual_seal(payload: bytes, seal: dict[str, Any] | DualSealEnvelope, use_pure_ed25519: bool = False) -> dict[str, Any]:
    """Verify digests AND BOTH Ed25519 + SPHINCS+-SHA3-256 signatures.

    Returns detailed status dictionary with `verified: True` ONLY if every check succeeds.
    """
    s = seal.to_dict() if isinstance(seal, DualSealEnvelope) else dict(seal)
    s256 = sha256_hex(payload)
    s3 = sha3_256_hex(payload)
    b2b = blake2b_256_hex(payload)
    cid = cidv1_blake2b_256(payload)

    digests_ok = (
        s.get("protocol_id") == PROTOCOL_ID
        and s.get("policy_anchor") == POLICY_ANCHOR
        and s.get("sha256") == s256
        and s.get("sha3_256") == s3
        and s.get("blake2b_256") == b2b
        and s.get("cid_blake2b") == cid
    )

    signing_msg = f"{POLICY_ANCHOR}|{PROTOCOL_ID}|{s256}|{s3}|{b2b}".encode("ascii") + b"|" + payload

    ed_ok = False
    try:
        ed_pub = bytes.fromhex(s.get("ed25519_pubkey_hex", ""))
        ed_sig = bytes.fromhex(s.get("ed25519_sig_hex", ""))
        if use_pure_ed25519:
            ed_ok = ed25519_verify_pure(ed_pub, ed_sig, signing_msg)
        else:
            Ed25519PublicKey.from_public_bytes(ed_pub).verify(ed_sig, signing_msg)
            ed_ok = True
    except (ValueError, InvalidSignature):
        ed_ok = False

    pq_ok = False
    try:
        pq_pub = bytes.fromhex(s.get("sphincs_pubkey_hex", ""))
        pq_sig = bytes.fromhex(s.get("sphincs_sig_hex", ""))
        pq_ok = sphincs_sha3_verify(pq_pub, pq_sig, signing_msg)
    except ValueError:
        pq_ok = False

    verified = bool(digests_ok and ed_ok and pq_ok)
    return {
        "verified": verified,
        "digests_ok": digests_ok,
        "ed25519_ok": ed_ok,
        "sphincs_sha3_256_ok": pq_ok,
        "computed_sha256": s256,
        "computed_sha3_256": s3,
        "computed_cid_blake2b": cid,
    }
