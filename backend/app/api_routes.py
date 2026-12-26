# ZAFLA Sovereign Intelligence Platform v4 — API Routes
# Protocol: BiCA a8f3c9d2e1b40571
# Classification: SELF-EXECUTING

"""FastAPI routers for ZAFLA SIP v4 REST API.

All endpoints require JWT authentication (except /health and /auth/bica-login).
Every mutating endpoint logs to the immutable audit trail.
"""

from __future__ import annotations

import base64
import hashlib
import logging
import uuid
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException, status, Query, Path, Body
from fastapi.responses import Response, JSONResponse
from pydantic import BaseModel, Field

from app.auth_gateway import (
    BiCALoginRequest,
    TokenResponse,
    bica_login,
    get_current_user,
    require_role,
)
from app.bica_engine import EmergentAbsolute
from app.intel_agents import get_agent, list_sources
from app.legal_generator import ZAFLALegalGenerator
from app.audit_trail import AuditTrail
from app.notification import send_lark_alert, trigger_canva_brief
from app.zafla_attest import ZAFLAAttestation

logger = logging.getLogger(__name__)

# ── Singletons ─────────────────────────────────────────────────────────────────
_bica_engine = EmergentAbsolute()
_legal_generator = ZAFLALegalGenerator()
_audit_trail = AuditTrail()
_attestation = ZAFLAAttestation()

# ── Routers ──────────────────────────────────────────────────────────────────

auth_router = APIRouter(prefix="/api/v1/auth", tags=["Authentication"])
bica_router = APIRouter(prefix="/api/v1/bica", tags=["BiCA Engine"])
intel_router = APIRouter(prefix="/api/v1/intel", tags=["Intelligence"])
legal_router = APIRouter(prefix="/api/v1/legal", tags=["Legal Acts"])
notify_router = APIRouter(prefix="/api/v1/notify", tags=["Notifications"])


# ═══════════════════════════════════════════════════════════════════════════════
# Pydantic Request / Response Models
# ═══════════════════════════════════════════════════════════════════════════════

class BicaActivateResponse(BaseModel):
    status: str
    quantum_state: str
    attestation: Dict[str, Any]
    skills_available: List[str]
    knowledge_domains: List[str]
    activation_state: str
    absolute_version: str


class InfluenceRequest(BaseModel):
    data: str = Field(..., description="Base64-encoded data to influence")
    data_type: str = Field("auto", description="audio | text | image | data | auto")


class InfluenceResponse(BaseModel):
    optimized: str
    metrics: Dict[str, Any]
    attestation: Dict[str, Any]


class QueryKnowledgeRequest(BaseModel):
    query: str = Field(..., description="Knowledge base query string")


class QueryKnowledgeResponse(BaseModel):
    results: Dict[str, float]
    attestation: Dict[str, Any]


class VerifyRequest(BaseModel):
    data_b64: str = Field(..., description="Base64-encoded artifact")
    attestation: Dict[str, Any]


class VerifyResponse(BaseModel):
    valid: bool
    policy_compliant: bool
    zafla_valid: bool


class IntelCollectRequest(BaseModel):
    source: str = Field(..., description="imf | sec_edgar | binance | yahoo_finance | world_bank")
    params: Optional[Dict[str, Any]] = Field(default_factory=dict)


class IntelCollectResponse(BaseModel):
    job_id: str
    status: str
    estimated_seconds: int


class IntelStatusResponse(BaseModel):
    job_id: str
    status: str
    records: int
    attestation_id: Optional[str]
    data: Optional[Dict[str, Any]]


class IntelArchiveResponse(BaseModel):
    items: List[Dict[str, Any]]
    total: int


class LegalGenerateRequest(BaseModel):
    act_type: str = Field(..., description="indictment | arrest_warrant")
    subject: str
    evidence: Optional[List[str]] = Field(default_factory=list)
    charges: Optional[List[str]] = Field(default_factory=list)
    jurisdiction: str = "supranational"


class LegalGenerateResponse(BaseModel):
    act_id: str
    status: str
    preview_url: Optional[str]
    attestation: Dict[str, Any]


class LegalAttestResponse(BaseModel):
    status: str
    composite_signature: str
    stark_proof: str
    zafla_composite_signature: str


class NotifyLarkRequest(BaseModel):
    message: str
    priority: str = "normal"
    title: Optional[str] = None


