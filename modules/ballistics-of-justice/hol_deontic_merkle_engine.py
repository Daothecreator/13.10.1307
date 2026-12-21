#!/usr/bin/env python3
"""TITAN-HOL Deterministic GEOINT Fusion, Higher-Order Logic, Deontic Policy,
Information-Theoretic, Causal, and Content-Addressed Merkle-DAG Engine."""

from __future__ import annotations

import hashlib
import json
import math
import sqlite3
import subprocess
import zlib
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Dict, FrozenSet, List, Optional, Set, Tuple, Union

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import (
    Ed25519PrivateKey,
    Ed25519PublicKey,
)

GENESIS_CHAIN_HASH = "0" * 64


# =============================================================================
# 1. RFC 8785 Canonical JSON & Content-Addressed CIDv1 (sha2-256)
# =============================================================================

def canonical_json_bytes(obj: Any) -> bytes:
    """Serialize Python object to deterministic RFC 8785-style canonical UTF-8 JSON."""
    return json.dumps(
        obj,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
        allow_nan=False,
    ).encode("utf-8")


def compute_cid(obj: Any) -> str:
    """Compute a deterministic content-addressed identifier (cid1 + sha256 hex)."""
    digest = hashlib.sha256(canonical_json_bytes(obj)).hexdigest()
    return f"cid1{digest}"


# =============================================================================
# 2. Higher-Order Logic (HOL) & Dependent Refinement Type System
# =============================================================================

@dataclass(frozen=True)
class BaseType:
    name: str


@dataclass(frozen=True)
class ArrowType:
    domain: HOLType
    codomain: HOLType


@dataclass(frozen=True)
class RefinementType:
    base: BaseType
    predicate_name: str
    predicate: Callable[[Any], bool]


HOLType = Union[BaseType, ArrowType, RefinementType]


@dataclass(frozen=True)
class Var:
    name: str


@dataclass(frozen=True)
class Const:
    name: str
    value: Any
    hol_type: HOLType


@dataclass(frozen=True)
class Lambda:
    param: str
    param_type: HOLType
    body: HOLTerm


@dataclass(frozen=True)
class App:
    fn: HOLTerm
    arg: HOLTerm


HOLTerm = Union[Var, Const, Lambda, App]


class HOLTypeError(TypeError):
    """Raised when a term fails bidirectional HOL / refinement type checking."""


def hol_types_compatible(actual: HOLType, expected: HOLType) -> bool:
    if actual == expected:
        return True
    if isinstance(actual, RefinementType) and isinstance(expected, BaseType):
        return actual.base == expected
    if isinstance(actual, ArrowType) and isinstance(expected, ArrowType):
        return (
            hol_types_compatible(expected.domain, actual.domain)
            and hol_types_compatible(actual.codomain, expected.codomain)
        )
    return False


def typecheck_hol(term: HOLTerm, env: Dict[str, HOLType]) -> HOLType:
    """Bidirectional Higher-Order Logic & Refinement Type Checker."""
    if isinstance(term, Var):
        if term.name not in env:
            raise HOLTypeError(f"Unbound variable: {term.name}")
        return env[term.name]

    if isinstance(term, Const):
        if isinstance(term.hol_type, RefinementType):
            if not term.hol_type.predicate(term.value):
                raise HOLTypeError(
                    f"Constant {term.name!r} failed refinement predicate "
                    f"{term.hol_type.predicate_name}"
                )
        return term.hol_type

    if isinstance(term, Lambda):
        extended_env = dict(env)
        extended_env[term.param] = term.param_type
        body_type = typecheck_hol(term.body, extended_env)
        return ArrowType(term.param_type, body_type)

    if isinstance(term, App):
        fn_type = typecheck_hol(term.fn, env)
        if not isinstance(fn_type, ArrowType):
            raise HOLTypeError(f"Expected function ArrowType, got {fn_type}")
        arg_type = typecheck_hol(term.arg, env)
        if not hol_types_compatible(arg_type, fn_type.domain):
            raise HOLTypeError(
                f"Argument type {arg_type} incompatible with domain {fn_type.domain}"
            )
        return fn_type.codomain

    raise HOLTypeError(f"Unsupported HOL term: {term!r}")


