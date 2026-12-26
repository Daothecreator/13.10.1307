# ZAFLA Sovereign Intelligence Platform v4 — Audit Trail
# Protocol: BiCA a8f3c9d2e1b40571
# Classification: SELF-EXECUTING

"""Immutable audit trail with SHA-3-256 entry hashing.

All decisions are logged to PostgreSQL ``audit.decision_log``.  Each entry
receives a deterministic hash of its JSON serialization, making tampering
detectable at the application level.
"""

from __future__ import annotations

import hashlib
import json
import logging
import time
import uuid
from typing import Any, Dict, Optional

from sqlalchemy import (
    Column, DateTime, String, JSON, text, create_engine, ForeignKey,
)
from sqlalchemy.dialects.postgresql import UUID as PGUUID
from sqlalchemy.orm import declarative_base, sessionmaker, Session

from app.config import settings

logger = logging.getLogger(__name__)

Base = declarative_base()


# ── SQLAlchemy Model (fallback for when DB is not yet migrated) ─────────────────

class DecisionLogEntry(Base):
    """Immutable audit decision log entry."""
    __tablename__ = "decision_log"
    __table_args__ = {"schema": "audit"}

    id = Column(PGUUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    action = Column(String(64), nullable=False)
    actor = Column(PGUUID(as_uuid=True), ForeignKey("auth.users.id"), nullable=True)
    target_type = Column(String(64), nullable=True)
    target_id = Column(PGUUID(as_uuid=True), nullable=True)
    context = Column(JSON, nullable=True)
    entry_hash = Column(String(64), nullable=False)
    timestamp = Column(DateTime(timezone=True), server_default=text("now()"))


# ── Audit Engine ───────────────────────────────────────────────────────────────

class AuditTrail:
    """ZAFLA immutable audit trail engine."""

    def __init__(self, database_url: Optional[str] = None):
        self.database_url = database_url or settings.DATABASE_URL
        self._engine: Optional[Any] = None
        self._session_factory: Optional[Any] = None

    def _ensure_engine(self) -> Any:
        if self._engine is None:
            self._engine = create_engine(
                self.database_url,
                pool_size=settings.DATABASE_POOL_SIZE,
                max_overflow=settings.DATABASE_MAX_OVERFLOW,
            )
            self._session_factory = sessionmaker(bind=self._engine)
        return self._engine

    def _compute_entry_hash(self, entry: Dict[str, Any]) -> str:
        """Compute SHA-3-256 hash of canonical JSON entry."""
        canonical = json.dumps(entry, sort_keys=True, default=str, ensure_ascii=False)
        return hashlib.sha3_256(canonical.encode("utf-8")).hexdigest()

    def log_decision(
        self,
        action: str,
        actor: Optional[str] = None,
        target_type: Optional[str] = None,
        target_id: Optional[str] = None,
        context: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        """Log an immutable decision to the audit trail.

        Args:
            action: Decision action code (e.g. 'legal.generate', 'intel.collect').
            actor: UUID of the acting user, or None for system actions.
            target_type: Category of the target (e.g. 'legal_act', 'intel_report').
            target_id: UUID of the target entity.
            context: Arbitrary JSON context.

        Returns:
            The logged entry with its computed hash.
        """
        entry = {
            "action": action,
            "actor": actor,
            "target_type": target_type,
            "target_id": target_id,
            "context": context or {},
            "timestamp": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            "system": "ZAFLA_SIP_v4",
        }
        entry["entry_hash"] = self._compute_entry_hash(entry)

        # Attempt DB write — fall back to in-memory / file logging if DB unavailable
        try:
            self._write_to_db(entry)
        except Exception as exc:
            logger.warning("Audit DB write failed (%s); logging to stderr fallback", exc)
            logger.info("AUDIT_FALLBACK: %s", json.dumps(entry, default=str))

        logger.info(
            "Audit decision logged: action=%s hash=%s", action, entry["entry_hash"][:16]
        )
        return entry

    def _write_to_db(self, entry: Dict[str, Any]) -> None:
        """Write entry to PostgreSQL audit.decision_log."""
        self._ensure_engine()
        if self._session_factory is None:
            return
        session: Session = self._session_factory()
        try:
            db_entry = DecisionLogEntry(
                action=entry["action"],
                actor=uuid.UUID(entry["actor"]) if entry.get("actor") else None,
                target_type=entry.get("target_type"),
                target_id=uuid.UUID(entry["target_id"]) if entry.get("target_id") else None,
                context=entry.get("context"),
                entry_hash=entry["entry_hash"],
            )
            session.add(db_entry)
            session.commit()
        except Exception:
            session.rollback()
            raise
        finally:
            session.close()

    def verify_entry(self, entry: Dict[str, Any]) -> bool:
        """Verify that an entry's hash matches its contents."""
        provided_hash = entry.get("entry_hash")
        if not provided_hash:
            return False
        computed = self._compute_entry_hash({k: v for k, v in entry.items() if k != "entry_hash"})
        return computed == provided_hash

    def get_recent(self, limit: int = 100) -> list[Dict[str, Any]]:
        """Retrieve recent audit entries (DB required)."""
        self._ensure_engine()
        if self._session_factory is None:
            return []
        session: Session = self._session_factory()
        try:
            rows = (
                session.query(DecisionLogEntry)
                .order_by(DecisionLogEntry.timestamp.desc())
                .limit(limit)
                .all()
            )
            return [
                {
                    "id": str(row.id),
                    "action": row.action,
                    "actor": str(row.actor) if row.actor else None,
                    "target_type": row.target_type,
                    "target_id": str(row.target_id) if row.target_id else None,
                    "context": row.context,
                    "entry_hash": row.entry_hash,
                    "timestamp": row.timestamp.isoformat() if row.timestamp else None,
                }
                for row in rows
            ]
        finally:
            session.close()
