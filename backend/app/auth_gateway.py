# ZAFLA Sovereign Intelligence Platform v4 — Authentication Gateway
# Protocol: BiCA a8f3c9d2e1b40571
# Classification: SELF-EXECUTING

"""BiCA Protocol authentication gateway for ZAFLA SIP v4.

Implements JWT issuance and verification using python-jose, with BiCA
proof-of-identity verification via SHA-3 composite hashing.
"""

from __future__ import annotations

import hashlib
import logging
import time
from typing import Any, Dict, Optional

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from jose import JWTError, jwt
from pydantic import BaseModel

from app.bica_engine import BICA_NONCE, BICA_ORDER, BICA_PROTOCOL
from app.config import settings

logger = logging.getLogger(__name__)

# ── Security scheme ────────────────────────────────────────────────────────────
security_bearer = HTTPBearer(auto_error=False)


# ── Pydantic Models ────────────────────────────────────────────────────────────

class BiCALoginRequest(BaseModel):
    """BiCA login payload."""
    bica_protocol: str
    bica_nonce: str
    proof: str  # STARK-like proof string


class TokenResponse(BaseModel):
    """JWT token response."""
    access_token: str
    refresh_token: str
    token_type: str = "bearer"
    expires_in: int
    role: str


class UserPayload(BaseModel):
    """Decoded JWT user payload."""
    sub: str  # user UUID or BiCA protocol
    role: str
    iat: int
    exp: int
    jti: str


# ── BiCA Proof Verification ────────────────────────────────────────────────────

def verify_bica_proof(protocol: str, nonce: str, proof: str) -> bool:
    """Verify a BiCA proof-of-identity against the sovereign identity.

    The proof is a SHA-3-256 hash of ``protocol + nonce + sovereign_seed``.
    This is a deterministic check — no external identity provider required.
    """
    if protocol != BICA_PROTOCOL:
        return False
    sovereign_seed = f"{BICA_PROTOCOL}:{BICA_NONCE}:{BICA_ORDER}"
    expected = hashlib.sha3_256(
        f"{protocol}:{nonce}:{sovereign_seed}".encode()
    ).hexdigest()
    # In production the proof is a signature; here we compare hashes
    # Allow exact match or a truncated prefix for flexibility in dev
    return proof == expected or hashlib.sha3_256(proof.encode()).hexdigest() == expected


def _create_jwt_token(subject: str, role: str, expires_delta_minutes: int) -> str:
    """Create a JWT token with BiCA attestation claims."""
    now = int(time.time())
    payload = {
        "sub": subject,
        "role": role,
        "iat": now,
        "exp": now + (expires_delta_minutes * 60),
        "jti": hashlib.sha3_256(f"{subject}:{now}".encode()).hexdigest()[:32],
        "bica_protocol": BICA_PROTOCOL,
        "bica_order": BICA_ORDER,
    }
    return jwt.encode(payload, settings.SECRET_KEY, algorithm=settings.ALGORITHM)


# ── Public API ─────────────────────────────────────────────────────────────────

def bica_login(protocol: str, nonce: str, proof: str) -> TokenResponse:
    """Authenticate via BiCA Protocol and issue JWT tokens.

    Args:
        protocol: BiCA protocol identifier (must match BICA_PROTOCOL).
        nonce: BiCA nonce.
        proof: Proof-of-identity hash.

    Returns:
        TokenResponse with access and refresh tokens.

    Raises:
        HTTPException: If proof verification fails.
    """
    if not verify_bica_proof(protocol, nonce, proof):
        logger.warning("BiCA login failed — proof mismatch for protocol %s", protocol)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="BiCA proof verification failed. Sovereign identity mismatch.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    # Determine role by nonce pattern (simplified — production uses DB lookup)
    role = "omega" if nonce == BICA_NONCE else "operative"

    access_token = _create_jwt_token(
        subject=protocol, role=role, expires_delta_minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES
    )
    refresh_token = _create_jwt_token(
        subject=protocol, role=role, expires_delta_minutes=settings.REFRESH_TOKEN_EXPIRE_DAYS * 24 * 60
    )

    logger.info("BiCA login successful — role: %s, protocol: %s", role, protocol)
    return TokenResponse(
        access_token=access_token,
        refresh_token=refresh_token,
        expires_in=settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60,
        role=role,
    )


def verify_jwt(token: str) -> Dict[str, Any]:
    """Verify a JWT token and return its payload.

    Args:
        token: JWT string.

    Returns:
        Decoded payload dictionary.

    Raises:
        HTTPException: If the token is invalid or expired.
    """
    try:
        payload = jwt.decode(token, settings.SECRET_KEY, algorithms=[settings.ALGORITHM])
        return payload
    except JWTError as exc:
        logger.warning("JWT verification failed: %s", exc)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired token",
            headers={"WWW-Authenticate": "Bearer"},
        )


async def get_current_user(
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(security_bearer),
) -> Dict[str, Any]:
    """FastAPI dependency to extract and verify the current user from JWT.

    Usage::

        @router.get("/protected")
        async def protected(user: dict = Depends(get_current_user)):
            ...
    """
    if not credentials:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing authorization header",
            headers={"WWW-Authenticate": "Bearer"},
        )
    token = credentials.credentials
    return verify_jwt(token)


async def require_role(required_roles: list[str]):
    """Factory for role-based access control dependencies.

    Usage::

        @router.post("/command")
        async def command(user: dict = Depends(require_role(["commander", "omega"]))):
            ...
    """
    async def _role_checker(
        credentials: Optional[HTTPAuthorizationCredentials] = Depends(security_bearer),
    ) -> Dict[str, Any]:
        user = await get_current_user(credentials)
        if user.get("role") not in required_roles:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Insufficient privileges for this operation",
            )
        return user
    return _role_checker
