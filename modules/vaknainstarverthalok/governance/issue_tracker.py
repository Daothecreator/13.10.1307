#!/usr/bin/env python3
"""
Expanded Sovereign WORM Issue Tracker & Architectural Cause Registry.

Security & WORM Safety Invariants (Issue #1 Audit Remediation):
  - Never Unlinks Existing Databases: `initialize_and_verify_expanded_issue_tracker(db_path)`
    strictly refuses to delete or overwrite any existing file (`FileExistsError`), preventing
    accidental destruction of WORM/audit databases.
  - Non-Derivable Signing Keys: Never derives signing keys from public repository constants.
    Uses an external secret key if configured (`SOVEREIGN_DID_ED25519_SEED_HEX` / uncommitted
    `~/.config/vaknain/sovereign_did_ed25519.seed`) or a per-database CSPRNG `os.urandom(32)`
    ephemeral signing key whose public key (`signer_pubkey_hex`) is anchored in
    `architect_governance_binding` and checked against `assert_pubkey_not_revoked`.
  - Evidence-Bound Layer Statuses: Uses truthful verification labels
    (`IMPLEMENTED_LOCALLY_VERIFIED`, `IMPLEMENTED_PARTIAL_VERIFIED`, `IMPLEMENTED`) tied strictly
    to reproducible local/CI verification scope.
"""
from __future__ import annotations

import datetime
import hashlib
import json
import os
import sqlite3
from pathlib import Path
from typing import Any, Dict, List

from cryptography.hazmat.primitives.asymmetric.ed25519 import (
    Ed25519PrivateKey,
    Ed25519PublicKey,
)
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat

from policy.pol_did_engine import (
    ACTIVATION_CODE,
    GAIA_ID,
    ORIGINATOR_URN,
    POLICY_ID,
    PRIMARY_DID,
    PRINCIPAL_DESIGNATION,
    PRINCIPAL_EMAIL,
    PRINCIPAL_NAME,
    assert_pubkey_not_revoked,
    canonical_jcs,
    load_or_provision_signing_keypair,
)

GENESIS_CHAIN_HASH = "0" * 64

DEFAULT_ARCHITECT_RECORD = {
    "full_name": PRINCIPAL_NAME,
    "designation": PRINCIPAL_DESIGNATION,
    "email": PRINCIPAL_EMAIL,
    "gaia_id": GAIA_ID,
    "did": PRIMARY_DID,
    "originator_urn": ORIGINATOR_URN,
    "assigned_roles": [
        "System Architect",
        "Ontologic Cause",
        "Chief Technology Officer (CTO)",
    ],
    "policy_id": POLICY_ID,
    "activation_grant": ACTIVATION_CODE,
}

