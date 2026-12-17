"""
integrations/email_service.py
-----------------------------
Email notification service with SMTP delivery and a local outbox fallback
when SMTP credentials are not configured.
"""

from __future__ import annotations

import logging
import smtplib
from email.message import EmailMessage
from typing import Any

from backend.app.config import get_settings

logger = logging.getLogger(__name__)
_OUTBOX_LOG: list[dict[str, Any]] = []


def send_email_notification(to_email: str, subject: str, body_text: str) -> dict[str, Any]:
    """Send an email via SMTP if configured, otherwise record in local mock outbox."""
    settings = get_settings()
    if not settings.SMTP_HOST or not settings.SMTP_USERNAME:
        entry = {
            "to": to_email,
            "subject": subject,
            "body_preview": body_text[:180],
            "mode": "mock_outbox",
            "status": "queued_locally",
        }
        _OUTBOX_LOG.append(entry)
        logger.info("[Email Mock Outbox] To=%s Subject=%s", to_email, subject)
        return entry

    msg = EmailMessage()
    msg["Subject"] = subject
    msg["From"] = settings.SMTP_FROM_EMAIL
    msg["To"] = to_email
    msg.set_content(body_text)

    try:
        with smtplib.SMTP(settings.SMTP_HOST, settings.SMTP_PORT, timeout=10) as server:
            if settings.SMTP_USE_TLS:
                server.starttls()
            server.login(settings.SMTP_USERNAME, settings.SMTP_PASSWORD)
            server.send_message(msg)
        return {"to": to_email, "subject": subject, "mode": "smtp", "status": "sent"}
    except Exception as exc:
        logger.warning("SMTP send failed for %s: %s", to_email, exc)
        return {"to": to_email, "subject": subject, "mode": "smtp", "status": "failed", "error": str(exc)}


def get_mock_outbox() -> list[dict[str, Any]]:
    return list(_OUTBOX_LOG)
