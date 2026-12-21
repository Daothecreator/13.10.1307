#!/usr/bin/env python3
"""Single-file bootstrapper for the AetherCAS (fractal_cas_mesh) project"""
from pathlib import Path
import sys

BASE_DIR = Path(sys.argv[1]) if len(sys.argv) > 1 else Path("fractal_cas_mesh")

FILES: dict[str, str] = {
    "pyproject.toml": r'''[build-system]
requires = ["setuptools>=68"]
build-backend = "setuptools.build_meta"

[project]
name = "fractal-cas-mesh"
version = "0.1.0"
description = "Local-first decentralized Merkle-DAG procedural synthesis & formal inference mesh"
requires-python = ">=3.11"
dependencies = ["numpy>=1.24", "sympy>=1.12", "mpmath>=1.3"]

[project.scripts]
aethercas = "fractal_cas_mesh.cli:main"
''',

    "Makefile": '''.PHONY: test run-node1 run-node2

test:
\tpython3 -m unittest discover -s tests -v

run-node1:
\tpython3 -m fractal_cas_mesh.cli serve --db ./data/node1.db --node-id node-alpha --port 8081 --seed

run-node2:
\tpython3 -m fractal_cas_mesh.cli serve --db ./data/node2.db --node-id node-beta --port 8082 --peer http://127.0.0.1:8081
''',

    "Dockerfile": r'''FROM python:3.12-slim
WORKDIR /app
COPY . /app
RUN pip install --no-cache-dir numpy sympy mpmath && pip install --no-cache-dir --no-deps -e .
EXPOSE 8080
CMD ["python3", "-m", "fractal_cas_mesh.cli", "serve", "--db", "/data/node.db", "--host", "0.0.0.0", "--port", "8080", "--seed"]
''',

    "fractal_cas_mesh/__init__.py": r'''"""Decentralized Local-First Procedural & Self-Similar CAS Mesh."""

__all__ = [
    "cas",
    "storage",
    "ontology",
    "synthesis",
    "pipeline",
    "p2p",
    "presets",
    "server",
    "cli",
]
''',

    "fractal_cas_mesh/cas.py": r'''from __future__ import annotations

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
''',

    "fractal_cas_mesh/storage.py": r'''from __future__ import annotations

import json
import sqlite3
import threading
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from .cas import (
    CASIntegrityError,
    MerkleNode,
    assert_cid,
    canonical_decode,
    compute_cid,
    parse_cid,
)


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


class LocalCASStore:
    """Thread-safe, Local-First SQLite3 WAL + WORM Content-Addressable Store."""

    def __init__(self, db_path: str | Path, node_id: Optional[str] = None) -> None:
        self.db_path = str(db_path)
        if self.db_path != ":memory:":
            Path(self.db_path).parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
        self._conn = sqlite3.connect(self.db_path, check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._init_schema(node_id)

    def close(self) -> None:
        with self._lock:
            self._conn.close()

    def _init_schema(self, node_id: Optional[str]) -> None:
        with self._lock:
            cur = self._conn.cursor()
            cur.execute("PRAGMA journal_mode=WAL;")
            cur.execute("PRAGMA synchronous=NORMAL;")
            cur.execute("PRAGMA foreign_keys=ON;")
            cur.execute("PRAGMA busy_timeout=5000;")

            cur.executescript(
                """
                -- Immutable Content-Addressable Storage Blocks (WORM)
                CREATE TABLE IF NOT EXISTS cas_blocks (
                    cid TEXT PRIMARY KEY,
                    codec TEXT NOT NULL,
                    kind TEXT NOT NULL,
                    size_bytes INTEGER NOT NULL CHECK(size_bytes >= 0),
                    payload BLOB NOT NULL,
                    created_at TEXT NOT NULL
                );

                -- Immutable Merkle-DAG Edges (WORM)
                CREATE TABLE IF NOT EXISTS merkle_links (
                    parent_cid TEXT NOT NULL,
                    child_cid TEXT NOT NULL,
                    relation TEXT NOT NULL DEFAULT 'link',
                    PRIMARY KEY (parent_cid, child_cid, relation),
                    FOREIGN KEY (parent_cid) REFERENCES cas_blocks(cid)
                );
                CREATE INDEX IF NOT EXISTS idx_merkle_child ON merkle_links(child_cid);

                -- Immutable Append-Only Causal Event / Audit Log (WORM)
                CREATE TABLE IF NOT EXISTS event_log (
                    seq INTEGER PRIMARY KEY AUTOINCREMENT,
                    lamport INTEGER NOT NULL CHECK(lamport >= 0),
                    node_id TEXT NOT NULL,
                    event_type TEXT NOT NULL,
                    root_cid TEXT,
                    details_json TEXT NOT NULL,
                    recorded_at TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_event_lamport ON event_log(lamport);

                -- WORM Triggers preventing mutation or deletion of CAS & causal log
                CREATE TRIGGER IF NOT EXISTS worm_cas_blocks_no_update
                BEFORE UPDATE ON cas_blocks
                BEGIN
                    SELECT RAISE(ABORT, 'WORM_VIOLATION: cas_blocks is immutable');
                END;

                CREATE TRIGGER IF NOT EXISTS worm_cas_blocks_no_delete
                BEFORE DELETE ON cas_blocks
                BEGIN
                    SELECT RAISE(ABORT, 'WORM_VIOLATION: cas_blocks cannot be deleted');
                END;

                CREATE TRIGGER IF NOT EXISTS worm_merkle_links_no_update
                BEFORE UPDATE ON merkle_links
                BEGIN
                    SELECT RAISE(ABORT, 'WORM_VIOLATION: merkle_links is immutable');
                END;

                CREATE TRIGGER IF NOT EXISTS worm_merkle_links_no_delete
                BEFORE DELETE ON merkle_links
                BEGIN
                    SELECT RAISE(ABORT, 'WORM_VIOLATION: merkle_links cannot be deleted');
                END;

                CREATE TRIGGER IF NOT EXISTS worm_event_log_no_update
                BEFORE UPDATE ON event_log
                BEGIN
                    SELECT RAISE(ABORT, 'WORM_VIOLATION: event_log is append-only');
                END;

                CREATE TRIGGER IF NOT EXISTS worm_event_log_no_delete
                BEFORE DELETE ON event_log
                BEGIN
                    SELECT RAISE(ABORT, 'WORM_VIOLATION: event_log cannot be deleted');
                END;

                -- Mutable Local-First Peer & CRDT State
                CREATE TABLE IF NOT EXISTS node_meta (
                    key TEXT PRIMARY KEY,
                    value TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS peers (
                    peer_id TEXT PRIMARY KEY,
                    url TEXT NOT NULL,
                    status TEXT NOT NULL DEFAULT 'active',
                    last_seen TEXT NOT NULL,
                    vector_clock_json TEXT NOT NULL DEFAULT '{}'
                );

                -- LWW-Element-Set CRDT for pinned semantic universes / workspaces
                CREATE TABLE IF NOT EXISTS crdt_pins (
                    pin_key TEXT PRIMARY KEY,
                    cid TEXT NOT NULL,
                    lamport INTEGER NOT NULL,
                    origin_node TEXT NOT NULL,
                    tombstone INTEGER NOT NULL DEFAULT 0 CHECK(tombstone IN (0, 1)),
                    updated_at TEXT NOT NULL
                );
                """
            )

            existing_id = self._get_meta_unlocked("node_id")
            resolved_id = existing_id or node_id or f"node-{uuid.uuid4().hex[:12]}"
            if not existing_id:
                cur.execute(
                    "INSERT INTO node_meta(key, value) VALUES('node_id', ?)",
                    (resolved_id,),
                )
            if self._get_meta_unlocked("lamport") is None:
                cur.execute("INSERT INTO node_meta(key, value) VALUES('lamport', '0')")
            if self._get_meta_unlocked("vector_clock") is None:
                cur.execute(
                    "INSERT INTO node_meta(key, value) VALUES('vector_clock', ?)",
                    (json.dumps({resolved_id: 0}),),
                )
            self._conn.commit()
            self.node_id = resolved_id

    def _get_meta_unlocked(self, key: str) -> Optional[str]:
        row = self._conn.execute("SELECT value FROM node_meta WHERE key=?", (key,)).fetchone()
        return str(row["value"]) if row is not None else None

    def tick_clock(self, remote_lamport: int = 0, remote_vclock: Optional[Dict[str, int]] = None) -> int:
        with self._lock:
            cur_lamport = int(self._get_meta_unlocked("lamport") or "0")
            new_lamport = max(cur_lamport, int(remote_lamport)) + 1
            vclock: Dict[str, int] = json.loads(self._get_meta_unlocked("vector_clock") or "{}")
            if remote_vclock:
                for k, v in remote_vclock.items():
                    vclock[k] = max(int(vclock.get(k, 0)), int(v))
            vclock[self.node_id] = int(vclock.get(self.node_id, 0)) + 1
            self._conn.execute(
                "INSERT OR REPLACE INTO node_meta(key, value) VALUES('lamport', ?)",
                (str(new_lamport),),
            )
            self._conn.execute(
                "INSERT OR REPLACE INTO node_meta(key, value) VALUES('vector_clock', ?)",
                (json.dumps(vclock, sort_keys=True),),
            )
            self._conn.commit()
            return new_lamport

    def get_clocks(self) -> Tuple[int, Dict[str, int]]:
        with self._lock:
            lamport = int(self._get_meta_unlocked("lamport") or "0")
            vclock = json.loads(self._get_meta_unlocked("vector_clock") or "{}")
            return lamport, vclock

    def append_event(self, event_type: str, root_cid: Optional[str], details: Dict[str, Any]) -> int:
        with self._lock:
            lamport = self.tick_clock()
            cur = self._conn.execute(
                """
                INSERT INTO event_log(lamport, node_id, event_type, root_cid, details_json, recorded_at)
                VALUES(?, ?, ?, ?, ?, ?)
                """,
                (lamport, self.node_id, event_type, root_cid, json.dumps(details, sort_keys=True), _utc_now()),
            )
            self._conn.commit()
            return int(cur.lastrowid)

    def put_raw_block(self, payload: bytes, codec: str = "raw", kind: str = "raw_chunk") -> str:
        cid = compute_cid(payload, codec=codec)
        with self._lock:
            exists = self._conn.execute("SELECT 1 FROM cas_blocks WHERE cid=?", (cid,)).fetchone()
            if not exists:
                self._conn.execute(
                    """
                    INSERT INTO cas_blocks(cid, codec, kind, size_bytes, payload, created_at)
                    VALUES(?, ?, ?, ?, ?, ?)
                    """,
                    (cid, codec, kind, len(payload), sqlite3.Binary(payload), _utc_now()),
                )
                self._conn.commit()
        return cid

    def put_verified_block(self, expected_cid: str, payload: bytes, kind: Optional[str] = None) -> str:
        """Verify cryptographic hash of incoming remote block before storing into WORM CAS."""
        assert_cid(expected_cid, payload)
        codec, _ = parse_cid(expected_cid)
        links: Tuple[str, ...] = ()
        resolved_kind = kind or ("raw_chunk" if codec == "raw" else "dag_node")
        if codec == "dag-json":
            doc = canonical_decode(payload)
            if isinstance(doc, dict) and "kind" in doc and "body" in doc:
                node = MerkleNode.from_payload(payload, expected_cid=expected_cid)
                resolved_kind = node.kind
                links = node.links

        with self._lock:
            exists = self._conn.execute("SELECT 1 FROM cas_blocks WHERE cid=?", (expected_cid,)).fetchone()
            if not exists:
                self._conn.execute(
                    """
                    INSERT INTO cas_blocks(cid, codec, kind, size_bytes, payload, created_at)
                    VALUES(?, ?, ?, ?, ?, ?)
                    """,
                    (
                        expected_cid,
                        codec,
                        resolved_kind,
                        len(payload),
                        sqlite3.Binary(payload),
                        _utc_now(),
                    ),
                )
                for child_cid in links:
                    self._conn.execute(
                        """
                        INSERT OR IGNORE INTO merkle_links(parent_cid, child_cid, relation)
                        VALUES(?, ?, 'link')
                        """,
                        (expected_cid, child_cid),
                    )
                self._conn.commit()
        return expected_cid

    def put_node(self, node: MerkleNode) -> str:
        payload = node.to_payload()
        cid = compute_cid(payload, codec=node.codec)
        with self._lock:
            exists = self._conn.execute("SELECT 1 FROM cas_blocks WHERE cid=?", (cid,)).fetchone()
            if not exists:
                self._conn.execute(
                    """
                    INSERT INTO cas_blocks(cid, codec, kind, size_bytes, payload, created_at)
                    VALUES(?, ?, ?, ?, ?, ?)
                    """,
                    (cid, node.codec, node.kind, len(payload), sqlite3.Binary(payload), _utc_now()),
                )
                for child_cid in sorted(set(node.links)):
                    self._conn.execute(
                        """
                        INSERT OR IGNORE INTO merkle_links(parent_cid, child_cid, relation)
                        VALUES(?, ?, 'link')
                        """,
                        (cid, child_cid),
                    )
                self._conn.commit()
        return cid

    def has_block(self, cid: str) -> bool:
        with self._lock:
            row = self._conn.execute("SELECT 1 FROM cas_blocks WHERE cid=?", (cid,)).fetchone()
            return row is not None

    def get_raw_block(self, cid: str) -> Optional[Tuple[str, str, bytes]]:
        with self._lock:
            row = self._conn.execute(
                "SELECT codec, kind, payload FROM cas_blocks WHERE cid=?", (cid,)
            ).fetchone()
            if row is None:
                return None
            payload = bytes(row["payload"])
            assert_cid(cid, payload)
            return str(row["codec"]), str(row["kind"]), payload

    def get_node(self, cid: str) -> Optional[MerkleNode]:
        res = self.get_raw_block(cid)
        if res is None:
            return None
        codec, _, payload = res
        if codec != "dag-json":
            raise CASIntegrityError(f"Block {cid} has codec {codec}, not dag-json")
        return MerkleNode.from_payload(payload, expected_cid=cid)

    def get_links(self, cid: str) -> List[str]:
        node = self.get_node(cid)
        if node is None:
            return []
        return list(node.links)

    def pin_root(self, pin_key: str, cid: str) -> Dict[str, Any]:
        with self._lock:
            lamport = self.tick_clock()
            existing = self._conn.execute(
                "SELECT lamport, origin_node FROM crdt_pins WHERE pin_key=?", (pin_key,)
            ).fetchone()
            if existing is None or (lamport, self.node_id) >= (
                int(existing["lamport"]),
                str(existing["origin_node"]),
            ):
                self._conn.execute(
                    """
                    INSERT OR REPLACE INTO crdt_pins(pin_key, cid, lamport, origin_node, tombstone, updated_at)
                    VALUES(?, ?, ?, ?, 0, ?)
                    """,
                    (pin_key, cid, lamport, self.node_id, _utc_now()),
                )
                self._conn.commit()
            self.append_event("PIN_ROOT", cid, {"pin_key": pin_key})
            return {
                "pin_key": pin_key,
                "cid": cid,
                "lamport": lamport,
                "origin_node": self.node_id,
                "tombstone": 0,
            }

    def unpin_root(self, pin_key: str) -> Dict[str, Any]:
        with self._lock:
            lamport = self.tick_clock()
            existing = self._conn.execute(
                "SELECT cid FROM crdt_pins WHERE pin_key=?", (pin_key,)
            ).fetchone()
            cid = str(existing["cid"]) if existing is not None else ""
            self._conn.execute(
                """
                INSERT OR REPLACE INTO crdt_pins(pin_key, cid, lamport, origin_node, tombstone, updated_at)
                VALUES(?, ?, ?, ?, 1, ?)
                """,
                (pin_key, cid, lamport, self.node_id, _utc_now()),
            )
            self._conn.commit()
            self.append_event("UNPIN_ROOT", cid or None, {"pin_key": pin_key})
            return {
                "pin_key": pin_key,
                "cid": cid,
                "lamport": lamport,
                "origin_node": self.node_id,
                "tombstone": 1,
            }

    def merge_crdt_pins(self, remote_pins: List[Dict[str, Any]]) -> int:
        """Deterministic LWW-Register CRDT merge across offline/reconnecting peers."""
        applied = 0
        with self._lock:
            max_remote = 0
            for item in remote_pins:
                pin_key = str(item["pin_key"])
                cid = str(item["cid"])
                r_lamport = int(item["lamport"])
                r_origin = str(item["origin_node"])
                r_tomb = int(item.get("tombstone", 0))
                max_remote = max(max_remote, r_lamport)

                cur = self._conn.execute(
                    "SELECT cid, lamport, origin_node, tombstone FROM crdt_pins WHERE pin_key=?",
                    (pin_key,),
                ).fetchone()
                if cur is None:
                    self._conn.execute(
                        """
                        INSERT INTO crdt_pins(pin_key, cid, lamport, origin_node, tombstone, updated_at)
                        VALUES(?, ?, ?, ?, ?, ?)
                        """,
                        (pin_key, cid, r_lamport, r_origin, r_tomb, _utc_now()),
                    )
                    applied += 1
                else:
                    local_key = (int(cur["lamport"]), str(cur["origin_node"]), str(cur["cid"]))
                    remote_key = (r_lamport, r_origin, cid)
                    if remote_key > local_key:
                        self._conn.execute(
                            """
                            UPDATE crdt_pins
                            SET cid=?, lamport=?, origin_node=?, tombstone=?, updated_at=?
                            WHERE pin_key=?
                            """,
                            (cid, r_lamport, r_origin, r_tomb, _utc_now(), pin_key),
                        )
                        applied += 1
            self._conn.commit()
            if max_remote > 0:
                self.tick_clock(remote_lamport=max_remote)
        return applied

    def list_pins(self, include_tombstones: bool = False) -> List[Dict[str, Any]]:
        with self._lock:
            q = "SELECT pin_key, cid, lamport, origin_node, tombstone, updated_at FROM crdt_pins"
            if not include_tombstones:
                q += " WHERE tombstone=0"
            q += " ORDER BY lamport DESC, pin_key ASC"
            rows = self._conn.execute(q).fetchall()
            return [dict(r) for r in rows]

    def register_peer(self, peer_id: str, url: str, vclock: Optional[Dict[str, int]] = None, status: str = "active") -> None:
        with self._lock:
            self._conn.execute(
                """
                INSERT OR REPLACE INTO peers(peer_id, url, status, last_seen, vector_clock_json)
                VALUES(?, ?, ?, ?, ?)
                """,
                (peer_id, url.rstrip("/"), status, _utc_now(), json.dumps(vclock or {}, sort_keys=True)),
            )
            self._conn.commit()

    def list_peers(self) -> List[Dict[str, Any]]:
        with self._lock:
            rows = self._conn.execute("SELECT * FROM peers ORDER BY peer_id").fetchall()
            out = []
            for r in rows:
                d = dict(r)
                d["vector_clock"] = json.loads(d.pop("vector_clock_json"))
                out.append(d)
            return out

    def stats(self) -> Dict[str, Any]:
        with self._lock:
            blk = self._conn.execute(
                "SELECT COUNT(*) AS cnt, COALESCE(SUM(size_bytes), 0) AS total_bytes FROM cas_blocks"
            ).fetchone()
            ev = self._conn.execute("SELECT COUNT(*) AS cnt FROM event_log").fetchone()
            lamport, vclock = self.get_clocks()
            return {
                "node_id": self.node_id,
                "block_count": int(blk["cnt"]),
                "cas_total_bytes": int(blk["total_bytes"]),
                "event_count": int(ev["cnt"]),
                "lamport": lamport,
                "vector_clock": vclock,
                "pins": self.list_pins(),
            }

    def list_blocks(self) -> List[Dict[str, Any]]:
        with self._lock:
            rows = self._conn.execute(
                "SELECT cid, codec, kind, size_bytes, created_at FROM cas_blocks ORDER BY created_at DESC"
            ).fetchall()
            return [dict(r) for r in rows]

    def list_events(self, limit: int = 50) -> List[Dict[str, Any]]:
        with self._lock:
            rows = self._conn.execute(
                "SELECT * FROM event_log ORDER BY seq DESC LIMIT ?", (limit,)
            ).fetchall()
            return [dict(r) for r in rows]
''',

    "fractal_cas_mesh/ontology.py": r'''from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any, Dict, Iterable, List, Optional, Set, Tuple

import numpy as np
import sympy as sp

from .cas import MerkleNode
from .storage import LocalCASStore


_TERM_RE = re.compile(r"^\s*(not\s+)?([a-zA-Z_][a-zA-Z0-9_]*)\((.*)\)\s*$")


@dataclass(frozen=True)
class Atom:
    predicate: str
    args: Tuple[str, ...]
    negated: bool = False

    def key(self) -> Tuple[str, Tuple[str, ...]]:
        return (self.predicate, self.args)

    def format(self) -> str:
        prefix = "not " if self.negated else ""
        return f"{prefix}{self.predicate}({', '.join(self.args)})"

    def to_dict(self) -> Dict[str, Any]:
        return {
            "predicate": self.predicate,
            "args": list(self.args),
            "negated": self.negated,
        }


def parse_atom(expr: str) -> Atom:
    m = _TERM_RE.match(expr)
    if not m:
        raise ValueError(f"Malformed predicate expression: {expr!r}")
    neg = bool(m.group(1))
    pred = m.group(2)
    raw_args = m.group(3).strip()
    args: List[str] = []
    if raw_args:
        cur = []
        in_quote = False
        quote_char = ""
        for ch in raw_args:
            if ch in ("'", '"') and not in_quote:
                in_quote = True
                quote_char = ch
            elif ch == quote_char and in_quote:
                in_quote = False
            elif ch == "," and not in_quote:
                args.append("".join(cur).strip().strip("'\""))
                cur = []
                continue
            cur.append(ch)
        args.append("".join(cur).strip().strip("'\""))
    return Atom(predicate=pred, args=tuple(args), negated=neg)


def _is_var(token: str) -> bool:
    return token.startswith("?") and len(token) > 1


def _unify_atom(
    pattern: Atom, fact: Atom, subst: Dict[str, str]
) -> Optional[Dict[str, str]]:
    if pattern.predicate != fact.predicate or len(pattern.args) != len(fact.args):
        return None
    env = dict(subst)
    for p_arg, f_arg in zip(pattern.args, fact.args):
        if _is_var(p_arg):
            bound = env.get(p_arg)
            if bound is not None and bound != f_arg:
                return None
            env[p_arg] = f_arg
        else:
            if p_arg != f_arg:
                return None
    return env


def _substitute(atom: Atom, subst: Dict[str, str]) -> Atom:
    new_args = tuple(subst.get(a, a) for a in atom.args)
    return Atom(predicate=atom.predicate, args=new_args, negated=atom.negated)


@dataclass(frozen=True)
class HornRule:
    name: str
    head: Atom
    body: Tuple[Atom, ...]

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "HornRule":
        head = parse_atom(str(data["head"]))
        if head.negated:
            raise ValueError(f"HornRule head cannot be negated: {data['head']!r}")
        body = tuple(parse_atom(str(b)) for b in data.get("body", []))
        return cls(name=str(data["name"]), head=head, body=body)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "name": self.name,
            "head": self.head.format(),
            "body": [b.format() for b in self.body],
        }


@dataclass(frozen=True)
class SymbolicInvariantSpec:
    name: str
    variables: Tuple[str, ...]
    invariant_expr: str
    transform_map: Dict[str, str]
    assumptions: Tuple[str, ...] = field(default_factory=tuple)

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "SymbolicInvariantSpec":
        return cls(
            name=str(data["name"]),
            variables=tuple(str(v) for v in data["variables"]),
            invariant_expr=str(data["invariant_expr"]),
            transform_map={str(k): str(v) for k, v in data["transform_map"].items()},
            assumptions=tuple(str(a) for a in data.get("assumptions", [])),
        )

    def to_dict(self) -> Dict[str, Any]:
        return {
            "name": self.name,
            "variables": list(self.variables),
            "invariant_expr": self.invariant_expr,
            "transform_map": dict(self.transform_map),
            "assumptions": list(self.assumptions),
        }


@dataclass
class VerificationReport:
    valid: bool
    universe_name: str
    derived_facts: List[str]
    derivation_trace: List[Dict[str, Any]]
    contraction_checks: List[Dict[str, Any]]
    symbolic_proofs: List[Dict[str, Any]]
    violations: List[str]

    def to_dict(self) -> Dict[str, Any]:
        return {
            "valid": self.valid,
            "universe_name": self.universe_name,
            "derived_facts": self.derived_facts,
            "derivation_trace": self.derivation_trace,
            "contraction_checks": self.contraction_checks,
            "symbolic_proofs": self.symbolic_proofs,
            "violations": self.violations,
        }


_SAFE_SYMPY_FUNCS: Dict[str, Any] = {
    "sin": sp.sin,
    "cos": sp.cos,
    "tan": sp.tan,
    "exp": sp.exp,
    "log": sp.log,
    "sqrt": sp.sqrt,
    "Abs": sp.Abs,
    "pi": sp.pi,
    "E": sp.E,
    "Rational": sp.Rational,
}


def verify_symbolic_invariant(spec: SymbolicInvariantSpec) -> Dict[str, Any]:
    """Prove algebraically via SymPy that I(T(x)) - I(x) == 0 under declared assumptions."""
    sym_map: Dict[str, sp.Symbol] = {
        v: sp.Symbol(v, real=True) for v in spec.variables
    }
    local_ns: Dict[str, Any] = dict(_SAFE_SYMPY_FUNCS)
    local_ns.update(sym_map)

    def _parse(expr_str: str) -> sp.Expr:
        parsed = sp.sympify(expr_str, locals=local_ns, evaluate=True)
        for s in parsed.free_symbols:
            if s.name not in local_ns:
                local_ns[s.name] = sp.Symbol(s.name, real=True)
        return sp.sympify(expr_str, locals=local_ns, evaluate=True)

    inv_expr = _parse(spec.invariant_expr)
    subst_dict = {sym_map[k]: _parse(v) for k, v in spec.transform_map.items() if k in sym_map}
    transformed_expr = inv_expr.subs(subst_dict, simultaneous=True)
    delta = sp.simplify(transformed_expr - inv_expr)

    if spec.assumptions and delta != 0:
        assumption_polys = [_parse(a) for a in spec.assumptions]
        try:
            _, rem = sp.reduced(delta, assumption_polys)
            delta = sp.simplify(rem)
        except Exception:
            for a_poly in assumption_polys:
                delta = sp.simplify(delta.subs(a_poly, 0))

    if delta != 0:
        delta = sp.trigsimp(sp.expand(delta))

    proved = bool(delta == 0)
    return {
        "name": spec.name,
        "proved": proved,
        "invariant_expr": str(inv_expr),
        "transformed_expr": str(sp.simplify(transformed_expr)),
        "residual": str(delta),
    }


def verify_ifs_contraction(gen_rule: Dict[str, Any]) -> Dict[str, Any]:
    """Verify Banach fixed-point contraction invariant ||A_k||_2 < 1 & sum(p_k) == 1."""
    ops = gen_rule.get("operators", [])
    if not ops:
        return {
            "generator": gen_rule.get("name", "ifs"),
            "valid": False,
            "reason": "IFS generator has zero affine operators",
            "max_spectral_norm": None,
        }
    probs: List[float] = []
    norms: List[float] = []
    offsets: List[float] = []
    details: List[Dict[str, Any]] = []
    for idx, op in enumerate(ops):
        mat = np.asarray(op["matrix"], dtype=np.float64)
        if mat.ndim != 2 or mat.shape[0] != mat.shape[1]:
            return {
                "generator": gen_rule.get("name", "ifs"),
                "valid": False,
                "reason": f"Operator {idx} matrix must be square, got {mat.shape}",
                "max_spectral_norm": None,
            }
        singular_vals = np.linalg.svd(mat, compute_uv=False)
        op_norm = float(singular_vals[0])
        off_norm = float(np.linalg.norm(np.asarray(op.get("offset", [0.0] * mat.shape[0]), dtype=np.float64)))
        p = float(op.get("p", 1.0 / len(ops)))
        probs.append(p)
        norms.append(op_norm)
        offsets.append(off_norm)
        details.append({"op_index": idx, "spectral_norm": op_norm, "p": p, "contractive": op_norm < 1.0})

    max_norm = max(norms)
    prob_sum = sum(probs)
    valid = all(n < 1.0 for n in norms) and all(p > 0.0 for p in probs) and abs(prob_sum - 1.0) <= 1e-4
    reasons = []
    if not all(n < 1.0 for n in norms):
        reasons.append(f"Non-contractive operator detected (max ||A||_2 = {max_norm:.6f} >= 1.0)")
    if not all(p > 0.0 for p in probs):
        reasons.append("All operator probabilities p must be > 0")
    if abs(prob_sum - 1.0) > 1e-4:
        reasons.append(f"Operator probabilities sum to {prob_sum:.6f}, expected 1.0")
    banach_radius = (max(offsets) / (1.0 - max_norm)) if max_norm < 1.0 else None
    return {
        "generator": gen_rule.get("name", "ifs"),
        "valid": valid,
        "max_spectral_norm": max_norm,
        "banach_radius_bound": banach_radius,
        "probability_sum": prob_sum,
        "operators": details,
        "reason": "; ".join(reasons) if reasons else "Banach contraction & probability measure verified",
    }


def verify_semantic_recursion(gen_rule: Dict[str, Any]) -> Dict[str, Any]:
    """Verify self-similar knowledge generator invariants (contraction factor & seed unit norm)."""
    dim = int(gen_rule.get("dim", 8))
    alpha = float(gen_rule.get("contraction_alpha", 0.618))
    branch_factor = int(gen_rule.get("branch_factor", 3))
    seed = np.asarray(gen_rule.get("seed_vector", [1.0] + [0.0] * (dim - 1)), dtype=np.float64)
    if seed.shape != (dim,):
        return {
            "generator": gen_rule.get("name", "semantic_recursion"),
            "valid": False,
            "reason": f"seed_vector shape {seed.shape} does not match dim {dim}",
        }
    norm = float(np.linalg.norm(seed))
    valid = (dim >= 2) and (0.0 < alpha < 1.0) and (branch_factor >= 1) and (abs(norm - 1.0) <= 1e-5)
    reasons = []
    if not (0.0 < alpha < 1.0):
        reasons.append(f"contraction_alpha={alpha} must lie strictly in (0, 1)")
    if abs(norm - 1.0) > 1e-5:
        reasons.append(f"seed_vector must lie on unit hypersphere (||v||_2 = {norm:.6f} != 1.0)")
    if branch_factor < 1 or dim < 2:
        reasons.append("dim >= 2 and branch_factor >= 1 required")
    return {
        "generator": gen_rule.get("name", "semantic_recursion"),
        "valid": valid,
        "dim": dim,
        "contraction_alpha": alpha,
        "seed_norm": norm,
        "cauchy_series_bound": (alpha / (1.0 - alpha)) if 0.0 < alpha < 1.0 else None,
        "reason": "; ".join(reasons) if reasons else "Unit-hypersphere & contractive scaling verified",
    }


class InferenceEngine:
    """Formal 4-Pillar Consistency, Unification, and Autonomous Derivation Engine."""

    def __init__(self, max_derivation_steps: int = 500) -> None:
        self.max_derivation_steps = max_derivation_steps

    def _match_body(
        self,
        body: Tuple[Atom, ...],
        idx: int,
        subst: Dict[str, str],
        positive_facts: Dict[Tuple[str, Tuple[str, ...]], Atom],
    ) -> Iterable[Dict[str, str]]:
        if idx >= len(body):
            yield subst
            return
        goal = body[idx]
        if goal.negated:
            resolved = _substitute(goal, subst)
            if any(_is_var(a) for a in resolved.args):
                return
            if resolved.key() not in positive_facts:
                yield from self._match_body(body, idx + 1, subst, positive_facts)
        else:
            for fact in positive_facts.values():
                next_subst = _unify_atom(goal, fact, subst)
                if next_subst is not None:
                    yield from self._match_body(body, idx + 1, next_subst, positive_facts)

    def verify_universe(self, universe: Dict[str, Any]) -> VerificationReport:
        name = str(universe.get("name", "unnamed-universe"))
        raw_axioms: List[str] = [str(a) for a in universe.get("axioms", [])]
        raw_rules: List[Dict[str, Any]] = list(universe.get("inference_rules", []))
        raw_invariants: Dict[str, Any] = dict(universe.get("invariants", {}))
        raw_generators: List[Dict[str, Any]] = list(universe.get("generative_principles", []))

        violations: List[str] = []
        positive_facts: Dict[Tuple[str, Tuple[str, ...]], Atom] = {}
        explicit_negations: Set[Tuple[str, Tuple[str, ...]]] = set()
        derivation_trace: List[Dict[str, Any]] = []

        # 1. Parse Axioms
        for ax_str in raw_axioms:
            try:
                atom = parse_atom(ax_str)
            except ValueError as exc:
                violations.append(str(exc))
                continue
            if atom.negated:
                explicit_negations.add(atom.key())
            else:
                positive_facts[atom.key()] = atom

        # 2. Parse Horn Rules (order positive literals before negated ones for safe stratification)
        horn_rules: List[HornRule] = []
        for r_dict in raw_rules:
            try:
                rule = HornRule.from_dict(r_dict)
                ordered_body = tuple(sorted(rule.body, key=lambda b: b.negated))
                horn_rules.append(HornRule(name=rule.name, head=rule.head, body=ordered_body))
            except Exception as exc:
                violations.append(f"Rule parse error in {r_dict!r}: {exc}")

        # 3. Fixed-point Horn forward chaining
        steps = 0
        changed = True
        while changed and steps < self.max_derivation_steps:
            changed = False
            for rule in horn_rules:
                matches = list(self._match_body(rule.body, 0, {}, dict(positive_facts)))
                for subst in matches:
                    derived = _substitute(rule.head, subst)
                    if any(_is_var(a) for a in derived.args):
                        violations.append(
                            f"Rule '{rule.name}' produced ungrounded variable in head: {derived.format()}"
                        )
                        continue
                    if derived.key() not in positive_facts:
                        positive_facts[derived.key()] = derived
                        derivation_trace.append(
                            {
                                "step": steps + 1,
                                "rule": rule.name,
                                "derived": derived.format(),
                                "bindings": subst,
                            }
                        )
                        changed = True
                        steps += 1
                        if steps >= self.max_derivation_steps:
                            break
                if steps >= self.max_derivation_steps:
                    break

        # 4. Logical & Deontic Consistency Checks
        for key in explicit_negations:
            if key in positive_facts:
                violations.append(
                    f"Logical contradiction: both {positive_facts[key].format()} and not {positive_facts[key].format()} hold"
                )

        for _, atom in positive_facts.items():
            if atom.predicate in ("contradiction", "inconsistent", "conflict"):
                violations.append(f"Derived contradiction predicate: {atom.format()}")

        obligated = {atom.args for atom in positive_facts.values() if atom.predicate == "obligatory"}
        forbidden = {atom.args for atom in positive_facts.values() if atom.predicate == "forbidden"}
        executed = {atom.args for atom in positive_facts.values() if atom.predicate == "executed"}

        for args in obligated & forbidden:
            violations.append(f"Deontic conflict: action {args} is both obligatory and forbidden")
        for args in forbidden & executed:
            violations.append(f"Deontic violation: forbidden action {args} was executed")

        for req_pred in raw_invariants.get("required_derived_predicates", []):
            if not any(atom.predicate == req_pred for atom in positive_facts.values()):
                violations.append(f"Required invariant predicate '{req_pred}' was not derived")

        # 5. Contraction & Generator Invariants
        contraction_checks: List[Dict[str, Any]] = []
        if not raw_generators:
            violations.append("Universe must define at least one generative_principle")
        for gen in raw_generators:
            gtype = gen.get("type")
            if gtype in ("ifs_attractor", "ifs_affine"):
                res = verify_ifs_contraction(gen)
                contraction_checks.append(res)
                if not res["valid"]:
                    violations.append(f"IFS Invariant failed ({res['generator']}): {res['reason']}")
            elif gtype == "semantic_recursion":
                res = verify_semantic_recursion(gen)
                contraction_checks.append(res)
                if not res["valid"]:
                    violations.append(
                        f"Semantic recursion invariant failed ({res['generator']}): {res['reason']}"
                    )
            elif gtype == "complex_dynamical":
                family = gen.get("family", "mandelbrot")
                escape_r = float(gen.get("escape_radius", 2.0))
                power = int(gen.get("power", 2))
                ok = family in ("mandelbrot", "julia") and escape_r >= 2.0 and power >= 2
                res = {
                    "generator": gen.get("name", family),
                    "valid": ok,
                    "family": family,
                    "escape_radius": escape_r,
                    "power": power,
                    "reason": "Dynamical escape invariant verified"
                    if ok
                    else "Invalid complex dynamical parameters (require escape_radius >= 2, power >= 2)",
                }
                contraction_checks.append(res)
                if not ok:
                    violations.append(res["reason"])
            else:
                violations.append(f"Unknown generative_principle type: {gtype!r}")

        # 6. SymPy Symbolic Conservation / Symmetry Invariants
        symbolic_proofs: List[Dict[str, Any]] = []
        for sym_dict in raw_invariants.get("symbolic", []):
            try:
                spec = SymbolicInvariantSpec.from_dict(sym_dict)
                proof = verify_symbolic_invariant(spec)
                symbolic_proofs.append(proof)
                if not proof["proved"]:
                    violations.append(
                        f"Symbolic invariant '{spec.name}' failed: residual={proof['residual']}"
                    )
            except Exception as exc:
                violations.append(f"Symbolic invariant error: {exc}")

        derived_list = sorted(a.format() for a in positive_facts.values())
        return VerificationReport(
            valid=(len(violations) == 0),
            universe_name=name,
            derived_facts=derived_list,
            derivation_trace=derivation_trace,
            contraction_checks=contraction_checks,
            symbolic_proofs=symbolic_proofs,
            violations=violations,
        )


def commit_verified_universe(
    store: LocalCASStore,
    universe: Dict[str, Any],
    pin_key: Optional[str] = None,
) -> Tuple[str, VerificationReport]:
    """Verify 4-pillar consistency and commit the full Merkle-DAG into local-first CAS."""
    engine = InferenceEngine()
    report = engine.verify_universe(universe)
    if not report.valid:
        raise ValueError(
            "Universe rejected by Inference & Consistency Engine:\n- "
            + "\n- ".join(report.violations)
        )

    axiom_node = MerkleNode(
        kind="axiom_bundle",
        body={"axioms": sorted(str(a) for a in universe.get("axioms", []))},
    )
    axiom_cid = store.put_node(axiom_node)

    inv_node = MerkleNode(
        kind="invariant_spec",
        body={"invariants": universe.get("invariants", {})},
        links=(axiom_cid,),
    )
    inv_cid = store.put_node(inv_node)

    gen_cids: List[str] = []
    for gen in universe.get("generative_principles", []):
        g_node = MerkleNode(
            kind="generative_rule",
            body=gen,
            links=(axiom_cid, inv_cid),
        )
        gen_cids.append(store.put_node(g_node))

    rule_node = MerkleNode(
        kind="inference_rule_set",
        body={"inference_rules": universe.get("inference_rules", [])},
        links=(axiom_cid,),
    )
    rule_cid = store.put_node(rule_node)

    proof_node = MerkleNode(
        kind="inference_proof",
        body=report.to_dict(),
        links=(axiom_cid, inv_cid, rule_cid, *gen_cids),
    )
    proof_cid = store.put_node(proof_node)

    root_body: Dict[str, Any] = {
        "name": str(universe.get("name", "unnamed-universe")),
        "version": int(universe.get("version", 1)),
        "axiom_cid": axiom_cid,
        "invariant_cid": inv_cid,
        "generator_cids": gen_cids,
        "rule_cid": rule_cid,
        "proof_cid": proof_cid,
    }
    links = [axiom_cid, inv_cid, rule_cid, proof_cid, *gen_cids]
    if universe.get("parent_root_cid"):
        root_body["parent_root_cid"] = str(universe["parent_root_cid"])
        links.append(str(universe["parent_root_cid"]))

    root_node = MerkleNode(
        kind="universe_root",
        body=root_body,
        links=tuple(links),
    )
    root_cid = store.put_node(root_node)

    resolved_pin = pin_key or f"universe/{root_node.body['name']}"
    store.pin_root(resolved_pin, root_cid)
    store.append_event(
        "COMMIT_UNIVERSE",
        root_cid,
        {"name": root_node.body["name"], "derived_count": len(report.derived_facts)},
    )
    return root_cid, report


def evolve_universe(
    store: LocalCASStore,
    root_cid: str,
    additional_axioms: Optional[List[str]] = None,
    additional_rules: Optional[List[Dict[str, Any]]] = None,
) -> Tuple[str, VerificationReport]:
    """Autonomously derive closure theorems, elevate derived facts into successor axioms, and re-commit."""
    root_node = store.get_node(root_cid)
    if root_node is None or root_node.kind != "universe_root":
        raise KeyError(f"Universe root {root_cid} not found in CAS")

    axiom_node = store.get_node(root_node.body["axiom_cid"])
    inv_node = store.get_node(root_node.body["invariant_cid"])
    rule_node = store.get_node(root_node.body["rule_cid"])
    proof_node = store.get_node(root_node.body["proof_cid"])
    assert axiom_node and inv_node and rule_node and proof_node

    generators = []
    for gcid in root_node.body["generator_cids"]:
        gnode = store.get_node(gcid)
        if gnode is None:
            raise KeyError(f"Missing generator {gcid}")
        generators.append(gnode.body)

    evolved_axioms = sorted(
        set(proof_node.body["derived_facts"])
        | set(axiom_node.body["axioms"])
        | set(additional_axioms or [])
    )
    evolved_rules = list(rule_node.body["inference_rules"]) + list(additional_rules or [])
    next_universe = {
        "name": root_node.body["name"],
        "version": int(root_node.body.get("version", 1)) + 1,
        "parent_root_cid": root_cid,
        "axioms": evolved_axioms,
        "invariants": inv_node.body["invariants"],
        "generative_principles": generators,
        "inference_rules": evolved_rules,
    }
    return commit_verified_universe(store, next_universe)
''',

    "fractal_cas_mesh/synthesis.py": r'''from __future__ import annotations

import base64
import hashlib
import math
import struct
import zlib
from functools import lru_cache
from typing import Any, Dict, List, Optional, Sequence, Tuple

import mpmath as mp
import numpy as np

from .cas import MerkleNode
from .storage import LocalCASStore


def encode_png_rgba(rgba: np.ndarray) -> bytes:
    """Deterministic pure-stdlib RGBA PNG encoder (zero external image library needed)."""
    if rgba.ndim != 3 or rgba.shape[2] != 4 or rgba.dtype != np.uint8:
        raise ValueError("rgba must be (H, W, 4) uint8 array")
    height, width, _ = rgba.shape

    def _chunk(tag: bytes, data: bytes) -> bytes:
        crc = zlib.crc32(tag + data) & 0xFFFFFFFF
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", crc)

    raw_rows = b"".join(b"\x00" + rgba[y].tobytes() for y in range(height))
    ihdr = struct.pack(">IIBBBBB", width, height, 8, 6, 0, 0, 0)
    idat = zlib.compress(raw_rows, level=6)
    return (
        b"\x89PNG\r\n\x1a\n"
        + _chunk(b"IHDR", ihdr)
        + _chunk(b"IDAT", idat)
        + _chunk(b"IEND", b"")
    )


def _palette_from_scalar(field: np.ndarray, interior_mask: Optional[np.ndarray] = None) -> np.ndarray:
    """Deterministic cosine-gradient scientific colormap -> (H, W, 4) uint8 RGBA."""
    h, w = field.shape
    rgba = np.zeros((h, w, 4), dtype=np.uint8)
    rgba[:, :, 3] = 255
    norm = field.astype(np.float64)
    vmax = float(norm.max()) if norm.size else 1.0
    if vmax > 0.0:
        t = np.clip(norm / vmax, 0.0, 1.0)
    else:
        t = np.zeros_like(norm)

    r = (0.5 + 0.5 * np.cos(2.0 * np.pi * (t + 0.00))) * 255.0
    g = (0.5 + 0.5 * np.cos(2.0 * np.pi * (t + 0.33))) * 255.0
    b = (0.5 + 0.5 * np.cos(2.0 * np.pi * (t + 0.67))) * 255.0
    rgba[:, :, 0] = np.clip(r, 0, 255).astype(np.uint8)
    rgba[:, :, 1] = np.clip(g, 0, 255).astype(np.uint8)
    rgba[:, :, 2] = np.clip(b, 0, 255).astype(np.uint8)
    if interior_mask is not None:
        rgba[interior_mask, 0] = 10
        rgba[interior_mask, 1] = 14
        rgba[interior_mask, 2] = 26
    return rgba


def _resolve_generator(
    store: LocalCASStore, cid: str, preferred_type: Optional[str] = None
) -> Tuple[str, Dict[str, Any], int]:
    """Load and cryptographically verify either a generative_rule CID or universe_root CID."""
    raw = store.get_raw_block(cid)
    if raw is None:
        raise KeyError(f"CID {cid} not found in local CAS")
    _, _, payload = raw
    node = MerkleNode.from_payload(payload, expected_cid=cid)
    if node.kind == "generative_rule":
        return cid, node.body, len(payload)
    if node.kind == "universe_root":
        gen_cids = list(node.body.get("generator_cids", []))
        candidates: List[Tuple[str, Dict[str, Any], int]] = []
        for gcid in gen_cids:
            graw = store.get_raw_block(gcid)
            if graw is None:
                raise KeyError(f"Referenced generator CID {gcid} missing in local CAS")
            gnode = MerkleNode.from_payload(graw[2], expected_cid=gcid)
            candidates.append((gcid, gnode.body, len(graw[2])))
        if preferred_type == "spatial":
            for item in candidates:
                if item[1].get("type") in ("complex_dynamical", "ifs_attractor", "ifs_affine"):
                    return item
        elif preferred_type == "semantic":
            for item in candidates:
                if item[1].get("type") == "semantic_recursion":
                    return item
        if candidates:
            return candidates[0]
    raise ValueError(f"CID {cid} does not resolve to a compatible generative_rule")


def _mandelbrot_julia_float64(
    family: str,
    cx: float,
    cy: float,
    zoom: float,
    width: int,
    height: int,
    max_iter: int,
    c_real: float,
    c_imag: float,
    escape_r: float,
    power: int,
) -> Tuple[np.ndarray, np.ndarray]:
    span = 3.0 / max(zoom, 1e-12)
    aspect = width / max(1, height)
    xs = cx + np.linspace(-0.5, 0.5, width, dtype=np.float64) * (span * aspect)
    ys = cy + np.linspace(-0.5, 0.5, height, dtype=np.float64) * span
    xr, yi = np.meshgrid(xs, ys)

    if family == "mandelbrot":
        zr = np.zeros_like(xr)
        zi = np.zeros_like(yi)
        cr, ci = xr, yi
    else:
        zr = xr.copy()
        zi = yi.copy()
        cr = np.full_like(xr, c_real)
        ci = np.full_like(yi, c_imag)

    r2_bound = escape_r * escape_r
    iters = np.full(xr.shape, max_iter, dtype=np.int32)
    smooth = np.zeros(xr.shape, dtype=np.float64)
    active = np.ones(xr.shape, dtype=bool)

    for n in range(max_iter):
        if not np.any(active):
            break
        za_r = zr[active]
        za_i = zi[active]
        if power == 2:
            nr = za_r * za_r - za_i * za_i + cr[active]
            ni = 2.0 * za_r * za_i + ci[active]
        else:
            zc = (za_r + 1j * za_i) ** power + (cr[active] + 1j * ci[active])
            nr = zc.real
            ni = zc.imag
        mag2 = nr * nr + ni * ni
        escaped = mag2 > r2_bound
        if np.any(escaped):
            idx = np.flatnonzero(active)[escaped]
            iters.flat[idx] = n + 1
            nu = np.log2(np.maximum(1.0001, 0.5 * np.log(np.maximum(mag2[escaped], r2_bound + 1e-6))))
            smooth.flat[idx] = (n + 1) + 1.0 - nu
            active.flat[idx] = False
        zr[active] = nr[~escaped]
        zi[active] = ni[~escaped]

    interior = iters >= max_iter
    return smooth, interior


def _trace_reference_orbit(
    cr: Any, ci: Any, max_iter: int, ref_escape2: float
) -> Tuple[np.ndarray, np.ndarray, int]:
    ref_r = np.zeros(max_iter, dtype=np.float64)
    ref_i = np.zeros(max_iter, dtype=np.float64)
    zr, zi = mp.mpf(0), mp.mpf(0)
    ref_len = max_iter
    for n in range(max_iter):
        ref_r[n] = float(zr)
        ref_i[n] = float(zi)
        zr2, zi2 = zr * zr, zi * zi
        if zr2 + zi2 > ref_escape2:
            ref_len = n + 1
            break
        zi = 2 * zr * zi + ci
        zr = zr2 - zi2 + cr
    return ref_r, ref_i, ref_len


def _mandelbrot_perturbation_mpmath(
    cx_str: str,
    cy_str: str,
    zoom_str: str,
    width: int,
    height: int,
    max_iter: int,
    escape_r: float,
) -> Tuple[np.ndarray, np.ndarray]:
    """Arbitrary-precision mpmath reference orbit + zoom-scaled float64 perturbation deltas."""
    zoom = mp.mpf(zoom_str)
    dps = max(35, int(mp.ceil(mp.log10(max(zoom, mp.mpf(10))))) + 25)
    mp.mp.dps = dps
    cx = mp.mpf(cx_str)
    cy = mp.mpf(cy_str)
    r2_bound = escape_r * escape_r
    ref_escape2 = max(16.0, r2_bound * 4.0)

    s_mp = mp.mpf(3.0) / zoom
    s_float = float(s_mp)
    aspect = width / max(1, height)

    u_ref_r, u_ref_i = 0.0, 0.0
    ref_r, ref_i, ref_len = _trace_reference_orbit(cx, cy, max_iter, ref_escape2)
    if ref_len < max_iter:
        best_len = ref_len
        for ox, oy in [
            (-0.25, 0.0), (0.25, 0.0), (0.0, -0.25), (0.0, 0.25),
            (-0.2, -0.2), (0.2, 0.2), (-0.2, 0.2), (0.2, -0.2),
        ]:
            cand_r, cand_i, cand_len = _trace_reference_orbit(
                cx + s_mp * mp.mpf(ox * aspect),
                cy + s_mp * mp.mpf(oy),
                max_iter,
                ref_escape2,
            )
            if cand_len > best_len:
                ref_r, ref_i, ref_len = cand_r, cand_i, cand_len
                best_len = cand_len
                u_ref_r = ox * aspect
                u_ref_i = oy
                if best_len == max_iter:
                    break

    xs = np.linspace(-0.5, 0.5, width, dtype=np.float64) * aspect - u_ref_r
    ys = np.linspace(-0.5, 0.5, height, dtype=np.float64) - u_ref_i
    uc_r, uc_i = np.meshgrid(xs, ys)
    ur = np.zeros_like(uc_r)
    ui = np.zeros_like(uc_i)

    iters = np.full(uc_r.shape, max_iter, dtype=np.int32)
    smooth = np.zeros(uc_r.shape, dtype=np.float64)
    active = np.ones(uc_r.shape, dtype=bool)

    for n in range(ref_len):
        if not np.any(active):
            break
        Xr = ref_r[n]
        Xi = ref_i[n]
        ur_a = ur[active]
        ui_a = ui[active]
        zr_tot = Xr + s_float * ur_a
        zi_tot = Xi + s_float * ui_a
        mag2 = zr_tot * zr_tot + zi_tot * zi_tot
        escaped = mag2 > r2_bound
        if np.any(escaped):
            idx = np.flatnonzero(active)[escaped]
            iters.flat[idx] = n + 1
            nu = np.log2(np.maximum(1.0001, 0.5 * np.log(np.maximum(mag2[escaped], r2_bound + 1e-6))))
            smooth.flat[idx] = (n + 1) + 1.0 - nu
            active.flat[idx] = False
            if not np.any(active):
                break
        ur_a = ur[active]
        ui_a = ui[active]
        ur2 = ur_a * ur_a - ui_a * ui_a
        ui2 = 2.0 * ur_a * ui_a
        new_ur = 2.0 * (Xr * ur_a - Xi * ui_a) + s_float * ur2 + uc_r[active]
        new_ui = 2.0 * (Xr * ui_a + Xi * ur_a) + s_float * ui2 + uc_i[active]
        ur[active] = new_ur
        ui[active] = new_ui

    interior = iters >= max_iter
    return smooth, interior


def _ifs_right_compose_tile(
    ops: List[Dict[str, Any]],
    cx: float,
    cy: float,
    zoom: float,
    width: int,
    height: int,
    max_active: int = 50000,
) -> Tuple[np.ndarray, np.ndarray]:
    """Deterministic viewport-pruned right-composition IFS synthesizer."""
    norms = [float(np.linalg.svd(np.asarray(op["matrix"], dtype=np.float64), compute_uv=False)[0]) for op in ops]
    offs = [float(np.linalg.norm(np.asarray(op["offset"], dtype=np.float64))) for op in ops]
    R = max(0.5, max(offs) / max(1e-9, 1.0 - max(norms)) * 1.25)

    span = 2.5 / max(zoom, 1e-9)
    aspect = width / max(1, height)
    vx0 = cx - 0.5 * span * aspect
    vx1 = cx + 0.5 * span * aspect
    vy0 = cy - 0.5 * span
    vy1 = cy + 0.5 * span

    base_corners = np.array([[-R, -R], [R, -R], [R, R], [-R, R]], dtype=np.float64)
    mats = [np.asarray(op["matrix"], dtype=np.float64) for op in ops]
    vecs = [np.asarray(op["offset"], dtype=np.float64) for op in ops]

    M = np.eye(2, dtype=np.float64)[None, :, :]
    t = np.zeros((1, 2), dtype=np.float64)
    pixel_w = (vx1 - vx0) / max(1, width)
    pixel_h = (vy1 - vy0) / max(1, height)
    grid = np.zeros((height, width), dtype=np.float64)

    max_depth = min(100, max(24, int(math.ceil(math.log2(max(1.0, zoom)) + 26))))
    for _ in range(max_depth):
        if len(M) == 0:
            break
        corners = np.einsum("cj,nij->nci", base_corners, M) + t[:, None, :]
        xmin = corners[:, :, 0].min(axis=1)
        xmax = corners[:, :, 0].max(axis=1)
        ymin = corners[:, :, 1].min(axis=1)
        ymax = corners[:, :, 1].max(axis=1)

        keep = (xmax >= vx0) & (xmin <= vx1) & (ymax >= vy0) & (ymin <= vy1)
        M, t = M[keep], t[keep]
        xmin, xmax, ymin, ymax = xmin[keep], xmax[keep], ymin[keep], ymax[keep]
        if len(M) == 0:
            break

        done = ((xmax - xmin) <= pixel_w * 0.8) & ((ymax - ymin) <= pixel_h * 0.8)
        if np.any(done):
            mx = 0.5 * (xmin[done] + xmax[done])
            my = 0.5 * (ymin[done] + ymax[done])
            px = ((mx - vx0) / (vx1 - vx0) * width).astype(np.int32)
            py = ((vy1 - my) / (vy1 - vy0) * height).astype(np.int32)
            valid = (px >= 0) & (px < width) & (py >= 0) & (py < height)
            np.add.at(grid, (py[valid], px[valid]), 1.0)

        M, t = M[~done], t[~done]
        if len(M) == 0:
            break
        if len(M) * len(mats) > max_active:
            mx = 0.5 * (xmin[~done] + xmax[~done])
            my = 0.5 * (ymin[~done] + ymax[~done])
            px = ((mx - vx0) / (vx1 - vx0) * width).astype(np.int32)
            py = ((vy1 - my) / (vy1 - vy0) * height).astype(np.int32)
            valid = (px >= 0) & (px < width) & (py >= 0) & (py < height)
            np.add.at(grid, (py[valid], px[valid]), 1.0)
            break
        M_next = np.concatenate([M @ A for A in mats], axis=0)
        t_next = np.concatenate([np.einsum("nij,j->ni", M, b) + t for b in vecs], axis=0)
        M, t = M_next, t_next

    log_density = np.log1p(grid)
    empty_mask = grid <= 0.0
    return log_density, empty_mask


def probe_coordinate(
    store: LocalCASStore,
    cid: str,
    x_str: str,
    y_str: str,
    max_iter: int = 400,
    _resolved: Optional[Tuple[str, Dict[str, Any], int]] = None,
) -> Dict[str, Any]:
    """Exact arbitrary-precision mpmath evaluation at a single coordinate point."""
    gen_cid, rule, rule_bytes = (
        _resolved if _resolved is not None else _resolve_generator(store, cid, preferred_type="spatial")
    )
    gtype = rule["type"]
    if gtype == "complex_dynamical":
        family = rule.get("family", "mandelbrot")
        escape_r = float(rule.get("escape_radius", 2.0))
        power = int(rule.get("power", 2))
        prec = max(40, len(x_str) + len(y_str) + 15)
        mp.mp.dps = prec
        px, py = mp.mpf(x_str), mp.mpf(y_str)
        if family == "mandelbrot":
            z = mp.mpc(0, 0)
            c = mp.mpc(px, py)
        else:
            z = mp.mpc(px, py)
            c = mp.mpc(mp.mpf(str(rule.get("c_real", -0.7))), mp.mpf(str(rule.get("c_imag", 0.27015))))
        escaped_at = None
        for n in range(1, max_iter + 1):
            z = (z ** power) + c
            if abs(z) > escape_r:
                escaped_at = n
                break
        return {
            "generator_cid": gen_cid,
            "rule_bytes": rule_bytes,
            "coordinate": [x_str, y_str],
            "precision_dps": prec,
            "escaped": escaped_at is not None,
            "iterations": escaped_at if escaped_at is not None else max_iter,
            "final_modulus": float(min(abs(z), 1e12)),
        }
    elif gtype in ("ifs_attractor", "ifs_affine"):
        tile = synthesize_spatial_tile(
            store, gen_cid, cx=x_str, cy=y_str, zoom="50", width=32, height=32, max_iter=max_iter
        )
        arr = np.array(tile["field"], dtype=np.float64)
        return {
            "generator_cid": gen_cid,
            "rule_bytes": rule_bytes,
            "coordinate": [x_str, y_str],
            "local_density_mean": float(arr.mean()),
            "local_density_peak": float(arr.max()),
            "tile_sha256": tile["tile_sha256"],
        }
    raise ValueError(f"Unsupported spatial generator type: {gtype}")


def synthesize_spatial_tile(
    store: LocalCASStore,
    cid: str,
    cx: str | float = "0.0",
    cy: str | float = "0.0",
    zoom: str | float = "1.0",
    width: int = 128,
    height: int = 128,
    max_iter: int = 200,
) -> Dict[str, Any]:
    """Statelessly synthesize a coordinate-addressed tile from a compact CAS rule."""
    if width < 8 or width > 1024 or height < 8 or height > 1024:
        raise ValueError("width and height must be between 8 and 1024")
    gen_cid, rule, rule_bytes = _resolve_generator(store, cid, preferred_type="spatial")
    gtype = rule["type"]

    cx_str, cy_str, zoom_str = str(cx), str(cy), str(zoom)
    zoom_mp = mp.mpf(zoom_str)
    zoom_val = float(zoom_mp) if zoom_mp < mp.mpf("1e300") else 1e300

    if gtype == "complex_dynamical":
        family = rule.get("family", "mandelbrot")
        escape_r = float(rule.get("escape_radius", 2.0))
        power = int(rule.get("power", 2))
        c_real = float(rule.get("c_real", -0.7))
        c_imag = float(rule.get("c_imag", 0.27015))
        if family == "mandelbrot" and power == 2 and zoom_val > 1e11:
            precision_mode = "mpmath_perturbation"
            field, mask = _mandelbrot_perturbation_mpmath(
                cx_str, cy_str, zoom_str, width, height, max_iter, escape_r
            )
        else:
            precision_mode = "float64_vectorized"
            field, mask = _mandelbrot_julia_float64(
                family, float(cx_str), float(cy_str), zoom_val, width, height, max_iter, c_real, c_imag, escape_r, power
            )
    elif gtype in ("ifs_attractor", "ifs_affine"):
        precision_mode = "ifs_right_composition_pruning"
        field, mask = _ifs_right_compose_tile(
            rule["operators"], float(cx_str), float(cy_str), zoom_val, width, height
        )
    else:
        raise ValueError(f"Generator {gen_cid} of type {gtype!r} is not spatial")

    rgba = _palette_from_scalar(field, interior_mask=mask)
    png_bytes = encode_png_rgba(rgba)
    tile_sha256 = hashlib.sha256(rgba.tobytes()).hexdigest()

    raw_rgba_bytes = int(width * height * 4)
    raw_field_bytes = int(width * height * 8)
    synthesized_raw_bytes = raw_rgba_bytes + raw_field_bytes
    compression_ratio = round(synthesized_raw_bytes / max(1, rule_bytes), 2)
    log10_virtual = round(2.0 * math.log10(max(1.0, zoom_val)) + math.log10(raw_rgba_bytes), 2)

    return {
        "generator_cid": gen_cid,
        "generator_type": gtype,
        "precision_mode": precision_mode,
        "coordinate": {"cx": cx_str, "cy": cy_str, "zoom": zoom_str},
        "width": width,
        "height": height,
        "max_iter": max_iter,
        "tile_sha256": tile_sha256,
        "png_base64": base64.b64encode(png_bytes).decode("ascii"),
        "field": np.round(field, 4).tolist(),
        "stats": {
            "field_min": float(field.min()),
            "field_max": float(field.max()),
            "field_mean": float(field.mean()),
            "nonzero_ratio": float((~mask).mean()),
        },
        "compression_telemetry": {
            "stored_rule_bytes": rule_bytes,
            "synthesized_raw_bytes": synthesized_raw_bytes,
            "png_bytes": len(png_bytes),
            "compression_ratio": compression_ratio,
            "naive_pyramid_log10_bytes": log10_virtual,
        },
    }


@lru_cache(maxsize=512)
def _branch_orthogonal_matrix(rule_cid: str, branch_idx: int, dim: int) -> np.ndarray:
    """Deterministically synthesize a strict orthogonal Householder product Q_k (Q^T Q = I)."""
    digest = hashlib.sha256(f"{rule_cid}:branch:{branch_idx}:dim:{dim}".encode("utf-8")).digest()
    seed = int.from_bytes(digest[:8], "big")
    rng = np.random.default_rng(seed)
    q = np.eye(dim, dtype=np.float64)
    for _ in range(3):
        u = rng.normal(size=dim)
        norm = float(np.linalg.norm(u))
        if norm > 1e-12:
            u = u / norm
            h = np.eye(dim, dtype=np.float64) - 2.0 * np.outer(u, u)
            q = q @ h
    q.setflags(write=False)
    return q


def unfold_semantic_node(
    store: LocalCASStore,
    cid: str,
    path: Sequence[int] | str = (),
    _resolved: Optional[Tuple[str, Dict[str, Any], int]] = None,
) -> Dict[str, Any]:
    """Deterministically compute a semantic knowledge node and its unit-hypersphere embedding at path."""
    gen_cid, rule, rule_bytes = (
        _resolved if _resolved is not None else _resolve_generator(store, cid, preferred_type="semantic")
    )
    if rule.get("type") != "semantic_recursion":
        raise ValueError(f"Generator {gen_cid} is not semantic_recursion")

    if isinstance(path, str):
        indices = [int(p) for p in path.split(".") if p.strip() != ""]
    else:
        indices = [int(p) for p in path]

    dim = int(rule.get("dim", 8))
    alpha = float(rule.get("contraction_alpha", 0.618))
    branch_factor = int(rule.get("branch_factor", 3))
    labels: List[str] = list(rule.get("labels", [f"facet-{i}" for i in range(branch_factor)]))
    relation_type = str(rule.get("relation_type", "refines"))

    vec = np.asarray(rule.get("seed_vector", [1.0] + [0.0] * (dim - 1)), dtype=np.float64)
    vec = vec / np.linalg.norm(vec)

    pos_x, pos_y = 0.0, 0.0
    scale = 1.0
    lineage: List[str] = ["root"]
    parent_vec = vec.copy()

    for depth_i, b_idx in enumerate(indices):
        if b_idx < 0 or b_idx >= branch_factor:
            raise ValueError(f"Branch index {b_idx} out of range [0, {branch_factor})")
        parent_vec = vec.copy()
        q = _branch_orthogonal_matrix(gen_cid, b_idx, dim)
        rotated = q @ vec
        step = alpha ** (depth_i + 1)
        blended = (1.0 - step) * vec + step * rotated
        norm = float(np.linalg.norm(blended))
        vec = blended / (norm if norm > 1e-12 else 1.0)

        angle = 2.0 * math.pi * (b_idx / branch_factor) + 0.35 * depth_i
        scale *= alpha
        pos_x += scale * math.cos(angle)
        pos_y += scale * math.sin(angle)
        label = labels[b_idx % len(labels)]
        lineage.append(f"{label}#{b_idx}")

    norm_error = abs(float(np.linalg.norm(vec)) - 1.0)
    parent_cos = float(np.dot(parent_vec, vec))
    path_str = ".".join(str(i) for i in indices) if indices else "root"
    node_digest = hashlib.sha256(
        f"{gen_cid}:{path_str}:{vec.tobytes().hex()}".encode("utf-8")
    ).hexdigest()

    return {
        "generator_cid": gen_cid,
        "stored_rule_bytes": rule_bytes,
        "path": path_str,
        "depth": len(indices),
        "lineage": lineage,
        "relation_type": relation_type,
        "spatial_coord": {"x": round(pos_x, 8), "y": round(pos_y, 8), "scale": round(scale, 8)},
        "embedding": [round(float(x), 6) for x in vec],
        "invariant_check": {
            "unit_norm": float(np.linalg.norm(vec)),
            "norm_error": norm_error,
            "parent_cosine_similarity": round(parent_cos, 6),
            "preserved": norm_error < 1e-9,
        },
        "node_digest": node_digest,
    }


def unfold_semantic_subtree(
    store: LocalCASStore,
    cid: str,
    start_path: str = "",
    rel_depth: int = 2,
) -> Dict[str, Any]:
    """Unfold a self-similar subtree from any zoom path without materializing nodes on disk."""
    if rel_depth < 0 or rel_depth > 5:
        raise ValueError("rel_depth must be between 0 and 5 per request")
    resolved = _resolve_generator(store, cid, preferred_type="semantic")
    gen_cid, rule, rule_bytes = resolved
    branch_factor = int(rule.get("branch_factor", 3))
    base_indices = [int(p) for p in start_path.split(".") if p.strip() != ""]

    nodes: List[Dict[str, Any]] = []
    edges: List[Dict[str, str]] = []

    def _walk(cur_idx: List[int], rem: int) -> None:
        cur_node = unfold_semantic_node(store, gen_cid, cur_idx, _resolved=resolved)
        nodes.append(cur_node)
        if rem <= 0:
            return
        for b in range(branch_factor):
            child_idx = cur_idx + [b]
            child_path = ".".join(str(i) for i in child_idx)
            edges.append(
                {
                    "from": cur_node["path"],
                    "to": child_path,
                    "relation": cur_node["relation_type"],
                }
            )
            _walk(child_idx, rem - 1)

    _walk(base_indices, rel_depth)
    virtual_space_at_max = sum(branch_factor ** d for d in range(len(base_indices) + rel_depth + 1))
    return {
        "generator_cid": gen_cid,
        "stored_rule_bytes": rule_bytes,
        "unfolded_node_count": len(nodes),
        "virtual_tree_capacity_to_depth": virtual_space_at_max,
        "nodes": nodes,
        "edges": edges,
    }


def search_semantic_coordinate_space(
    store: LocalCASStore,
    cid: str,
    query_vector: Sequence[float],
    max_depth: int = 8,
    beam_width: int = 4,
) -> Dict[str, Any]:
    """Beam-search infinite virtual semantic fractal space without storing an index on disk."""
    resolved = _resolve_generator(store, cid, preferred_type="semantic")
    gen_cid, rule, rule_bytes = resolved
    if rule.get("type") != "semantic_recursion":
        raise ValueError(f"Generator {gen_cid} is not semantic_recursion")
    dim = int(rule.get("dim", 8))
    branch_factor = int(rule.get("branch_factor", 3))
    qvec = np.asarray(query_vector, dtype=np.float64)
    if qvec.shape != (dim,):
        raise ValueError(f"query_vector shape {qvec.shape} does not match manifold dim {dim}")
    qnorm = float(np.linalg.norm(qvec))
    if qnorm <= 1e-12:
        raise ValueError("query_vector must be non-zero")
    qvec = qvec / qnorm

    root = unfold_semantic_node(store, gen_cid, [], _resolved=resolved)
    root_sim = float(np.dot(np.asarray(root["embedding"], dtype=np.float64), qvec))
    beam: List[Tuple[float, List[int], Dict[str, Any]]] = [(root_sim, [], root)]
    best = (root_sim, [], root)
    evaluated = 1

    for _ in range(max_depth):
        candidates: List[Tuple[float, List[int], Dict[str, Any]]] = []
        for _, path_idx, _ in beam:
            for b in range(branch_factor):
                c_idx = path_idx + [b]
                c_node = unfold_semantic_node(store, gen_cid, c_idx, _resolved=resolved)
                evaluated += 1
                sim = float(np.dot(np.asarray(c_node["embedding"], dtype=np.float64), qvec))
                item = (sim, c_idx, c_node)
                candidates.append(item)
                if sim > best[0]:
                    best = item
        candidates.sort(key=lambda x: x[0], reverse=True)
        beam = candidates[:beam_width]

    virtual_nodes = (branch_factor ** (max_depth + 1) - 1) // max(1, branch_factor - 1)
    return {
        "generator_cid": gen_cid,
        "stored_rule_bytes": rule_bytes,
        "evaluated_nodes": evaluated,
        "virtual_space_nodes": virtual_nodes,
        "best_cosine_similarity": round(best[0], 6),
        "best_node": best[2],
        "top_beam": [
            {"similarity": round(sim, 6), "path": node["path"], "lineage": node["lineage"]}
            for sim, _, node in beam
        ],
    }
''',

    "fractal_cas_mesh/pipeline.py": r'''from __future__ import annotations

import hashlib
import operator
from collections import deque
from typing import Any, Callable, Deque, Dict, Iterable, Iterator, List, Optional, Tuple

from .cas import MerkleNode, canonical_encode
from .storage import LocalCASStore
from .synthesis import _resolve_generator, probe_coordinate, unfold_semantic_node


_CMP_OPS: Dict[str, Callable[[Any, Any], bool]] = {
    "==": operator.eq,
    "!=": operator.ne,
    ">": operator.gt,
    ">=": operator.ge,
    "<": operator.lt,
    "<=": operator.le,
    "in": lambda a, b: a in b,
    "contains": lambda a, b: b in a,
}


def _eval_predicate(item: Dict[str, Any], pred: Dict[str, Any]) -> bool:
    if not pred or "default" in pred:
        return True
    if "all" in pred:
        return all(_eval_predicate(item, sub) for sub in pred["all"])
    if "any" in pred:
        return any(_eval_predicate(item, sub) for sub in pred["any"])
    field_path = str(pred["field"]).split(".")
    cur: Any = item
    for part in field_path:
        if isinstance(cur, dict) and part in cur:
            cur = cur[part]
        else:
            return False
    cmp_name = str(pred.get("cmp", "=="))
    if cmp_name not in _CMP_OPS:
        raise ValueError(f"Unsupported comparison operator: {cmp_name!r}")
    return bool(_CMP_OPS[cmp_name](cur, pred["value"]))


def commit_pipeline_spec(store: LocalCASStore, spec: Dict[str, Any]) -> str:
    """Persist declarative dataflow pipeline DAG into immutable CAS."""
    links = []
    if spec.get("universe_cid"):
        links.append(str(spec["universe_cid"]))
    node = MerkleNode(kind="pipeline_spec", body=spec, links=tuple(links))
    cid = store.put_node(node)
    store.append_event("COMMIT_PIPELINE", cid, {"name": spec.get("name", "unnamed-pipeline")})
    return cid


def stream_declarative_pipeline(
    store: LocalCASStore,
    spec: Dict[str, Any],
    source: Iterable[Dict[str, Any]],
    universe_cid: Optional[str] = None,
    window_size: int = 32,
    commit_spec: bool = True,
) -> Iterator[Dict[str, Any]]:
    """
    Lazy, O(1)-memory streaming execution engine for declarative dataflow pipelines.
    Yields transformed records incrementally without materializing the input stream.
    """
    resolved_cid = universe_cid or spec.get("universe_cid")
    if commit_spec:
        commit_pipeline_spec(store, spec)

    stages: List[Dict[str, Any]] = list(spec.get("stages", []))
    sem_cache: Dict[str, Tuple[str, Dict[str, Any], int]] = {}
    probe_cache: Dict[str, Tuple[str, Dict[str, Any], int]] = {}

    for raw_item in source:
        env: Dict[str, Any] = {
            "channel": str(raw_item.get("channel", "default")),
            "data": dict(raw_item),
            "trace": [],
            "dropped": False,
        }
        for stage in stages:
            if env["dropped"]:
                break
            op = stage.get("op")
            target_ch = stage.get("channel", "*")
            if target_ch != "*" and env["channel"] != target_ch:
                continue

            if op == "filter":
                if not _eval_predicate(env["data"], stage):
                    env["dropped"] = True
                    env["trace"].append(f"{stage.get('id', 'filter')}:dropped")
                    break
                env["trace"].append(f"{stage.get('id', 'filter')}:passed")

            elif op == "route":
                matched = False
                for rule in stage.get("routes", []):
                    if "when" in rule and _eval_predicate(env["data"], rule["when"]):
                        env["channel"] = str(rule["channel"])
                        matched = True
                        break
                    if "default" in rule:
                        env["channel"] = str(rule["default"])
                        matched = True
                env["trace"].append(f"{stage.get('id', 'route')}->{env['channel']}")
                if not matched:
                    env["channel"] = "unrouted"

            elif op == "map_transform":
                expr_type = stage.get("transform", "scale_coords")
                if expr_type == "scale_coords":
                    factor = float(stage.get("factor", 1.0))
                    if "x" in env["data"]:
                        env["data"]["x"] = float(env["data"]["x"]) * factor
                    if "y" in env["data"]:
                        env["data"]["y"] = float(env["data"]["y"]) * factor
                elif expr_type == "tag":
                    env["data"][str(stage.get("key", "tag"))] = stage.get("value")
                env["trace"].append(f"{stage.get('id', 'map')}:{expr_type}")

            elif op == "synthesize_probe":
                cid = str(stage.get("universe_cid") or resolved_cid or "")
                if not cid:
                    raise ValueError("synthesize_probe stage requires universe_cid")
                x_val = str(env["data"].get("x", "0.0"))
                y_val = str(env["data"].get("y", "0.0"))
                max_iter = int(stage.get("max_iter", 120))
                if cid not in probe_cache:
                    probe_cache[cid] = _resolve_generator(store, cid, preferred_type="spatial")
                res = probe_coordinate(
                    store, cid, x_val, y_val, max_iter=max_iter, _resolved=probe_cache[cid]
                )
                env["data"]["synthesis"] = res
                env["trace"].append(f"{stage.get('id', 'probe')}:ok")

            elif op == "unfold_semantic":
                cid = str(stage.get("universe_cid") or resolved_cid or "")
                if not cid:
                    raise ValueError("unfold_semantic stage requires universe_cid")
                path_val = str(env["data"].get("path", ""))
                if cid not in sem_cache:
                    sem_cache[cid] = _resolve_generator(store, cid, preferred_type="semantic")
                node = unfold_semantic_node(store, cid, path_val, _resolved=sem_cache[cid])
                env["data"]["semantic"] = node
                env["trace"].append(f"{stage.get('id', 'semantic')}:depth={node['depth']}")

            elif op == "verify_invariant":
                sem = env["data"].get("semantic")
                if sem is not None:
                    if not sem["invariant_check"]["preserved"]:
                        env["dropped"] = True
                        env["data"]["invariant_violation"] = "unit_norm_drift"
                        break
                env["data"]["invariant_verified"] = True
                env["trace"].append(f"{stage.get('id', 'verify')}:ok")

            else:
                raise ValueError(f"Unsupported pipeline stage op: {op!r}")

        if not env["dropped"]:
            yield env


def run_bounded_pipeline(
    store: LocalCASStore,
    spec: Dict[str, Any],
    source: Iterable[Dict[str, Any]],
    universe_cid: Optional[str] = None,
    sample_window: int = 8,
    commit_spec: bool = True,
) -> Dict[str, Any]:
    """
    Consume an arbitrary-length (e.g., 50k+ items) declarative pipeline using strict O(1) memory,
    computing rolling SHA-256 stream digest, channel counts, and bounded tail samples.
    """
    spec_cid = commit_pipeline_spec(store, spec) if commit_spec else None
    tail_samples: Deque[Dict[str, Any]] = deque(maxlen=max(1, sample_window))
    channel_counts: Dict[str, int] = {}
    rolling_hash = hashlib.sha256()
    processed_count = 0

    for item in stream_declarative_pipeline(
        store=store,
        spec=spec,
        source=source,
        universe_cid=universe_cid,
        commit_spec=False,
    ):
        processed_count += 1
        ch = item["channel"]
        channel_counts[ch] = channel_counts.get(ch, 0) + 1
        rolling_hash.update(canonical_encode({"seq": processed_count, "ch": ch, "data": item["data"]}))
        tail_samples.append(item)

    return {
        "pipeline_cid": spec_cid,
        "pipeline_name": spec.get("name", "unnamed-pipeline"),
        "processed_count": processed_count,
        "channel_counts": channel_counts,
        "stream_sha256": rolling_hash.hexdigest(),
        "tail_samples": list(tail_samples),
    }
''',

    "fractal_cas_mesh/p2p.py": r'''from __future__ import annotations

import json
import threading
import urllib.error
import urllib.request
from collections import deque
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any, Callable, Dict, List, Optional, Set, Tuple

from .cas import CASIntegrityError, MerkleNode, assert_cid, reassemble_shards, shard_payload
from .storage import LocalCASStore


def _http_json(url: str, method: str = "GET", body: Optional[Dict[str, Any]] = None, timeout: float = 3.0) -> Any:
    data = json.dumps(body).encode("utf-8") if body is not None else None
    headers = {"Content-Type": "application/json"} if data is not None else {}
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


def _http_bytes(url: str, timeout: float = 3.0) -> Tuple[bytes, Dict[str, str]]:
    req = urllib.request.Request(url, method="GET")
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        headers = {k.lower(): v for k, v in resp.headers.items()}
        return resp.read(), headers


def _http_post_bytes(url: str, payload: bytes, headers: Dict[str, str], timeout: float = 3.0) -> Any:
    req = urllib.request.Request(url, data=payload, headers=headers, method="POST")
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


class _ReuseThreadingHTTPServer(ThreadingHTTPServer):
    allow_reuse_address = True
    daemon_threads = True


class P2PNode:
    """Decentralized, serverless local-first P2P CAS & Gossip node."""

    def __init__(
        self,
        store: LocalCASStore,
        host: str = "127.0.0.1",
        port: int = 0,
        extra_get_handler: Optional[Callable[[BaseHTTPRequestHandler, str], bool]] = None,
        extra_post_handler: Optional[Callable[[BaseHTTPRequestHandler, str, bytes], bool]] = None,
    ) -> None:
        self.store = store
        self.host = host
        self.port = port
        self._extra_get = extra_get_handler
        self._extra_post = extra_post_handler
        self._server: Optional[_ReuseThreadingHTTPServer] = None
        self._thread: Optional[threading.Thread] = None
        self.url: str = ""

    @property
    def node_id(self) -> str:
        return self.store.node_id

    def start(self) -> str:
        node_ref = self

        class Handler(BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.0"

            def log_message(self, format: str, *args: Any) -> None:
                return

            def _send_json(self, code: int, obj: Any) -> None:
                raw = json.dumps(obj, ensure_ascii=False).encode("utf-8")
                self.send_response(code)
                self.send_header("Content-Type", "application/json; charset=utf-8")
                self.send_header("Content-Length", str(len(raw)))
                self.end_headers()
                self.wfile.write(raw)

            def _send_bytes(self, code: int, raw: bytes, extra_headers: Optional[Dict[str, str]] = None) -> None:
                self.send_response(code)
                self.send_header("Content-Type", "application/octet-stream")
                self.send_header("Content-Length", str(len(raw)))
                if extra_headers:
                    for k, v in extra_headers.items():
                        self.send_header(k, v)
                self.end_headers()
                self.wfile.write(raw)

            def do_GET(self) -> None:
                path = self.path.split("?", 1)[0]
                try:
                    if path == "/p2p/status":
                        st = node_ref.store.stats()
                        st["url"] = node_ref.url
                        st["peers"] = node_ref.store.list_peers()
                        st["block_cids"] = [b["cid"] for b in node_ref.store.list_blocks()]
                        self._send_json(200, st)
                        return

                    if path.startswith("/p2p/has/"):
                        cid = path[len("/p2p/has/") :]
                        self._send_json(200, {"cid": cid, "has": node_ref.store.has_block(cid)})
                        return

                    if path.startswith("/p2p/block/"):
                        cid = path[len("/p2p/block/") :]
                        blk = node_ref.store.get_raw_block(cid)
                        if blk is None:
                            self._send_json(404, {"error": f"Block {cid} not found"})
                            return
                        codec, kind, payload = blk
                        self._send_bytes(
                            200,
                            payload,
                            {"X-Block-Codec": codec, "X-Block-Kind": kind, "X-Block-Cid": cid},
                        )
                        return

                    if node_ref._extra_get and node_ref._extra_get(self, self.path):
                        return
                    self._send_json(404, {"error": f"Not found: {path}"})
                except Exception as exc:
                    self._send_json(500, {"error": str(exc)})

            def do_POST(self) -> None:
                path = self.path.split("?", 1)[0]
                length = int(self.headers.get("Content-Length", "0"))
                raw_body = self.rfile.read(length) if length > 0 else b""
                try:
                    if path == "/p2p/gossip":
                        msg = json.loads(raw_body.decode("utf-8"))
                        remote_id = str(msg["node_id"])
                        remote_url = str(msg["url"]).rstrip("/")
                        remote_vclock = dict(msg.get("vector_clock", {}))
                        remote_lamport = int(msg.get("lamport", 0))
                        if remote_id != node_ref.node_id and remote_url:
                            node_ref.store.register_peer(remote_id, remote_url, remote_vclock, status="active")
                        node_ref.store.tick_clock(remote_lamport=remote_lamport, remote_vclock=remote_vclock)
                        for p in msg.get("peers", []):
                            pid = str(p["peer_id"])
                            purl = str(p["url"]).rstrip("/")
                            if pid != node_ref.node_id and purl:
                                node_ref.store.register_peer(pid, purl, p.get("vector_clock", {}), status="active")
                        merged = node_ref.store.merge_crdt_pins(msg.get("pins", []))
                        lamport, vclock = node_ref.store.get_clocks()
                        self._send_json(
                            200,
                            {
                                "node_id": node_ref.node_id,
                                "url": node_ref.url,
                                "lamport": lamport,
                                "vector_clock": vclock,
                                "pins": node_ref.store.list_pins(include_tombstones=True),
                                "peers": node_ref.store.list_peers(),
                                "merged_pins": merged,
                            },
                        )
                        return

                    if path == "/p2p/push_block":
                        cid = self.headers.get("X-Block-Cid", "")
                        kind = self.headers.get("X-Block-Kind")
                        stored = node_ref.store.put_verified_block(cid, raw_body, kind=kind)
                        self._send_json(200, {"stored": stored, "bytes": len(raw_body)})
                        return

                    if node_ref._extra_post and node_ref._extra_post(self, self.path, raw_body):
                        return
                    self._send_json(404, {"error": f"Not found: {path}"})
                except CASIntegrityError as exc:
                    self._send_json(400, {"error": f"CAS integrity failure: {exc}"})
                except Exception as exc:
                    self._send_json(500, {"error": str(exc)})

        self._server = _ReuseThreadingHTTPServer((self.host, self.port), Handler)
        actual_port = self._server.server_address[1]
        self.port = actual_port
        self.url = f"http://{self.host}:{actual_port}"
        self._thread = threading.Thread(target=self._server.serve_forever, daemon=True)
        self._thread.start()
        return self.url

    def stop(self) -> None:
        if self._server is not None:
            self._server.shutdown()
            self._server.server_close()
            self._server = None
        if self._thread is not None:
            self._thread.join(timeout=2.0)
            self._thread = None

    def connect_peer(self, peer_url: str) -> Dict[str, Any]:
        """Connect to a seed peer via decentralized gossip (no central tracker)."""
        peer_url = peer_url.rstrip("/")
        status = _http_json(f"{peer_url}/p2p/status")
        pid = str(status["node_id"])
        if pid != self.node_id:
            self.store.register_peer(pid, peer_url, status.get("vector_clock", {}), status="active")
        return self._gossip_with_url(peer_url)

    def _gossip_with_url(self, peer_url: str) -> Dict[str, Any]:
        lamport, vclock = self.store.get_clocks()
        payload = {
            "node_id": self.node_id,
            "url": self.url,
            "lamport": lamport,
            "vector_clock": vclock,
            "pins": self.store.list_pins(include_tombstones=True),
            "peers": self.store.list_peers(),
        }
        reply = _http_json(f"{peer_url}/p2p/gossip", method="POST", body=payload)
        self.store.register_peer(
            str(reply["node_id"]),
            str(reply["url"]),
            reply.get("vector_clock", {}),
            status="active",
        )
        for p in reply.get("peers", []):
            if str(p["peer_id"]) != self.node_id:
                self.store.register_peer(
                    str(p["peer_id"]),
                    str(p["url"]),
                    p.get("vector_clock", {}),
                    status=str(p.get("status", "active")),
                )
        self.store.merge_crdt_pins(reply.get("pins", []))
        return reply

    def _active_peer_urls(self) -> List[str]:
        urls = []
        for p in self.store.list_peers():
            if p["peer_id"] != self.node_id and p["url"] != self.url:
                urls.append(p["url"])
        return urls

    def push_block_to_peer(self, peer_url: str, cid: str) -> bool:
        blk = self.store.get_raw_block(cid)
        if blk is None:
            raise KeyError(f"Local block {cid} missing")
        codec, kind, payload = blk
        _http_post_bytes(
            f"{peer_url.rstrip('/')}/p2p/push_block",
            payload,
            {"X-Block-Cid": cid, "X-Block-Kind": kind, "X-Block-Codec": codec},
        )
        return True

    def replicate_dag_to_peers(self, root_cid: str) -> Dict[str, Any]:
        """Traverse local Merkle-DAG reachable from root_cid and push all blocks to active peers."""
        visited: Set[str] = set()
        queue = deque([root_cid])
        dag_cids: List[str] = []
        while queue:
            cid = queue.popleft()
            if cid in visited:
                continue
            visited.add(cid)
            if not self.store.has_block(cid):
                continue
            dag_cids.append(cid)
            blk = self.store.get_raw_block(cid)
            if blk and blk[0] == "dag-json":
                node = MerkleNode.from_payload(blk[2], expected_cid=cid)
                for child in node.links:
                    if child not in visited:
                        queue.append(child)

        replicated_to: List[str] = []
        failed_peers: List[str] = []
        for peer in self.store.list_peers():
            if peer["peer_id"] == self.node_id:
                continue
            purl = peer["url"]
            try:
                for cid in dag_cids:
                    self.push_block_to_peer(purl, cid)
                self._gossip_with_url(purl)
                replicated_to.append(peer["peer_id"])
            except Exception:
                self.store.register_peer(peer["peer_id"], purl, peer["vector_clock"], status="unreachable")
                failed_peers.append(peer["peer_id"])
        self.store.append_event(
            "P2P_REPLICATE_DAG",
            root_cid,
            {"blocks": len(dag_cids), "replicated_to": replicated_to, "failed": failed_peers},
        )
        return {
            "root_cid": root_cid,
            "blocks_pushed": len(dag_cids),
            "replicated_to": replicated_to,
            "failed_peers": failed_peers,
        }

    def distribute_sharded_block(
        self,
        raw_bytes: bytes,
        chunk_size: int = 256,
        replicas_per_chunk: int = 2,
        original_codec: str = "dag-json",
    ) -> Dict[str, Any]:
        """
        Split a block into content-addressed chunks + ShardManifest and distribute
        fragments across connected peers (without requiring every peer to hold every chunk).
        """
        manifest, chunks = shard_payload(raw_bytes, chunk_size=chunk_size, original_codec=original_codec)
        manifest_cid = self.store.put_node(manifest)
        peers = [p for p in self.store.list_peers() if p["peer_id"] != self.node_id and p["status"] == "active"]
        if not peers:
            for cid, cbytes in chunks:
                self.store.put_verified_block(cid, cbytes, kind="raw_chunk")
            return {
                "manifest_cid": manifest_cid,
                "whole_cid": manifest.body["whole_cid"],
                "chunk_count": len(chunks),
                "placement": {c[0]: [self.node_id] for c in chunks},
            }

        placement: Dict[str, List[str]] = {}
        for idx, (chunk_cid, chunk_bytes) in enumerate(chunks):
            assigned: List[str] = []
            for offset in range(min(len(peers), max(1, replicas_per_chunk))):
                peer = peers[(idx + offset) % len(peers)]
                try:
                    _http_post_bytes(
                        f"{peer['url']}/p2p/push_block",
                        chunk_bytes,
                        {"X-Block-Cid": chunk_cid, "X-Block-Kind": "raw_chunk", "X-Block-Codec": "raw"},
                    )
                    assigned.append(peer["peer_id"])
                except Exception:
                    pass
            if not assigned:
                self.store.put_verified_block(chunk_cid, chunk_bytes, kind="raw_chunk")
                assigned.append(self.node_id)
            placement[chunk_cid] = assigned

        manifest_bytes = manifest.to_payload()
        for peer in peers:
            try:
                _http_post_bytes(
                    f"{peer['url']}/p2p/push_block",
                    manifest_bytes,
                    {"X-Block-Cid": manifest_cid, "X-Block-Kind": "shard_manifest", "X-Block-Codec": "dag-json"},
                )
            except Exception:
                pass

        return {
            "manifest_cid": manifest_cid,
            "whole_cid": manifest.body["whole_cid"],
            "chunk_count": len(chunks),
            "placement": placement,
        }

    def fetch_block_from_peers(self, cid: str) -> bytes:
        """Locate and verify a missing CID across surviving peers with automatic failover."""
        existing = self.store.get_raw_block(cid)
        if existing is not None:
            return existing[2]

        peers = [p for p in self.store.list_peers() if p["peer_id"] != self.node_id]
        errors: List[str] = []
        for peer in peers:
            purl = peer["url"]
            try:
                has_resp = _http_json(f"{purl}/p2p/has/{cid}", timeout=2.0)
                if not has_resp.get("has"):
                    continue
                raw_bytes, headers = _http_bytes(f"{purl}/p2p/block/{cid}", timeout=3.0)
                assert_cid(cid, raw_bytes)
                self.store.put_verified_block(cid, raw_bytes, kind=headers.get("x-block-kind"))
                self.store.register_peer(peer["peer_id"], purl, peer["vector_clock"], status="active")
                return raw_bytes
            except Exception as exc:
                errors.append(f"{peer['peer_id']}: {exc}")
                self.store.register_peer(peer["peer_id"], purl, peer["vector_clock"], status="unreachable")
        raise RuntimeError(f"Failed to retrieve verified block {cid} from any surviving peer ({errors})")

    def fetch_dag_from_peers(self, root_cid: str) -> Dict[str, Any]:
        """BFS-fetch an entire Merkle-DAG from surviving peers, verifying every node cryptographically."""
        queue = deque([root_cid])
        visited: Set[str] = set()
        fetched = 0
        while queue:
            cid = queue.popleft()
            if cid in visited:
                continue
            visited.add(cid)
            was_local = self.store.has_block(cid)
            payload = self.fetch_block_from_peers(cid)
            if not was_local:
                fetched += 1
            blk = self.store.get_raw_block(cid)
            if blk and blk[0] == "dag-json":
                node = MerkleNode.from_payload(payload, expected_cid=cid)
                for child in node.links:
                    if child not in visited:
                        queue.append(child)
        self.store.append_event(
            "P2P_FETCH_DAG",
            root_cid,
            {"total_dag_blocks": len(visited), "newly_fetched": fetched},
        )
        return {"root_cid": root_cid, "total_dag_blocks": len(visited), "newly_fetched": fetched}

    def reconstruct_sharded_payload(self, manifest_cid: str) -> bytes:
        """Fetch ShardManifest + fragments from surviving peers, reassemble and verify whole hash."""
        self.fetch_dag_from_peers(manifest_cid)
        manifest = self.store.get_node(manifest_cid)
        if manifest is None:
            raise KeyError(f"Manifest {manifest_cid} missing")
        chunk_lookup: Dict[str, bytes] = {}
        for chunk_cid in manifest.body["chunk_cids"]:
            chunk_lookup[chunk_cid] = self.fetch_block_from_peers(chunk_cid)
        reassembled = reassemble_shards(manifest, chunk_lookup)
        self.store.put_verified_block(manifest.body["whole_cid"], reassembled)
        return reassembled

    def sync_with_mesh(self) -> Dict[str, Any]:
        """Run decentralized anti-entropy: gossip clocks/pins, then pull missing Merkle-DAGs."""
        gossiped = 0
        unreachable: List[str] = []
        for peer in list(self.store.list_peers()):
            if peer["peer_id"] == self.node_id:
                continue
            try:
                self._gossip_with_url(peer["url"])
                gossiped += 1
            except Exception:
                self.store.register_peer(peer["peer_id"], peer["url"], peer["vector_clock"], status="unreachable")
                unreachable.append(peer["peer_id"])

        pulled_roots: List[Dict[str, Any]] = []
        failed_roots: List[Dict[str, str]] = []
        for pin in self.store.list_pins():
            try:
                res = self.fetch_dag_from_peers(pin["cid"])
                pulled_roots.append(res)
            except Exception as exc:
                failed_roots.append({"cid": pin["cid"], "error": str(exc)})

        return {
            "node_id": self.node_id,
            "gossiped_peers": gossiped,
            "unreachable_peers": unreachable,
            "synced_roots": pulled_roots,
            "failed_roots": failed_roots,
        }
''',

    "fractal_cas_mesh/presets.py": r'''from __future__ import annotations

from typing import Any, Dict, List


def get_builtin_universes() -> List[Dict[str, Any]]:
    return [
        {
            "name": "mandelbrot-semantic-atlas",
            "version": 1,
            "axioms": [
                "domain(spatial, C_plane)",
                "metric(spatial, euclidean)",
                "domain(knowledge, unit_hypersphere_8d)",
                "entity(sensor_eo)",
                "entity(sensor_sar)",
                "capabilities(sensor_eo, optical)",
                "capabilities(sensor_sar, all_weather)",
                "obligatory(verify_cid)",
                "permitted(synthesize_on_demand)",
                "forbidden(store_raw_bitmap_bloat)",
            ],
            "invariants": {
                "required_derived_predicates": ["fusion_ready", "governed_node"],
                "symbolic": [
                    {
                        "name": "euclidean_rotation_norm",
                        "variables": ["x", "y", "theta"],
                        "invariant_expr": "x**2 + y**2",
                        "transform_map": {
                            "x": "cos(theta)*x - sin(theta)*y",
                            "y": "sin(theta)*x + cos(theta)*y",
                        },
                    }
                ],
            },
            "generative_principles": [
                {
                    "name": "mandelbrot_escape_kernel",
                    "type": "complex_dynamical",
                    "family": "mandelbrot",
                    "power": 2,
                    "escape_radius": 2.0,
                },
                {
                    "name": "geoint_semantic_manifold",
                    "type": "semantic_recursion",
                    "dim": 8,
                    "branch_factor": 3,
                    "contraction_alpha": 0.6180339887,
                    "relation_type": "refines_scale",
                    "labels": ["electro_optical", "synthetic_aperture", "epistemic_fusion"],
                    "seed_vector": [1.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0],
                },
            ],
            "inference_rules": [
                {
                    "name": "derive_fusion_ready",
                    "head": "fusion_ready(?A, ?B)",
                    "body": [
                        "capabilities(?A, optical)",
                        "capabilities(?B, all_weather)",
                        "not forbidden(?A)",
                    ],
                },
                {
                    "name": "derive_governed_node",
                    "head": "governed_node(?E)",
                    "body": [
                        "entity(?E)",
                        "obligatory(verify_cid)",
                        "not forbidden(?E)",
                    ],
                },
            ],
        },
        {
            "name": "sierpinski-contractive-ifs",
            "version": 1,
            "axioms": [
                "domain(geometry, R2)",
                "metric(geometry, banach_contraction)",
                "obligatory(preserve_self_similarity)",
                "seed_state(sierpinski_gasket)",
            ],
            "invariants": {
                "required_derived_predicates": ["attractor_unique"],
                "symbolic": [
                    {
                        "name": "scaling_ratio_identity",
                        "variables": ["r"],
                        "invariant_expr": "3 * (r**2) - Rational(3, 4)",
                        "transform_map": {"r": "r"},
                        "assumptions": ["r - Rational(1, 2)"],
                    }
                ],
            },
            "generative_principles": [
                {
                    "name": "sierpinski_three_maps",
                    "type": "ifs_attractor",
                    "operators": [
                        {"matrix": [[0.5, 0.0], [0.0, 0.5]], "offset": [0.0, 0.0], "p": 0.3333333333},
                        {"matrix": [[0.5, 0.0], [0.0, 0.5]], "offset": [0.5, 0.0], "p": 0.3333333333},
                        {"matrix": [[0.5, 0.0], [0.0, 0.5]], "offset": [0.25, 0.4330127019], "p": 0.3333333334},
                    ],
                }
            ],
            "inference_rules": [
                {
                    "name": "banach_attractor_existence",
                    "head": "attractor_unique(?S)",
                    "body": [
                        "seed_state(?S)",
                        "metric(geometry, banach_contraction)",
                    ],
                }
            ],
        },
        {
            "name": "barnsley-botanical-ifs",
            "version": 1,
            "axioms": [
                "domain(botany, R2)",
                "seed_state(barnsley_fern)",
                "obligatory(contractive_bound)",
            ],
            "invariants": {
                "required_derived_predicates": ["attractor_unique"],
                "symbolic": [],
            },
            "generative_principles": [
                {
                    "name": "barnsley_four_maps",
                    "type": "ifs_attractor",
                    "operators": [
                        {"matrix": [[0.0, 0.0], [0.0, 0.16]], "offset": [0.0, 0.0], "p": 0.01},
                        {"matrix": [[0.85, 0.04], [-0.04, 0.85]], "offset": [0.0, 1.60], "p": 0.85},
                        {"matrix": [[0.20, -0.26], [0.23, 0.22]], "offset": [0.0, 1.60], "p": 0.07},
                        {"matrix": [[-0.15, 0.28], [0.26, 0.24]], "offset": [0.0, 0.44], "p": 0.07},
                    ],
                }
            ],
            "inference_rules": [
                {
                    "name": "fern_attractor_theorem",
                    "head": "attractor_unique(?S)",
                    "body": ["seed_state(?S)", "obligatory(contractive_bound)"],
                }
            ],
        },
    ]
''',

    "fractal_cas_mesh/server.py": r'''from __future__ import annotations

import json
import mimetypes
from collections import deque
from http.server import BaseHTTPRequestHandler
from pathlib import Path
from typing import Any, Dict, List, Optional, Set

from .cas import MerkleNode, canonical_decode
from .ontology import InferenceEngine, commit_verified_universe, evolve_universe
from .p2p import P2PNode
from .pipeline import run_bounded_pipeline
from .presets import get_builtin_universes
from .storage import LocalCASStore
from .synthesis import (
    probe_coordinate,
    search_semantic_coordinate_space,
    synthesize_spatial_tile,
    unfold_semantic_subtree,
)

STATIC_DIR = Path(__file__).resolve().parent / "static"


def _json_reply(handler: BaseHTTPRequestHandler, code: int, obj: Any) -> None:
    raw = json.dumps(obj, ensure_ascii=False).encode("utf-8")
    handler.send_response(code)
    handler.send_header("Content-Type", "application/json; charset=utf-8")
    handler.send_header("Content-Length", str(len(raw)))
    handler.end_headers()
    handler.wfile.write(raw)


def _inspect_dag(store: LocalCASStore, root_cid: str) -> Dict[str, Any]:
    queue = deque([root_cid])
    visited: Set[str] = set()
    nodes: List[Dict[str, Any]] = []
    edges: List[Dict[str, str]] = []
    while queue:
        cid = queue.popleft()
        if cid in visited:
            continue
        visited.add(cid)
        blk = store.get_raw_block(cid)
        if blk is None:
            nodes.append({"cid": cid, "kind": "missing", "size_bytes": 0})
            continue
        codec, kind, payload = blk
        entry: Dict[str, Any] = {
            "cid": cid,
            "codec": codec,
            "kind": kind,
            "size_bytes": len(payload),
        }
        if codec == "dag-json":
            doc = canonical_decode(payload)
            if isinstance(doc, dict) and "kind" in doc and "body" in doc:
                mnode = MerkleNode.from_payload(payload, expected_cid=cid)
                entry["body"] = mnode.body
                entry["links"] = list(mnode.links)
                for child in mnode.links:
                    edges.append({"parent": cid, "child": child})
                    if child not in visited:
                        queue.append(child)
            else:
                entry["body"] = doc
        nodes.append(entry)
    return {
        "root_cid": root_cid,
        "node_count": len(nodes),
        "total_bytes": sum(n["size_bytes"] for n in nodes),
        "nodes": nodes,
        "edges": edges,
    }


def create_fullstack_node(
    db_path: str | Path,
    host: str = "127.0.0.1",
    port: int = 0,
    node_id: Optional[str] = None,
    seed_presets: bool = False,
) -> P2PNode:
    store = LocalCASStore(db_path, node_id=node_id)
    if seed_presets and not store.list_pins():
        for u in get_builtin_universes():
            commit_verified_universe(store, u)

    def handle_get(handler: BaseHTTPRequestHandler, full_path: str) -> bool:
        path = full_path.split("?", 1)[0]
        if path == "/" or path == "/index.html":
            file_path = STATIC_DIR / "index.html"
            if file_path.exists():
                raw = file_path.read_bytes()
                handler.send_response(200)
                handler.send_header("Content-Type", "text/html; charset=utf-8")
                handler.send_header("Content-Length", str(len(raw)))
                handler.end_headers()
                handler.wfile.write(raw)
                return True

        if path.startswith("/static/"):
            rel = path[len("/static/") :]
            target = (STATIC_DIR / rel).resolve()
            if target.is_file() and STATIC_DIR.resolve() in target.parents:
                raw = target.read_bytes()
                ctype, _ = mimetypes.guess_type(str(target))
                handler.send_response(200)
                handler.send_header("Content-Type", ctype or "application/octet-stream")
                handler.send_header("Content-Length", str(len(raw)))
                handler.end_headers()
                handler.wfile.write(raw)
                return True

        if path == "/api/universes":
            pins = store.list_pins()
            out = []
            for p in pins:
                unode = store.get_node(p["cid"]) if store.has_block(p["cid"]) else None
                if unode and unode.kind == "universe_root":
                    proof = store.get_node(unode.body["proof_cid"])
                    out.append(
                        {
                            "pin_key": p["pin_key"],
                            "cid": p["cid"],
                            "name": unode.body["name"],
                            "version": unode.body.get("version", 1),
                            "generator_cids": unode.body.get("generator_cids", []),
                            "derived_count": len(proof.body["derived_facts"]) if proof else 0,
                            "origin_node": p["origin_node"],
                            "lamport": p["lamport"],
                        }
                    )
            _json_reply(handler, 200, {"node_id": store.node_id, "universes": out})
            return True

        if path == "/api/presets":
            _json_reply(handler, 200, {"presets": get_builtin_universes()})
            return True

        if path.startswith("/api/dag/"):
            cid = path[len("/api/dag/") :]
            _json_reply(handler, 200, _inspect_dag(store, cid))
            return True

        if path == "/api/p2p/mesh":
            st = store.stats()
            st["url"] = node.url
            st["peers"] = store.list_peers()
            st["events"] = store.list_events(limit=25)
            _json_reply(handler, 200, st)
            return True

        return False

    def handle_post(handler: BaseHTTPRequestHandler, full_path: str, raw_body: bytes) -> bool:
        path = full_path.split("?", 1)[0]
        try:
            body = json.loads(raw_body.decode("utf-8")) if raw_body else {}
        except Exception as exc:
            _json_reply(handler, 400, {"error": f"Invalid JSON body: {exc}"})
            return True

        try:
            if path == "/api/universes/verify":
                report = InferenceEngine().verify_universe(body)
                _json_reply(handler, 200, report.to_dict())
                return True

            if path == "/api/universes":
                pin_key = body.pop("pin_key", None)
                root_cid, report = commit_verified_universe(store, body, pin_key=pin_key)
                _json_reply(
                    handler,
                    201,
                    {"root_cid": root_cid, "report": report.to_dict()},
                )
                return True

            if path == "/api/universes/seed":
                seeded = []
                for u in get_builtin_universes():
                    rcid, _ = commit_verified_universe(store, u)
                    seeded.append({"name": u["name"], "root_cid": rcid})
                _json_reply(handler, 201, {"seeded": seeded})
                return True

            if path.startswith("/api/universes/") and path.endswith("/evolve"):
                cid = path[len("/api/universes/") : -len("/evolve")]
                new_cid, report = evolve_universe(
                    store,
                    cid,
                    additional_axioms=body.get("additional_axioms"),
                    additional_rules=body.get("additional_rules"),
                )
                _json_reply(handler, 201, {"root_cid": new_cid, "report": report.to_dict()})
                return True

            if path == "/api/synthesize/tile":
                res = synthesize_spatial_tile(
                    store,
                    cid=str(body["cid"]),
                    cx=body.get("cx", "0.0"),
                    cy=body.get("cy", "0.0"),
                    zoom=body.get("zoom", "1.0"),
                    width=int(body.get("width", 128)),
                    height=int(body.get("height", 128)),
                    max_iter=int(body.get("max_iter", 200)),
                )
                if not body.get("include_field", False):
                    res.pop("field", None)
                _json_reply(handler, 200, res)
                return True

            if path == "/api/synthesize/probe":
                res = probe_coordinate(
                    store,
                    cid=str(body["cid"]),
                    x_str=str(body.get("x", "0.0")),
                    y_str=str(body.get("y", "0.0")),
                    max_iter=int(body.get("max_iter", 400)),
                )
                _json_reply(handler, 200, res)
                return True

            if path == "/api/synthesize/semantic":
                res = unfold_semantic_subtree(
                    store,
                    cid=str(body["cid"]),
                    start_path=str(body.get("start_path", "")),
                    rel_depth=int(body.get("rel_depth", 2)),
                )
                _json_reply(handler, 200, res)
                return True

            if path == "/api/synthesize/semantic_search":
                res = search_semantic_coordinate_space(
                    store,
                    cid=str(body["cid"]),
                    query_vector=body["query_vector"],
                    max_depth=int(body.get("max_depth", 6)),
                    beam_width=int(body.get("beam_width", 4)),
                )
                _json_reply(handler, 200, res)
                return True

            if path == "/api/pipeline/run":
                spec = dict(body["spec"])
                universe_cid = body.get("universe_cid") or spec.get("universe_cid")
                count = int(body.get("stream_count", 250))
                if count < 1 or count > 100000:
                    raise ValueError("stream_count must be in [1, 100000]")

                def _coord_gen():
                    for i in range(count):
                        t = (i % 50) / 50.0
                        yield {
                            "seq": i,
                            "x": -0.75 + 0.35 * (t - 0.5),
                            "y": 0.1 + 0.35 * (t - 0.5),
                            "zoom": 10 if i % 3 != 0 else 5000,
                            "path": f"{i % 3}.{(i // 3) % 3}",
                        }

                res = run_bounded_pipeline(
                    store,
                    spec=spec,
                    source=_coord_gen(),
                    universe_cid=universe_cid,
                    sample_window=int(body.get("sample_window", 5)),
                )
                _json_reply(handler, 200, res)
                return True

            if path == "/api/p2p/connect":
                peer_url = str(body["peer_url"])
                res = node.connect_peer(peer_url)
                _json_reply(handler, 200, res)
                return True

            if path == "/api/p2p/sync":
                res = node.sync_with_mesh()
                _json_reply(handler, 200, res)
                return True

            if path == "/api/p2p/replicate":
                root_cid = str(body["root_cid"])
                res = node.replicate_dag_to_peers(root_cid)
                _json_reply(handler, 200, res)
                return True
        except ValueError as exc:
            _json_reply(handler, 400, {"error": str(exc)})
            return True
        except KeyError as exc:
            _json_reply(handler, 404, {"error": str(exc)})
            return True
        except Exception as exc:
            _json_reply(handler, 500, {"error": str(exc)})
            return True

        return False

    node = P2PNode(
        store=store,
        host=host,
        port=port,
        extra_get_handler=handle_get,
        extra_post_handler=handle_post,
    )
    return node
''',

    "fractal_cas_mesh/cli.py": r'''from __future__ import annotations

import argparse
import json
import signal
import sys
import time
from pathlib import Path

from .ontology import commit_verified_universe, evolve_universe
from .pipeline import run_bounded_pipeline
from .presets import get_builtin_universes
from .server import create_fullstack_node
from .storage import LocalCASStore
from .synthesis import (
    search_semantic_coordinate_space,
    synthesize_spatial_tile,
    unfold_semantic_subtree,
)


def cmd_init(args: argparse.Namespace) -> int:
    store = LocalCASStore(args.db, node_id=args.node_id)
    if args.seed:
        roots = []
        for u in get_builtin_universes():
            cid, rep = commit_verified_universe(store, u)
            roots.append({"name": u["name"], "root_cid": cid, "derived": len(rep.derived_facts)})
        print(json.dumps({"initialized": args.db, "node_id": store.node_id, "seeded": roots}, indent=2))
    else:
        print(json.dumps(store.stats(), indent=2))
    store.close()
    return 0


def cmd_commit(args: argparse.Namespace) -> int:
    data = json.loads(Path(args.file).read_text(encoding="utf-8"))
    store = LocalCASStore(args.db)
    cid, report = commit_verified_universe(store, data)
    print(json.dumps({"root_cid": cid, "report": report.to_dict()}, indent=2))
    store.close()
    return 0


def cmd_evolve(args: argparse.Namespace) -> int:
    store = LocalCASStore(args.db)
    new_cid, report = evolve_universe(store, args.cid)
    print(json.dumps({"evolved_root_cid": new_cid, "report": report.to_dict()}, indent=2))
    store.close()
    return 0


def cmd_synthesize(args: argparse.Namespace) -> int:
    store = LocalCASStore(args.db)
    res = synthesize_spatial_tile(
        store,
        cid=args.cid,
        cx=args.cx,
        cy=args.cy,
        zoom=args.zoom,
        width=args.size,
        height=args.size,
        max_iter=args.max_iter,
    )
    if args.out_png:
        import base64
        Path(args.out_png).write_bytes(base64.b64decode(res["png_base64"]))
    res.pop("png_base64", None)
    res.pop("field", None)
    print(json.dumps(res, indent=2))
    store.close()
    return 0


def cmd_semantic(args: argparse.Namespace) -> int:
    store = LocalCASStore(args.db)
    if args.query_vector:
        vec = json.loads(args.query_vector)
        res = search_semantic_coordinate_space(store, args.cid, vec, max_depth=args.depth)
    else:
        res = unfold_semantic_subtree(store, args.cid, start_path=args.path, rel_depth=args.depth)
    print(json.dumps(res, indent=2))
    store.close()
    return 0


def cmd_pipeline(args: argparse.Namespace) -> int:
    store = LocalCASStore(args.db)
    spec = json.loads(Path(args.spec).read_text(encoding="utf-8"))
    count = int(args.count)

    def _stream():
        for i in range(count):
            t = (i % 50) / 50.0
            yield {
                "seq": i,
                "x": -0.75 + 0.35 * (t - 0.5),
                "y": 0.1 + 0.35 * (t - 0.5),
                "zoom": 1500 if (i % 4 == 0) else (0 if i % 10 == 9 else 10),
                "path": f"{i % 3}.{(i // 3) % 3}",
            }

    res = run_bounded_pipeline(store, spec=spec, source=_stream(), universe_cid=args.cid)
    print(json.dumps(res, indent=2))
    store.close()
    return 0


def cmd_serve(args: argparse.Namespace) -> int:
    node = create_fullstack_node(
        db_path=args.db,
        host=args.host,
        port=args.port,
        node_id=args.node_id,
        seed_presets=args.seed,
    )
    url = node.start()
    for peer in args.peers:
        node.connect_peer(peer)
    if args.peers:
        node.sync_with_mesh()
    print(json.dumps({"listening": url, "node_id": node.node_id, "peers": node.store.list_peers()}, indent=2), flush=True)

    stop_flag = False

    def _sig(_signum, _frame):
        nonlocal stop_flag
        stop_flag = True

    signal.signal(signal.SIGINT, _sig)
    signal.signal(signal.SIGTERM, _sig)
    while not stop_flag:
        time.sleep(0.3)
    node.stop()
    node.store.close()
    return 0


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="aethercas", description="Local-First Procedural & Self-Similar P2P CAS Mesh")
    sub = p.add_subparsers(dest="command", required=True)

    p_init = sub.add_parser("init")
    p_init.add_argument("--db", default="./node.db")
    p_init.add_argument("--node-id", default=None)
    p_init.add_argument("--seed", action="store_true")
    p_init.set_defaults(func=cmd_init)

    p_commit = sub.add_parser("commit")
    p_commit.add_argument("--db", default="./node.db")
    p_commit.add_argument("--file", required=True)
    p_commit.set_defaults(func=cmd_commit)

    p_evolve = sub.add_parser("evolve")
    p_evolve.add_argument("--db", default="./node.db")
    p_evolve.add_argument("--cid", required=True)
    p_evolve.set_defaults(func=cmd_evolve)

    p_synth = sub.add_parser("synthesize")
    p_synth.add_argument("--db", default="./node.db")
    p_synth.add_argument("--cid", required=True)
    p_synth.add_argument("--cx", default="-0.7436438870371587")
    p_synth.add_argument("--cy", default="0.13182590420531197")
    p_synth.add_argument("--zoom", default="1.5")
    p_synth.add_argument("--size", type=int, default=128)
    p_synth.add_argument("--max-iter", type=int, default=200)
    p_synth.add_argument("--out-png", default=None)
    p_synth.set_defaults(func=cmd_synthesize)

    p_sem = sub.add_parser("semantic")
    p_sem.add_argument("--db", default="./node.db")
    p_sem.add_argument("--cid", required=True)
    p_sem.add_argument("--path", default="")
    p_sem.add_argument("--depth", type=int, default=2)
    p_sem.add_argument("--query-vector", default=None)
    p_sem.set_defaults(func=cmd_semantic)

    p_pipe = sub.add_parser("pipeline")
    p_pipe.add_argument("--db", default="./node.db")
    p_pipe.add_argument("--spec", required=True)
    p_pipe.add_argument("--cid", default=None)
    p_pipe.add_argument("--count", type=int, default=1000)
    p_pipe.set_defaults(func=cmd_pipeline)

    p_serve = sub.add_parser("serve")
    p_serve.add_argument("--db", default="./node.db")
    p_serve.add_argument("--host", default="127.0.0.1")
    p_serve.add_argument("--port", type=int, default=8080)
    p_serve.add_argument("--node-id", default=None)
    p_serve.add_argument("--seed", action="store_true")
    p_serve.add_argument("--peer", dest="peers", action="append", default=[])
    p_serve.set_defaults(func=cmd_serve)

    return p


def main() -> int:
    parser = build_parser()
    args = parser.parse_args()
    return int(args.func(args))


if __name__ == "__main__":
    sys.exit(main())
''',

    "fractal_cas_mesh/static/index.html": r'''<!DOCTYPE html>
<html lang="ru">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>AetherCAS — Local-First Procedural & Self-Similar P2P Mesh</title>
  <link rel="stylesheet" href="/static/style.css" />
</head>
<body>
  <header class="topbar">
    <div class="brand">
      <span class="dot"></span>
      <strong>AetherCAS</strong>
      <span class="subtitle">Local-First Merkle-DAG · Procedural Synthesis · Formal Inference</span>
    </div>
    <div class="node-pill" id="node-badge">Connecting...</div>
  </header>

  <nav class="tabs">
    <button class="tab active" data-tab="spatial">1. Координатный синтез</button>
    <button class="tab" data-tab="ontology">2. Аксиомы / Инварианты / Вывод</button>
    <button class="tab" data-tab="semantic">3. Самоподобные знания</button>
    <button class="tab" data-tab="pipeline">4. Декларативный конвейер</button>
    <button class="tab" data-tab="mesh">5. P2P Mesh & Merkle-DAG</button>
  </nav>

  <main class="container">
    <!-- TAB 1: SPATIAL FRACTAL SYNTHESIS -->
    <section id="tab-spatial" class="panel active">
      <div class="grid-two">
        <div class="card">
          <h2>Безразмерный координатный синтез</h2>
          <label>Вселенная / Генератор (CID)</label>
          <select id="spatial-universe"></select>

          <div class="row-3">
            <div><label>Center X</label><input id="coord-cx" value="-0.7436438870371587" /></div>
            <div><label>Center Y</label><input id="coord-cy" value="0.13182590420531197" /></div>
            <div><label>Zoom</label><input id="coord-zoom" value="1.5" /></div>
          </div>

          <div class="row-2">
            <div><label>Max Iter</label><input id="coord-iter" type="number" value="220" /></div>
            <div><label>Resolution</label>
              <select id="coord-res">
                <option value="128">128 x 128</option>
                <option value="256" selected>256 x 256</option>
                <option value="384">384 x 384</option>
              </select>
            </div>
          </div>

          <div class="btn-row">
            <button id="btn-synth" class="primary">Синтезировать (on-the-fly)</button>
            <button id="btn-zoom-in">Zoom x5</button>
            <button id="btn-deep-zoom">Deep Zoom 1e13 (mpmath)</button>
            <button id="btn-reset-coord">Reset</button>
          </div>

          <div id="synth-telemetry" class="telemetry-box"></div>
        </div>

        <div class="card canvas-card">
          <div class="canvas-header">
            <span>Клик по полю: центрирование и zoom x4 без хранения пикселей на диске</span>
            <span id="precision-badge" class="badge">ready</span>
          </div>
          <canvas id="fractal-canvas" width="256" height="256"></canvas>
        </div>
      </div>
    </section>

    <!-- TAB 2: 4-PILLAR ONTOLOGY & INFERENCE -->
    <section id="tab-ontology" class="panel">
      <div class="grid-two">
        <div class="card">
          <h2>4 Столпа: Аксиомы → Инварианты → Генерация → Логика вывода</h2>
          <div class="btn-row">
            <button id="btn-load-valid-preset">Загрузить корректный шаблон</button>
            <button id="btn-load-bad-preset">Тест противоречия (должен отклонить)</button>
          </div>
          <textarea id="universe-json" rows="20" spellcheck="false"></textarea>
          <div class="btn-row">
            <button id="btn-verify-universe">Проверить непротиворечивость</button>
            <button id="btn-commit-universe" class="primary">Зафиксировать в CAS Merkle-DAG</button>
            <button id="btn-evolve-universe">Автономная эволюция (Evolve)</button>
          </div>
        </div>
        <div class="card">
          <h2>Доказательство, SymPy-инварианты и цепь вывода</h2>
          <pre id="ontology-output" class="code-out">Ожидание проверки...</pre>
        </div>
      </div>
    </section>

    <!-- TAB 3: SELF-SIMILAR SEMANTIC GRAPH -->
    <section id="tab-semantic" class="panel">
      <div class="grid-two">
        <div class="card">
          <h2>Самоподобный граф знаний и векторное пространство</h2>
          <label>Вселенная</label>
          <select id="semantic-universe"></select>
          <div class="row-2">
            <div><label>Путь масштаба (напр. пусто, 0, 0.2.1)</label><input id="sem-path" value="" /></div>
            <div><label>Глубина развёртки (0–4)</label><input id="sem-depth" type="number" min="0" max="4" value="2" /></div>
          </div>
          <div class="btn-row">
            <button id="btn-unfold-sem" class="primary">Развернуть по координатам</button>
          </div>
          <hr />
          <h3>Координатный векторный поиск (Beam Search без индекса на диске)</h3>
          <label>Целевой 8D-вектор (JSON)</label>
          <input id="sem-qvec" value="[0.4, 0.5, -0.3, 0.2, 0.1, 0.4, -0.2, 0.45]" />
          <div class="btn-row">
            <button id="btn-search-sem">Найти в виртуальном пространстве</button>
          </div>
          <pre id="sem-output" class="code-out"></pre>
        </div>
        <div class="card canvas-card">
          <div class="canvas-header">
            <span>Проекция самоподобных узлов (0 дополнительных байт в БД)</span>
            <span id="sem-cap-badge" class="badge">-</span>
          </div>
          <canvas id="semantic-canvas" width="420" height="420"></canvas>
        </div>
      </div>
    </section>

    <!-- TAB 4: DECLARATIVE STREAMING PIPELINE -->
    <section id="tab-pipeline" class="panel">
      <div class="grid-two">
        <div class="card">
          <h2>Декларативный потоковый конвейер (O(1) память)</h2>
          <label>Количество потоковых фреймов</label>
          <input id="pipe-count" type="number" value="1000" min="1" max="50000" />
          <label>Декларативная спецификация (JSON)</label>
          <textarea id="pipeline-json" rows="16" spellcheck="false"></textarea>
          <div class="btn-row">
            <button id="btn-run-pipe" class="primary">Запустить потоковый конвейер</button>
          </div>
        </div>
        <div class="card">
          <h2>Маршрутизация каналов и хэш потока</h2>
          <pre id="pipeline-output" class="code-out">Нажмите «Запустить потоковый конвейер»...</pre>
        </div>
      </div>
    </section>

    <!-- TAB 5: P2P MESH & MERKLE-DAG -->
    <section id="tab-mesh" class="panel">
      <div class="grid-two">
        <div class="card">
          <h2>P2P Mesh & Local-First CRDT</h2>
          <div class="row-2">
            <div><label>URL удалённого узла (Peer)</label><input id="peer-url" placeholder="http://127.0.0.1:8082" /></div>
            <div style="display:flex;align-items:flex-end;gap:8px;">
              <button id="btn-connect-peer">Подключить</button>
              <button id="btn-sync-mesh" class="primary">Синхронизация (Gossip + Pull)</button>
            </div>
          </div>
          <pre id="mesh-output" class="code-out"></pre>
        </div>
        <div class="card">
          <h2>Инспектор Merkle-DAG</h2>
          <div class="row-2">
            <select id="dag-root-select"></select>
            <button id="btn-inspect-dag">Разобрать Merkle-DAG</button>
          </div>
          <pre id="dag-output" class="code-out"></pre>
        </div>
      </div>
    </section>
  </main>

  <script src="/static/app.js"></script>
</body>
</html>
''',

    "fractal_cas_mesh/static/style.css": r'''* { box-sizing: border-box; }
body {
  margin: 0; font-family: ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace;
  background: #0b101b; color: #e2e8f0;
}
.topbar {
  display: flex; justify-content: space-between; align-items: center;
  padding: 12px 20px; background: #111827; border-bottom: 1px solid #1f2937;
}
.brand { display: flex; align-items: center; gap: 10px; font-size: 15px; }
.dot { width: 10px; height: 10px; border-radius: 50%; background: #10b981; box-shadow: 0 0 8px #10b981; }
.subtitle { color: #94a3b8; font-size: 12px; }
.node-pill {
  background: #1e293b; border: 1px solid #334155; border-radius: 6px;
  padding: 5px 10px; font-size: 12px; color: #38bdf8;
}
.tabs {
  display: flex; flex-wrap: wrap; gap: 6px; padding: 10px 20px;
  background: #0f172a; border-bottom: 1px solid #1f2937;
}
.tab {
  background: #1e293b; color: #cbd5e1; border: 1px solid #334155;
  padding: 8px 14px; border-radius: 6px; cursor: pointer; font-family: inherit; font-size: 12px;
}
.tab.active { background: #2563eb; color: #fff; border-color: #3b82f6; }
.container { padding: 18px 20px; max-width: 1400px; margin: 0 auto; }
.panel { display: none; }
.panel.active { display: block; }
.grid-two { display: grid; grid-template-columns: 1fr 1fr; gap: 16px; }
@media (max-width: 960px) { .grid-two { grid-template-columns: 1fr; } }
.card {
  background: #111827; border: 1px solid #1f2937; border-radius: 8px;
  padding: 16px; display: flex; flex-direction: column; gap: 10px;
}
h2 { margin: 0 0 6px; font-size: 14px; color: #93c5fd; }
h3 { margin: 6px 0 4px; font-size: 13px; color: #a5b4fc; }
label { display: block; font-size: 11px; color: #94a3b8; margin-bottom: 4px; }
input, select, textarea {
  width: 100%; background: #0b101b; color: #e2e8f0; border: 1px solid #334155;
  border-radius: 5px; padding: 7px 9px; font-family: inherit; font-size: 12px;
}
.row-2 { display: grid; grid-template-columns: 1fr 1fr; gap: 10px; }
.row-3 { display: grid; grid-template-columns: 1fr 1fr 1fr; gap: 10px; }
.btn-row { display: flex; flex-wrap: wrap; gap: 8px; margin-top: 4px; }
button {
  background: #1e293b; color: #e2e8f0; border: 1px solid #334155;
  padding: 7px 12px; border-radius: 5px; cursor: pointer; font-family: inherit; font-size: 12px;
}
button:hover { background: #334155; }
button.primary { background: #2563eb; border-color: #3b82f6; color: #fff; }
button.primary:hover { background: #1d4ed8; }
.canvas-card { align-items: center; }
.canvas-header {
  width: 100%; display: flex; justify-content: space-between; align-items: center;
  font-size: 11px; color: #94a3b8;
}
.badge {
  background: #0f172a; border: 1px solid #334155; border-radius: 4px;
  padding: 3px 8px; color: #34d399; font-size: 11px;
}
canvas {
  background: #050811; border: 1px solid #334155; border-radius: 6px;
  max-width: 100%; cursor: crosshair; image-rendering: pixelated;
}
.telemetry-box, .code-out {
  background: #0b101b; border: 1px solid #1e293b; border-radius: 6px;
  padding: 10px; font-size: 11.5px; overflow: auto; max-height: 430px;
  white-space: pre-wrap; word-break: break-word; line-height: 1.45;
}
hr { border: 0; border-top: 1px solid #1f2937; margin: 6px 0; }
''',

    "fractal_cas_mesh/static/app.js": r'''async function api(url, method = "GET", body = null) {
  const opts = { method, headers: {} };
  if (body !== null) {
    opts.headers["Content-Type"] = "application/json";
    opts.body = JSON.stringify(body);
  }
  const res = await fetch(url, opts);
  const data = await res.json();
  if (!res.ok) throw new Error(data.error || `HTTP ${res.status}`);
  return data;
}

let currentUniverses = [];
let presetsCache = [];

function setupTabs() {
  document.querySelectorAll(".tab").forEach((btn) => {
    btn.addEventListener("click", () => {
      document.querySelectorAll(".tab").forEach((b) => b.classList.remove("active"));
      document.querySelectorAll(".panel").forEach((p) => p.classList.remove("active"));
      btn.classList.add("active");
      document.getElementById(`tab-${btn.dataset.tab}`).classList.add("active");
    });
  });
}

async function refreshState() {
  const [uData, meshData, pData] = await Promise.all([
    api("/api/universes"),
    api("/api/p2p/mesh"),
    api("/api/presets"),
  ]);
  currentUniverses = uData.universes || [];
  presetsCache = pData.presets || [];
  document.getElementById("node-badge").textContent =
    `${meshData.node_id} | CAS: ${meshData.block_count} blk (${meshData.cas_total_bytes} B) | Lamport: ${meshData.lamport}`;

  const selects = ["spatial-universe", "semantic-universe", "dag-root-select"];
  selects.forEach((id) => {
    const el = document.getElementById(id);
    const prev = el.value;
    el.innerHTML = "";
    currentUniverses.forEach((u) => {
      const opt = document.createElement("option");
      opt.value = u.cid;
      opt.textContent = `${u.name} v${u.version} (${u.cid.slice(0, 26)}...)`;
      el.appendChild(opt);
    });
    if (prev && [...el.options].some((o) => o.value === prev)) el.value = prev;
  });

  document.getElementById("mesh-output").textContent = JSON.stringify(meshData, null, 2);
}

async function renderSpatialTile() {
  const cid = document.getElementById("spatial-universe").value;
  if (!cid) return;
  const cx = document.getElementById("coord-cx").value.trim();
  const cy = document.getElementById("coord-cy").value.trim();
  const zoom = document.getElementById("coord-zoom").value.trim();
  const maxIter = parseInt(document.getElementById("coord-iter").value || "220", 10);
  const size = parseInt(document.getElementById("coord-res").value || "256", 10);

  document.getElementById("precision-badge").textContent = "synthesizing...";
  const res = await api("/api/synthesize/tile", "POST", {
    cid, cx, cy, zoom, width: size, height: size, max_iter: maxIter,
  });
  document.getElementById("precision-badge").textContent = res.precision_mode;

  const canvas = document.getElementById("fractal-canvas");
  canvas.width = size;
  canvas.height = size;
  const ctx = canvas.getContext("2d");
  const img = new Image();
  img.onload = () => ctx.drawImage(img, 0, 0);
  img.src = `data:image/png;base64,${res.png_base64}`;

  const t = res.compression_telemetry;
  document.getElementById("synth-telemetry").textContent =
    `Generator CID: ${res.generator_cid}\n` +
    `Precision Mode: ${res.precision_mode}\n` +
    `Tile SHA-256: ${res.tile_sha256}\n` +
    `Stored Rule Bytes: ${t.stored_rule_bytes} B\n` +
    `Synthesized Raw Bytes: ${t.synthesized_raw_bytes} B (${t.compression_ratio}x)\n` +
    `Naive Pyramid Size: ~10^${t.naive_pyramid_log10_bytes} B`;
}

function bindSpatialEvents() {
  document.getElementById("btn-synth").addEventListener("click", () => renderSpatialTile().catch(alert));
  document.getElementById("btn-zoom-in").addEventListener("click", () => {
    const z = parseFloat(document.getElementById("coord-zoom").value || "1") * 5;
    document.getElementById("coord-zoom").value = z.toString();
    renderSpatialTile().catch(alert);
  });
  document.getElementById("btn-deep-zoom").addEventListener("click", () => {
    document.getElementById("coord-cx").value = "-0.743643887037158704752191506114774";
    document.getElementById("coord-cy").value = "0.131825904205311970493132056385139";
    document.getElementById("coord-zoom").value = "1e13";
    document.getElementById("coord-iter").value = "3200";
    renderSpatialTile().catch(alert);
  });
  document.getElementById("btn-reset-coord").addEventListener("click", () => {
    document.getElementById("coord-cx").value = "-0.5";
    document.getElementById("coord-cy").value = "0.0";
    document.getElementById("coord-zoom").value = "1.0";
    document.getElementById("coord-iter").value = "220";
    renderSpatialTile().catch(alert);
  });
  document.getElementById("fractal-canvas").addEventListener("click", (ev) => {
    const canvas = ev.target;
    const rect = canvas.getBoundingClientRect();
    const nx = (ev.clientX - rect.left) / rect.width - 0.5;
    const ny = (ev.clientY - rect.top) / rect.height - 0.5;
    const zoom = parseFloat(document.getElementById("coord-zoom").value || "1");
    const span = 3.0 / zoom;
    const cx = parseFloat(document.getElementById("coord-cx").value || "0") + nx * span;
    const cy = parseFloat(document.getElementById("coord-cy").value || "0") + ny * span;
    document.getElementById("coord-cx").value = cx.toPrecision(15);
    document.getElementById("coord-cy").value = cy.toPrecision(15);
    document.getElementById("coord-zoom").value = (zoom * 4).toPrecision(8);
    renderSpatialTile().catch(alert);
  });
}

function bindOntologyEvents() {
  document.getElementById("btn-load-valid-preset").addEventListener("click", () => {
    if (presetsCache.length) {
      document.getElementById("universe-json").value = JSON.stringify(presetsCache[0], null, 2);
    }
  });
  document.getElementById("btn-load-bad-preset").addEventListener("click", () => {
    const broken = {
      name: "broken-contradictory-universe",
      axioms: ["obligatory(verify_cid)", "forbidden(verify_cid)"],
      invariants: { symbolic: [] },
      generative_principles: [
        {
          name: "divergent_ifs",
          type: "ifs_attractor",
          operators: [{ matrix: [[1.25, 0], [0, 1.25]], offset: [0, 0], p: 1.0 }],
        },
      ],
      inference_rules: [],
    };
    document.getElementById("universe-json").value = JSON.stringify(broken, null, 2);
  });
  document.getElementById("btn-verify-universe").addEventListener("click", async () => {
    try {
      const payload = JSON.parse(document.getElementById("universe-json").value);
      const rep = await api("/api/universes/verify", "POST", payload);
      document.getElementById("ontology-output").textContent = JSON.stringify(rep, null, 2);
    } catch (e) {
      document.getElementById("ontology-output").textContent = `ERROR: ${e.message}`;
    }
  });
  document.getElementById("btn-commit-universe").addEventListener("click", async () => {
    try {
      const payload = JSON.parse(document.getElementById("universe-json").value);
      const res = await api("/api/universes", "POST", payload);
      document.getElementById("ontology-output").textContent = JSON.stringify(res, null, 2);
      await refreshState();
    } catch (e) {
      document.getElementById("ontology-output").textContent = `REJECTED:\n${e.message}`;
    }
  });
  document.getElementById("btn-evolve-universe").addEventListener("click", async () => {
    try {
      const cid = document.getElementById("spatial-universe").value;
      const res = await api(`/api/universes/${cid}/evolve`, "POST", {});
      document.getElementById("ontology-output").textContent = JSON.stringify(res, null, 2);
      await refreshState();
    } catch (e) {
      document.getElementById("ontology-output").textContent = `ERROR: ${e.message}`;
    }
  });
}

function drawSemanticGraph(data) {
  const canvas = document.getElementById("semantic-canvas");
  const ctx = canvas.getContext("2d");
  ctx.clearRect(0, 0, canvas.width, canvas.height);
  const nodes = data.nodes || [];
  const edges = data.edges || [];
  if (!nodes.length) return;

  const xs = nodes.map((n) => n.spatial_coord.x);
  const ys = nodes.map((n) => n.spatial_coord.y);
  const minX = Math.min(...xs) - 0.3, maxX = Math.max(...xs) + 0.3;
  const minY = Math.min(...ys) - 0.3, maxY = Math.max(...ys) + 0.3;
  const span = Math.max(maxX - minX, maxY - minY, 0.5);
  const mapX = (x) => ((x - minX) / span) * (canvas.width - 50) + 25;
  const mapY = (y) => ((y - minY) / span) * (canvas.height - 50) + 25;
  const byPath = Object.fromEntries(nodes.map((n) => [n.path, n]));

  ctx.strokeStyle = "#334155";
  ctx.lineWidth = 1.3;
  edges.forEach((e) => {
    const a = byPath[e.from], b = byPath[e.to];
    if (!a || !b) return;
    ctx.beginPath();
    ctx.moveTo(mapX(a.spatial_coord.x), mapY(a.spatial_coord.y));
    ctx.lineTo(mapX(b.spatial_coord.x), mapY(b.spatial_coord.y));
    ctx.stroke();
  });

  nodes.forEach((n) => {
    const px = mapX(n.spatial_coord.x);
    const py = mapY(n.spatial_coord.y);
    ctx.fillStyle = n.depth === 0 ? "#f59e0b" : "#38bdf8";
    ctx.beginPath();
    ctx.arc(px, py, Math.max(3, 7 - n.depth), 0, Math.PI * 2);
    ctx.fill();
    ctx.fillStyle = "#cbd5e1";
    ctx.font = "10px monospace";
    ctx.fillText(n.path, px + 6, py + 3);
  });
}

function bindSemanticEvents() {
  document.getElementById("btn-unfold-sem").addEventListener("click", async () => {
    try {
      const cid = document.getElementById("semantic-universe").value;
      const start_path = document.getElementById("sem-path").value.trim();
      const rel_depth = parseInt(document.getElementById("sem-depth").value || "2", 10);
      const data = await api("/api/synthesize/semantic", "POST", { cid, start_path, rel_depth });
      document.getElementById("sem-cap-badge").textContent =
        `Unfolded: ${data.unfolded_node_count} | Virtual Cap: ${data.virtual_tree_capacity_to_depth} | Rule: ${data.stored_rule_bytes} B`;
      document.getElementById("sem-output").textContent = JSON.stringify(data.nodes.slice(0, 6), null, 2);
      drawSemanticGraph(data);
    } catch (e) {
      document.getElementById("sem-output").textContent = `ERROR: ${e.message}`;
    }
  });
  document.getElementById("btn-search-sem").addEventListener("click", async () => {
    try {
      const cid = document.getElementById("semantic-universe").value;
      const query_vector = JSON.parse(document.getElementById("sem-qvec").value);
      const data = await api("/api/synthesize/semantic_search", "POST", {
        cid, query_vector, max_depth: 6, beam_width: 4,
      });
      document.getElementById("sem-output").textContent = JSON.stringify(data, null, 2);
    } catch (e) {
      document.getElementById("sem-output").textContent = `ERROR: ${e.message}`;
    }
  });
}

function bindPipelineAndMesh() {
  const defaultPipe = {
    name: "declarative-coordinate-router",
    stages: [
      { id: "only_valid_zoom", op: "filter", field: "zoom", cmp: ">=", value: 1 },
      {
        id: "scale_router",
        op: "route",
        routes: [
          { when: { field: "zoom", cmp: ">=", value: 1000 }, channel: "deep_mpmath" },
          { default: "standard" },
        ],
      },
      { id: "probe_deep", op: "synthesize_probe", channel: "deep_mpmath", max_iter: 120 },
      { id: "unfold_std", op: "unfold_semantic", channel: "standard" },
      { id: "invariant_check", op: "verify_invariant", channel: "*" },
    ],
  };
  document.getElementById("pipeline-json").value = JSON.stringify(defaultPipe, null, 2);

  document.getElementById("btn-run-pipe").addEventListener("click", async () => {
    try {
      const spec = JSON.parse(document.getElementById("pipeline-json").value);
      const universe_cid = document.getElementById("spatial-universe").value;
      const stream_count = parseInt(document.getElementById("pipe-count").value || "1000", 10);
      const res = await api("/api/pipeline/run", "POST", { spec, universe_cid, stream_count });
      document.getElementById("pipeline-output").textContent = JSON.stringify(res, null, 2);
    } catch (e) {
      document.getElementById("pipeline-output").textContent = `ERROR: ${e.message}`;
    }
  });

  document.getElementById("btn-connect-peer").addEventListener("click", async () => {
    try {
      const peer_url = document.getElementById("peer-url").value.trim();
      await api("/api/p2p/connect", "POST", { peer_url });
      await refreshState();
    } catch (e) {
      alert(e.message);
    }
  });

  document.getElementById("btn-sync-mesh").addEventListener("click", async () => {
    try {
      const res = await api("/api/p2p/sync", "POST", {});
      await refreshState();
      document.getElementById("dag-output").textContent = JSON.stringify(res, null, 2);
    } catch (e) {
      alert(e.message);
    }
  });

  document.getElementById("btn-inspect-dag").addEventListener("click", async () => {
    try {
      const cid = document.getElementById("dag-root-select").value;
      const res = await api(`/api/dag/${cid}`);
      document.getElementById("dag-output").textContent = JSON.stringify(res, null, 2);
    } catch (e) {
      alert(e.message);
    }
  });
}

window.addEventListener("DOMContentLoaded", async () => {
  setupTabs();
  bindSpatialEvents();
  bindOntologyEvents();
  bindSemanticEvents();
  bindPipelineAndMesh();
  await refreshState();
  if (presetsCache.length) {
    document.getElementById("universe-json").value = JSON.stringify(presetsCache[0], null, 2);
  }
  await renderSpatialTile();
});
''',

    "tests/test_e2e_fullstack.py": r'''from __future__ import annotations

import json
import sqlite3
import tempfile
import tracemalloc
import unittest
import urllib.error
import urllib.request
from pathlib import Path

from fractal_cas_mesh.cas import (
    CASIntegrityError,
    MerkleNode,
    canonical_encode,
    reassemble_shards,
    shard_payload,
)
from fractal_cas_mesh.ontology import (
    InferenceEngine,
    commit_verified_universe,
    evolve_universe,
)
from fractal_cas_mesh.pipeline import run_bounded_pipeline
from fractal_cas_mesh.presets import get_builtin_universes
from fractal_cas_mesh.server import create_fullstack_node
from fractal_cas_mesh.storage import LocalCASStore
from fractal_cas_mesh.synthesis import (
    probe_coordinate,
    search_semantic_coordinate_space,
    synthesize_spatial_tile,
    unfold_semantic_node,
    unfold_semantic_subtree,
)


def _http_get(url: str):
    with urllib.request.urlopen(url, timeout=3.0) as r:
        return r.status, r.read()


def _http_post(url: str, obj: dict):
    req = urllib.request.Request(
        url,
        data=json.dumps(obj).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=5.0) as r:
        return r.status, json.loads(r.read().decode("utf-8"))


class FullStackE2ETest(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.tmp_dir = Path(self.tmp.name)

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def test_01_cas_integrity_and_sharding(self) -> None:
        n1 = MerkleNode(kind="axiom_bundle", body={"b": 2, "a": 1})
        n2 = MerkleNode(kind="axiom_bundle", body={"a": 1, "b": 2})
        self.assertEqual(n1.cid, n2.cid)

        raw = b"deterministic-fractal-payload-" * 80
        manifest, chunks = shard_payload(raw, chunk_size=300, original_codec="raw")
        self.assertGreater(len(chunks), 5)

        lookup = {cid: data for cid, data in chunks}
        self.assertEqual(reassemble_shards(manifest, lookup), raw)

        # Corrupt 1 byte in one chunk -> must fail cryptographic verification
        bad_cid, bad_bytes = chunks[0]
        lookup[bad_cid] = b"X" + bad_bytes[1:]
        with self.assertRaises(CASIntegrityError):
            reassemble_shards(manifest, lookup)

    def test_02_sqlite_wal_worm_and_crdt(self) -> None:
        db = self.tmp_dir / "worm.db"
        store = LocalCASStore(db, node_id="node-worm")
        mode = store._conn.execute("PRAGMA journal_mode;").fetchone()[0]
        self.assertEqual(mode.lower(), "wal")

        cid = store.put_raw_block(b"immutable-block", codec="raw", kind="raw_chunk")
        store.pin_root("universe/test", cid)

        # Direct SQL UPDATE/DELETE on WORM tables must abort
        with self.assertRaises(sqlite3.DatabaseError) as ctx1:
            store._conn.execute("UPDATE cas_blocks SET payload=X'00' WHERE cid=?", (cid,))
        self.assertIn("WORM_VIOLATION", str(ctx1.exception))

        with self.assertRaises(sqlite3.DatabaseError) as ctx2:
            store._conn.execute("DELETE FROM event_log")
        self.assertIn("WORM_VIOLATION", str(ctx2.exception))

        self.assertEqual(store.get_raw_block(cid)[2], b"immutable-block")

        # Offline CRDT merge convergence (higher lamport wins)
        merged = store.merge_crdt_pins(
            [{"pin_key": "universe/test", "cid": "cidv1-sha256-raw-" + "a" * 64, "lamport": 99, "origin_node": "node-remote"}]
        )
        self.assertEqual(merged, 1)
        self.assertEqual(store.list_pins()[0]["origin_node"], "node-remote")
        store.close()

    def test_03_four_pillar_inference_symbolic_and_rejection(self) -> None:
        engine = InferenceEngine()
        presets = get_builtin_universes()
        mandel_rep = engine.verify_universe(presets[0])
        self.assertTrue(mandel_rep.valid, mandel_rep.violations)
        self.assertTrue(mandel_rep.symbolic_proofs[0]["proved"])
        self.assertIn("fusion_ready(sensor_eo, sensor_sar)", mandel_rep.derived_facts)

        # Reject broken symbolic invariant
        bad_sym = json.loads(json.dumps(presets[0]))
        bad_sym["invariants"]["symbolic"][0]["invariant_expr"] = "x**2 + 3*y**2"
        rep_bad_sym = engine.verify_universe(bad_sym)
        self.assertFalse(rep_bad_sym.valid)
        self.assertTrue(any("Symbolic invariant" in v for v in rep_bad_sym.violations))

        # Reject non-contractive IFS operator (||A||_2 = 1.25 >= 1.0)
        bad_ifs = json.loads(json.dumps(presets[1]))
        bad_ifs["generative_principles"][0]["operators"][0]["matrix"] = [[1.25, 0.0], [0.0, 1.25]]
        rep_bad_ifs = engine.verify_universe(bad_ifs)
        self.assertFalse(rep_bad_ifs.valid)
        self.assertTrue(any("Non-contractive" in v for v in rep_bad_ifs.violations))

        # Reject deontic contradiction (obligatory + forbidden)
        bad_deontic = json.loads(json.dumps(presets[0]))
        bad_deontic["axioms"].append("forbidden(verify_cid)")
        rep_bad_deontic = engine.verify_universe(bad_deontic)
        self.assertFalse(rep_bad_deontic.valid)
        self.assertTrue(any("Deontic conflict" in v for v in rep_bad_deontic.violations))

        # Autonomous evolution (v1 -> v2)
        store = LocalCASStore(self.tmp_dir / "onto.db")
        cid_v1, _ = commit_verified_universe(store, presets[0])
        cid_v2, rep_v2 = evolve_universe(
            store,
            cid_v1,
            additional_rules=[
                {
                    "name": "derive_tactical_tier",
                    "head": "tactical_fusion_tier(?A, ?B, verified)",
                    "body": ["fusion_ready(?A, ?B)", "governed_node(?A)", "governed_node(?B)"],
                }
            ],
        )
        self.assertNotEqual(cid_v1, cid_v2)
        self.assertIn("tactical_fusion_tier(sensor_eo, sensor_sar, verified)", rep_v2.derived_facts)
        store.close()

    def test_04_deep_zoom_synthesis_compression_and_semantic_space(self) -> None:
        store = LocalCASStore(self.tmp_dir / "synth.db")
        presets = get_builtin_universes()
        mandel_cid, _ = commit_verified_universe(store, presets[0])
        sierp_cid, _ = commit_verified_universe(store, presets[1])
        fern_cid, _ = commit_verified_universe(store, presets[2])

        bytes_before = store.stats()["cas_total_bytes"]

        # 1. Mandelbrot float64 + deep mpmath perturbation (zoom=1e13)
        t_std = synthesize_spatial_tile(store, mandel_cid, cx="-0.5", cy="0.0", zoom="1.0", width=96, height=96, max_iter=150)
        self.assertEqual(t_std["precision_mode"], "float64_vectorized")
        self.assertGreater(t_std["compression_telemetry"]["compression_ratio"], 100.0)

        t_deep = synthesize_spatial_tile(
            store,
            mandel_cid,
            cx="-0.743643887037158704752191506114774",
            cy="0.131825904205311970493132056385139",
            zoom="1e13",
            width=64,
            height=64,
            max_iter=3000,
        )
        self.assertEqual(t_deep["precision_mode"], "mpmath_perturbation")
        self.assertGreater(t_deep["stats"]["field_max"] - t_deep["stats"]["field_min"], 1.0)

        probe = probe_coordinate(
            store,
            mandel_cid,
            x_str="-0.743643887037158704752191506114774",
            y_str="0.131825904205311970493132056385139",
            max_iter=300,
        )
        self.assertFalse(probe["escaped"])

        # 2. IFS Deep Zoom (Sierpinski @ zoom=1000 & Barnsley Fern @ zoom=0.3)
        t_sierp = synthesize_spatial_tile(store, sierp_cid, cx="0.0005", cy="0.0005", zoom="1000", width=96, height=96)
        self.assertEqual(t_sierp["precision_mode"], "ifs_right_composition_pruning")
        self.assertGreater(t_sierp["stats"]["nonzero_ratio"], 0.05)

        t_fern = synthesize_spatial_tile(store, fern_cid, cx="0.2", cy="5.0", zoom="0.3", width=96, height=96)
        self.assertGreater(t_fern["stats"]["nonzero_ratio"], 0.03)

        # 3. Self-Similar Semantic Knowledge Space & Beam Search
        deep_node = unfold_semantic_node(store, mandel_cid, "0.2.1.0.2")
        self.assertTrue(deep_node["invariant_check"]["preserved"])
        self.assertLess(deep_node["invariant_check"]["norm_error"], 1e-9)

        subtree = unfold_semantic_subtree(store, mandel_cid, start_path="1", rel_depth=2)
        self.assertEqual(subtree["unfolded_node_count"], 13)

        target_node = unfold_semantic_node(store, mandel_cid, "0.2.1.0")
        found = search_semantic_coordinate_space(
            store, mandel_cid, query_vector=target_node["embedding"], max_depth=5, beam_width=4
        )
        self.assertEqual(found["best_node"]["path"], "0.2.1.0")
        self.assertAlmostEqual(found["best_cosine_similarity"], 1.0, places=4)

        # Zero additional bytes written to CAS during all spatial & semantic synthesis!
        self.assertEqual(store.stats()["cas_total_bytes"], bytes_before)
        store.close()

    def test_05_declarative_streaming_bounded_memory(self) -> None:
        store = LocalCASStore(self.tmp_dir / "pipe.db")
        mandel_cid, _ = commit_verified_universe(store, get_builtin_universes()[0])

        spec = {
            "name": "bounded-stream-router",
            "universe_cid": mandel_cid,
            "stages": [
                {"id": "filter_positive", "op": "filter", "field": "zoom", "cmp": ">=", "value": 1},
                {
                    "id": "route_zoom",
                    "op": "route",
                    "routes": [
                        {"when": {"field": "zoom", "cmp": ">=", "value": 1000}, "channel": "deep"},
                        {"default": "standard"},
                    ],
                },
                {"id": "semantic_step", "op": "unfold_semantic", "channel": "standard"},
                {"id": "guard", "op": "verify_invariant", "channel": "*"},
            ],
        }

        def _huge_stream(n: int):
            for i in range(n):
                yield {
                    "seq": i,
                    "x": -0.5,
                    "y": 0.1,
                    "zoom": 1500 if (i % 4 == 0) else (0 if i % 10 == 9 else 10),
                    "path": f"{i % 3}.{(i // 3) % 3}",
                }

        tracemalloc.start()
        snap_start = tracemalloc.take_snapshot()
        res = run_bounded_pipeline(store, spec, _huge_stream(30000), sample_window=4)
        snap_end = tracemalloc.take_snapshot()
        tracemalloc.stop()

        total_diff = sum(stat.size_diff for stat in snap_end.compare_to(snap_start, "lineno") if stat.size_diff > 0)
        self.assertLess(total_diff, 1_500_000)
        self.assertEqual(res["processed_count"], 27000)
        self.assertEqual(res["channel_counts"]["deep"], 7500)
        self.assertEqual(res["channel_counts"]["standard"], 19500)
        store.close()

    def test_06_p2p_mesh_failover_sharded_recovery_and_web_api(self) -> None:
        node_a = create_fullstack_node(self.tmp_dir / "node_a.db", node_id="node-A", seed_presets=True)
        node_b = create_fullstack_node(self.tmp_dir / "node_b.db", node_id="node-B")
        node_c = create_fullstack_node(self.tmp_dir / "node_c.db", node_id="node-C")
        node_d = create_fullstack_node(self.tmp_dir / "node_d.db", node_id="node-D")

        try:
            node_a.start()
            url_b = node_b.start()
            url_c = node_c.start()
            url_d = node_d.start()

            node_a.connect_peer(url_b)
            node_a.connect_peer(url_c)
            node_b.connect_peer(url_c)

            pins_a = node_a.store.list_pins()
            self.assertGreaterEqual(len(pins_a), 3)
            mandel_root = next(p["cid"] for p in pins_a if p["pin_key"] == "universe/mandelbrot-semantic-atlas")
            sierp_root = next(p["cid"] for p in pins_a if p["pin_key"] == "universe/sierpinski-contractive-ifs")

            for pin in pins_a:
                node_a.replicate_dag_to_peers(pin["cid"])

            big_payload = canonical_encode({"matrix": list(range(500)), "tag": "sharded-geoint-rule"})
            shard_info = node_a.distribute_sharded_block(big_payload, chunk_size=200, replicas_per_chunk=2)
            manifest_cid = shard_info["manifest_cid"]

            ref_tile = synthesize_spatial_tile(node_a.store, mandel_root, cx="-0.74", cy="0.13", zoom="8", width=64, height=64)
            ref_sem = unfold_semantic_node(node_a.store, mandel_root, "2.1.0")

            # HARD SHUTDOWN OF NODE A
            node_a.stop()
            node_a.store.close()

            # Brand-new Node D connects ONLY to surviving Node B (discovers C transitively via gossip)
            node_d.connect_peer(url_b)
            sync_report = node_d.sync_with_mesh()
            self.assertEqual(len(sync_report["synced_roots"]), len(pins_a))
            self.assertEqual(sync_report["failed_roots"], [])

            recovered_bytes = node_d.reconstruct_sharded_payload(manifest_cid)
            self.assertEqual(recovered_bytes, big_payload)

            d_tile = synthesize_spatial_tile(node_d.store, mandel_root, cx="-0.74", cy="0.13", zoom="8", width=64, height=64)
            d_sem = unfold_semantic_node(node_d.store, mandel_root, "2.1.0")
            self.assertEqual(d_tile["tile_sha256"], ref_tile["tile_sha256"])
            self.assertEqual(d_sem["node_digest"], ref_sem["node_digest"])

            # Full-stack HTTP Web UI & REST API verification on surviving Node D
            st_html, html_bytes = _http_get(f"{url_d}/")
            self.assertEqual(st_html, 200)
            self.assertIn(b"AetherCAS", html_bytes)

            st_js, js_bytes = _http_get(f"{url_d}/static/app.js")
            self.assertEqual(st_js, 200)
            self.assertIn(b"/api/synthesize/tile", js_bytes)

            st_api, tile_api = _http_post(
                f"{url_d}/api/synthesize/tile",
                {"cid": sierp_root, "cx": "0.5", "cy": "0.4", "zoom": "2.0", "width": 64, "height": 64},
            )
            self.assertEqual(st_api, 200)
            self.assertTrue(len(tile_api["png_base64"]) > 100)

            st_sem, sem_api = _http_post(
                f"{url_d}/api/synthesize/semantic",
                {"cid": mandel_root, "start_path": "0", "rel_depth": 2},
            )
            self.assertEqual(st_sem, 200)
            self.assertEqual(sem_api["unfolded_node_count"], 13)

            st_dag, dag_bytes = _http_get(f"{url_d}/api/dag/{manifest_cid}")
            self.assertEqual(st_dag, 200)
            dag_json = json.loads(dag_bytes.decode("utf-8"))
            self.assertGreater(dag_json["node_count"], 5)

            st_pipe, pipe_api = _http_post(
                f"{url_d}/api/pipeline/run",
                {
                    "universe_cid": mandel_root,
                    "stream_count": 120,
                    "spec": {
                        "name": "http-pipe",
                        "stages": [
                            {"id": "f1", "op": "filter", "field": "zoom", "cmp": ">=", "value": 1},
                            {"id": "s1", "op": "unfold_semantic", "channel": "*"},
                            {"id": "v1", "op": "verify_invariant", "channel": "*"},
                        ],
                    },
                },
            )
            self.assertEqual(st_pipe, 200)
            self.assertEqual(pipe_api["processed_count"], 120)
        finally:
            for n in (node_a, node_b, node_c, node_d):
                try:
                    n.stop()
                except Exception:
                    pass
                try:
                    n.store.close()
                except Exception:
                    pass


if __name__ == "__main__":
    unittest.main()
''',
}


def main() -> None:
    for rel_path, content in FILES.items():
        target = BASE_DIR / rel_path
        target.parent.mkdir(parents=True, exist_ok=True)
        with target.open("w", encoding="utf-8", newline="\n") as f:
            f.write(content)
        print(f"Wrote {target} ({len(content.encode('utf-8'))} B)")
    print(f"\nProject deployed to: {BASE_DIR.resolve()}")
    print("Next steps:")
    print(f"  cd {BASE_DIR}")
    print("  pip install numpy sympy mpmath")
    print("  python3 -m unittest discover -s tests -v")


if __name__ == "__main__":
    main()
