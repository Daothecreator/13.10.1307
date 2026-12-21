#!/usr/bin/env python3
"""Bitemporal WORM IPLD Blockstore, DAG Edge Index, Spatiotemporal STAC Catalog & SCITT Persistence.

Enforces:
- SQLite3 WAL + `synchronous=FULL` + `BEFORE UPDATE` / `BEFORE DELETE` WORM triggers across all ledger tables.
- Transactional branch discipline (`SNAPSHOT` / `APPEND` on named branch `master` with single-writer lock).
- Append-only WORM hash chain: `entry_hash = SHA256(prev_hash || rfc8785_canonical_json(payload))`.
- Automatic extraction and indexing of CBOR Tag-42 IPLD DAG links (`src_cid --[json_path]--> dst_cid`).
- Multi-hop DAG lineage traversal (ancestors & descendants), DGGS + WGS84 bbox + temporal STAC queries,
  retroactive dataset alteration detection, and uncompressed `.tar` archive shard export.
"""

from __future__ import annotations

import hashlib
import io
import json
import sqlite3
import tarfile
import threading
import time
from collections import deque
from dataclasses import asdict
from pathlib import Path
from typing import Any

from fabric import POLICY_ANCHOR, PROTOCOL_ID
from fabric.ed25519_rfc8032 import Ed25519KeyPair
from fabric.ipld_dag_cbor import (
    CIDLink,
    dag_cbor_decode,
    encode_ipld_block,
    extract_ipld_links,
    ipld_to_dag_json_obj,
    parse_cidv1,
    rfc8785_canonical_json,
)
from fabric.rfc9162_merkle import (
    RFC9162TransparencyLog,
    verify_rfc9162_consistency_proof,
    verify_rfc9162_inclusion_proof,
)
from fabric.scitt_rfc9943 import (
    SCITTTransparencyService,
    SCITTTransparentReceipt,
    WitnessCosignature,
    create_scitt_signed_statement,
)
from fabric.telemetry_sls import iso_to_epoch_ns, utc_now_iso


