#!/usr/bin/env python3
"""ABSOLUTE Vault, Shamir Secret Sharing, BIP-39 & STLC Kernel Bridge.

Integrates the ABSOLUTE repository architecture (`ABSOLUTE/absolute/core/vault/vault-format.md`):
- KDF: Argon2id (RFC 9106: 64 MiB default, 3 iterations, parallelism 2, 16-byte salt)
- AEAD: ChaCha20-Poly1305 (RFC 8439: 12-byte nonce, AAD = vault_version || object_path || created_at)
- Recovery: Deterministic BIP-39 24-word mnemonic (256-bit entropy + 8-bit SHA-256 checksum)
- Threshold Custody: Exact k-of-n (default 3-of-5) Shamir Secret Sharing over GF(2^8)
  (AES irreducible polynomial x^8 + x^4 + x^3 + x + 1 = 0x11B) via Lagrange interpolation
- Content-Addressed Audit Encyclopedia (CIDv1 + BLAKE2b-256)
- Native C11 STLC Policy Engine bridge (`build/absolute_stlc_core`)
"""

from __future__ import annotations

import base64
import hashlib
import json
import os
import subprocess
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

try:
    from argon2.low_level import Type as _Argon2Type, hash_secret_raw as _argon2_hash_raw
    ARGON2_BACKEND = "argon2id_rfc9106"
except ImportError:
    _Argon2Type = None
    _argon2_hash_raw = None
    ARGON2_BACKEND = "stdlib_scrypt_rfc7914"

from cryptography.hazmat.primitives.ciphers.aead import ChaCha20Poly1305

from .bica_seal import blake2b_256_hex, cidv1_blake2b_256, jcs_canonicalize, sha256_hex


# ---------------------------------------------------------------------------
# 1. Exact GF(256) Arithmetic (x^8 + x^4 + x^3 + x + 1 = 0x11B) for Shamir SSS
# ---------------------------------------------------------------------------

_GF_EXP = [0] * 512
_GF_LOG = [0] * 256


def _init_gf256() -> None:
    x = 1
    for i in range(255):
        _GF_EXP[i] = x
        _GF_EXP[i + 255] = x
        _GF_LOG[x] = i
        # Multiply by generator 0x03 in GF(2^8) / (0x11B)
        x_mul2 = (x << 1) ^ (0x11B if (x & 0x80) else 0)
        x = (x_mul2 ^ x) & 0xFF
    _GF_LOG[0] = 0


_init_gf256()


def _gf_mul(a: int, b: int) -> int:
    if a == 0 or b == 0:
        return 0
    return _GF_EXP[_GF_LOG[a] + _GF_LOG[b]]


def _gf_div(a: int, b: int) -> int:
    if b == 0:
        raise ZeroDivisionError("Division by zero in GF(256)")
    if a == 0:
        return 0
    return _GF_EXP[(_GF_LOG[a] - _GF_LOG[b]) % 255]


def shamir_split_secret(secret: bytes, threshold: int = 3, num_shares: int = 5, deterministic_seed: bytes | None = None) -> list[str]:
    """Split arbitrary byte secret into `num_shares` shares requiring `threshold` shares to reconstruct."""
    if not (2 <= threshold <= num_shares <= 255):
        raise ValueError("Invalid Shamir threshold parameters")
    if not secret:
        raise ValueError("Cannot split empty secret")

    coeff_stream = (
        hashlib.shake_256(b"ABSOLUTE_SHAMIR_COEFFS:" + deterministic_seed + secret).digest(len(secret) * (threshold - 1))
        if deterministic_seed is not None
        else os.urandom(len(secret) * (threshold - 1))
    )

    share_payloads = [bytearray(len(secret)) for _ in range(num_shares)]
    pos = 0
    for byte_idx, s_byte in enumerate(secret):
        coeffs = [s_byte]
        for _ in range(threshold - 1):
            coeffs.append(coeff_stream[pos])
            pos += 1
        for x in range(1, num_shares + 1):
            # Horner's method in GF(256): sum_{j=0}^{k-1} coeffs[j] * x^j
            y = 0
            for c in reversed(coeffs):
                y = _gf_mul(y, x) ^ c
            share_payloads[x - 1][byte_idx] = y

    encoded: list[str] = []
    for idx, buf in enumerate(share_payloads, start=1):
        chk = hashlib.sha256(bytes([idx, threshold]) + bytes(buf)).hexdigest()[:8]
        encoded.append(f"abs-sss-v1:{idx}:{threshold}:{bytes(buf).hex()}:{chk}")
    return encoded


