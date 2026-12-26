#!/usr/bin/env python3
"""Dual-Backend RFC 8032 Ed25519 Digital Signature Engine.

Uses C/Rust `cryptography` Ed25519 implementation automatically when installed;
falls back cleanly to an exact, deterministic pure-Python RFC 8032 Ed25519
implementation (key generation, deterministic SHA-512 clamping & signing, and
strict `S < L` verification) so all SCITT COSE_Sign1 and Witness Quorum operations
execute identically in zero-dependency standard-library environments.
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass

try:
    from cryptography.exceptions import InvalidSignature as _InvalidSignature
    from cryptography.hazmat.primitives import serialization as _serialization
    from cryptography.hazmat.primitives.asymmetric.ed25519 import (
        Ed25519PrivateKey as _NativeEd25519Priv,
        Ed25519PublicKey as _NativeEd25519Pub,
    )
    ED25519_BACKEND = "native_cryptography"
except ImportError:
    _NativeEd25519Priv = None  # type: ignore[assignment]
    _NativeEd25519Pub = None  # type: ignore[assignment]
    _InvalidSignature = Exception  # type: ignore[assignment]
    _serialization = None  # type: ignore[assignment]
    ED25519_BACKEND = "pure_python_rfc8032"


# Edwards25519 curve constants per IETF RFC 8032 Section 5.1
_P = (1 << 255) - 19
_L = (1 << 252) + 27742317777372353535851937790883648493
_D = (-121665 * pow(121666, _P - 2, _P)) % _P
_I = pow(2, (_P - 1) // 4, _P)
_BY = (4 * pow(5, _P - 2, _P)) % _P
_BX = 15112221349535400772501151409588531511454012693041857206046113283949847762202
_BASE_POINT = (_BX, _BY, 1, (_BX * _BY) % _P)


def _point_add(
    P: tuple[int, int, int, int],
    Q: tuple[int, int, int, int],
) -> tuple[int, int, int, int]:
    x1, y1, z1, t1 = P
    x2, y2, z2, t2 = Q
    a = ((y1 - x1) * (y2 - x2)) % _P
    b = ((y1 + x1) * (y2 + x2)) % _P
    c = (t1 * 2 * _D * t2) % _P
    d = (z1 * 2 * z2) % _P
    e = (b - a) % _P
    f = (d - c) % _P
    g = (d + c) % _P
    h = (b + a) % _P
    return (e * f) % _P, (g * h) % _P, (f * g) % _P, (e * h) % _P


def _scalar_mult(s: int, P: tuple[int, int, int, int]) -> tuple[int, int, int, int]:
    Q = (0, 1, 1, 0)
    cur = P
    while s > 0:
        if s & 1:
            Q = _point_add(Q, cur)
        cur = _point_add(cur, cur)
        s >>= 1
    return Q


def _encode_point(P: tuple[int, int, int, int]) -> bytes:
    x, y, z, _ = P
    zi = pow(z, _P - 2, _P)
    xp = (x * zi) % _P
    yp = (y * zi) % _P
    out = bytearray(yp.to_bytes(32, "little"))
    if xp & 1:
        out[31] |= 0x80
    return bytes(out)


def _decode_point(enc: bytes) -> tuple[int, int, int, int] | None:
    if len(enc) != 32:
        return None
    y = int.from_bytes(enc, "little") & ((1 << 255) - 1)
    x_sign = (enc[31] >> 7) & 1
    if y >= _P:
        return None
    y2 = (y * y) % _P
    u = (y2 - 1) % _P
    v = (_D * y2 + 1) % _P
    x2 = (u * pow(v, _P - 2, _P)) % _P
    if x2 == 0:
        if x_sign:
            return None
        return 0, y, 1, 0
    x = pow(x2, (_P + 3) // 8, _P)
    if (x * x - x2) % _P != 0:
        x = (x * _I) % _P
    if (x * x - x2) % _P != 0:
        return None
    if (x & 1) != x_sign:
        x = _P - x
    return x, y, 1, (x * y) % _P


def ed25519_pubkey_from_seed_pure(seed_32b: bytes) -> bytes:
    """Derive 32-byte RFC 8032 Ed25519 public key from 32-byte secret seed."""
    if len(seed_32b) != 32:
        raise ValueError("Ed25519 seed must be exactly 32 bytes")
    h = bytearray(hashlib.sha512(seed_32b).digest())
    h[0] &= 248
    h[31] &= 127
    h[31] |= 64
    a = int.from_bytes(h[:32], "little")
    return _encode_point(_scalar_mult(a, _BASE_POINT))


def ed25519_sign_pure(seed_32b: bytes, message: bytes) -> bytes:
    """Compute deterministic 64-byte RFC 8032 Ed25519 signature."""
    if len(seed_32b) != 32:
        raise ValueError("Ed25519 seed must be exactly 32 bytes")
    h = bytearray(hashlib.sha512(seed_32b).digest())
    prefix = bytes(h[32:64])
    h[0] &= 248
    h[31] &= 127
    h[31] |= 64
    a = int.from_bytes(h[:32], "little")
    A_enc = _encode_point(_scalar_mult(a, _BASE_POINT))
    r = int.from_bytes(hashlib.sha512(prefix + message).digest(), "little") % _L
    R_enc = _encode_point(_scalar_mult(r, _BASE_POINT))
    k = int.from_bytes(hashlib.sha512(R_enc + A_enc + message).digest(), "little") % _L
    S = (r + k * a) % _L
    return R_enc + S.to_bytes(32, "little")


def ed25519_verify_pure(pubkey_32b: bytes, signature_64b: bytes, message: bytes) -> bool:
    """Verify 64-byte RFC 8032 Ed25519 signature with strict cofactorless S < L check."""
    if len(pubkey_32b) != 32 or len(signature_64b) != 64:
        return False
    R_enc = signature_64b[:32]
    S = int.from_bytes(signature_64b[32:], "little")
    if S >= _L:
        return False
    A = _decode_point(pubkey_32b)
    R = _decode_point(R_enc)
    if A is None or R is None:
        return False
    k = int.from_bytes(hashlib.sha512(R_enc + pubkey_32b + message).digest(), "little") % _L
    lhs = _scalar_mult(S, _BASE_POINT)
    rhs = _point_add(R, _scalar_mult(k, A))
    return (lhs[0] * rhs[2] - rhs[0] * lhs[2]) % _P == 0 and (lhs[1] * rhs[2] - rhs[1] * lhs[2]) % _P == 0


@dataclass(frozen=True)
class Ed25519KeyPair:
    """Deterministic Ed25519 signing identity for SCITT Issuers and Witness Nodes."""

    key_id: str
    seed_bytes: bytes
    public_key_bytes: bytes

    @classmethod
    def from_seed(cls, key_id: str, seed_32b: bytes) -> Ed25519KeyPair:
        if len(seed_32b) != 32:
            raise ValueError("Ed25519 seed must be 32 bytes")
        if _NativeEd25519Priv is not None and _serialization is not None:
            priv = _NativeEd25519Priv.from_private_bytes(seed_32b)
            pub = priv.public_key().public_bytes(
                encoding=_serialization.Encoding.Raw,
                format=_serialization.PublicFormat.Raw,
            )
        else:
            pub = ed25519_pubkey_from_seed_pure(seed_32b)
        return cls(key_id=key_id, seed_bytes=seed_32b, public_key_bytes=pub)

    @classmethod
    def from_domain_label(cls, key_id: str, domain_secret: str) -> Ed25519KeyPair:
        seed = hashlib.sha256(f"SCITT_ED25519_KEYGEN_V1|{key_id}|{domain_secret}".encode("utf-8")).digest()
        return cls.from_seed(key_id=key_id, seed_32b=seed)

    @property
    def public_key_hex(self) -> str:
        return self.public_key_bytes.hex()

    def sign(self, message: bytes) -> bytes:
        if _NativeEd25519Priv is not None:
            return _NativeEd25519Priv.from_private_bytes(self.seed_bytes).sign(message)
        return ed25519_sign_pure(self.seed_bytes, message)


def verify_ed25519(pubkey_32b: bytes, signature_64b: bytes, message: bytes, force_pure: bool = False) -> bool:
    """Verify Ed25519 signature using native backend when available or pure-Python RFC 8032."""
    if len(pubkey_32b) != 32 or len(signature_64b) != 64:
        return False
    if not force_pure and _NativeEd25519Pub is not None:
        try:
            _NativeEd25519Pub.from_public_bytes(pubkey_32b).verify(signature_64b, message)
            return True
        except (_InvalidSignature, ValueError):
            return False
    return ed25519_verify_pure(pubkey_32b, signature_64b, message)