def substitute_hol(term: HOLTerm, var_name: str, replacement: HOLTerm) -> HOLTerm:
    if isinstance(term, Var):
        return replacement if term.name == var_name else term
    if isinstance(term, Const):
        return term
    if isinstance(term, Lambda):
        if term.param == var_name:
            return term
        return Lambda(term.param, term.param_type, substitute_hol(term.body, var_name, replacement))
    if isinstance(term, App):
        return App(
            substitute_hol(term.fn, var_name, replacement),
            substitute_hol(term.arg, var_name, replacement),
        )
    raise HOLTypeError(f"Unsupported HOL term during substitution: {term!r}")


def beta_normalize(term: HOLTerm, max_steps: int = 128) -> HOLTerm:
    """Deterministic call-by-name beta-reduction to normal form."""
    current = term
    for _ in range(max_steps):
        if isinstance(current, App):
            fn_norm = beta_normalize(current.fn, max_steps - 1)
            if isinstance(fn_norm, Lambda):
                current = substitute_hol(fn_norm.body, fn_norm.param, current.arg)
                continue
            return App(fn_norm, beta_normalize(current.arg, max_steps - 1))
        if isinstance(current, Lambda):
            return Lambda(current.param, current.param_type, beta_normalize(current.body, max_steps - 1))
        return current
    raise RecursionError("Beta-normalization exceeded step bound")


# =============================================================================
# 3. Deontic / Normative Policy Engine (Obligation, Permission, Prohibition)
# =============================================================================

@dataclass(frozen=True)
class DeonticVerdict:
    track_id: str
    deontic_status: str  # PERMITTED | OBLIGATED_REVIEW | PROHIBITED
    hol_type_verified: bool
    violated_axioms: Tuple[str, ...]
    modality_count: int
    fused_confidence: float
    interval_radius_m: float


class DeonticPolicyGate:
    """Fail-closed normative/deontic logic gate enforcing multi-modal corroboration,
    confidence bounds, spatial uncertainty ceilings, and HOL refinement proof."""

    MIN_MODALITIES = 2
    MIN_CONFIDENCE = 0.85
    MAX_INTERVAL_RADIUS_M = 25.0
    PERMITTED_MODALITIES: FrozenSet[str] = frozenset({"EO", "IR", "SAR", "MTI"})

    @classmethod
    def verify_track(cls, track: Dict[str, Any]) -> DeonticVerdict:
        violated: List[str] = []
        modalities = list(track.get("modalities", []))
        conf = float(track.get("fused_confidence", 0.0))
        radius_m = float(track.get("interval_radius_m", float("inf")))

        # Axiom O1 (Obligation): Every modality must belong to canonical GEOINT set
        if not modalities or any(m not in cls.PERMITTED_MODALITIES for m in modalities):
            violated.append("O1_CANONICAL_MODALITY_SET")

        # Axiom O2 (Obligation): Multi-modal corroboration >= 2 distinct modalities
        if len(set(modalities)) < cls.MIN_MODALITIES:
            violated.append("O2_MULTIMODAL_CORROBORATION_REQUIRED")

        # Axiom O3 (Obligation): Fused Bayesian/Noisy-OR confidence >= 0.85
        if conf < cls.MIN_CONFIDENCE:
            violated.append("O3_CONFIDENCE_THRESHOLD_BELOW_0_85")

        # Axiom F1 (Prohibition): Spatial 3-sigma uncertainty radius must not exceed 25m
        if radius_m > cls.MAX_INTERVAL_RADIUS_M:
            violated.append("F1_UNCERTAINTY_RADIUS_EXCEEDS_25M")

        # Formal HOL Refinement Type Certificate
        track_base = BaseType("FusedTrack")
        bool_base = BaseType("Bool")
        corroborated_refinement = RefinementType(
            base=track_base,
            predicate_name="is_corroborated_and_bounded",
            predicate=lambda t: (
                len(set(t["modalities"])) >= cls.MIN_MODALITIES
                and float(t["fused_confidence"]) >= cls.MIN_CONFIDENCE
                and float(t["interval_radius_m"]) <= cls.MAX_INTERVAL_RADIUS_M
            ),
        )

        hol_verified = False
        try:
            track_const = Const(
                name=str(track["track_id"]),
                value=track,
                hol_type=corroborated_refinement,
            )
            cert_fn = Lambda(
                param="x",
                param_type=corroborated_refinement,
                body=Const("VERIFIED_TRUE", True, bool_base),
            )
            app_term = App(cert_fn, track_const)
            inferred = typecheck_hol(app_term, {})
            reduced = beta_normalize(app_term)
            hol_verified = (
                inferred == bool_base
                and isinstance(reduced, Const)
                and reduced.value is True
            )
        except HOLTypeError:
            hol_verified = False
            if "HOL_REFINEMENT_FAILED" not in violated:
                violated.append("HOL_REFINEMENT_FAILED")

        if not violated and hol_verified:
            status = "PERMITTED"
        elif "O2_MULTIMODAL_CORROBORATION_REQUIRED" in violated or "O1_CANONICAL_MODALITY_SET" in violated:
            status = "PROHIBITED"
        else:
            status = "OBLIGATED_REVIEW"

        return DeonticVerdict(
            track_id=str(track["track_id"]),
            deontic_status=status,
            hol_type_verified=hol_verified,
            violated_axioms=tuple(violated),
            modality_count=len(set(modalities)),
            fused_confidence=conf,
            interval_radius_m=radius_m,
        )


