# ZAFLA Sovereign Intelligence Platform v4 — Notification Module
# Protocol: BiCA a8f3c9d2e1b40571
# Classification: SELF-EXECUTING

"""Notification delivery layer for ZAFLA SIP v4.

Supports:
- Lark webhook alerts (POST to configured webhook URL)
- Canva visual brief generation triggers (placeholder for MCP integration)

All notifications carry ZAFLA header metadata.
"""

from __future__ import annotations

import json
import logging
from typing import Any, Dict, Optional

import httpx

from app.config import settings

logger = logging.getLogger(__name__)

# ZAFLA notification header
ZAFLA_HEADER = {
    "X-ZAFLA-Protocol": "a8f3c9d2e1b40571",
    "X-ZAFLA-Version": "4.0.0",
    "Content-Type": "application/json; charset=utf-8",
}


class NotificationError(Exception):
    """Raised when a notification delivery fails."""
    pass


# ═══════════════════════════════════════════════════════════════════════════════
# Lark Notifications
# ═══════════════════════════════════════════════════════════════════════════════

async def send_lark_alert(
    message: str,
    priority: str = "normal",
    title: Optional[str] = None,
    extras: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Send a Lark webhook alert.

    Args:
        message: Markdown-supported message body.
        priority: ``urgent``, ``high``, ``normal``, or ``low``.
        title: Optional alert title.
        extras: Additional key-value pairs to attach.

    Returns:
        Lark API response dict or local status if webhook not configured.
    """
    webhook_url = settings.LARK_WEBHOOK_URL
    if not webhook_url:
        logger.warning("LARK_WEBHOOK_URL not configured; alert logged locally")
        return {
            "status": "SKIPPED",
            "reason": "LARK_WEBHOOK_URL not set",
            "message": message,
            "priority": priority,
        }

    payload = {
        "msg_type": "interactive",
        "card": {
            "config": {"wide_screen_mode": True},
            "header": {
                "title": {
                    "tag": "plain_text",
                    "content": title or f"ZAFLA Alert — {priority.upper()}",
                },
                "template": _lark_color_for_priority(priority),
            },
            "elements": [
                {
                    "tag": "div",
                    "text": {
                        "tag": "lark_md",
                        "content": message,
                    },
                },
                {
                    "tag": "div",
                    "text": {
                        "tag": "lark_md",
                        "content": f"**Protocol:** BiCA {settings.BICA_PROTOCOL}\n**Version:** {settings.APP_VERSION}",
                    },
                },
            ],
        },
    }

    if extras:
        payload["card"]["elements"].append({
            "tag": "div",
            "text": {
                "tag": "lark_md",
                "content": f"```json\n{json.dumps(extras, default=str, indent=2)}\n```",
            },
        })

    try:
        async with httpx.AsyncClient(timeout=30.0) as client:
            response = await client.post(
                webhook_url,
                headers=ZAFLA_HEADER,
                json=payload,
            )
            response.raise_for_status()
            logger.info("Lark alert sent — priority=%s status=%s", priority, response.status_code)
            return {
                "status": "SENT",
                "priority": priority,
                "lark_status_code": response.status_code,
                "lark_response": response.text,
            }
    except Exception as exc:
        logger.error("Lark alert failed: %s", exc)
        raise NotificationError(f"Lark delivery failed: {exc}") from exc


def _lark_color_for_priority(priority: str) -> str:
    """Map ZAFLA priority to Lark card color."""
    mapping = {
        "urgent": "red",
        "high": "orange",
        "normal": "blue",
        "low": "grey",
    }
    return mapping.get(priority.lower(), "blue")


# ═══════════════════════════════════════════════════════════════════════════════
# Canva Visual Brief Triggers
# ═══════════════════════════════════════════════════════════════════════════════

async def trigger_canva_brief(
    data: Dict[str, Any],
    template_type: str = "intelligence_brief",
) -> Dict[str, Any]:
    """Trigger a Canva visual brief generation.

    This is a placeholder for the Canva MCP ``generate-design`` integration.
    When the Canva API token is configured, it will dispatch a design job.

    Args:
        data: Brief data payload (title, metrics, charts, etc.).
        template_type: Canva template type identifier.

    Returns:
        Status dict with job ID or fallback HTML brief path.
    """
    if not settings.CANVA_API_TOKEN:
        logger.info("Canva brief queued as HTML fallback — token not configured")
        return {
            "status": "FALLBACK",
            "reason": "CANVA_API_TOKEN not set",
            "template_type": template_type,
            "fallback_format": "HTML",
            "data_summary": {k: v for k, v in data.items() if k != "raw_data"},
        }

    # Placeholder for real Canva MCP dispatch
    # In production, this would call the Canva generate-design endpoint
    job_id = f"canva-{template_type}-{hash(str(data)) & 0xFFFFFFFF:08x}"
    logger.info("Canva brief triggered — job_id=%s template=%s", job_id, template_type)
    return {
        "status": "QUEUED",
        "job_id": job_id,
        "template_type": template_type,
        "canva_status": "pending",
    }