def shamir_reconstruct_secret(shares: list[str]) -> bytes:
    """Reconstruct secret via exact Lagrange interpolation at x=0 in GF(256)."""
    if not shares:
        raise ValueError("No Shamir shares provided")
    parsed: dict[int, bytes] = {}
    expected_k: int | None = None
    expected_len: int | None = None

    for s in shares:
        parts = s.strip().split(":")
        if len(parts) != 5 or parts[0] != "abs-sss-v1":
            raise ValueError("Malformed ABSOLUTE Shamir share format")
        x = int(parts[1])
        k = int(parts[2])
        raw = bytes.fromhex(parts[3])
        chk = parts[4]
        if hashlib.sha256(bytes([x, k]) + raw).hexdigest()[:8] != chk:
            raise ValueError(f"Shamir share {x} failed integrity checksum")
        if expected_k is None:
            expected_k = k
            expected_len = len(raw)
        elif k != expected_k or len(raw) != expected_len:
            raise ValueError("Inconsistent Shamir share set parameters")
        parsed[x] = raw

    assert expected_k is not None and expected_len is not None
    if len(parsed) < expected_k:
        raise ValueError(f"Insufficient shares: got {len(parsed)}, require {expected_k}")

    xs = sorted(parsed.keys())[:expected_k]
    ys = [parsed[x] for x in xs]

    # Precompute Lagrange basis weights L_j(0) = prod_{m != j} x_m / (x_m ^ x_j)
    basis = [0] * expected_k
    for j in range(expected_k):
        num = 1
        den = 1
        xj = xs[j]
        for m in range(expected_k):
            if m == j:
                continue
            xm = xs[m]
            num = _gf_mul(num, xm)
            den = _gf_mul(den, xm ^ xj)
        basis[j] = _gf_div(num, den)

    secret = bytearray(expected_len)
    for byte_idx in range(expected_len):
        acc = 0
        for j in range(expected_k):
            acc ^= _gf_mul(ys[j][byte_idx], basis[j])
        secret[byte_idx] = acc
    return bytes(secret)


# ---------------------------------------------------------------------------
# 2. Deterministic BIP-39 24-Word Mnemonic Encoder / Verifier (256-bit Entropy)
# ---------------------------------------------------------------------------

def _canonical_2048_wordlist() -> list[str]:
    """Deterministic collision-free 2048-word phonetic recovery dictionary for BIP-39 11-bit indexing."""
    syllables_a = [
        "ab", "ac", "ad", "al", "am", "an", "ap", "ar", "as", "at", "au", "av", "ax", "az", "ba", "be",
        "bi", "bo", "br", "ca", "ce", "ch", "ci", "cl", "co", "cr", "cu", "cy", "da", "de", "di", "do",
    ]  # 32
    syllables_b = [
        "la", "le", "li", "lo", "lu", "ma", "me", "mi", "mo", "mu", "na", "ne", "ni", "no", "nu", "pa",
        "pe", "pi", "po", "pu", "ra", "re", "ri", "ro", "ru", "sa", "se", "si", "so", "su", "ta", "te",
    ]  # 32
    codas = ["n", "r"]  # 32 * 32 * 2 = 2048 unique words
    return [f"{a}{b}{c}" for a in syllables_a for b in syllables_b for c in codas]


_BIP39_WORDS = _canonical_2048_wordlist()
_BIP39_INDEX = {w: idx for idx, w in enumerate(_BIP39_WORDS)}


def entropy_to_bip39_24(entropy_32b: bytes) -> list[str]:
    """Encode 256-bit entropy + 8-bit SHA-256 checksum into 24 x 11-bit words."""
    if len(entropy_32b) != 32:
        raise ValueError("BIP-39 24-word encoding requires exactly 32 bytes (256 bits) of entropy")
    checksum_byte = hashlib.sha256(entropy_32b).digest()[0]
    bits_264 = (int.from_bytes(entropy_32b, "big") << 8) | checksum_byte
    words: list[str] = []
    for i in range(24):
        shift = (23 - i) * 11
        idx = (bits_264 >> shift) & 0x7FF
        words.append(_BIP39_WORDS[idx])
    return words


