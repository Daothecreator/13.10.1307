#!/usr/bin/env python3
"""
Production FastAPI REST SDK exposing the Sovereign AI-HPC Orchestration Layer,
Sovereign CTO Policy (POL) & W3C DID Registry, and Expanded WORM Issue Tracker.
"""
from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, Optional

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel

from bdoa.bdoa_soim_v2 import verify_bdoa_soim_v2
from contracts.evm_gate_verifier import AlphabetIGWELManifoldEVM, STRAP1EnclaveNetworkWORM
from formal.smt_cdcl_solver import solve_smt_lib, verify_mls_non_interference_cdcl
from governance.issue_tracker import ExpandedSovereignIssueTracker
from policy.pol_did_engine import build_and_verify_pol_and_did

STRAPSO_ADDR = "0x1111111111111111111111111111111111111111"
CDS_GUARD_ADDR = "0x2222222222222222222222222222222222222222"
SUBJECT_ENCLAVE = "0xaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"
TARGET_FRONTIER = "0xbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb"
TARGET_UNTRUSTED = "0xcccccccccccccccccccccccccccccccccccccccc"


class RouteReq(BaseModel):
    caller_guard: str
    subject: str
    target: str
    strapso_cosigned: bool
    payload_hash: str


class SmtReq(BaseModel):
    smt_lib_script: str


class IssueCreateReq(BaseModel):
    issue_key: str
    layer: str
    title: str
    category: str = "ontologic-cause / architecture"
    status: str = "OPEN_EXPANDED"
    summary: str


def build_app(worm_db_path: Path, issue_db_path: Optional[Path] = None) -> FastAPI:
    root_dir = Path(__file__).resolve().parent.parent
    manifold = AlphabetIGWELManifoldEVM(STRAPSO_ADDR, CDS_GUARD_ADDR)
    manifold.register_enclave(STRAPSO_ADDR, SUBJECT_ENCLAVE, True, 0x00000003, 1)
    manifold.register_enclave(STRAPSO_ADDR, TARGET_FRONTIER, True, 0x0000000F, 2)
    manifold.register_enclave(STRAPSO_ADDR, TARGET_UNTRUSTED, False, 0x00000001, 0)
    gate = STRAP1EnclaveNetworkWORM(manifold, worm_db_path)

    resolved_issue_db = issue_db_path or (worm_db_path.parent / "expanded_issue_tracker.db")
    tracker = ExpandedSovereignIssueTracker(resolved_issue_db)
    tracker.bootstrap_expanded_taxonomy()

    app = FastAPI(
        title="Sovereign AI-HPC Orchestration SDK (424242-HPC)",
        version="2.1.0",
    )

    @app.post("/v1/route")
    def route_cross_domain(req: RouteReq) -> Dict[str, object]:
        try:
            rid, allowed, receipt = gate.route_cross_domain(
                req.caller_guard, req.subject, req.target, req.strapso_cosigned, req.payload_hash
            )
            return {
                "route_id": rid,
                "allowed": allowed,
                "worm_receipt_hash": receipt,
                "worm_immutability_verified": gate.verify_worm_immutability(),
            }
        except (PermissionError, ValueError) as exc:
            raise HTTPException(status_code=403, detail=str(exc))

    @app.post("/v1/verify/smt")
    def verify_smt(req: SmtReq) -> Dict[str, object]:
        return {
            "user_smt": solve_smt_lib(req.smt_lib_script),
            "mls_cdcl_proof": verify_mls_non_interference_cdcl(),
        }

    @app.get("/v1/bdoa/verify")
    def verify_bdoa() -> Dict[str, object]:
        return verify_bdoa_soim_v2()

    @app.get("/v1/policy/did")
    def get_policy_and_did() -> Dict[str, Any]:
        return build_and_verify_pol_and_did(root_dir / "policy")

    @app.get("/v1/issues")
    def list_expanded_issues() -> Dict[str, Any]:
        return {
            "integrity": tracker.verify_integrity(),
            "issues": tracker.list_issues(),
        }

    @app.post("/v1/issues")
    def create_expanded_issue(req: IssueCreateReq) -> Dict[str, Any]:
        return tracker.append_issue(
            issue_key=req.issue_key,
            layer=req.layer,
            title=req.title,
            category=req.category,
            status=req.status,
            summary=req.summary,
        )

    return app