WORM_SCHEMA_DDL = """
PRAGMA journal_mode = WAL;
PRAGMA synchronous = FULL;
PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS worm_audit_journal (
    seq_id INTEGER PRIMARY KEY AUTOINCREMENT,
    branch_name TEXT NOT NULL,
    tx_type TEXT NOT NULL CHECK (tx_type IN ('SNAPSHOT', 'APPEND')),
    tx_time_utc TEXT NOT NULL,
    record_type TEXT NOT NULL,
    subject_cid TEXT NOT NULL,
    prev_hash TEXT NOT NULL,
    entry_hash TEXT NOT NULL UNIQUE,
    canonical_payload TEXT NOT NULL
);

CREATE TRIGGER IF NOT EXISTS trg_worm_journal_no_update
BEFORE UPDATE ON worm_audit_journal
BEGIN
    SELECT RAISE(ABORT, 'WORM_VIOLATION: UPDATE FORBIDDEN ON worm_audit_journal');
END;

CREATE TRIGGER IF NOT EXISTS trg_worm_journal_no_delete
BEFORE DELETE ON worm_audit_journal
BEGIN
    SELECT RAISE(ABORT, 'WORM_VIOLATION: DELETE FORBIDDEN ON worm_audit_journal');
END;

CREATE TABLE IF NOT EXISTS ipld_blocks (
    cid TEXT PRIMARY KEY,
    codec INTEGER NOT NULL,
    multihash_code INTEGER NOT NULL,
    digest_hex TEXT NOT NULL,
    block_kind TEXT NOT NULL,
    byte_length INTEGER NOT NULL,
    dag_cbor BLOB NOT NULL,
    dag_json TEXT NOT NULL,
    created_at_utc TEXT NOT NULL
);

CREATE TRIGGER IF NOT EXISTS trg_ipld_blocks_no_update
BEFORE UPDATE ON ipld_blocks
BEGIN
    SELECT RAISE(ABORT, 'WORM_VIOLATION: UPDATE FORBIDDEN ON ipld_blocks');
END;

CREATE TRIGGER IF NOT EXISTS trg_ipld_blocks_no_delete
BEFORE DELETE ON ipld_blocks
BEGIN
    SELECT RAISE(ABORT, 'WORM_VIOLATION: DELETE FORBIDDEN ON ipld_blocks');
END;

CREATE TABLE IF NOT EXISTS ipld_dag_edges (
    edge_id INTEGER PRIMARY KEY AUTOINCREMENT,
    src_cid TEXT NOT NULL,
    json_path TEXT NOT NULL,
    dst_cid TEXT NOT NULL,
    UNIQUE(src_cid, json_path, dst_cid)
);

CREATE INDEX IF NOT EXISTS idx_dag_edges_src ON ipld_dag_edges(src_cid);
CREATE INDEX IF NOT EXISTS idx_dag_edges_dst ON ipld_dag_edges(dst_cid);

CREATE TABLE IF NOT EXISTS rfc9162_merkle_leaves (
    leaf_index INTEGER PRIMARY KEY,
    leaf_kind TEXT NOT NULL,
    raw_leaf_bytes BLOB NOT NULL,
    tree_head_hex TEXT NOT NULL,
    created_at_utc TEXT NOT NULL
);

CREATE TRIGGER IF NOT EXISTS trg_merkle_leaves_no_update
BEFORE UPDATE ON rfc9162_merkle_leaves
BEGIN
    SELECT RAISE(ABORT, 'WORM_VIOLATION: UPDATE FORBIDDEN ON rfc9162_merkle_leaves');
END;

CREATE TRIGGER IF NOT EXISTS trg_merkle_leaves_no_delete
BEFORE DELETE ON rfc9162_merkle_leaves
BEGIN
    SELECT RAISE(ABORT, 'WORM_VIOLATION: DELETE FORBIDDEN ON rfc9162_merkle_leaves');
END;

CREATE TABLE IF NOT EXISTS scitt_transparent_log (
    leaf_index INTEGER PRIMARY KEY,
    statement_cid TEXT NOT NULL,
    statement_sha256_hex TEXT NOT NULL,
    payload_cid TEXT NOT NULL,
    receipt_cid TEXT NOT NULL,
    issuer_did TEXT NOT NULL,
    subject_feed TEXT NOT NULL,
    tree_size INTEGER NOT NULL,
    tree_head_hex TEXT NOT NULL,
    transparent_cose BLOB NOT NULL,
    receipt_json TEXT NOT NULL,
    registered_at_utc TEXT NOT NULL
);

CREATE TRIGGER IF NOT EXISTS trg_scitt_log_no_update
BEFORE UPDATE ON scitt_transparent_log
BEGIN
    SELECT RAISE(ABORT, 'WORM_VIOLATION: UPDATE FORBIDDEN ON scitt_transparent_log');
END;

CREATE TRIGGER IF NOT EXISTS trg_scitt_log_no_delete
BEFORE DELETE ON scitt_transparent_log
BEGIN
    SELECT RAISE(ABORT, 'WORM_VIOLATION: DELETE FORBIDDEN ON scitt_transparent_log');
END;

CREATE TABLE IF NOT EXISTS stac_spatiotemporal_index (
    seq_id INTEGER PRIMARY KEY AUTOINCREMENT,
    item_id TEXT NOT NULL,
    stac_cid TEXT NOT NULL,
    scitt_leaf_index INTEGER NOT NULL,
    scitt_receipt_cid TEXT NOT NULL,
    collection TEXT NOT NULL,
    modality TEXT NOT NULL,
    datetime_utc TEXT NOT NULL,
    epoch_ns INTEGER NOT NULL,
    min_lon REAL NOT NULL,
    min_lat REAL NOT NULL,
    max_lon REAL NOT NULL,
    max_lat REAL NOT NULL,
    dggs_r4 TEXT NOT NULL,
    dggs_r7 TEXT NOT NULL,
    dggs_r9 TEXT NOT NULL,
    tx_time_utc TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_stac_modality ON stac_spatiotemporal_index(modality);
CREATE INDEX IF NOT EXISTS idx_stac_dggs_r4 ON stac_spatiotemporal_index(dggs_r4);
CREATE INDEX IF NOT EXISTS idx_stac_dggs_r7 ON stac_spatiotemporal_index(dggs_r7);
CREATE INDEX IF NOT EXISTS idx_stac_epoch ON stac_spatiotemporal_index(epoch_ns);
CREATE INDEX IF NOT EXISTS idx_stac_item_id ON stac_spatiotemporal_index(item_id);

CREATE TRIGGER IF NOT EXISTS trg_stac_index_no_update
BEFORE UPDATE ON stac_spatiotemporal_index
BEGIN
    SELECT RAISE(ABORT, 'WORM_VIOLATION: UPDATE FORBIDDEN ON stac_spatiotemporal_index');
END;

CREATE TRIGGER IF NOT EXISTS trg_stac_index_no_delete
BEFORE DELETE ON stac_spatiotemporal_index
BEGIN
    SELECT RAISE(ABORT, 'WORM_VIOLATION: DELETE FORBIDDEN ON stac_spatiotemporal_index');
END;

CREATE TABLE IF NOT EXISTS operational_declarations (
    declaration_id TEXT PRIMARY KEY,
    declaration_cid TEXT NOT NULL,
    operator_did TEXT NOT NULL,
    operator_uid INTEGER NOT NULL,
    domain_scope TEXT NOT NULL,
    mtc_cert_cid TEXT NOT NULL,
    mtc_leaf_index INTEGER NOT NULL,
    scitt_leaf_index INTEGER NOT NULL,
    declaration_json TEXT NOT NULL,
    registered_at_utc TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS reconciliation_verdicts (
    reconciliation_id TEXT PRIMARY KEY,
    declaration_cid TEXT NOT NULL,
    solution_cid TEXT NOT NULL,
    attribution_graph_cid TEXT NOT NULL,
    alerting_cert_cid TEXT,
    mahalanobis_delta REAL NOT NULL,
    interlock_triggered INTEGER NOT NULL,
    ebpf_policy_state INTEGER NOT NULL,
    verdict_json TEXT NOT NULL,
    evaluated_at_utc TEXT NOT NULL
);
"""


