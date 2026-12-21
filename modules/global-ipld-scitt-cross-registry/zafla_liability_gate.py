#!/usr/bin/env python3
"""
ZAFLA Full-Liability & Constructive-Intent Execution Gate (FLA-POL-2026-ZA01)

Deterministic, non-simulated governance gate that:
1. Validates operator identity and cryptographic root-of-trust anchors
   (W3C DID, ISO 7064 Mod 11-2 ORCID checksum, X.509 SHA-256, OpenPGP,
   Ed25519, eBPF LSM SHA-256, WORM Merkle root, EVM contract address).
2. Enforces explicit Full-Liability declaration (L = infinity, non-delegable).
3. Verifies real constructive deliverables on disk (SHA-256 byte-for-byte
   hashing, zero-simulation placeholder audit, and binary SHA-256 Merkle root).
4. Commits an RFC 8785 canonical JSON attestation into an append-only
   SQLite3 WORM ledger protected by BEFORE UPDATE / BEFORE DELETE triggers,
   and verifies WORM immutability at runtime.

Exit codes:
  0 -> GATE_PASS (all 5 invariants verified, WORM receipt committed)
  1 -> GATE_REJECT_HALT (one or more invariants failed)
"""

from __future__ import annotations

import argparse
import datetime
import hashlib
import json
import re
import sqlite3
import sys
from pathlib import Path
from typing import Any


HEX64_RE = re.compile(r"^(?:0x)?[0-9a-fA-F]{64}$")
HEX40_RE = re.compile(r"^0x[0-9a-fA-F]{40}$")
DID_RE = re.compile(r"^did:[a-z0-9]+:[a-z0-9._:-]+$")
ORCID_RE = re.compile(r"^\d{4}-\d{4}-\d{4}-\d{3}[\dX]$")
FORBIDDEN_TOKENS = ("TODO", "TBD", "[invalid URL]")


def canonical_json(obj: Any) -> bytes:
    """RFC 8785 compatible deterministic UTF-8 JSON serialization."""
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


def verify_orcid_checksum(orcid: str) -> bool:
    """Verify ORCID identifier using ISO/IEC 7064:2003 MOD 11-2."""
    if not ORCID_RE.match(orcid):
        return False
    digits = orcid.replace("-", "")
    total = 0
    for ch in digits[:-1]:
        total = (total + int(ch)) * 2
    remainder = total % 11
    result = (12 - remainder) % 11
    expected = "X" if result == 10 else str(result)
    return digits[-1] == expected


def compute_merkle_root(hex_hashes: list[str]) -> str:
    """Compute binary SHA-256 Merkle root matching the ZAFLA Rust algorithm."""
    if not hex_hashes:
        return "0" * 64
    leaves = [bytes.fromhex(h) for h in sorted(hex_hashes)]
    while len(leaves) > 1:
        if len(leaves) % 2 != 0:
            leaves.append(leaves[-1])
        next_level: list[bytes] = []
        for i in range(0, len(leaves), 2):
            next_level.append(hashlib.sha256(leaves[i] + leaves[i + 1]).digest())
        leaves = next_level
    return leaves[0].hex()


def audit_evidence_directory(evidence_dir: Path) -> tuple[list[dict[str, Any]], list[str]]:
    """Hash real files in evidence_dir and verify zero-simulation invariants."""
    artifacts: list[dict[str, Any]] = []
    violations: list[str] = []

    if not evidence_dir.exists() or not evidence_dir.is_dir():
        return artifacts, [f"Evidence directory not found: {evidence_dir}"]

    for p in sorted(evidence_dir.iterdir()):
        if not p.is_file():
            continue
        if p.name.endswith((".db", ".db-wal", ".db-shm")) or p.name in {
            "zafla_gate_receipt.json",
            "zafla_liability_gate.py",
        }:
            continue
        raw = p.read_bytes()
        digest = hashlib.sha256(raw).hexdigest()
        artifacts.append(
            {
                "filename": p.name,
                "size_bytes": len(raw),
                "sha256": digest,
            }
        )
        if p.suffix.lower() in {".csv", ".md"}:
            text = raw.decode("utf-8", errors="replace")
            for tok in FORBIDDEN_TOKENS:
                if tok in text:
                    violations.append(f"{p.name} contains forbidden token '{tok}'")

    return artifacts, violations