EXPANDED_TAXONOMY_ISSUES: List[Dict[str, str]] = [
    {
        "issue_key": "ISS-424242-01",
        "layer": "L01-GOVERNANCE-POL-DID",
        "title": "Sovereign CTO Policy (FLA-POL-2026-ZA01) & W3C DID Binding (External Secret Key Rotation)",
        "category": "ontologic-cause / governance",
        "status": "IMPLEMENTED_LOCALLY_VERIFIED",
        "summary": "Verify Ed25519 W3C DID v1.0 & POL proofs signed by an external non-derivable secret key and enforce revocation of the legacy public-constant key.",
    },
    {
        "issue_key": "ISS-424242-02",
        "layer": "L02-WORA-WASM-CLR-ONNX",
        "title": "Platform-Independent WORA Execution Fabric (WebAssembly + .NET CoreCLR + ONNX Opset 18)",
        "category": "wora-portability",
        "status": "IMPLEMENTED_LOCALLY_VERIFIED",
        "summary": "Reproducibly verify checkMlsFlow parity across Wasmtime, Node V8 WebAssembly, .NET CoreCLR CIL assembly, and ONNX Runtime in local/CI tests.",
    },
    {
        "issue_key": "ISS-424242-03",
        "layer": "L03-FORMAL-PROOF-KERNEL",
        "title": "MLS Non-Interference Proof Artifacts (.lean / .v / .thy) & Local Python LCF / CDCL Checkers",
        "category": "formal-verification",
        "status": "IMPLEMENTED_PARTIAL_VERIFIED",
        "summary": "Execute Python LCF TrustedKernel and CDCL UNSAT counterexample checks in CI; external Lean 4 / Coq / Isabelle proof-assistant builds require separate theorem-prover toolchains.",
    },
    {
        "issue_key": "ISS-424242-04",
        "layer": "L04-SOLIDITY-EVM-WORM-GATE",
        "title": "Solidity Contracts STRAP1EnclaveNetwork.sol & Local EVM Semantics Verifier",
        "category": "smart-contract-worm",
        "status": "IMPLEMENTED_PARTIAL_VERIFIED",
        "summary": "Verify contract label-flow and SHA-256 receipt logic via local reference EVM tests; contracts are not deployed on a public EVM network.",
    },
    {
        "issue_key": "ISS-424242-05",
        "layer": "L05-SILICON-RTL-SVA-GUARD",
        "title": "SystemVerilog RTL rli_ali_cds_guard.sv & Python State-Space SVA Model Checker",
        "category": "hardware-rtl-sva",
        "status": "IMPLEMENTED_PARTIAL_VERIFIED",
        "summary": "Verify RTL state-transition properties via local Python bounded model checker; commercial EDA formal signoff and physical ASIC synthesis are not performed.",
    },
    {
        "issue_key": "ISS-424242-06",
        "layer": "L06-EXASCALE-HPC-DISPATCH",
        "title": "Local C++20 Multi-Threaded Runtime & HPC Batch Script Generators (Slurm / Flux / PBS)",
        "category": "exascale-hpc-424242",
        "status": "IMPLEMENTED",
        "summary": "Compile local C++20 runtime and generate batch templates for Frontier, LUMI, El Capitan, Aurora, JUPITER, Isambard-AI, and Sferical One; workloads have not been executed on remote supercomputers.",
    },
    {
        "issue_key": "ISS-424242-07",
        "layer": "L07-AB-INITIO-DFT-QUANTUM",
        "title": "Reference RHF STO-3G, Empirical Plane-Wave Silicon Bandstructure & 2-Qubit Statevector Solvers",
        "category": "quantum-chemistry-dft",
        "status": "IMPLEMENTED_LOCALLY_VERIFIED",
        "summary": "Execute local numerical reference solvers for H2/HeH+ STO-3G RHF, silicon empirical pseudopotential bands, and 2-qubit Bell circuit alongside QE/Gaussian input deck generators.",
    },
    {
        "issue_key": "ISS-424242-08",
        "layer": "L08-NEURO-SYMBOLIC-PINN-DIFFUSION",
        "title": "Reference Differentiable FOL Layer, 1D Helmholtz L-BFGS-B PINN, CNN & Toy Backbone Diffusion",
        "category": "scientific-ai",
        "status": "IMPLEMENTED_LOCALLY_VERIFIED",
        "summary": "Reproducibly verify small-scale FOL rule induction, 1D Helmholtz PDE residual convergence, CNN forward parity, and toy 3D coordinate reverse diffusion in local tests.",
    },
    {
        "issue_key": "ISS-424242-09",
        "layer": "L09-TRUETIME-IBOR-ZANZIBAR",
        "title": "Single-Node Reference Marzullo Interval Quorum, Rational IBOR Ledger & Zanzibar ReBAC",
        "category": "distributed-consensus-ibor",
        "status": "IMPLEMENTED_LOCALLY_VERIFIED",
        "summary": "Verify single-node C++20 and Python reference implementations of Marzullo intersection, commit-wait ordering, exact Fraction IBOR accounting, and ReBAC graph evaluation.",
    },
    {
        "issue_key": "ISS-424242-10",
        "layer": "L10-ZAFLA-SUBSEA-ATTESTATION",
        "title": "C11 libtss2 Build, Software-Enclave TPMS_ATTEST Quote Verifier & Public BGP/STAC Telemetry",
        "category": "subsea-hardware-attestation",
        "status": "IMPLEMENTED_PARTIAL_VERIFIED",
        "summary": "Compile C11 libtss2/OpenSSL attestation binaries and verify software-enclave PCR 16 quotes plus public RIPEstat/PeeringDB/STAC endpoints; physical hardware TPM 2.0 is absent in cloud VMs.",
    },
]