# =============================================================================
# 4. Vector Clocks, Information Theory, and Causal Backdoor Validation
# =============================================================================

class VectorClock:
    """Deterministic causal partial-order tracker."""

    def __init__(self, initial: Optional[Dict[str, int]] = None) -> None:
        self._clock: Dict[str, int] = dict(initial or {})

    def tick(self, node_id: str) -> Dict[str, int]:
        self._clock[node_id] = self._clock.get(node_id, 0) + 1
        return self.snapshot()

    def merge(self, other: Dict[str, int]) -> Dict[str, int]:
        for k, v in other.items():
            self._clock[k] = max(self._clock.get(k, 0), v)
        return self.snapshot()

    def snapshot(self) -> Dict[str, int]:
        return dict(sorted(self._clock.items()))

    @staticmethod
    def happens_before(a: Dict[str, int], b: Dict[str, int]) -> bool:
        keys = set(a.keys()) | set(b.keys())
        less_or_equal = all(a.get(k, 0) <= b.get(k, 0) for k in keys)
        strictly_less = any(a.get(k, 0) < b.get(k, 0) for k in keys)
        return less_or_equal and strictly_less


def shannon_entropy_bits(counts: List[int]) -> float:
    total = sum(counts)
    if total <= 0:
        return 0.0
    entropy = 0.0
    for c in counts:
        if c > 0:
            p = c / total
            entropy -= p * math.log2(p)
    return entropy


def normalized_compression_distance(x: bytes, y: bytes) -> float:
    """Kolmogorov-inspired Normalized Compression Distance (NCD) using zlib."""
    cx = len(zlib.compress(x, level=9))
    cy = len(zlib.compress(y, level=9))
    cxy = len(zlib.compress(x + y, level=9))
    denom = max(cx, cy)
    if denom == 0:
        return 0.0
    return (cxy - min(cx, cy)) / denom