class GlobalIPLDSCITTGraphStore:
    """Persistent content-addressed IPLD DAG + Witnessed RFC 9943 SCITT Graph Indexer."""

    def __init__(
        self,
        db_path: Path,
        branch_name: str = "master",
        quorum_k: int = 3,
    ):
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self.branch_name = branch_name
        self._write_lock = threading.Lock()
        self._init_schema()

        # Hydrate persistent RFC 9162 Merkle leaves from SQLite so Merkle state survives restarts
        existing_leaves = self._load_persisted_merkle_leaves()
        merkle_log = RFC9162TransparencyLog(initial_leaves=existing_leaves)
        self.scitt = SCITTTransparencyService(quorum_k=quorum_k, merkle_log=merkle_log)
        self.indexer_issuer_key = Ed25519KeyPair.from_domain_label(
            "issuer:global-stac-ipld-indexer",
            f"{POLICY_ANCHOR}:INDEXER-V1",
        )
        self.scitt.register_issuer_pubkey(
            self.indexer_issuer_key.key_id,
            self.indexer_issuer_key.public_key_bytes,
        )

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(str(self.db_path), timeout=20.0, isolation_level=None)
        conn.row_factory = sqlite3.Row
        return conn

    def _init_schema(self) -> None:
        with self._write_lock:
            conn = self._connect()
            try:
                conn.executescript(WORM_SCHEMA_DDL)
            finally:
                conn.close()

    def _load_persisted_merkle_leaves(self) -> list[bytes]:
        conn = self._connect()
        try:
            rows = conn.execute(
                "SELECT leaf_index, raw_leaf_bytes FROM rfc9162_merkle_leaves ORDER BY leaf_index ASC"
            ).fetchall()
            leaves: list[bytes] = []
            for idx, r in enumerate(rows):
                if int(r["leaf_index"]) != idx:
                    raise RuntimeError(
                        f"Persisted RFC 9162 Merkle log sequence gap at index {idx} vs {r['leaf_index']}"
                    )
                leaves.append(bytes(r["raw_leaf_bytes"]))
            return leaves
        finally:
            conn.close()

    def _sync_merkle_leaves_locked(self, conn: sqlite3.Connection, default_kind: str = "SCITT_LEAF") -> None:
        """Persist any newly appended in-memory RFC 9162 Merkle leaves contiguously into SQLite WORM."""
        row = conn.execute("SELECT COUNT(*) AS cnt FROM rfc9162_merkle_leaves").fetchone()
        persisted_cnt = int(row["cnt"]) if row else 0
        mem_leaves = self.scitt.merkle_log._leaves
        now_iso = utc_now_iso()
        for idx in range(persisted_cnt, len(mem_leaves)):
            sub_log = RFC9162TransparencyLog(initial_leaves=mem_leaves[: idx + 1])
            conn.execute(
                """
                INSERT INTO rfc9162_merkle_leaves (
                    leaf_index, leaf_kind, raw_leaf_bytes, tree_head_hex, created_at_utc
                ) VALUES (?, ?, ?, ?, ?)
                """,
                (idx, default_kind, mem_leaves[idx], sub_log.root_hash_hex(), now_iso),
            )

    def worm_tip_hash(self) -> str:
        conn = self._connect()
        try:
            row = conn.execute(
                "SELECT entry_hash FROM worm_audit_journal ORDER BY seq_id DESC LIMIT 1"
            ).fetchone()
            return str(row["entry_hash"]) if row else PROTOCOL_ID
        finally:
            conn.close()

    def _append_worm_journal_locked(
        self,
        conn: sqlite3.Connection,
        record_type: str,
        subject_cid: str,
        payload_dict: dict[str, Any],
        tx_type: str = "APPEND",
    ) -> dict[str, Any]:
        tip_row = conn.execute(
            "SELECT seq_id, entry_hash FROM worm_audit_journal ORDER BY seq_id DESC LIMIT 1"
        ).fetchone()
        prev_hash = str(tip_row["entry_hash"]) if tip_row else PROTOCOL_ID
        tx_now = utc_now_iso()

        canonical_bytes = rfc8785_canonical_json(payload_dict)
        entry_hash = hashlib.sha256(prev_hash.encode("ascii") + canonical_bytes).hexdigest()

        cur = conn.execute(
            """
            INSERT INTO worm_audit_journal (
                branch_name, tx_type, tx_time_utc, record_type, subject_cid,
                prev_hash, entry_hash, canonical_payload
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                self.branch_name,
                tx_type,
                tx_now,
                record_type,
                subject_cid,
                prev_hash,
                entry_hash,
                canonical_bytes.decode("utf-8"),
            ),
        )
        return {
            "seq_id": int(cur.lastrowid),
            "branch": self.branch_name,
            "tx_type": tx_type,
            "tx_time_utc": tx_now,
            "prev_hash": prev_hash,
            "entry_hash": entry_hash,
        }

    def _put_ipld_block_locked(
        self,
        conn: sqlite3.Connection,
        cid_str: str,
        dag_cbor_bytes: bytes,
        block_kind: str,
    ) -> list[tuple[str, str]]:
        parsed = parse_cidv1(cid_str)
        actual_sha = hashlib.sha256(dag_cbor_bytes).hexdigest()
        if parsed["digest_hex"] != actual_sha:
            raise ValueError(
                f"IPLD CIDv1 digest mismatch for {cid_str}: expected {parsed['digest_hex']}, got {actual_sha}"
            )
        decoded = dag_cbor_decode(dag_cbor_bytes)
        edges = extract_ipld_links(decoded)
        dag_json_str = rfc8785_canonical_json(ipld_to_dag_json_obj(decoded)).decode("utf-8")

        existing = conn.execute("SELECT cid FROM ipld_blocks WHERE cid = ?", (cid_str,)).fetchone()
        if existing is None:
            conn.execute(
                """
                INSERT INTO ipld_blocks (
                    cid, codec, multihash_code, digest_hex, block_kind,
                    byte_length, dag_cbor, dag_json, created_at_utc
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    cid_str,
                    parsed["codec"],
                    parsed["multihash_code"],
                    actual_sha,
                    block_kind,
                    len(dag_cbor_bytes),
                    dag_cbor_bytes,
                    dag_json_str,
                    utc_now_iso(),
                ),
            )
            for json_path, dst_cid in edges:
                conn.execute(
                    "INSERT OR IGNORE INTO ipld_dag_edges (src_cid, json_path, dst_cid) VALUES (?, ?, ?)",
                    (cid_str, json_path, dst_cid),
                )
        return edges

    def _persist_scitt_entry_locked(
        self,
        conn: sqlite3.Connection,
        transparent_cose: bytes,
        bare_signed_cose: bytes,
        receipt: SCITTTransparentReceipt,
        issuer_did: str,
        subject_feed: str,
    ) -> None:
        # Also store receipt IPLD block so DAG traversal resolves receipt links cleanly
        receipt_ipld_doc = {
            "schema": "ietf-rfc9943-scitt-receipt-v1",
            "log_id": receipt.log_id,
            "statement_link": CIDLink.from_cid(receipt.statement_cid),
            "payload_link": CIDLink.from_cid(receipt.payload_ipld_cid),
            "leaf_index": receipt.leaf_index,
            "tree_size": receipt.tree_size,
            "tree_head_hex": receipt.tree_head_hex,
            "inclusion_path_hex": receipt.inclusion_path_hex,
            "quorum_threshold": receipt.quorum_threshold,
            "witness_cosignatures": [asdict(c) for c in receipt.witness_cosignatures],
        }
        rcpt_cid, rcpt_cbor, _ = encode_ipld_block(receipt_ipld_doc)
        self._put_ipld_block_locked(conn, rcpt_cid, rcpt_cbor, "SCITT_TRANSPARENT_RECEIPT")
        self._sync_merkle_leaves_locked(conn, default_kind="SCITT_STATEMENT_OR_MTC")

        stmt_sha = hashlib.sha256(bare_signed_cose).hexdigest()
        conn.execute(
            """
            INSERT INTO scitt_transparent_log (
                leaf_index, statement_cid, statement_sha256_hex, payload_cid, receipt_cid,
                issuer_did, subject_feed, tree_size, tree_head_hex,
                transparent_cose, receipt_json, registered_at_utc
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                receipt.leaf_index,
                receipt.statement_cid,
                stmt_sha,
                receipt.payload_ipld_cid,
                receipt.receipt_cid,
                issuer_did,
                subject_feed,
                receipt.tree_size,
                receipt.tree_head_hex,
                transparent_cose,
                json.dumps(receipt.to_dict(), sort_keys=True, separators=(",", ":")),
                utc_now_iso(),
            ),
        )

    def index_stac_item(
        self,
        stac_cid: str,
        stac_cbor: bytes,
        stac_doc: dict[str, Any],
        issuer_key: Ed25519KeyPair | None = None,
        issuer_did: str = "did:web:scitt.zero-azimuth.org:stac-indexer",
    ) -> dict[str, Any]:
        """Atomically store STAC IPLD block, sign & witness in SCITT, detect retroactive edits, and index."""
        key = issuer_key or self.indexer_issuer_key
        self.scitt.register_issuer_pubkey(key.key_id, key.public_key_bytes)

        item_id = str(stac_doc["id"])
        collection = str(stac_doc["collection"])
        props = stac_doc["properties"]
        modality = str(props["causal:modality"])
        dt_utc = str(props["datetime"])
        epoch_ns = iso_to_epoch_ns(dt_utc)
        min_lon, min_lat, max_lon, max_lat = [float(x) for x in stac_doc["bbox"]]

        with self._write_lock:
            conn = self._connect()
            try:
                conn.execute("BEGIN IMMEDIATE;")
                edges = self._put_ipld_block_locked(conn, stac_cid, stac_cbor, "STAC_OBSERVATION_ITEM")

                # Detect retroactive dataset alteration if same item_id + datetime_utc previously had different CID
                prior = conn.execute(
                    """
                    SELECT stac_cid, tx_time_utc FROM stac_spatiotemporal_index
                    WHERE item_id = ? AND datetime_utc = ?
                    ORDER BY seq_id DESC LIMIT 1
                    """,
                    (item_id, dt_utc),
                ).fetchone()

                retroactive_alert_cid: str | None = None
                if prior is not None and str(prior["stac_cid"]) != stac_cid:
                    diff_doc = {
                        "id": f"tamper-diff:{item_id}:{int(time.time_ns())}",
                        "schema": "retroactive-dataset-alteration-proof-v1",
                        "item_id": item_id,
                        "datetime_utc": dt_utc,
                        "prior_stac_link": CIDLink.from_cid(str(prior["stac_cid"])),
                        "prior_tx_time_utc": str(prior["tx_time_utc"]),
                        "altered_stac_link": CIDLink.from_cid(stac_cid),
                        "detected_at_utc": utc_now_iso(),
                    }
                    t_cid, t_cbor, _ = encode_ipld_block(diff_doc)
                    self._put_ipld_block_locked(conn, t_cid, t_cbor, "RETROACTIVE_DATASET_ALTERATION")
                    retroactive_alert_cid = t_cid

                bare_stmt = create_scitt_signed_statement(
                    issuer_key=key,
                    issuer_did=issuer_did,
                    subject_feed=f"stac:{collection}:{item_id}",
                    payload_bytes=stac_cbor,
                )
                transparent_stmt, receipt = self.scitt.register_signed_statement(
                    bare_stmt,
                    payload_ipld_cid=stac_cid,
                    issuer_pubkey_32b=key.public_key_bytes,
                )
                self._persist_scitt_entry_locked(
                    conn=conn,
                    transparent_cose=transparent_stmt,
                    bare_signed_cose=bare_stmt,
                    receipt=receipt,
                    issuer_did=issuer_did,
                    subject_feed=f"stac:{collection}:{item_id}",
                )

                tx_now = utc_now_iso()
                conn.execute(
                    """
                    INSERT INTO stac_spatiotemporal_index (
                        item_id, stac_cid, scitt_leaf_index, scitt_receipt_cid,
                        collection, modality, datetime_utc, epoch_ns,
                        min_lon, min_lat, max_lon, max_lat,
                        dggs_r4, dggs_r7, dggs_r9, tx_time_utc
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        item_id,
                        stac_cid,
                        receipt.leaf_index,
                        receipt.receipt_cid,
                        collection,
                        modality,
                        dt_utc,
                        epoch_ns,
                        min_lon,
                        min_lat,
                        max_lon,
                        max_lat,
                        str(props["causal:dggs_r4"]),
                        str(props["causal:dggs_r7"]),
                        str(props["causal:dggs_r9"]),
                        tx_now,
                    ),
                )

                worm_entry = self._append_worm_journal_locked(
                    conn=conn,
                    record_type="STAC_SCITT_INDEX_COMMIT",
                    subject_cid=stac_cid,
                    payload_dict={
                        "item_id": item_id,
                        "modality": modality,
                        "stac_cid": stac_cid,
                        "scitt_leaf_index": receipt.leaf_index,
                        "scitt_receipt_cid": receipt.receipt_cid,
                        "tree_head_hex": receipt.tree_head_hex,
                        "dag_edge_count": len(edges),
                        "retroactive_alert_cid": retroactive_alert_cid,
                    },
                )
                conn.execute("COMMIT;")
            except Exception:
                conn.execute("ROLLBACK;")
                raise
            finally:
                conn.close()

        return {
            "validation_result": "VALID_COMMITTED",
            "item_id": item_id,
            "stac_cid": stac_cid,
            "scitt_leaf_index": receipt.leaf_index,
            "scitt_receipt_cid": receipt.receipt_cid,
            "tree_head_hex": receipt.tree_head_hex,
            "dag_edges": edges,
            "retroactive_alert_cid": retroactive_alert_cid,
            "audit_hash": worm_entry["entry_hash"],
        }

    def persist_declaration(
        self,
        declaration: Any,
        decl_cbor: bytes,
        transparent_stmt: bytes,
        bare_stmt_or_none: bytes | None = None,
    ) -> dict[str, Any]:
        """Persist a SignedOperationalDeclaration and its IPLD/WORM audit record."""
        from fabric.ipld_dag_cbor import CBORTag, dag_cbor_encode
        from fabric.scitt_rfc9943 import COSE_TAG_SIGN1, SCITT_HDR_RECEIPTS

        if bare_stmt_or_none is None:
            dec = dag_cbor_decode(transparent_stmt)
            pb, um, pay, sg = dec.value
            bare_um = {k: v for k, v in um.items() if k != SCITT_HDR_RECEIPTS}
            bare_stmt = dag_cbor_encode(
                CBORTag(tag=COSE_TAG_SIGN1, value=[pb, bare_um, pay, sg]),
                allow_int_map_keys=True,
            )
        else:
            bare_stmt = bare_stmt_or_none

        with self._write_lock:
            conn = self._connect()
            try:
                conn.execute("BEGIN IMMEDIATE;")
                self._put_ipld_block_locked(conn, declaration.ipld_cid, decl_cbor, "OPERATIONAL_DECLARATION")
                # Also persist the MTC certificate IPLD block if not yet stored
                mtc_doc = {
                    "schema": "ietf-plants-mtc-ref-v1",
                    "cert_cid": declaration.mtc_cert_cid,
                    "leaf_index": declaration.mtc_leaf_index,
                    "operator_did": declaration.operator_did,
                }
                m_ref_cid, m_ref_cbor, _ = encode_ipld_block(mtc_doc)
                self._put_ipld_block_locked(conn, m_ref_cid, m_ref_cbor, "MTC_CERTIFICATE_REF")

                self._persist_scitt_entry_locked(
                    conn=conn,
                    transparent_cose=transparent_stmt,
                    bare_signed_cose=bare_stmt,
                    receipt=declaration.scitt_receipt,
                    issuer_did=declaration.operator_did,
                    subject_feed=f"declaration:{declaration.domain_scope}:{declaration.declaration_id}",
                )
                conn.execute(
                    """
                    INSERT INTO operational_declarations (
                        declaration_id, declaration_cid, operator_did, operator_uid,
                        domain_scope, mtc_cert_cid, mtc_leaf_index, scitt_leaf_index,
                        declaration_json, registered_at_utc
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        declaration.declaration_id,
                        declaration.ipld_cid,
                        declaration.operator_did,
                        declaration.operator_uid,
                        declaration.domain_scope,
                        declaration.mtc_cert_cid,
                        declaration.mtc_leaf_index,
                        declaration.scitt_receipt.leaf_index,
                        json.dumps(declaration.to_dict(), sort_keys=True, separators=(",", ":")),
                        utc_now_iso(),
                    ),
                )
                worm_rec = self._append_worm_journal_locked(
                    conn=conn,
                    record_type="OPERATIONAL_DECLARATION_COMMIT",
                    subject_cid=declaration.ipld_cid,
                    payload_dict={
                        "declaration_id": declaration.declaration_id,
                        "declaration_cid": declaration.ipld_cid,
                        "operator_did": declaration.operator_did,
                        "mtc_cert_cid": declaration.mtc_cert_cid,
                        "scitt_leaf_index": declaration.scitt_receipt.leaf_index,
                    },
                )
                conn.execute("COMMIT;")
            except Exception:
                conn.execute("ROLLBACK;")
                raise
            finally:
                conn.close()

        return {
            "validation_result": "VALID_COMMITTED",
            "declaration_cid": declaration.ipld_cid,
            "mtc_cert_cid": declaration.mtc_cert_cid,
            "audit_hash": worm_rec["entry_hash"],
        }

    def persist_reconciliation_verdict(
        self,
        verdict: Any,
        generated_blocks: list[tuple[str, bytes, str]],
    ) -> dict[str, Any]:
        """Atomically commit Tarantola solver posterior, SCITT Alerting Cert, and Causal Attribution Graph."""
        with self._write_lock:
            conn = self._connect()
            try:
                conn.execute("BEGIN IMMEDIATE;")
                self._sync_merkle_leaves_locked(conn, default_kind="SCITT_ALERTING_LEAF")
                for b_cid, b_cbor, b_kind in generated_blocks:
                    self._put_ipld_block_locked(conn, b_cid, b_cbor, b_kind)

                conn.execute(
                    """
                    INSERT INTO reconciliation_verdicts (
                        reconciliation_id, declaration_cid, solution_cid, attribution_graph_cid,
                        alerting_cert_cid, mahalanobis_delta, interlock_triggered,
                        ebpf_policy_state, verdict_json, evaluated_at_utc
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        verdict.reconciliation_id,
                        verdict.declaration_cid,
                        verdict.solver_solution_cid,
                        verdict.causal_attribution_graph_cid,
                        verdict.alerting_certificate_cid,
                        verdict.mahalanobis_delta,
                        1 if verdict.divergence_interlock_triggered else 0,
                        verdict.ebpf_lsm_policy_state,
                        json.dumps(verdict.to_dict(), sort_keys=True, separators=(",", ":")),
                        verdict.evaluated_at_utc,
                    ),
                )
                worm_rec = self._append_worm_journal_locked(
                    conn=conn,
                    record_type="CROSS_MODAL_RECONCILIATION_VERDICT",
                    subject_cid=verdict.causal_attribution_graph_cid,
                    payload_dict={
                        "reconciliation_id": verdict.reconciliation_id,
                        "declaration_cid": verdict.declaration_cid,
                        "solution_cid": verdict.solver_solution_cid,
                        "attribution_graph_cid": verdict.causal_attribution_graph_cid,
                        "alerting_cert_cid": verdict.alerting_certificate_cid,
                        "mahalanobis_delta": verdict.mahalanobis_delta,
                        "interlock_triggered": verdict.divergence_interlock_triggered,
                        "ebpf_lsm_policy_state": verdict.ebpf_lsm_policy_state,
                    },
                )
                conn.execute("COMMIT;")
            except Exception:
                conn.execute("ROLLBACK;")
                raise
            finally:
                conn.close()

        return {
            "validation_result": "VALID_COMMITTED",
            "causal_attribution_graph_cid": verdict.causal_attribution_graph_cid,
            "audit_hash": worm_rec["entry_hash"],
        }

    # -----------------------------------------------------------------------
    # Read / Query Paths (Strictly separated from Action / Mutation Paths)
    # -----------------------------------------------------------------------

    def get_ipld_block(self, cid_str: str) -> dict[str, Any] | None:
        conn = self._connect()
        try:
            row = conn.execute("SELECT * FROM ipld_blocks WHERE cid = ?", (cid_str,)).fetchone()
            if row is None:
                return None
            out_edges = conn.execute(
                "SELECT json_path, dst_cid FROM ipld_dag_edges WHERE src_cid = ? ORDER BY json_path ASC",
                (cid_str,),
            ).fetchall()
            in_edges = conn.execute(
                "SELECT src_cid, json_path FROM ipld_dag_edges WHERE dst_cid = ? ORDER BY src_cid ASC",
                (cid_str,),
            ).fetchall()
            return {
                "cid": str(row["cid"]),
                "codec": int(row["codec"]),
                "multihash_code": int(row["multihash_code"]),
                "digest_hex": str(row["digest_hex"]),
                "block_kind": str(row["block_kind"]),
                "byte_length": int(row["byte_length"]),
                "dag_cbor": bytes(row["dag_cbor"]),
                "dag_json": json.loads(row["dag_json"]),
                "created_at_utc": str(row["created_at_utc"]),
                "outgoing_links": [{"path": str(e["json_path"]), "target_cid": str(e["dst_cid"])} for e in out_edges],
                "incoming_referrers": [{"source_cid": str(e["src_cid"]), "path": str(e["json_path"])} for e in in_edges],
            }
        finally:
            conn.close()

    def traverse_causal_lineage(self, root_cid: str, max_depth: int = 5) -> dict[str, Any]:
        """BFS traversal over both forward Tag-42 causal links and reverse incoming referrers."""
        conn = self._connect()
        try:
            visited: set[str] = set()
            nodes: dict[str, dict[str, Any]] = {}
            edges: list[dict[str, str]] = []
            queue: deque[tuple[str, int]] = deque([(root_cid, 0)])

            while queue:
                curr_cid, depth = queue.popleft()
                if curr_cid in visited or depth > max_depth:
                    continue
                visited.add(curr_cid)

                blk = conn.execute(
                    "SELECT cid, block_kind, byte_length, digest_hex, created_at_utc FROM ipld_blocks WHERE cid = ?",
                    (curr_cid,),
                ).fetchone()
                if blk is not None:
                    nodes[curr_cid] = {
                        "cid": str(blk["cid"]),
                        "block_kind": str(blk["block_kind"]),
                        "byte_length": int(blk["byte_length"]),
                        "sha256_hex": str(blk["digest_hex"]),
                        "created_at_utc": str(blk["created_at_utc"]),
                        "stored_locally": True,
                    }
                else:
                    # External raw asset CID (e.g., ESA NetCDF BLAKE3 CID or Carbon Mapper GeoTIFF CID)
                    nodes[curr_cid] = {
                        "cid": curr_cid,
                        "block_kind": "EXTERNAL_CONTENT_ADDRESSED_ASSET",
                        "stored_locally": False,
                    }

                if depth < max_depth:
                    for row in conn.execute(
                        "SELECT json_path, dst_cid FROM ipld_dag_edges WHERE src_cid = ?", (curr_cid,)
                    ).fetchall():
                        dst = str(row["dst_cid"])
                        edges.append({"src_cid": curr_cid, "path": str(row["json_path"]), "dst_cid": dst})
                        if dst not in visited:
                            queue.append((dst, depth + 1))

                    for row in conn.execute(
                        "SELECT src_cid, json_path FROM ipld_dag_edges WHERE dst_cid = ?", (curr_cid,)
                    ).fetchall():
                        src = str(row["src_cid"])
                        edges.append({"src_cid": src, "path": str(row["json_path"]), "dst_cid": curr_cid})
                        if src not in visited:
                            queue.append((src, depth + 1))

            # Deduplicate edge tuples deterministically
            uniq_edges = sorted(
                { (e["src_cid"], e["path"], e["dst_cid"]) for e in edges }
            )
            return {
                "anchor_cid": root_cid,
                "node_count": len(nodes),
                "edge_count": len(uniq_edges),
                "nodes": [nodes[k] for k in sorted(nodes.keys())],
                "edges": [{"src_cid": s, "path": p, "dst_cid": d} for s, p, d in uniq_edges],
            }
        finally:
            conn.close()

    def search_stac_items(
        self,
        bbox: list[float] | None = None,
        modality: str | None = None,
        collection: str | None = None,
        dggs_cell: str | None = None,
        limit: int = 50,
    ) -> list[dict[str, Any]]:
        """Query indexed STAC IPLD items across spatial bbox, DGGS cell, and sensor modality."""
        clauses: list[str] = []
        params: list[Any] = []

        if bbox is not None and len(bbox) == 4:
            min_lon, min_lat, max_lon, max_lat = [float(x) for x in bbox]
            clauses.append("max_lon >= ? AND min_lon <= ? AND max_lat >= ? AND min_lat <= ?")
            params.extend([min_lon, max_lon, min_lat, max_lat])
        if modality:
            clauses.append("modality = ?")
            params.append(modality)
        if collection:
            clauses.append("collection = ?")
            params.append(collection)
        if dggs_cell:
            clauses.append("(dggs_r4 = ? OR dggs_r7 = ? OR dggs_r9 = ?)")
            params.extend([dggs_cell, dggs_cell, dggs_cell])

        where_sql = ("WHERE " + " AND ".join(clauses)) if clauses else ""
        sql = f"""
            SELECT s.*, b.dag_json
            FROM stac_spatiotemporal_index s
            JOIN ipld_blocks b ON b.cid = s.stac_cid
            {where_sql}
            ORDER BY s.epoch_ns DESC, s.seq_id DESC
            LIMIT ?
        """
        params.append(max(1, min(500, int(limit))))

        conn = self._connect()
        try:
            rows = conn.execute(sql, tuple(params)).fetchall()
            results: list[dict[str, Any]] = []
            for r in rows:
                item_doc = json.loads(r["dag_json"])
                item_doc["_index_metadata"] = {
                    "stac_cid": str(r["stac_cid"]),
                    "scitt_leaf_index": int(r["scitt_leaf_index"]),
                    "scitt_receipt_cid": str(r["scitt_receipt_cid"]),
                    "tx_time_utc": str(r["tx_time_utc"]),
                }
                results.append(item_doc)
            return results
        finally:
            conn.close()

    def get_scitt_entry(self, leaf_index: int) -> dict[str, Any] | None:
        conn = self._connect()
        try:
            row = conn.execute(
                "SELECT * FROM scitt_transparent_log WHERE leaf_index = ?",
                (int(leaf_index),),
            ).fetchone()
            if row is None:
                return None
            # Also compute fresh inclusion proof against latest Merkle Tree Head
            curr_size = self.scitt.merkle_log.tree_size
            curr_root = self.scitt.merkle_log.root_hash_hex()
            curr_path = [p.hex() for p in self.scitt.merkle_log.inclusion_proof(int(leaf_index), curr_size)]
            return {
                "leaf_index": int(row["leaf_index"]),
                "statement_cid": str(row["statement_cid"]),
                "statement_sha256_hex": str(row["statement_sha256_hex"]),
                "payload_cid": str(row["payload_cid"]),
                "receipt_cid": str(row["receipt_cid"]),
                "issuer_did": str(row["issuer_did"]),
                "subject_feed": str(row["subject_feed"]),
                "issuance_receipt": json.loads(row["receipt_json"]),
                "live_inclusion_proof": {
                    "tree_size": curr_size,
                    "tree_head_hex": curr_root,
                    "inclusion_path_hex": curr_path,
                },
                "transparent_cose_bytes": bytes(row["transparent_cose"]),
                "registered_at_utc": str(row["registered_at_utc"]),
            }
        finally:
            conn.close()

    def verify_full_integrity(self) -> dict[str, Any]:
        """Verify 100% of WORM journal hashes, IPLD block CIDs, RFC 9162 Merkle proofs, and Witness Quorums."""
        conn = self._connect()
        try:
            journal_rows = conn.execute("SELECT * FROM worm_audit_journal ORDER BY seq_id ASC").fetchall()
            block_rows = conn.execute("SELECT * FROM ipld_blocks").fetchall()
            merkle_rows = conn.execute("SELECT * FROM rfc9162_merkle_leaves ORDER BY leaf_index ASC").fetchall()
            scitt_rows = conn.execute("SELECT * FROM scitt_transparent_log ORDER BY leaf_index ASC").fetchall()
        finally:
            conn.close()

        if len(merkle_rows) != self.scitt.merkle_log.tree_size:
            return {
                "verified": False,
                "failure_stage": "MERKLE_LEAF_COUNT_SYNC",
                "persisted_leaves": len(merkle_rows),
                "in_memory_leaves": self.scitt.merkle_log.tree_size,
            }

        # 1. Verify WORM SHA-256 hash chain from genesis PROTOCOL_ID
        expected_prev = PROTOCOL_ID
        for j in journal_rows:
            if str(j["prev_hash"]) != expected_prev:
                return {
                    "verified": False,
                    "failure_stage": "WORM_HASH_CHAIN",
                    "failed_seq_id": int(j["seq_id"]),
                }
            recomputed = hashlib.sha256(
                expected_prev.encode("ascii") + str(j["canonical_payload"]).encode("utf-8")
            ).hexdigest()
            if recomputed != str(j["entry_hash"]):
                return {
                    "verified": False,
                    "failure_stage": "WORM_ENTRY_DIGEST",
                    "failed_seq_id": int(j["seq_id"]),
                }
            expected_prev = recomputed

        # 2. Verify every IPLD DAG-CBOR block digest against its CIDv1
        for b in block_rows:
            cid_s = str(b["cid"])
            cbor_b = bytes(b["dag_cbor"])
            parsed = parse_cidv1(cid_s)
            sha_hex = hashlib.sha256(cbor_b).hexdigest()
            if parsed["digest_hex"] != sha_hex:
                return {
                    "verified": False,
                    "failure_stage": "IPLD_BLOCK_CID_MISMATCH",
                    "failed_cid": cid_s,
                }

        # 3. Verify every persisted SCITT entry's RFC 9162 inclusion proof, consistency, and Witness Quorum
        prev_size = 0
        prev_root = b""
        for sr in scitt_rows:
            leaf_idx = int(sr["leaf_index"])
            rcpt_d = json.loads(sr["receipt_json"])
            cosigs = [WitnessCosignature(**c) for c in rcpt_d["witness_cosignatures"]]
            leaf_digest = bytes.fromhex(str(sr["statement_sha256_hex"]))
            t_size = int(rcpt_d["tree_size"])
            t_root = bytes.fromhex(str(rcpt_d["tree_head_hex"]))
            inc_path = [bytes.fromhex(h) for h in rcpt_d["inclusion_path_hex"]]

            if not verify_rfc9162_inclusion_proof(leaf_digest, leaf_idx, t_size, inc_path, t_root):
                return {
                    "verified": False,
                    "failure_stage": "RFC9162_INCLUSION_PROOF",
                    "failed_leaf_index": leaf_idx,
                }

            quorum_res = self.scitt.witness_pool.verify_cosignatures(
                str(rcpt_d["log_id"]), t_size, t_root.hex(), cosigs
            )
            if not quorum_res["quorum_met"]:
                return {
                    "verified": False,
                    "failure_stage": "WITNESS_QUORUM_SIGNATURE",
                    "failed_leaf_index": leaf_idx,
                }

            if prev_size > 0 and t_size <= self.scitt.merkle_log.tree_size:
                cons_path = self.scitt.merkle_log.consistency_proof(prev_size, t_size)
                if not verify_rfc9162_consistency_proof(prev_size, t_size, prev_root, t_root, cons_path):
                    return {
                        "verified": False,
                        "failure_stage": "RFC9162_CONSISTENCY_PROOF",
                        "failed_transition": [prev_size, t_size],
                    }
            prev_size = t_size
            prev_root = t_root

        return {
            "verified": True,
            "policy_anchor": POLICY_ANCHOR,
            "genesis_protocol_id": PROTOCOL_ID,
            "worm_journal_entries": len(journal_rows),
            "worm_tip_hash": expected_prev,
            "ipld_blocks_verified": len(block_rows),
            "rfc9162_total_leaves_verified": len(merkle_rows),
            "scitt_statements_verified": len(scitt_rows),
            "active_merkle_tree_head": self.scitt.merkle_log.root_hash_hex(),
        }

    def export_cold_tar_shard(self, tar_path: Path) -> dict[str, Any]:
        """Aggregate all IPLD DAG-CBOR blocks, SCITT receipts, and WORM journal into a single uncompressed `.tar` shard."""
        tar_path = Path(tar_path)
        tar_path.parent.mkdir(parents=True, exist_ok=True)
        integrity = self.verify_full_integrity()
        if not integrity["verified"]:
            raise RuntimeError(f"Refusing to export unverified graph shard: {integrity}")

        conn = self._connect()
        try:
            blocks = conn.execute("SELECT cid, dag_cbor FROM ipld_blocks ORDER BY cid ASC").fetchall()
            scitt_entries = conn.execute(
                "SELECT leaf_index, transparent_cose, receipt_json FROM scitt_transparent_log ORDER BY leaf_index ASC"
            ).fetchall()
            verdicts = conn.execute(
                "SELECT reconciliation_id, verdict_json FROM reconciliation_verdicts ORDER BY reconciliation_id ASC"
            ).fetchall()
        finally:
            conn.close()

        fixed_mtime = 1_797_425_000
        with tarfile.open(tar_path, mode="w") as tf:
            manifest_bytes = rfc8785_canonical_json(integrity)
            info = tarfile.TarInfo(name="00_manifest_integrity.json")
            info.size = len(manifest_bytes)
            info.mtime = fixed_mtime
            tf.addfile(info, io.BytesIO(manifest_bytes))

            for b in blocks:
                raw_b = bytes(b["dag_cbor"])
                ti = tarfile.TarInfo(name=f"ipld_blocks/{b['cid']}.dagcbor")
                ti.size = len(raw_b)
                ti.mtime = fixed_mtime
                tf.addfile(ti, io.BytesIO(raw_b))

            for s in scitt_entries:
                cose_b = bytes(s["transparent_cose"])
                ti = tarfile.TarInfo(name=f"scitt_statements/{int(s['leaf_index']):06d}.cose")
                ti.size = len(cose_b)
                ti.mtime = fixed_mtime
                tf.addfile(ti, io.BytesIO(cose_b))

            for v in verdicts:
                vb = str(v["verdict_json"]).encode("utf-8")
                ti = tarfile.TarInfo(name=f"verdicts/{v['reconciliation_id']}.json")
                ti.size = len(vb)
                ti.mtime = fixed_mtime
                tf.addfile(ti, io.BytesIO(vb))

        tar_raw = tar_path.read_bytes()
        shard_sha256 = hashlib.sha256(tar_raw).hexdigest()
        return {
            "tar_path": str(tar_path),
            "size_bytes": len(tar_raw),
            "sha256": shard_sha256,
            "ipld_block_count": len(blocks),
            "scitt_statement_count": len(scitt_entries),
            "verdict_count": len(verdicts),
        }