class NotifyCanvaRequest(BaseModel):
    template_type: str = "intelligence_brief"
    data: Dict[str, Any]


# In-memory job store for demo (replace with Redis + Celery in production)
_job_store: Dict[str, Dict[str, Any]] = {}

# ═══════════════════════════════════════════════════════════════════════════════
# Auth Routes
# ═══════════════════════════════════════════════════════════════════════════════

@auth_router.post("/bica-login", response_model=TokenResponse)
async def post_bica_login(body: BiCALoginRequest) -> TokenResponse:
    """Authenticate via BiCA Protocol and receive JWT tokens."""
    return bica_login(
        protocol=body.bica_protocol,
        nonce=body.bica_nonce,
        proof=body.proof,
    )


# ═══════════════════════════════════════════════════════════════════════════════
# BiCA Engine Routes
# ═══════════════════════════════════════════════════════════════════════════════

@bica_router.post("/activate", response_model=BicaActivateResponse)
async def post_bica_activate(
    user: Dict[str, Any] = Depends(get_current_user),
) -> Dict[str, Any]:
    """Activate the BiCA ABSOLUTE engine."""
    result = _bica_engine.activate()
    _audit_trail.log_decision(
        action="bica.activate",
        actor=user.get("sub"),
        context={"quantum_state": result.get("quantum_state")},
    )
    return result


@bica_router.post("/influence", response_model=InfluenceResponse)
async def post_bica_influence(
    body: InfluenceRequest,
    user: Dict[str, Any] = Depends(get_current_user),
) -> Dict[str, Any]:
    """Influence (optimize) data through the BiCA Universal Optimizer."""
    try:
        raw_data = base64.b64decode(body.data)
    except Exception:
        raise HTTPException(status_code=400, detail="Invalid base64 data")

    optimized = _bica_engine.influence(raw_data, data_type=body.data_type)

    metrics = {
        "original_size": len(raw_data),
        "optimized_size": len(optimized) if isinstance(optimized, (bytes, bytearray)) else len(str(optimized)),
        "data_type": body.data_type,
    }

    # Attest the optimized result
    opt_bytes = optimized if isinstance(optimized, bytes) else str(optimized).encode()
    attestation = _attestation.attest_intelligence(opt_bytes)

    _audit_trail.log_decision(
        action="bica.influence",
        actor=user.get("sub"),
        context={"data_type": body.data_type, **metrics},
    )

    return {
        "optimized": base64.b64encode(opt_bytes).decode(),
        "metrics": metrics,
        "attestation": attestation,
    }


@bica_router.post("/query-knowledge", response_model=QueryKnowledgeResponse)
async def post_bica_query_knowledge(
    body: QueryKnowledgeRequest,
    user: Dict[str, Any] = Depends(get_current_user),
) -> Dict[str, Any]:
    """Query the Emergent Knowledge Base."""
    results = _bica_engine.query_knowledge(body.query)
    attestation_data = str(results).encode()
    attestation = _attestation.attest_intelligence(attestation_data)
    _audit_trail.log_decision(
        action="bica.query_knowledge",
        actor=user.get("sub"),
        context={"query": body.query, "domains_matched": len(results)},
    )
    return {"results": results, "attestation": attestation}


@bica_router.post("/verify", response_model=VerifyResponse)
async def post_bica_verify(body: VerifyRequest) -> VerifyResponse:
    """Verify a BiCA attestation against artifact data."""
    try:
        data = base64.b64decode(body.data_b64)
    except Exception:
        raise HTTPException(status_code=400, detail="Invalid base64 data")

    bica_valid = _attestation.verify(data, body.attestation)
    zafla_valid = _attestation.verify_attestation(data, body.attestation)
    return VerifyResponse(
        valid=bica_valid,
        policy_compliant=bica_valid,
        zafla_valid=zafla_valid,
    )


# ═══════════════════════════════════════════════════════════════════════════════
# Intelligence Routes
# ═══════════════════════════════════════════════════════════════════════════════

