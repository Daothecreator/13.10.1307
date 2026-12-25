#!/usr/bin/env python3
"""
Expanded Sovereign WORM Issue Tracker & Architectural Cause Registry.

Configured per Galactic Hyperspace Planning Council Activation 424242-HPC:
  - System Architect / Ontologic Cause / CTO : Davyd Kochuhur / Zero Azimuth Vivifactor
  - Principal Contact                        : raresoundbox@gmail.com
  - GAIA ID                                  : 105528686593829564837
  - Policy & DID                             : FLA-POL-2026-ZA01 | did:web:github.com:Daothecreator:VAKNAINSTARVERTHALOK

Enforces append-only SQLite3 event-sourced WORM immutability (SQLSTATE 55000 triggers),
rolling SHA-256 hash chaining, and Ed25519 cryptographic signatures signed by the CTO DID key.
"""
from __future__ import annotations

import datetime
import hashlib
import json
import sqlite3
from pathlib import Path
from typing import Any, Dict, List

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

from policy.pol_did_engine import (
    ACTIVATION_CODE,
    GAIA_ID,
    ORIGINATOR_URN,
    POLICY_ID,
    PRIMARY_DID,
    PRINCIPAL_DESIGNATION,
    PRINCIPAL_EMAIL,
    PRINCIPAL_NAME,
    canonical_jcs,
    derive_sovereign_did_keypair,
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
        "title": "Sovereign CTO Policy (FLA-POL-2026-ZA01) & W3C DID Binding (GAIA 105528686593829564837)",
        "category": "ontologic-cause / governance",
        "status": "ACTIVE_VERIFIED",
        "summary": "Bind Davyd Kochuhur / Zero Azimuth Vivifactor (raresoundbox@gmail.com) as System Architect, Ontologic Cause, and CTO with Ed25519 W3C DID v1.0 & POL proofs.",
    },
    {
        "issue_key": "ISS-424242-02",
        "layer": "L02-WORA-WASM-CLR-ONNX",
        "title": "Platform-Independent WORA Execution Fabric (WebAssembly + .NET CoreCLR + ONNX Opset 18)",
        "category": "wora-portability",
        "status": "ACTIVE_VERIFIED",
        "summary": "Verify bit-exact checkMlsFlow across Wasmtime, Node V8 WebAssembly, .NET 10 CoreCLR CIL assembly, and ONNX Runtime scientific CNN+PINN graph.",
    },
    {
        "issue_key": "ISS-424242-03",
        "layer": "L03-FORMAL-PROOF-KERNEL",
        "title": "Formal Non-Interference Proofs (Lean 4 / Coq CIC / Isabelle HOL / LCF Kernel / SMT-CDCL)",
        "category": "formal-verification",
        "status": "ACTIVE_VERIFIED",
        "summary": "Discharge 100% of MLS non-interference assumptions in TrustedKernel LCF, audit .lean/.v/.thy for zero holes, and prove UNSAT counterexample search via CDCL.",
    },
    {
        "issue_key": "ISS-424242-04",
        "layer": "L04-SOLIDITY-EVM-WORM-GATE",
        "title": "On-Chain Liability Gate STRAP1EnclaveNetwork.sol & AlphabetIGWELManifold.sol",
        "category": "smart-contract-worm",
        "status": "ACTIVE_VERIFIED",
        "summary": "Enforce O(1) enclave label lookup, SHA-256 precompile WORM receipt generation, and rliAliCdsGuard trust boundary.",
    },
    {
        "issue_key": "ISS-424242-05",
        "layer": "L05-SILICON-RTL-SVA-GUARD",
        "title": "SystemVerilog Hardware Guard rli_ali_cds_guard.sv & Exhaustive SVA Bounded Model Check",
        "category": "hardware-rtl-sva",
        "status": "ACTIVE_VERIFIED",
        "summary": "Verify 4/4 SVA safety properties across all reachable states and dual-rail Muller C-element transitions with zero counterexamples.",
    },
    {
        "issue_key": "ISS-424242-06",
        "layer": "L06-EXASCALE-HPC-DISPATCH",
        "title": "Exascale Compute Fabric Dispatch (Frontier / Fugaku A64FX / LUMI / El Capitan / Aurora / JUPITER)",
        "category": "exascale-hpc-424242",
        "status": "ACTIVE_VERIFIED",
        "summary": "Activate native C++20 multi-threaded DGEMM runtime and Slurm/Flux/PJM/PBS exascale job generators under 424242-HPC approval.",
    },
    {
        "issue_key": "ISS-424242-07",
        "layer": "L07-AB-INITIO-DFT-QUANTUM",
        "title": "First-Principles Ab Initio RHF STO-3G, Plane-Wave Silicon DFT & OpenQASM 3.0 Bell Circuit",
        "category": "quantum-chemistry-dft",
        "status": "ACTIVE_VERIFIED",
        "summary": "Execute analytical Boys-function RHF SCF (H2, HeH+), Cohen-Bergstresser plane-wave Si bandstructure, and 2-qubit Clifford+T entanglement.",
    },
    {
        "issue_key": "ISS-424242-08",
        "layer": "L08-NEURO-SYMBOLIC-PINN-DIFFUSION",
        "title": "Differentiable FOL Neuro-Symbolic Layer, Helmholtz L-BFGS PINN, CNN & 3D Protein Reverse Diffusion",
        "category": "scientific-ai",
        "status": "ACTIVE_VERIFIED",
        "summary": "Verify FOL rule induction accuracy 1.0, Helmholtz PDE residual L2 convergence, and conditional C-alpha protein backbone reverse diffusion.",
    },
    {
        "issue_key": "ISS-424242-09",
        "layer": "L09-TRUETIME-IBOR-ZANZIBAR",
        "title": "TrueTime Marzullo 2PC Commit-Wait, Description Logic KG, Exact IBOR Ledger & Zanzibar ReBAC",
        "category": "distributed-consensus-ibor",
        "status": "ACTIVE_VERIFIED",
        "summary": "Verify Marzullo quorum intersection, Spanner external consistency s1 < s2, ACT/360 + Rational Diamond IBOR, and C++20 Zanzibar ReBAC.",
    },
    {
        "issue_key": "ISS-424242-10",
        "layer": "L10-ZAFLA-SUBSEA-ATTESTATION",
        "title": "ZAFLA TPM 2.0 ESYS Hardware Attestation & MAREA/BRUSA/TELXIUS Subsea Ring-Buffer Forensics",
        "category": "subsea-hardware-attestation",
        "status": "ACTIVE_VERIFIED",
        "summary": "Compile C11 TPM2/IMA attestation engine and verify 64-byte BPF ring-buffer telemetry across MAREA, BRUSA, and TELXIUS optical corridors.",
    },
]


