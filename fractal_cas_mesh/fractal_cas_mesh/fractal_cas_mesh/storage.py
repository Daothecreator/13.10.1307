from __future__ import annotations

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
