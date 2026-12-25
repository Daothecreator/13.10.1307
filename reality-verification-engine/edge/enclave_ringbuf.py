#!/usr/bin/env python3
"""Edge Enclave ChaCha20-Poly1305 Encrypted Circular Ring Buffer.

Maintains raw physiological & micro-kinematic telemetry `B(t)` strictly inside an encrypted,
bounded-capacity circular buffer with deterministic cryptographic slot wiping on wrap-around.
Raw plaintext `B(t)` is NEVER serialized to network connectors or public evidence archives.
"""

from __future__ import annotations

import hashlib
import json
import os
from dataclasses import dataclass
from typing import Any

from cryptography.hazmat.primitives.ciphers.aead import ChaCha20Poly1305


@dataclass
class _EncryptedSlot:
    seq_no: int
    timestamp_utc_ns: int
    nonce_12b: bytes
    ciphertext_buf: bytearray


class EnclaveEncryptedRingBuffer:
    """In-enclave AEAD ring buffer (`ChaCha20-Poly1305` RFC 8439) with explicit byte zeroization on eviction."""

    def __init__(self, capacity: int = 256, enclave_key_32b: bytes | None = None):
        if capacity < 2:
            raise ValueError("Ring buffer capacity must be >= 2")
        self.capacity = capacity
        self._key = enclave_key_32b if enclave_key_32b is not None else os.urandom(32)
        if len(self._key) != 32:
            raise ValueError("ChaCha20-Poly1305 enclave key must be 32 bytes")
        self._aead = ChaCha20Poly1305(self._key)
        self._slots: list[_EncryptedSlot | None] = [None] * capacity
        self._write_seq = 0

    @staticmethod
    def _zeroize(buf: bytearray) -> None:
        for i in range(len(buf)):
            buf[i] = 0

    def push_sample(self, timestamp_utc_ns: int, sample_dict: dict[str, Any]) -> dict[str, Any]:
        slot_idx = self._write_seq % self.capacity
        existing = self._slots[slot_idx]
        if existing is not None:
            self._zeroize(existing.ciphertext_buf)

        seq = self._write_seq
        self._write_seq += 1

        nonce = hashlib.blake2b(
            self._key + seq.to_bytes(8, "big") + int(timestamp_utc_ns).to_bytes(8, "big"),
            digest_size=12,
        ).digest()
        aad = f"ENCLAVE_RINGBUF_V1|slot={slot_idx}|seq={seq}|ts={timestamp_utc_ns}".encode("ascii")
        plaintext = json.dumps(sample_dict, sort_keys=True, separators=(",", ":")).encode("utf-8")
        ct = self._aead.encrypt(nonce, plaintext, aad)
        self._slots[slot_idx] = _EncryptedSlot(
            seq_no=seq,
            timestamp_utc_ns=int(timestamp_utc_ns),
            nonce_12b=nonce,
            ciphertext_buf=bytearray(ct),
        )
        return {
            "slot_index": slot_idx,
            "seq_no": seq,
            "ciphertext_sha256": hashlib.sha256(ct).hexdigest(),
            "encrypted_bytes": len(ct),
        }

    def read_window_in_enclave(self, t_min_ns: int, t_max_ns: int) -> list[dict[str, Any]]:
        """Decrypt matching samples strictly inside enclave memory for ZK predicate witness generation."""
        out: list[dict[str, Any]] = []
        for idx, slot in enumerate(self._slots):
            if slot is None:
                continue
            if t_min_ns <= slot.timestamp_utc_ns <= t_max_ns:
                aad = f"ENCLAVE_RINGBUF_V1|slot={idx}|seq={slot.seq_no}|ts={slot.timestamp_utc_ns}".encode("ascii")
                pt = self._aead.decrypt(slot.nonce_12b, bytes(slot.ciphertext_buf), aad)
                out.append(json.loads(pt.decode("utf-8")))
        return out

    def status_summary(self) -> dict[str, Any]:
        occupied = sum(1 for s in self._slots if s is not None)
        return {
            "cipher": "ChaCha20-Poly1305 (RFC 8439)",
            "capacity_slots": self.capacity,
            "occupied_slots": occupied,
            "total_ingested_seq": self._write_seq,
            "raw_biometrics_exported": False,
        }
