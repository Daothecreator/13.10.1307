#!/usr/bin/env python3
"""
Production FastAPI REST SDK exposing the Sovereign AI-HPC Orchestration Layer.
"""
from pathlib import Path
from typing import Dict
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel

from contracts.evm_gate_verifier import AlphabetIGWELManifoldEVM, STRAP1EnclaveNetworkWORM
from formal.smt_cdcl_solver import solve_smt_lib, verify_mls_non_interference_cdcl
from bdoa.bdoa_soim_v2 import verify_bdoa_soim_v2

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


def build_app(worm_db_path: Path) -> FastAPI:
    manifold = AlphabetIGWELManifoldEVM(STRAPSO_ADDR, CDS_GUARD_ADDR)
    manifold.register_enclave(STRAPSO_ADDR, SUBJECT_ENCLAVE, True, 0x00000003, 1)
    manifold.register_enclave(STRAPSO_ADDR, TARGET_FRONTIER, True, 0x0000000F, 2)
    manifold.register_enclave(STRAPSO_ADDR, TARGET_UNTRUSTED, False, 0x00000001, 0)
    gate = STRAP1EnclaveNetworkWORM(manifold, worm_db_path)

    app = FastAPI(title="Sovereign AI-HPC Orchestration SDK", version="2.0.0")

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

    return app