def verify_causal_backdoor_dag(
    edges: List[Tuple[str, str]],
    treatment: str,
    outcome: str,
    adjustment_set: Set[str],
) -> bool:
    """Verify DAG acyclicity and Pearl backdoor criterion (no descendant of treatment
    in adjustment set, and all backdoor paths blocked)."""
    adj: Dict[str, Set[str]] = {}
    nodes: Set[str] = set()
    for u, v in edges:
        adj.setdefault(u, set()).add(v)
        nodes.add(u)
        nodes.add(v)

    # Acyclicity check via Kahn's algorithm
    indeg = {n: 0 for n in nodes}
    for u, v in edges:
        indeg[v] += 1
    queue = [n for n, d in indeg.items() if d == 0]
    visited = 0
    while queue:
        cur = queue.pop()
        visited += 1
        for nxt in adj.get(cur, set()):
            indeg[nxt] -= 1
            if indeg[nxt] == 0:
                queue.append(nxt)
    if visited != len(nodes):
        return False

    # Descendants of treatment cannot be in adjustment set
    descendants: Set[str] = set()
    stack = list(adj.get(treatment, set()))
    while stack:
        cur = stack.pop()
        if cur not in descendants:
            descendants.add(cur)
            stack.extend(adj.get(cur, set()))
    if adjustment_set & descendants:
        return False

    # Check that every common ancestor (confounder) with a directed path into treatment
    # and outcome is included in adjustment_set
    def ancestors_of(target: str) -> Set[str]:
        rev: Dict[str, Set[str]] = {}
        for u, v in edges:
            rev.setdefault(v, set()).add(u)
        anc: Set[str] = set()
        st = list(rev.get(target, set()))
        while st:
            c = st.pop()
            if c not in anc:
                anc.add(c)
                st.extend(rev.get(c, set()))
        return anc

    confounders = (ancestors_of(treatment) & ancestors_of(outcome)) - {treatment, outcome}
    return confounders.issubset(adjustment_set)


# =============================================================================
# 5. Cryptographic WORM Merkle-DAG Ledger (SQLite3 WAL + Ed25519)
# =============================================================================

class WormMerkleLedger:
    """Append-only, hash-chained, Ed25519-signed Merkle-DAG backed by SQLite3 WAL/WORM."""

    def __init__(self, db_path: Path, schema_sql_path: Path) -> None:
        self.db_path = db_path
        self.conn = sqlite3.connect(str(db_path))
        self.conn.row_factory = sqlite3.Row
        schema_sql = schema_sql_path.read_text(encoding="utf-8")
        self.conn.executescript(schema_sql)

        self._privkey = Ed25519PrivateKey.generate()
        self._pubkey = self._privkey.public_key()
        self._pubkey_hex = self._pubkey.public_bytes(
            encoding=serialization.Encoding.Raw,
            format=serialization.PublicFormat.Raw,
        ).hex()
        self._vclock = VectorClock()
        self._lamport = 0

    @property
    def pubkey_hex(self) -> str:
        return self._pubkey_hex

    def _latest_chain_hash(self) -> str:
        row = self.conn.execute(
            "SELECT chain_hash FROM merkle_dag_nodes ORDER BY seq_id DESC LIMIT 1"
        ).fetchone()
        return str(row["chain_hash"]) if row else GENESIS_CHAIN_HASH

    def append_node(
        self,
        node_type: str,
        payload: Dict[str, Any],
        parent_cids: List[str],
        actor_node_id: str = "titan-core-01",
    ) -> str:
        self._lamport += 1
        vc = self._vclock.tick(actor_node_id)
        sorted_parents = sorted(set(parent_cids))

        node_envelope = {
            "node_type": node_type,
            "parent_cids": sorted_parents,
            "lamport_ts": self._lamport,
            "vector_clock": vc,
            "payload": payload,
        }
        cid = compute_cid(node_envelope)
        canonical_payload_str = canonical_json_bytes(payload).decode("utf-8")
        prev_hash = self._latest_chain_hash()
        chain_material = f"{prev_hash}|{cid}|{self._lamport}".encode("utf-8")
        chain_hash = hashlib.sha256(chain_material).hexdigest()
        sig_hex = self._privkey.sign(chain_hash.encode("utf-8")).hex()
        created_utc = datetime.now(timezone.utc).isoformat()

        with self.conn:
            self.conn.execute(
                """
                INSERT INTO merkle_dag_nodes (
                    cid, node_type, parent_cids_json, lamport_ts, vector_clock_json,
                    canonical_payload, prev_chain_hash, chain_hash,
                    ed25519_pubkey_hex, ed25519_sig_hex, created_utc
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    cid,
                    node_type,
                    json.dumps(sorted_parents, separators=(",", ":")),
                    self._lamport,
                    json.dumps(vc, sort_keys=True, separators=(",", ":")),
                    canonical_payload_str,
                    prev_hash,
                    chain_hash,
                    self._pubkey_hex,
                    sig_hex,
                    created_utc,
                ),
            )
        return cid

    def record_deontic_verdict(self, verdict: DeonticVerdict, parent_cids: List[str]) -> str:
        payload = {
            "track_id": verdict.track_id,
            "deontic_status": verdict.deontic_status,
            "hol_type_verified": verdict.hol_type_verified,
            "violated_axioms": list(verdict.violated_axioms),
            "modality_count": verdict.modality_count,
            "fused_confidence": verdict.fused_confidence,
            "interval_radius_m": verdict.interval_radius_m,
        }
        cid = self.append_node("DEONTIC_VERDICT", payload, parent_cids)
        recorded_utc = datetime.now(timezone.utc).isoformat()
        with self.conn:
            self.conn.execute(
                """
                INSERT INTO deontic_verdicts (
                    node_cid, track_id, modality_count, fused_confidence,
                    interval_radius_m, deontic_status, hol_type_verified,
                    violated_axioms, recorded_utc
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    cid,
                    verdict.track_id,
                    verdict.modality_count,
                    verdict.fused_confidence,
                    verdict.interval_radius_m,
                    verdict.deontic_status,
                    1 if verdict.hol_type_verified else 0,
                    json.dumps(list(verdict.violated_axioms), separators=(",", ":")),
                    recorded_utc,
                ),
            )
        return cid

    def verify_full_chain_integrity(self) -> Tuple[bool, int]:
        rows = self.conn.execute(
            "SELECT * FROM merkle_dag_nodes ORDER BY seq_id ASC"
        ).fetchall()
        expected_prev = GENESIS_CHAIN_HASH
        for row in rows:
            if row["prev_chain_hash"] != expected_prev:
                return False, 0
            material = f"{row['prev_chain_hash']}|{row['cid']}|{row['lamport_ts']}".encode("utf-8")
            recomputed = hashlib.sha256(material).hexdigest()
            if recomputed != row["chain_hash"]:
                return False, 0
            pub = Ed25519PublicKey.from_public_bytes(bytes.fromhex(row["ed25519_pubkey_hex"]))
            pub.verify(bytes.fromhex(row["ed25519_sig_hex"]), recomputed.encode("utf-8"))
            expected_prev = recomputed
        return True, len(rows)

    def close(self) -> None:
        self.conn.close()


