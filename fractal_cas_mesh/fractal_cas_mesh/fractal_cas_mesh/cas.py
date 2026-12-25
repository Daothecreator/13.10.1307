from __future__ import annotations

import hashlib
import hmac
import json
import math
import re
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Tuple

CID_PREFIX = "cidv1-sha256"
_CODEC_RE = re.compile(r"^[a-z0-9][a-z0-9_-]*$")


class CASIntegrityError(ValueError):
    """Raised when block bytes fail cryptographic CID verification."""


def _normalize_for_canonical(obj: Any) -> Any:
    if obj is None or isinstance(obj, (bool, str, int)):
        return obj
    if isinstance(obj, float):
        if not math.isfinite(obj):
            raise ValueError(f"Non-finite float not allowed in canonical encoding: {obj!r}")
        if obj == 0.0:
            return 0.0
        return float(f"{obj:.15g}")
    if isinstance(obj, (list, tuple)):
        return [_normalize_for_canonical(item) for item in obj]
    if isinstance(obj, dict):
        out: Dict[str, Any] = {}
        for k in sorted(obj.keys(), key=lambda x: str(x)):
            if not isinstance(k, str):
                raise TypeError(f"Canonical JSON keys must be str, got {type(k).__name__}")
            out[k] = _normalize_for_canonical(obj[k])
        return out
    raise TypeError(f"Unsupported type for canonical DAG encoding: {type(obj).__name__}")


def canonical_encode(obj: Any) -> bytes:
    """Serialize any Python structure into deterministic canonical DAG-JSON bytes."""
    normalized = _normalize_for_canonical(obj)
    text = json.dumps(
        normalized,
        ensure_ascii=False,
        separators=(",", ":"),
        sort_keys=True,
        allow_nan=False,
    )
    return text.encode("utf-8")


def canonical_decode(payload: bytes) -> Any:
    return json.loads(payload.decode("utf-8"))


def compute_cid(payload: bytes, codec: str = "dag-json") -> str:
    if not isinstance(payload, (bytes, bytearray)):
        raise TypeError("payload must be bytes")
    if not _CODEC_RE.match(codec):
        raise ValueError(f"Invalid codec identifier: {codec!r}")
    digest = hashlib.sha256(payload).hexdigest()
    return f"{CID_PREFIX}-{codec}-{digest}"


def parse_cid(cid: str) -> Tuple[str, str]:
    """Return (codec, sha256_hex) for a CID string."""
    if not cid.startswith(f"{CID_PREFIX}-"):
        raise CASIntegrityError(f"Invalid CID prefix: {cid!r}")
    rest = cid[len(CID_PREFIX) + 1 :]
    if "-" not in rest:
        raise CASIntegrityError(f"Malformed CID: {cid!r}")
    codec, digest = rest.rsplit("-", 1)
    if not _CODEC_RE.match(codec):
        raise CASIntegrityError(f"Invalid codec in CID: {cid!r}")
    if len(digest) != 64 or any(c not in "0123456789abcdef" for c in digest):
        raise CASIntegrityError(f"Invalid SHA-256 hex digest in CID: {cid!r}")
    return codec, digest


def verify_cid(cid: str, payload: bytes) -> bool:
    try:
        _, expected_hex = parse_cid(cid)
    except CASIntegrityError:
        return False
    actual_hex = hashlib.sha256(payload).hexdigest()
    return hmac.compare_digest(actual_hex, expected_hex)


def assert_cid(cid: str, payload: bytes) -> None:
    if not verify_cid(cid, payload):
        raise CASIntegrityError(f"Cryptographic mismatch for CID {cid}")


@dataclass(frozen=True)
class MerkleNode:
    kind: str
    body: Dict[str, Any]
    links: Tuple[str, ...] = field(default_factory=tuple)
    codec: str = "dag-json"

    def to_payload(self) -> bytes:
        doc = {
            "kind": self.kind,
            "links": sorted(set(self.links)),
            "body": self.body,
        }
        return canonical_encode(doc)

    @property
    def cid(self) -> str:
        return compute_cid(self.to_payload(), codec=self.codec)

    @classmethod
    def from_payload(cls, payload: bytes, expected_cid: Optional[str] = None) -> "MerkleNode":
        if expected_cid is not None:
            assert_cid(expected_cid, payload)
        doc = canonical_decode(payload)
        if not isinstance(doc, dict) or "kind" not in doc or "body" not in doc:
            raise CASIntegrityError("Invalid MerkleNode structure")
        links = tuple(str(x) for x in doc.get("links", []))
        return cls(
            kind=str(doc["kind"]),
            body=doc["body"],
            links=links,
            codec="dag-json",
        )


def shard_payload(
    raw_bytes: bytes,
    chunk_size: int = 1024,
    original_codec: str = "dag-json",
) -> Tuple[MerkleNode, List[Tuple[str, bytes]]]:
    """Split a payload into content-addressed raw chunks + a ShardManifest MerkleNode."""
    if chunk_size <= 0:
        raise ValueError("chunk_size must be positive")
    chunks: List[Tuple[str, bytes]] = []
    chunk_cids: List[str] = []
    if len(raw_bytes) == 0:
        cid = compute_cid(b"", codec="raw")
        chunks.append((cid, b""))
        chunk_cids.append(cid)
    else:
        for offset in range(0, len(raw_bytes), chunk_size):
            part = raw_bytes[offset : offset + chunk_size]
            cid = compute_cid(part, codec="raw")
            chunks.append((cid, part))
            chunk_cids.append(cid)

    whole_sha256 = hashlib.sha256(raw_bytes).hexdigest()
    whole_cid = compute_cid(raw_bytes, codec=original_codec)
    manifest = MerkleNode(
        kind="shard_manifest",
        body={
            "whole_cid": whole_cid,
            "whole_sha256": whole_sha256,
            "original_codec": original_codec,
            "total_bytes": len(raw_bytes),
            "chunk_size": chunk_size,
            "chunk_cids": chunk_cids,
        },
        links=tuple(chunk_cids),
    )
    return manifest, chunks


def reassemble_shards(
    manifest: MerkleNode,
    chunk_lookup: Dict[str, bytes],
) -> bytes:
    """Reassemble and verify payload from a ShardManifest and retrieved raw chunks."""
    if manifest.kind != "shard_manifest":
        raise CASIntegrityError(f"Expected shard_manifest, got {manifest.kind}")
    chunk_cids: List[str] = list(manifest.body["chunk_cids"])
    parts: List[bytes] = []
    for cid in chunk_cids:
        if cid not in chunk_lookup:
            raise CASIntegrityError(f"Missing chunk {cid} during shard reassembly")
        chunk_bytes = chunk_lookup[cid]
        assert_cid(cid, chunk_bytes)
        parts.append(chunk_bytes)
    reassembled = b"".join(parts)
    if len(reassembled) != int(manifest.body["total_bytes"]):
        raise CASIntegrityError("Reassembled byte length mismatch")
    actual_sha = hashlib.sha256(reassembled).hexdigest()
    if not hmac.compare_digest(actual_sha, manifest.body["whole_sha256"]):
        raise CASIntegrityError("Reassembled whole-payload SHA-256 mismatch")
    assert_cid(manifest.body["whole_cid"], reassembled)
    return reassembled