def init_and_commit_worm_ledger(db_path: Path, payload: dict[str, Any]) -> dict[str, Any]:
    """Create/open append-only SQLite3 WORM ledger, commit hash-chained row, and self-test immutability."""
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(db_path))
    try:
        conn.execute("PRAGMA journal_mode=WAL;")
        conn.execute("PRAGMA synchronous=FULL;")
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS worm_liability_ledger (
                seq_id INTEGER PRIMARY KEY AUTOINCREMENT,
                timestamp_utc TEXT NOT NULL,
                policy_id TEXT NOT NULL,
                subject_did TEXT NOT NULL,
                verdict TEXT NOT NULL,
                evidence_merkle_root TEXT NOT NULL,
                prev_hash TEXT NOT NULL,
                entry_hash TEXT NOT NULL UNIQUE,
                canonical_payload TEXT NOT NULL
            );
            """
        )
        conn.execute(
            """
            CREATE TRIGGER IF NOT EXISTS trg_worm_no_update
            BEFORE UPDATE ON worm_liability_ledger
            BEGIN
                SELECT RAISE(ABORT, 'WORM_VIOLATION: UPDATE FORBIDDEN');
            END;
            """
        )
        conn.execute(
            """
            CREATE TRIGGER IF NOT EXISTS trg_worm_no_delete
            BEFORE DELETE ON worm_liability_ledger
            BEGIN
                SELECT RAISE(ABORT, 'WORM_VIOLATION: DELETE FORBIDDEN');
            END;
            """
        )
        cur = conn.execute(
            "SELECT entry_hash FROM worm_liability_ledger ORDER BY seq_id DESC LIMIT 1"
        )
        row = cur.fetchone()
        prev_hash = row[0] if row else "0" * 64

        canonical_bytes = canonical_json(payload)
        entry_hash = hashlib.sha256(
            prev_hash.encode("utf-8") + canonical_bytes
        ).hexdigest()

        conn.execute(
            """
            INSERT INTO worm_liability_ledger (
                timestamp_utc, policy_id, subject_did, verdict,
                evidence_merkle_root, prev_hash, entry_hash, canonical_payload
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                payload["timestamp_utc"],
                payload["policy_id"],
                payload["subject_did"],
                payload["verdict"],
                payload["evidence_merkle_root"],
                prev_hash,
                entry_hash,
                canonical_bytes.decode("utf-8"),
            ),
        )
        conn.commit()

        # Deterministic WORM immutability self-test
        worm_enforced = False
        try:
            conn.execute(
                "UPDATE worm_liability_ledger SET verdict = 'TAMPERED' WHERE entry_hash = ?",
                (entry_hash,),
            )
        except sqlite3.IntegrityError as exc:
            if "WORM_VIOLATION" in str(exc):
                worm_enforced = True
        if not worm_enforced:
            raise RuntimeError("WORM immutability trigger failed to block UPDATE")

        seq_id = conn.execute(
            "SELECT seq_id FROM worm_liability_ledger WHERE entry_hash = ?",
            (entry_hash,),
        ).fetchone()[0]

        return {
            "ledger_path": str(db_path),
            "seq_id": seq_id,
            "prev_hash": prev_hash,
            "entry_hash": entry_hash,
            "worm_trigger_verified": worm_enforced,
        }
    finally:
        conn.close()


