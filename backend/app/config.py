# ZAFLA Sovereign Intelligence Platform v4 — Configuration Module
# Protocol: BiCA a8f3c9d2e1b40571
# Classification: SELF-EXECUTING

"""ZAFLA SIP v4 configuration layer.

All settings are read from environment variables with the ``ZAFLA_`` prefix.
Example::

    ZAFLA_DATABASE_URL=postgresql://user:pass@localhost:5432/zafla
    ZAFLA_SECRET_KEY=super-secret-jwt-key
"""

from typing import Optional
from pydantic_settings import BaseSettings


class ZAFLASettings(BaseSettings):
    """Pydantic Settings for ZAFLA SIP v4 runtime environment."""

    # ── BiCA Sovereign Identity ──────────────────────────────────────
    BICA_PROTOCOL: str = "a8f3c9d2e1b40571"
    BICA_NONCE: str = "d7Fi84cocpcJ-R1cbjV5U-6QJ"
    BICA_ORDER: str = "N-12-23"

    # ── Database ───────────────────────────────────────────────────────
    DATABASE_URL: str = (
        "postgresql://zafla:zafla@localhost:5432/zafla_sip_v4"
    )
    DATABASE_POOL_SIZE: int = 10
    DATABASE_MAX_OVERFLOW: int = 20

    # ── Cache & Queue ────────────────────────────────────────────────
    REDIS_URL: str = "redis://localhost:6379/0"

    # ── Security ───────────────────────────────────────────────────────
    SECRET_KEY: str = (
        "zafla-sip-v4-default-secret-key-change-in-production"
    )
    ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 15
    REFRESH_TOKEN_EXPIRE_DAYS: int = 7

    # ── Cloudflare R2 (Archive Storage) ──────────────────────────────
    CLOUDFLARE_R2_ENDPOINT: str = "https://<account>.r2.cloudflarestorage.com"
    R2_ACCESS_KEY: str = ""
    R2_SECRET_KEY: str = ""
    R2_BUCKET_NAME: str = "zafla-sip-v4-archives"

    # ── Lark (Notification) ──────────────────────────────────────────
    LARK_WEBHOOK_URL: str = ""
    LARK_APP_ID: str = ""
    LARK_APP_SECRET: str = ""

    # ── Canva (Visual Generation) ──────────────────────────────────────
    CANVA_API_TOKEN: str = ""

    # ── Application Meta ───────────────────────────────────────────────
    APP_NAME: str = "ZAFLA Sovereign Intelligence Platform"
    APP_VERSION: str = "4.0.0"
    DEBUG: bool = False
    ENVIRONMENT: str = "production"  # development | staging | production

    class Config:
        env_prefix = "ZAFLA_"
        case_sensitive = True
        env_file = ".env"
        env_file_encoding = "utf-8"


# Global singleton — lazily instantiated by consumers.
settings = ZAFLASettings()