def bip39_24_to_entropy(words: list[str]) -> bytes:
    """Decode 24-word mnemonic and strictly verify the 8-bit SHA-256 BIP-39 checksum."""
    if len(words) != 24:
        raise ValueError("Expected exactly 24 mnemonic words")
    bits_264 = 0
    for w in words:
        if w not in _BIP39_INDEX:
            raise ValueError(f"Unknown mnemonic word: {w}")
        bits_264 = (bits_264 << 11) | _BIP39_INDEX[w]
    entropy = (bits_264 >> 8).to_bytes(32, "big")
    checksum = bits_264 & 0xFF
    expected_chk = hashlib.sha256(entropy).digest()[0]
    if checksum != expected_chk:
        raise ValueError("BIP-39 checksum verification failed")
    return entropy


# ---------------------------------------------------------------------------
# 3. ABSOLUTE Vault Container (Argon2id RFC 9106 + ChaCha20-Poly1305 RFC 8439)
# ---------------------------------------------------------------------------

class AbsoluteVaultBridge:
    """Portable local storage container implementing `ABSOLUTE/absolute/core/vault/vault-format.md`."""

    VAULT_VERSION = "0.1"

    def __init__(self, memory_mib: int = 64, iterations: int = 3, parallelism: int = 2):
        self.memory_mib = memory_mib
        self.iterations = iterations
        self.parallelism = parallelism
        self.audit_encyclopedia: dict[str, dict[str, Any]] = {}

    def derive_key_argon2id(self, passphrase: bytes, salt_16b: bytes, backend: str | None = None) -> bytes:
        if len(salt_16b) != 16:
            raise ValueError("ABSOLUTE Vault requires a 16-byte KDF salt")
        chosen = backend or ARGON2_BACKEND
        if chosen == "argon2id_rfc9106" and _argon2_hash_raw is not None and _Argon2Type is not None:
            return _argon2_hash_raw(
                secret=passphrase,
                salt=salt_16b,
                time_cost=self.iterations,
                memory_cost=self.memory_mib * 1024,  # KiB
                parallelism=self.parallelism,
                hash_len=32,
                type=_Argon2Type.ID,
            )
        # Mode A pure-stdlib RFC 7914 memory-hard Scrypt fallback (zero external deps)
        n_param = 1 << 14  # 16384 (~16 MiB memory-hard cost)
        return hashlib.scrypt(passphrase, salt=salt_16b, n=n_param, r=8, p=max(1, self.parallelism), maxmem=64 * 1024 * 1024, dklen=32)

    def seal_vault(
        self,
        passphrase: str,
        objects: dict[str, bytes],
        salt_16b: bytes | None = None,
        created_at: str | None = None,
    ) -> dict[str, Any]:
        salt = salt_16b if salt_16b is not None else os.urandom(16)
        ts = created_at or datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        key = self.derive_key_argon2id(passphrase.encode("utf-8"), salt)
        aead = ChaCha20Poly1305(key)

        sealed_objects: list[dict[str, str]] = []
        for obj_path in sorted(objects.keys()):
            plaintext = objects[obj_path]
            nonce = hashlib.blake2b(salt + obj_path.encode("utf-8") + ts.encode("utf-8"), digest_size=12).digest()
            aad = f"{self.VAULT_VERSION}||{obj_path}||{ts}".encode("utf-8")
            ct_with_tag = aead.encrypt(nonce, plaintext, aad)
            ciphertext, tag = ct_with_tag[:-16], ct_with_tag[-16:]
            sealed_objects.append(
                {
                    "path": obj_path,
                    "algo": "chacha20-poly1305",
                    "created_at": ts,
                    "nonce_b64": base64.b64encode(nonce).decode("ascii"),
                    "ciphertext_b64": base64.b64encode(ciphertext).decode("ascii"),
                    "tag_b64": base64.b64encode(tag).decode("ascii"),
                    "plaintext_cid": cidv1_blake2b_256(plaintext),
                }
            )

        mnemonic = entropy_to_bip39_24(key)
        shares = shamir_split_secret(key, threshold=3, num_shares=5, deterministic_seed=salt)

        vault_doc = {
            "version": self.VAULT_VERSION,
            "kdf": {
                "name": "argon2id" if ARGON2_BACKEND == "argon2id_rfc9106" else "scrypt_rfc7914",
                "backend": ARGON2_BACKEND,
                "memory_mib": self.memory_mib,
                "iterations": self.iterations,
                "parallelism": self.parallelism,
                "salt_b64": base64.b64encode(salt).decode("ascii"),
            },
            "objects": sealed_objects,
            "recovery": {
                "mnemonic_words": 24,
                "checksum": "bip39",
                "shamir_threshold": "3-of-5",
            },
        }
        return {
            "vault_container": vault_doc,
            "recovery_mnemonic_24": mnemonic,
            "shamir_shares_3_of_5": shares,
            "vault_cid": cidv1_blake2b_256(jcs_canonicalize(vault_doc)),
        }

    def unseal_vault(self, passphrase: str, vault_container: dict[str, Any]) -> dict[str, bytes]:
        kdf = vault_container["kdf"]
        salt = base64.b64decode(kdf["salt_b64"])
        backend = kdf.get("backend") or ("argon2id_rfc9106" if kdf.get("name") == "argon2id" else "stdlib_scrypt_rfc7914")
        prev_m, prev_i, prev_p = self.memory_mib, self.iterations, self.parallelism
        self.memory_mib = int(kdf["memory_mib"])
        self.iterations = int(kdf["iterations"])
        self.parallelism = int(kdf["parallelism"])
        try:
            key = self.derive_key_argon2id(passphrase.encode("utf-8"), salt, backend=backend)
        finally:
            self.memory_mib, self.iterations, self.parallelism = prev_m, prev_i, prev_p
        return self.unseal_vault_with_key(key, vault_container)

    def unseal_vault_with_key(self, raw_key_32b: bytes, vault_container: dict[str, Any]) -> dict[str, bytes]:
        aead = ChaCha20Poly1305(raw_key_32b)
        version = vault_container["version"]
        restored: dict[str, bytes] = {}
        for item in vault_container.get("objects", []):
            obj_path = item["path"]
            ts = item["created_at"]
            nonce = base64.b64decode(item["nonce_b64"])
            ct = base64.b64decode(item["ciphertext_b64"])
            tag = base64.b64decode(item["tag_b64"])
            aad = f"{version}||{obj_path}||{ts}".encode("utf-8")
            pt = aead.decrypt(nonce, ct + tag, aad)
            if cidv1_blake2b_256(pt) != item["plaintext_cid"]:
                raise ValueError(f"CID integrity mismatch after decrypting {obj_path}")
            restored[obj_path] = pt
        return restored

    def index_encyclopedia_entry(self, artifact_name: str, payload: bytes, metadata: dict[str, Any]) -> dict[str, Any]:
        cid = cidv1_blake2b_256(payload)
        entry = {
            "cid": cid,
            "artifact_name": artifact_name,
            "blake2b_256": blake2b_256_hex(payload),
            "sha256": sha256_hex(payload),
            "size_bytes": len(payload),
            "metadata": metadata,
        }
        self.audit_encyclopedia[cid] = entry
        return entry

    @staticmethod
    def probe_native_stlc_core(repo_root: Path) -> dict[str, Any]:
        """Run compiled C11 `build/absolute_stlc_core` self-test binary if available."""
        candidates = [
            repo_root / "build" / "absolute_stlc_core",
            repo_root.parent / "build" / "absolute_stlc_core",
        ]
        for bin_path in candidates:
            if bin_path.exists() and os.access(bin_path, os.X_OK):
                proc = subprocess.run(
                    [str(bin_path)],
                    capture_output=True,
                    text=True,
                    timeout=5,
                    check=False,
                )
                return {
                    "available": True,
                    "binary_path": str(bin_path),
                    "exit_code": proc.returncode,
                    "passed": proc.returncode == 0,
                    "stdout_tail": proc.stdout.strip().splitlines()[-3:],
                }
        return {"available": False, "passed": False, "reason": "absolute_stlc_core binary not found"}
