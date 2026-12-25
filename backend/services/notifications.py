"""Notification persistence and graceful sandbox email dispatch."""

from __future__ import annotations

import html
import logging
import sqlite3
from typing import Any

from backend.db import require_lastrowid, utc_now_iso

logger = logging.getLogger(__name__)


def create_notification(
    conn: sqlite3.Connection,
    user_id: int,
    category: str,
    title: str,
    body: str,
    link_url: str = "",
) -> int:
    cur = conn.execute(
        """
        INSERT INTO notifications (user_id, category, title, body, link_url, is_read, created_at)
        VALUES (?, ?, ?, ?, ?, 0, ?);
        """,
        (user_id, category[:60], title[:180], body[:1000], link_url[:300], utc_now_iso()),
    )
    return require_lastrowid(cur.lastrowid)


def safe_send_email(
    integrations: Any,
    to_email: str,
    subject: str,
    text_body: str,
    html_body: str | None = None,
    category: str = "general",
) -> None:
    """Send an email through the configured adapter without ever breaking the primary workflow."""
    if integrations is None or not to_email:
        return
    try:
        rendered_html = (
            html_body
            if html_body is not None
            else (
                "<div style='font-family:Inter,system-ui,sans-serif;color:#1B241E'>"
                f"<h2 style='margin:0 0 12px'>{html.escape(subject)}</h2>"
                f"<p style='line-height:1.5'>{html.escape(text_body)}</p>"
                "<hr style='border:none;border-top:1px solid #E4DFD5;margin:16px 0'/>"
                "<small style='color:#5A655D'>PantryBridge Wholesale Marketplace (Sandbox)</small>"
                "</div>"
            )
        )
        integrations.email.send_email(
            to_email=to_email,
            subject=subject,
            html_body=rendered_html,
            text_body=text_body,
            category=category,
        )
    except Exception as exc:  # pragma: no cover - defensive guard
        logger.warning("Email dispatch failed for %s (%s): %s", to_email, category, exc)