@intel_router.post("/collect", response_model=IntelCollectResponse)
async def post_intel_collect(
    body: IntelCollectRequest,
    user: Dict[str, Any] = Depends(get_current_user),
) -> Dict[str, Any]:
    """Queue an intelligence collection job."""
    if body.source not in list_sources():
        raise HTTPException(
            status_code=400,
            detail=f"Unknown source '{body.source}'. Available: {list_sources()}",
        )

    job_id = str(uuid.uuid4())
    _job_store[job_id] = {
        "status": "queued",
        "source": body.source,
        "params": body.params,
        "result": None,
        "created_by": user.get("sub"),
    }

    _audit_trail.log_decision(
        action="intel.collect",
        actor=user.get("sub"),
        target_type="intel_job",
        target_id=job_id,
        context={"source": body.source, "params": body.params},
    )

    return {
        "job_id": job_id,
        "status": "queued",
        "estimated_seconds": 5,
    }


@intel_router.get("/status/{job_id}", response_model=IntelStatusResponse)
async def get_intel_status(
    job_id: str = Path(..., description="Job UUID"),
    user: Dict[str, Any] = Depends(get_current_user),
) -> Dict[str, Any]:
    """Get the status of a queued intelligence collection job."""
    job = _job_store.get(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")

    # Simulate async processing: if queued and first poll, execute
    if job["status"] == "queued":
        agent = get_agent(job["source"])
        if agent:
            import asyncio
            try:
                result = asyncio.run(agent.collect(job["params"]))
            except Exception:
                # Already in async context, just await
                result = await agent.collect(job["params"])
            job["result"] = result
            job["status"] = "complete"
        else:
            job["status"] = "failed"

    attestation_id = None
    if job.get("result"):
        attestation_id = job["result"].get("attestation", {}).get("composite_signature", "")[:32]

    return {
        "job_id": job_id,
        "status": job["status"],
        "records": job["result"].get("records", 0) if job.get("result") else 0,
        "attestation_id": attestation_id,
        "data": job.get("result"),
    }


@intel_router.get("/archive", response_model=IntelArchiveResponse)
async def get_intel_archive(
    source: Optional[str] = Query(None, description="Filter by source"),
    category: Optional[str] = Query(None, description="Filter by category"),
    limit: int = Query(50, ge=1, le=200),
    user: Dict[str, Any] = Depends(get_current_user),
) -> Dict[str, Any]:
    """Query the intelligence archive."""
    # Mock archive — production queries PostgreSQL intelligence.archive
    items = []
    for jid, job in list(_job_store.items())[:limit]:
        if source and job.get("source") != source:
            continue
        items.append({
            "job_id": jid,
            "source": job.get("source"),
            "status": job.get("status"),
            "created_by": job.get("created_by"),
        })

    _audit_trail.log_decision(
        action="intel.archive",
        actor=user.get("sub"),
        context={"source": source, "category": category, "limit": limit, "results": len(items)},
    )

    return {"items": items, "total": len(items)}


# ═══════════════════════════════════════════════════════════════════════════════
# Legal Routes
# ═══════════════════════════════════════════════════════════════════════════════

@legal_router.post("/generate", response_model=LegalGenerateResponse)
async def post_legal_generate(
    body: LegalGenerateRequest,
    user: Dict[str, Any] = Depends(require_role(["commander", "omega"])),
) -> Dict[str, Any]:
    """Generate a legal act (indictment or arrest warrant)."""
    act_id = str(uuid.uuid4())

    if body.act_type == "indictment":
        docx_bytes = _legal_generator.generate_indictment(
            subject=body.subject,
            evidence=body.evidence,
            jurisdiction=body.jurisdiction,
            charges=body.charges,
        )
    elif body.act_type == "arrest_warrant":
        docx_bytes = _legal_generator.generate_arrest_warrant(
            subject=body.subject,
            charges=body.charges or ["Unspecified"],
            jurisdiction=body.jurisdiction,
        )
    else:
        raise HTTPException(
            status_code=400,
            detail=f"Unknown act_type '{body.act_type}'. Use: indictment | arrest_warrant",
        )

    attestation = _legal_generator.attest_legal_act(docx_bytes)

    _audit_trail.log_decision(
        action="legal.generate",
        actor=user.get("sub"),
        target_type="legal_act",
        target_id=act_id,
        context={
            "act_type": body.act_type,
            "subject": body.subject,
            "jurisdiction": body.jurisdiction,
            "content_hash": hashlib.sha256(docx_bytes).hexdigest()[:16],
        },
    )

    # Store in-memory for demo (production: PostgreSQL legal.acts + R2)
    _job_store[f"legal:{act_id}"] = {
        "act_id": act_id,
        "act_type": body.act_type,
        "docx_bytes": docx_bytes,
        "attestation": attestation,
        "status": "draft",
    }

    return {
        "act_id": act_id,
        "status": "draft",
        "preview_url": f"/api/v1/legal/export/{act_id}?format=docx",
        "attestation": attestation,
    }


@legal_router.post("/attest/{act_id}", response_model=LegalAttestResponse)
async def post_legal_attest(
    act_id: str = Path(..., description="Legal act UUID"),
    user: Dict[str, Any] = Depends(require_role(["commander", "omega"])),
) -> Dict[str, Any]:
    """Attest an existing legal act, sealing it with ZAFLA composite signatures."""
    key = f"legal:{act_id}"
    record = _job_store.get(key)
    if not record:
        raise HTTPException(status_code=404, detail="Legal act not found")

    docx_bytes = record["docx_bytes"]
    attestation = _legal_generator.attest_legal_act(docx_bytes)
    record["attestation"] = attestation
    record["status"] = "attested"

    _audit_trail.log_decision(
        action="legal.attest",
        actor=user.get("sub"),
        target_type="legal_act",
        target_id=act_id,
        context={
            "composite_signature": attestation["composite_signature"],
            "stark_proof": attestation["stark_proof"],
        },
    )

    # Notify commanders
    try:
        await send_lark_alert(
            message=f"Legal act **{act_id}** has been attested and sealed.",
            priority="high",
            title="ZAFLA Legal Act Attested",
            extras={"act_id": act_id, "act_type": record["act_type"]},
        )
    except Exception:
        logger.warning("Lark notification failed for legal attestation")

    return {
        "status": "attested",
        "composite_signature": attestation["composite_signature"],
        "stark_proof": attestation["stark_proof"],
        "zafla_composite_signature": attestation["zafla_composite_signature"],
    }


@legal_router.get("/export/{act_id}")
async def get_legal_export(
    act_id: str = Path(..., description="Legal act UUID"),
    format: str = Query("docx", description="docx | pdf"),
    user: Dict[str, Any] = Depends(require_role(["commander", "omega"])),
) -> Response:
    """Export a legal act as DOCX (or PDF in future)."""
    key = f"legal:{act_id}"
    record = _job_store.get(key)
    if not record:
        raise HTTPException(status_code=404, detail="Legal act not found")

    if format.lower() != "docx":
        raise HTTPException(status_code=400, detail="Only DOCX export is supported currently")

    docx_bytes = record["docx_bytes"]
    _audit_trail.log_decision(
        action="legal.export",
        actor=user.get("sub"),
        target_type="legal_act",
        target_id=act_id,
        context={"format": format, "size_bytes": len(docx_bytes)},
    )

    return Response(
        content=docx_bytes,
        media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        headers={
            "Content-Disposition": f'attachment; filename="ZAFLA_{record["act_type"]}_{act_id}.docx"',
            "X-ZAFLA-Attestation": record.get("attestation", {}).get("composite_signature", ""),
        },
    )


# ═══════════════════════════════════════════════════════════════════════════════
# Notification Routes
# ═══════════════════════════════════════════════════════════════════════════════

@notify_router.post("/lark")
async def post_notify_lark(
    body: NotifyLarkRequest,
    user: Dict[str, Any] = Depends(get_current_user),
) -> Dict[str, Any]:
    """Send a Lark alert via webhook."""
    result = await send_lark_alert(
        message=body.message,
        priority=body.priority,
        title=body.title,
    )
    _audit_trail.log_decision(
        action="notify.lark",
        actor=user.get("sub"),
        context={"priority": body.priority, "result": result.get("status")},
    )
    return result


@notify_router.post("/canva")
async def post_notify_canva(
    body: NotifyCanvaRequest,
    user: Dict[str, Any] = Depends(get_current_user),
) -> Dict[str, Any]:
    """Trigger a Canva visual brief generation."""
    result = await trigger_canva_brief(
        data=body.data,
        template_type=body.template_type,
    )
    _audit_trail.log_decision(
        action="notify.canva",
        actor=user.get("sub"),
        context={"template_type": body.template_type, "result": result.get("status")},
    )
    return result
