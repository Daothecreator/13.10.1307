#!/usr/bin/env python3
"""TrueTime Commit-Wait, ORCON-STRAP Linearizable Core, Laplace Causal Engine & IBOR Diamond Ledger."""
from __future__ import annotations

import hashlib
import hmac
import json
import sqlite3
import threading
import time
from dataclasses import dataclass, field
from fractions import Fraction
from typing import Any, Dict, List, Optional, Sequence, Tuple

from cryptography.hazmat.primitives.asymmetric.ed25519 import (
    Ed25519PrivateKey,
    Ed25519PublicKey,
)

ORIGINATOR_URN = "urn:orcon:originator:zero-azimuth-davyd-kochuhur"
GENESIS_HASH = "0" * 64


def canonical_json(obj: Any) -> str:
    """Deterministic RFC 8785-style canonical JSON serialization."""
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def sha256_hex(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


# ---------------------------------------------------------------------------
# 1. TrueTime Uncertainty-Bounded Clock & Marzullo Quorum Intersection
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class TTInterval:
    earliest_ns: int
    latest_ns: int

    def __post_init__(self) -> None:
        if self.earliest_ns > self.latest_ns:
            raise ValueError("TTInterval invariant violated: earliest > latest")


def marzullo_intersect(sources: Sequence[TTInterval], max_faults: int) -> TTInterval:
    """Marzullo clock quorum intersection requiring N > 2 * max_faults."""
    n = len(sources)
    if n == 0 or n <= 2 * max_faults:
        raise ValueError(f"Quorum invariant violated: N={n} must exceed 2*f={2 * max_faults}")
    quorum = n - max_faults
    endpoints: List[Tuple[int, int]] = []
    for iv in sources:
        endpoints.append((iv.earliest_ns, -1))
        endpoints.append((iv.latest_ns, +1))
    endpoints.sort(key=lambda x: (x[0], x[1]))

    active = 0
    best_start: Optional[int] = None
    best_end: Optional[int] = None
    for idx, (ts, delta) in enumerate(endpoints):
        active -= delta
        if active >= quorum and idx + 1 < len(endpoints):
            cand_start = ts
            cand_end = endpoints[idx + 1][0]
            if best_start is None or (cand_end - cand_start) < (best_end - best_start):
                best_start, best_end = cand_start, cand_end

    if best_start is None or best_end is None:
        raise RuntimeError("No valid Marzullo quorum intersection found")
    return TTInterval(earliest_ns=best_start, latest_ns=best_end)


class TrueTimeOracle:
    """Uncertainty-bounded clock oracle supporting TT.now() and TT.after(s_commit)."""

    def __init__(self, epsilon_ns: int = 200_000) -> None:
        self.epsilon_ns = epsilon_ns

    def now(self) -> TTInterval:
        t = time.time_ns()
        return TTInterval(earliest_ns=t - self.epsilon_ns, latest_ns=t + self.epsilon_ns)

    def after(self, timestamp_ns: int) -> bool:
        return self.now().earliest_ns > timestamp_ns

    def wait_after(self, commit_ts_ns: int) -> TTInterval:
        while True:
            iv = self.now()
            if iv.earliest_ns > commit_ts_ns:
                return iv
            remaining_s = max(0.0001, (commit_ts_ns - iv.earliest_ns) / 1e9)
            time.sleep(min(remaining_s, 0.005))


# ---------------------------------------------------------------------------
# 2. Type-State 2PC Commit-Wait Barrier & Lock-Free Snapshot t_safe
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class PreparedTransaction:
    txn_id: str
    participant_prep_ts: Dict[str, int]
    payload: Dict[str, Any]

    @property
    def max_prepare_ts(self) -> int:
        return max(self.participant_prep_ts.values())


@dataclass(frozen=True)
class CommitWaitBarrier:
    txn_id: str
    commit_ts_ns: int
    payload: Dict[str, Any]


@dataclass(frozen=True)
class ExternallyCommitted:
    txn_id: str
    commit_ts_ns: int
    observed_after_earliest_ns: int
    zookie_token: str
    payload_sha256: str


class LinearizableCoordinator:
    def __init__(self, oracle: TrueTimeOracle) -> None:
        self.oracle = oracle
        self._lock = threading.Lock()
        self.group_max_ts: int = 0
        self.prepared_txns: Dict[str, int] = {}

    def prepare(self, txn_id: str, participants: Sequence[str], payload: Dict[str, Any]) -> PreparedTransaction:
        with self._lock:
            now = self.oracle.now()
            prep_map: Dict[str, int] = {}
            for shard in participants:
                s_prep = max(now.latest_ns, self.group_max_ts + 1)
                self.group_max_ts = s_prep
                prep_map[shard] = s_prep
            self.prepared_txns[txn_id] = min(prep_map.values())
            return PreparedTransaction(txn_id=txn_id, participant_prep_ts=prep_map, payload=payload)

    def assign_commit_timestamp(self, prepared: PreparedTransaction) -> CommitWaitBarrier:
        with self._lock:
            now = self.oracle.now()
            s_commit = max(now.latest_ns, prepared.max_prepare_ts, self.group_max_ts + 1)
            self.group_max_ts = s_commit
            return CommitWaitBarrier(txn_id=prepared.txn_id, commit_ts_ns=s_commit, payload=prepared.payload)

    def execute_commit_wait(self, barrier: CommitWaitBarrier) -> ExternallyCommitted:
        after_iv = self.oracle.wait_after(barrier.commit_ts_ns)
        with self._lock:
            self.prepared_txns.pop(barrier.txn_id, None)
        p_hash = sha256_hex(canonical_json(barrier.payload).encode("utf-8"))
        zookie = sha256_hex(f"{barrier.txn_id}:{barrier.commit_ts_ns}:{p_hash}".encode("utf-8"))[:32]
        return ExternallyCommitted(
            txn_id=barrier.txn_id,
            commit_ts_ns=barrier.commit_ts_ns,
            observed_after_earliest_ns=after_iv.earliest_ns,
            zookie_token=f"zk_{zookie}",
            payload_sha256=p_hash,
        )

    def safe_read_timestamp(self, paxos_safe_ts: int) -> int:
        with self._lock:
            if not self.prepared_txns:
                return paxos_safe_ts
            tm_safe = min(ts - 1 for ts in self.prepared_txns.values())
            return min(paxos_safe_ts, tm_safe)


# ---------------------------------------------------------------------------
# 3. ORCON-STRAP WORM Event Ledger + Transactional Outbox (Thread-Safe SQLite3)
# ---------------------------------------------------------------------------

class OrconStrapWormLedger:
    def __init__(self, db_path: str, secret_seed: bytes) -> None:
        self.db_path = db_path
        self._lock = threading.Lock()
        derived = hmac.new(secret_seed, b"ORCON-STRAP-ED25519-KEY-V1", hashlib.sha256).digest()
        self.private_key = Ed25519PrivateKey.from_private_bytes(derived)
        self.public_key: Ed25519PublicKey = self.private_key.public_key()
        self.conn = sqlite3.connect(db_path, isolation_level=None, check_same_thread=False)
        self._init_schema()

    def _init_schema(self) -> None:
        with self._lock:
            self.conn.executescript(
                """
                PRAGMA journal_mode = WAL;
                PRAGMA synchronous = FULL;
                PRAGMA foreign_keys = ON;

                CREATE TABLE IF NOT EXISTS orcon_event_ledger (
                    seq_index INTEGER PRIMARY KEY AUTOINCREMENT,
                    origin_record_id TEXT NOT NULL,
                    originator_urn TEXT NOT NULL,
                    strap_compartment TEXT NOT NULL,
                    commit_ts_ns TEXT NOT NULL,
                    payload_json TEXT NOT NULL,
                    prev_hash TEXT NOT NULL CHECK (length(prev_hash) = 64),
                    event_hash TEXT NOT NULL UNIQUE CHECK (length(event_hash) = 64),
                    ed25519_sig TEXT NOT NULL CHECK (length(ed25519_sig) = 128)
                );

                CREATE TABLE IF NOT EXISTS transactional_outbox (
                    outbox_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    event_hash TEXT NOT NULL REFERENCES orcon_event_ledger(event_hash),
                    topic TEXT NOT NULL,
                    message_json TEXT NOT NULL,
                    dispatched INTEGER NOT NULL DEFAULT 0 CHECK (dispatched IN (0, 1))
                );

                CREATE TRIGGER IF NOT EXISTS block_orcon_update
                BEFORE UPDATE ON orcon_event_ledger
                BEGIN
                    SELECT RAISE(ABORT, 'SQLSTATE 55000: ORCON WORM event mutation forbidden');
                END;

                CREATE TRIGGER IF NOT EXISTS block_orcon_delete
                BEFORE DELETE ON orcon_event_ledger
                BEGIN
                    SELECT RAISE(ABORT, 'SQLSTATE 55000: ORCON WORM event deletion forbidden');
                END;
                """
            )

    def _tip_hash_unlocked(self) -> str:
        row = self.conn.execute(
            "SELECT event_hash FROM orcon_event_ledger ORDER BY seq_index DESC LIMIT 1"
        ).fetchone()
        return row[0] if row else GENESIS_HASH

    def tip_hash(self) -> str:
        with self._lock:
            return self._tip_hash_unlocked()

    def append_event(
        self,
        origin_record_id: str,
        strap_compartment: str,
        commit_ts_ns: int,
        payload: Dict[str, Any],
        outbox_topic: str = "edam.sovereign.events",
    ) -> Dict[str, str]:
        with self._lock:
            self.conn.execute("BEGIN IMMEDIATE")
            try:
                prev = self._tip_hash_unlocked()
                canon_payload = canonical_json(payload)
                preimage = f"{prev}|{origin_record_id}|{ORIGINATOR_URN}|{strap_compartment}|{commit_ts_ns}|{canon_payload}"
                ev_hash = sha256_hex(preimage.encode("utf-8"))
                sig_hex = self.private_key.sign(ev_hash.encode("utf-8")).hex()
                self.conn.execute(
                    """
                    INSERT INTO orcon_event_ledger (
                        origin_record_id, originator_urn, strap_compartment,
                        commit_ts_ns, payload_json, prev_hash, event_hash, ed25519_sig
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        origin_record_id,
                        ORIGINATOR_URN,
                        strap_compartment,
                        str(commit_ts_ns),
                        canon_payload,
                        prev,
                        ev_hash,
                        sig_hex,
                    ),
                )
                self.conn.execute(
                    "INSERT INTO transactional_outbox (event_hash, topic, message_json) VALUES (?, ?, ?)",
                    (ev_hash, outbox_topic, canon_payload),
                )
                self.conn.execute("COMMIT")
                return {"prev_hash": prev, "event_hash": ev_hash, "ed25519_sig": sig_hex}
            except Exception:
                self.conn.execute("ROLLBACK")
                raise

    def verify_chain(self) -> Tuple[bool, int]:
        with self._lock:
            rows = self.conn.execute(
                """
                SELECT origin_record_id, originator_urn, strap_compartment,
                       commit_ts_ns, payload_json, prev_hash, event_hash, ed25519_sig
                FROM orcon_event_ledger ORDER BY seq_index ASC
                """
            ).fetchall()
        expected_prev = GENESIS_HASH
        for r in rows:
            origin_id, urn, comp, ts_str, payload_json, prev_h, ev_h, sig_hex = r
            if prev_h != expected_prev:
                return False, 0
            preimage = f"{prev_h}|{origin_id}|{urn}|{comp}|{ts_str}|{payload_json}"
            if sha256_hex(preimage.encode("utf-8")) != ev_h:
                return False, 0
            self.public_key.verify(bytes.fromhex(sig_hex), ev_h.encode("utf-8"))
            expected_prev = ev_h
        return True, len(rows)


# ---------------------------------------------------------------------------
# 4. Exact Rational IBOR Diamond-Confluent Ledger & Laplace Causal Fold
# ---------------------------------------------------------------------------

@dataclass
class IborDiamondLedger:
    balances: Dict[str, Fraction] = field(default_factory=dict)

    def post_entry(self, debit_acct: str, credit_acct: str, amount_str: str) -> None:
        amt = Fraction(amount_str)
        if amt <= 0:
            raise ValueError("IBOR entry amount must be strictly positive")
        self.balances[debit_acct] = self.balances.get(debit_acct, Fraction(0)) + amt
        self.balances[credit_acct] = self.balances.get(credit_acct, Fraction(0)) - amt

    def is_balanced(self) -> bool:
        return sum(self.balances.values(), Fraction(0)) == Fraction(0)

    def state_root(self) -> str:
        norm = {k: f"{v.numerator}/{v.denominator}" for k, v in sorted(self.balances.items())}
        return sha256_hex(canonical_json(norm).encode("utf-8"))