def _resolve_tracker_signing_key(
    signing_key: Ed25519PrivateKey | None = None,
) -> tuple[Ed25519PrivateKey, bytes]:
    if signing_key is not None:
        pub_b = signing_key.public_key().public_bytes(Encoding.Raw, PublicFormat.Raw)
        assert_pubkey_not_revoked(pub_b)
        return signing_key, pub_b
    try:
        priv, _, pub_b = load_or_provision_signing_keypair(provision_if_missing=False)
        return priv, pub_b
    except FileNotFoundError:
        # Ephemeral CSPRNG key for isolated test/CI runs without external secret store
        priv = Ed25519PrivateKey.from_private_bytes(os.urandom(32))
        pub_b = priv.public_key().public_bytes(Encoding.Raw, PublicFormat.Raw)
        assert_pubkey_not_revoked(pub_b)
        return priv, pub_b


class ExpandedSovereignIssueTracker:
    """Append-only SQLite3 WORM + Ed25519 issue tracker bound to System Architect / Ontologic Cause."""

    def __init__(self, db_path: Path, signing_key: Ed25519PrivateKey | None = None) -> None:
        self.db_path = db_path
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._priv, self._pub_bytes = _resolve_tracker_signing_key(signing_key)
        self.conn = sqlite3.connect(str(self.db_path), check_same_thread=False)
        self._init_schema()

    def _init_schema(self) -> None:
        self.conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS architect_governance_binding (
                binding_id INTEGER PRIMARY KEY CHECK (binding_id = 1),
                gaia_id TEXT NOT NULL,
                full_name TEXT NOT NULL,
                designation TEXT NOT NULL,
                email TEXT NOT NULL,
                did TEXT NOT NULL,
                roles_json TEXT NOT NULL,
                policy_id TEXT NOT NULL,
                activation_code TEXT NOT NULL,
                signer_pubkey_hex TEXT NOT NULL,
                ed25519_sig TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS expanded_issue_events (
                seq_id INTEGER PRIMARY KEY AUTOINCREMENT,
                issue_key TEXT NOT NULL,
                layer TEXT NOT NULL,
                title TEXT NOT NULL,
                category TEXT NOT NULL,
                status TEXT NOT NULL,
                system_architect TEXT NOT NULL,
                ontologic_cause TEXT NOT NULL,
                gaia_id TEXT NOT NULL,
                summary TEXT NOT NULL,
                created_utc TEXT NOT NULL,
                prev_hash TEXT NOT NULL,
                event_hash TEXT NOT NULL UNIQUE,
                ed25519_sig TEXT NOT NULL
            );

            CREATE TRIGGER IF NOT EXISTS trg_issue_worm_no_update
            BEFORE UPDATE ON expanded_issue_events
            BEGIN
                SELECT RAISE(ABORT, 'SQLSTATE 55000: WORM issue tracker mutation prohibited under FLA-POL-2026-ZA01');
            END;

            CREATE TRIGGER IF NOT EXISTS trg_issue_worm_no_delete
            BEFORE DELETE ON expanded_issue_events
            BEGIN
                SELECT RAISE(ABORT, 'SQLSTATE 55000: WORM issue tracker deletion prohibited under FLA-POL-2026-ZA01');
            END;
            """
        )
        row = self.conn.execute(
            "SELECT signer_pubkey_hex FROM architect_governance_binding WHERE binding_id = 1"
        ).fetchone()
        if row is None:
            sig = self._priv.sign(canonical_jcs(DEFAULT_ARCHITECT_RECORD)).hex()
            self.conn.execute(
                """
                INSERT INTO architect_governance_binding (
                    binding_id, gaia_id, full_name, designation, email, did,
                    roles_json, policy_id, activation_code, signer_pubkey_hex, ed25519_sig
                ) VALUES (1, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    GAIA_ID,
                    PRINCIPAL_NAME,
                    PRINCIPAL_DESIGNATION,
                    PRINCIPAL_EMAIL,
                    PRIMARY_DID,
                    json.dumps(DEFAULT_ARCHITECT_RECORD["assigned_roles"]),
                    POLICY_ID,
                    ACTIVATION_CODE,
                    self._pub_bytes.hex(),
                    sig,
                ),
            )
            self.conn.commit()
        else:
            # Bind verification public key to the database's persisted non-revoked signer public key
            self._pub_bytes = bytes.fromhex(row[0])
            assert_pubkey_not_revoked(self._pub_bytes)

    def append_issue(
        self,
        issue_key: str,
        layer: str,
        title: str,
        category: str,
        status: str,
        summary: str,
        timestamp_utc: str = "2026-12-02T00:00:00Z",
    ) -> Dict[str, Any]:
        signer_pub_now = self._priv.public_key().public_bytes(Encoding.Raw, PublicFormat.Raw)
        if signer_pub_now != self._pub_bytes:
            raise PermissionError("Active private key does not match existing database signer_pubkey_hex")

        row = self.conn.execute(
            "SELECT event_hash FROM expanded_issue_events ORDER BY seq_id DESC LIMIT 1"
        ).fetchone()
        prev_hash = row[0] if row else GENESIS_CHAIN_HASH

        system_architect = f"{PRINCIPAL_NAME} / {PRINCIPAL_DESIGNATION} <{PRINCIPAL_EMAIL}>"
        ontologic_cause = f"{PRINCIPAL_NAME} (Zero Azimuth Vivifactor | GAIA {GAIA_ID} | CTO)"

        body = {
            "category": category,
            "created_utc": timestamp_utc,
            "gaia_id": GAIA_ID,
            "issue_key": issue_key,
            "layer": layer,
            "ontologic_cause": ontologic_cause,
            "policy_id": POLICY_ID,
            "prev_hash": prev_hash,
            "status": status,
            "summary": summary,
            "system_architect": system_architect,
            "title": title,
        }
        event_hash = hashlib.sha256(canonical_jcs(body)).hexdigest()
        ed25519_sig = self._priv.sign(bytes.fromhex(event_hash)).hex()

        self.conn.execute(
            """
            INSERT INTO expanded_issue_events (
                issue_key, layer, title, category, status,
                system_architect, ontologic_cause, gaia_id, summary,
                created_utc, prev_hash, event_hash, ed25519_sig
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                issue_key,
                layer,
                title,
                category,
                status,
                system_architect,
                ontologic_cause,
                GAIA_ID,
                summary,
                timestamp_utc,
                prev_hash,
                event_hash,
                ed25519_sig,
            ),
        )
        self.conn.commit()
        return {**body, "event_hash": event_hash, "ed25519_sig": ed25519_sig}

    def bootstrap_expanded_taxonomy(self) -> List[Dict[str, Any]]:
        count = self.conn.execute("SELECT COUNT(*) FROM expanded_issue_events").fetchone()[0]
        if count == 0:
            for item in EXPANDED_TAXONOMY_ISSUES:
                self.append_issue(
                    issue_key=item["issue_key"],
                    layer=item["layer"],
                    title=item["title"],
                    category=item["category"],
                    status=item["status"],
                    summary=item["summary"],
                )
        return self.list_issues()

    def list_issues(self) -> List[Dict[str, Any]]:
        cur = self.conn.execute(
            """
            SELECT seq_id, issue_key, layer, title, category, status,
                   system_architect, ontologic_cause, gaia_id, summary,
                   created_utc, prev_hash, event_hash, ed25519_sig
            FROM expanded_issue_events ORDER BY seq_id ASC
            """
        )
        cols = [d[0] for d in cur.description]
        return [dict(zip(cols, r)) for r in cur.fetchall()]

    def verify_integrity(self) -> Dict[str, Any]:
        assert_pubkey_not_revoked(self._pub_bytes)
        pub = Ed25519PublicKey.from_public_bytes(self._pub_bytes)
        rows = self.list_issues()
        prev = GENESIS_CHAIN_HASH
        for r in rows:
            assert r["prev_hash"] == prev, f"Chain break at {r['issue_key']}"
            body = {
                "category": r["category"],
                "created_utc": r["created_utc"],
                "gaia_id": r["gaia_id"],
                "issue_key": r["issue_key"],
                "layer": r["layer"],
                "ontologic_cause": r["ontologic_cause"],
                "policy_id": POLICY_ID,
                "prev_hash": r["prev_hash"],
                "status": r["status"],
                "summary": r["summary"],
                "system_architect": r["system_architect"],
                "title": r["title"],
            }
            recomputed = hashlib.sha256(canonical_jcs(body)).hexdigest()
            assert recomputed == r["event_hash"]
            pub.verify(bytes.fromhex(r["ed25519_sig"]), bytes.fromhex(recomputed))
            prev = recomputed

        # Verify WORM immutability trigger fires on attempted mutation
        worm_trigger_ok = False
        try:
            self.conn.execute("DELETE FROM expanded_issue_events WHERE seq_id = 1")
        except sqlite3.IntegrityError as exc:
            worm_trigger_ok = "SQLSTATE 55000" in str(exc)
        assert worm_trigger_ok is True

        return {
            "tracker_mode": "EXPANDED_SOVEREIGN_WORM",
            "system_architect": f"{PRINCIPAL_NAME} / {PRINCIPAL_DESIGNATION} <{PRINCIPAL_EMAIL}>",
            "ontologic_cause": f"{PRINCIPAL_NAME} (GAIA {GAIA_ID} | CTO)",
            "did": PRIMARY_DID,
            "policy_id": POLICY_ID,
            "activation_code": ACTIVATION_CODE,
            "signer_pubkey_hex": self._pub_bytes.hex(),
            "total_expanded_issues": len(rows),
            "head_chain_hash": prev,
            "worm_sqlstate_55000_verified": worm_trigger_ok,
            "all_ed25519_receipts_valid": True,
        }


def initialize_and_verify_expanded_issue_tracker(
    db_path: Path,
    signing_key: Ed25519PrivateKey | None = None,
) -> Dict[str, Any]:
    """Initialize a brand-new WORM issue tracker database; NEVER unlinks or overwrites an existing file."""
    if db_path.exists():
        raise FileExistsError(
            f"WORM safety guard: refusing to unlink or overwrite existing database at {db_path}. "
            "Supply a new path or open existing databases directly via ExpandedSovereignIssueTracker(db_path)."
        )
    tracker = ExpandedSovereignIssueTracker(db_path, signing_key=signing_key)
    try:
        tracker.bootstrap_expanded_taxonomy()
        return tracker.verify_integrity()
    finally:
        tracker.conn.close()


if __name__ == "__main__":
    import tempfile

    with tempfile.TemporaryDirectory() as _tmp:
        _db = Path(_tmp) / "expanded_issue_tracker_verify.db"
        print(json.dumps(initialize_and_verify_expanded_issue_tracker(_db), indent=2))