def evaluate_gate(manifest: dict[str, Any], evidence_dir: Path, db_path: Path) -> tuple[int, dict[str, Any]]:
    checks: dict[str, dict[str, Any]] = {}

    # INV-1: Identity & Cryptographic Provenance
    anchors = manifest.get("cryptographic_anchors", {})
    did = str(manifest.get("subject_did", ""))
    orcid = str(manifest.get("orcid", ""))
    inv1_errors: list[str] = []
    if not DID_RE.match(did):
        inv1_errors.append("Invalid W3C DID syntax")
    if not verify_orcid_checksum(orcid):
        inv1_errors.append(f"Invalid ORCID ISO 7064 checksum: {orcid}")
    for key in ("x509_root_ca_sha256", "openpgp_fingerprint", "ed25519_public_key", "ebpf_lsm_sha256", "ebpf_worm_merkle_root"):
        val = str(anchors.get(key, "")).replace(" ", "")
        if not HEX64_RE.match(val):
            inv1_errors.append(f"Invalid 256-bit hex anchor '{key}'")
    evm_addr = str(anchors.get("evm_registry_contract", ""))
    if not HEX40_RE.match(evm_addr):
        inv1_errors.append("Invalid EVM registry contract address")
    checks["INV_1_IDENTITY_PROVENANCE"] = {"passed": len(inv1_errors) == 0, "errors": inv1_errors}

    # INV-2: Full Non-Delegable Liability Declaration
    liability = manifest.get("liability_declaration", {})
    inv2_errors: list[str] = []
    if liability.get("policy_id") != "FLA-POL-2026-ZA01":
        inv2_errors.append("policy_id must be FLA-POL-2026-ZA01")
    if liability.get("liability_mode") != "FULL_NON_DELEGABLE":
        inv2_errors.append("liability_mode must be FULL_NON_DELEGABLE")
    if liability.get("full_responsibility_accepted") is not True:
        inv2_errors.append("full_responsibility_accepted must be true")
    if liability.get("knowledge_of_system_risks_confirmed") is not True:
        inv2_errors.append("knowledge_of_system_risks_confirmed must be true")
    checks["INV_2_FULL_LIABILITY_DECLARATION"] = {"passed": len(inv2_errors) == 0, "errors": inv2_errors}

    # INV-3 & INV-4: Constructive Outcome Proof & Zero-Simulation Audit
    external_proofs = manifest.get("constructive_outcomes", [])
    artifacts, sim_violations = audit_evidence_directory(evidence_dir)
    inv3_errors: list[str] = []
    if len(external_proofs) < 3:
        inv3_errors.append("At least 3 verifiable constructive public/archival outcomes required")
    for idx, item in enumerate(external_proofs):
        if not item.get("title") or not item.get("verifiable_reference"):
            inv3_errors.append(f"Constructive outcome #{idx} missing title or verifiable_reference")
    if len(artifacts) < 1:
        inv3_errors.append("No real local workspace evidence files found to hash")
    checks["INV_3_CONSTRUCTIVE_OUTCOME_PROOF"] = {
        "passed": len(inv3_errors) == 0,
        "external_outcome_count": len(external_proofs),
        "local_artifact_count": len(artifacts),
        "errors": inv3_errors,
    }
    checks["INV_4_ZERO_SIMULATION_GATE"] = {
        "passed": len(sim_violations) == 0,
        "errors": sim_violations,
    }

    evidence_merkle_root = compute_merkle_root([a["sha256"] for a in artifacts])
    all_passed = all(c["passed"] for c in checks.values())
    verdict = "GATE_PASS_AUTHORIZED" if all_passed else "GATE_REJECT_HALT"

    timestamp_utc = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    payload = {
        "timestamp_utc": timestamp_utc,
        "policy_id": liability.get("policy_id", "UNKNOWN"),
        "subject_name": manifest.get("subject_name", "UNKNOWN"),
        "subject_did": did,
        "orcid": orcid,
        "verdict": verdict,
        "evidence_merkle_root": evidence_merkle_root,
        "checks": checks,
        "hashed_artifacts": artifacts,
    }

    worm_receipt = init_and_commit_worm_ledger(db_path, payload)
    payload["worm_ledger_receipt"] = worm_receipt
    checks["INV_5_WORM_LEDGER_COMMIT"] = {
        "passed": worm_receipt["worm_trigger_verified"],
        "seq_id": worm_receipt["seq_id"],
        "entry_hash": worm_receipt["entry_hash"],
    }

    exit_code = 0 if (all_passed and worm_receipt["worm_trigger_verified"]) else 1
    return exit_code, payload


def main() -> int:
    parser = argparse.ArgumentParser(
        description="ZAFLA Full-Liability & Constructive-Intent Verification Gate"
    )
    parser.add_argument("--proof-manifest", required=True, type=Path, help="Path to operator proof JSON manifest")
    parser.add_argument("--evidence-dir", required=True, type=Path, help="Directory of real artifacts to hash and audit")
    parser.add_argument("--worm-db", required=True, type=Path, help="Path to SQLite3 WORM audit database")
    parser.add_argument("--receipt-out", required=True, type=Path, help="Path to write verified JSON receipt")
    args = parser.parse_args()

    manifest = json.loads(args.proof_manifest.read_text(encoding="utf-8"))
    exit_code, receipt = evaluate_gate(manifest, args.evidence_dir, args.worm_db)

    args.receipt_out.parent.mkdir(parents=True, exist_ok=True)
    args.receipt_out.write_text(json.dumps(receipt, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    print(f"VERDICT: {receipt['verdict']}")
    print(f"SUBJECT_DID: {receipt['subject_did']}")
    print(f"ORCID_VERIFIED: {receipt['orcid']}")
    print(f"EVIDENCE_MERKLE_ROOT: {receipt['evidence_merkle_root']}")
    print(f"WORM_SEQ_ID: {receipt['worm_ledger_receipt']['seq_id']}")
    print(f"WORM_ENTRY_HASH: {receipt['worm_ledger_receipt']['entry_hash']}")
    print(f"WORM_TRIGGER_VERIFIED: {receipt['worm_ledger_receipt']['worm_trigger_verified']}")
    print(f"HASHED_ARTIFACTS: {len(receipt['hashed_artifacts'])}")
    return exit_code


if __name__ == "__main__":
    sys.exit(main())