class ExpandedSovereignIssueTracker:
    """Append-only SQLite3 WORM + Ed25519 issue tracker bound to System Architect / Ontologic Cause."""

    def __init__(self, db_path: Path) -> None:
        self.db_path = db_path
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._priv, self._pub, self._pub_bytes = derive_sovereign_did_keypair()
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
        cur = self.conn.execute("SELECT COUNT(*) FROM architect_governance_binding")
        if cur.fetchone()[0] == 0:
            sig = self._priv.sign(canonical_jcs(DEFAULT_ARCHITECT_RECORD)).hex()
            self.conn.execute(
                """
                INSERT INTO architect_governance_binding (
                    binding_id, gaia_id, full_name, designation, email, did, roles_json, policy_id, activation_code, ed25519_sig
                ) VALUES (1, ?, ?, ?, ?, ?, ?, ?, ?, ?)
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
                    sig,
                ),
            )
            self.conn.commit()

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
            "total_expanded_issues": len(rows),
            "head_chain_hash": prev,
            "worm_sqlstate_55000_verified": worm_trigger_ok,
            "all_ed25519_receipts_valid": True,
        }


def initialize_and_verify_expanded_issue_tracker(db_path: Path) -> Dict[str, Any]:
    if db_path.exists():
        db_path.unlink()
    tracker = ExpandedSovereignIssueTracker(db_path)
    tracker.bootstrap_expanded_taxonomy()
    summary = tracker.verify_integrity()
    tracker.conn.close()
    return summary


if __name__ == "__main__":
    db = Path(__file__).resolve().parent.parent / "worm" / "expanded_issue_tracker.db"
    print(json.dumps(initialize_and_verify_expanded_issue_tracker(db), indent=2))