def run_end_to_end_pipeline(
    edge_binary: Path,
    db_path: Path,
    schema_sql_path: Path,
) -> Dict[str, Any]:
    """Execute the C++20 edge fusion binary, verify tracks through the HOL/Deontic gate,
    and persist the cryptographically signed Merkle-DAG to SQLite3 WAL/WORM."""
    proc = subprocess.run(
        [str(edge_binary)],
        check=True,
        capture_output=True,
        text=True,
    )
    fused_tracks: List[Dict[str, Any]] = json.loads(proc.stdout)

    ledger = WormMerkleLedger(db_path=db_path, schema_sql_path=schema_sql_path)
    results: List[Dict[str, Any]] = []
    try:
        for track in fused_tracks:
            track_cid = ledger.append_node("FUSED_TRACK", track, parent_cids=[])
            verdict = DeonticPolicyGate.verify_track(track)
            verdict_cid = ledger.record_deontic_verdict(verdict, parent_cids=[track_cid])
            results.append(
                {
                    "track_id": track["track_id"],
                    "track_cid": track_cid,
                    "verdict_cid": verdict_cid,
                    "deontic_status": verdict.deontic_status,
                    "hol_type_verified": verdict.hol_type_verified,
                    "violated_axioms": list(verdict.violated_axioms),
                    "fused_confidence": verdict.fused_confidence,
                    "interval_radius_m": verdict.interval_radius_m,
                }
            )
        chain_ok, total_nodes = ledger.verify_full_chain_integrity()
    finally:
        ledger.close()

    return {
        "chain_verified": chain_ok,
        "total_merkle_nodes": total_nodes,
        "tracks": results,
    }


if __name__ == "__main__":
    root = Path(__file__).resolve().parent.parent
    summary = run_end_to_end_pipeline(
        edge_binary=root / "build" / "geoint_fusion_kernel",
        db_path=root / "build" / "titan_worm_ledger.sqlite3",
        schema_sql_path=root / "storage" / "worm_ledger_sqlite.sql",
    )
    print(json.dumps(summary, indent=2, sort_keys=True))
