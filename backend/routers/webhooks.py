"""Payment webhook ingestion with HMAC-SHA256 verification and replay/idempotency guard."""

from __future__ import annotations

import json
import sqlite3
from typing import Any

from fastapi import APIRouter, Request

from backend.db import Database, utc_now_iso
from backend.errors import AppError
from backend.services.notifications import create_notification, safe_send_email

router = APIRouter(prefix="/api/webhooks", tags=["webhooks"])

MAX_WEBHOOK_BODY_BYTES = 1024 * 1024


def process_signed_payment_webhook(
    db: Database,
    integrations: Any,
    raw_body: bytes,
    signature_header: str,
) -> dict[str, Any]:
    """Verify HMAC signature over exact raw body bytes, deduplicate event_id, and update invoice."""
    secret = integrations.config.payment_webhook_secret
    is_valid = integrations.payments.verify_webhook(
        raw_body=raw_body,
        signature_header=signature_header,
        secret=secret,
        tolerance_seconds=300,
    )
    if not is_valid:
        raise AppError(
            401,
            "INVALID_WEBHOOK_SIGNATURE",
            "Webhook signature verification failed.",
        )

    try:
        payload = json.loads(raw_body.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError):
        raise AppError(400, "INVALID_JSON", "Webhook body must be valid JSON.")

    if not isinstance(payload, dict):
        raise AppError(400, "INVALID_WEBHOOK_PAYLOAD", "Webhook payload must be a JSON object.")

    event_id = str(payload.get("event_id") or payload.get("id") or "").strip()
    event_type = str(payload.get("event_type") or payload.get("type") or "").strip()
    raw_data = payload.get("data")
    data: dict[str, Any] = raw_data if isinstance(raw_data, dict) else payload
    invoice_id = data.get("invoice_id")
    payment_intent_id = data.get("payment_intent_id")

    parsed_invoice_id: int | None = None
    if invoice_id is not None:
        if isinstance(invoice_id, bool):
            raise AppError(400, "INVALID_WEBHOOK_PAYLOAD", "invoice_id must be an integer.")
        if isinstance(invoice_id, int):
            parsed_invoice_id = invoice_id
        elif isinstance(invoice_id, str) and invoice_id.isascii() and invoice_id.isdigit():
            parsed_invoice_id = int(invoice_id)
        else:
            raise AppError(400, "INVALID_WEBHOOK_PAYLOAD", "invoice_id must be an integer.")

    if not event_id or not event_type:
        raise AppError(400, "INVALID_WEBHOOK_PAYLOAD", "Missing event_id or event_type.")

    now = utc_now_iso()
    email_jobs: list[tuple[str, str, str, str]] = []

    with db.write() as conn:
        existing = conn.execute(
            "SELECT id, processed_status FROM webhook_events WHERE event_id = ?;",
            (event_id,),
        ).fetchone()
        if existing:
            return {
                "received": True,
                "duplicate": True,
                "event_id": event_id,
                "processed_status": existing["processed_status"],
            }

        invoice = None
        if parsed_invoice_id is not None:
            invoice = conn.execute(
                """
                SELECT inv.*, po.po_number,
                       r.user_id AS restaurant_user_id, ru.email AS restaurant_email,
                       s.user_id AS supplier_user_id, su.email AS supplier_email,
                       s.business_name AS supplier_name, r.business_name AS restaurant_name
                FROM invoices inv
                JOIN purchase_orders po ON po.id = inv.order_id
                JOIN restaurants r ON r.id = inv.restaurant_id
                JOIN users ru ON ru.id = r.user_id
                JOIN suppliers s ON s.id = inv.supplier_id
                JOIN users su ON su.id = s.user_id
                WHERE inv.id = ?;
                """,
                (parsed_invoice_id,),
            ).fetchone()
        elif payment_intent_id:
            invoice = conn.execute(
                """
                SELECT inv.*, po.po_number,
                       r.user_id AS restaurant_user_id, ru.email AS restaurant_email,
                       s.user_id AS supplier_user_id, su.email AS supplier_email,
                       s.business_name AS supplier_name, r.business_name AS restaurant_name
                FROM invoices inv
                JOIN purchase_orders po ON po.id = inv.order_id
                JOIN restaurants r ON r.id = inv.restaurant_id
                JOIN users ru ON ru.id = r.user_id
                JOIN suppliers s ON s.id = inv.supplier_id
                JOIN users su ON su.id = s.user_id
                WHERE inv.payment_intent_id = ?;
                """,
                (str(payment_intent_id),),
            ).fetchone()

        processed_status = "ignored"
        resolved_inv_id = int(invoice["id"]) if invoice else None

        if invoice:
            if event_type in ("payment.succeeded", "payment_intent.succeeded"):
                raw_amount = data.get("amount_cents")
                raw_currency = data.get("currency")
                if invoice["status"] == "void":
                    processed_status = "ignored_void_invoice"
                elif invoice["status"] == "paid":
                    processed_status = "already_paid"
                elif "amount_cents" in data and (
                    raw_amount is None
                    or isinstance(raw_amount, bool)
                    or not isinstance(raw_amount, int)
                    or raw_amount != int(invoice["total_cents"])
                ):
                    processed_status = "ignored_amount_mismatch"
                elif "currency" in data and (
                    raw_currency is None
                    or not isinstance(raw_currency, str)
                    or raw_currency.strip().upper() != str(invoice["currency"]).strip().upper()
                ):
                    processed_status = "ignored_currency_mismatch"
                elif "payment_intent_id" in data and payment_intent_id is None or (
                    invoice["payment_intent_id"]
                    and payment_intent_id
                    and str(payment_intent_id) != str(invoice["payment_intent_id"])
                ):
                    processed_status = "ignored_intent_mismatch"
                else:
                    conn.execute(
                        """
                        UPDATE invoices
                        SET status = 'paid',
                            payment_intent_id = COALESCE(?, payment_intent_id),
                            paid_at = ?,
                            updated_at = ?
                        WHERE id = ?;
                        """,
                        (str(payment_intent_id) if payment_intent_id else None, now, now, resolved_inv_id),
                    )
                    processed_status = "paid"
                    create_notification(
                        conn,
                        int(invoice["supplier_user_id"]),
                        "payment",
                        f"Invoice {invoice['invoice_number']} paid",
                        f"{invoice['restaurant_name']} settled ${invoice['total_cents'] / 100:.2f} for {invoice['po_number']}.",
                        "/invoices",
                    )
                    create_notification(
                        conn,
                        int(invoice["restaurant_user_id"]),
                        "payment",
                        f"Payment confirmed for {invoice['invoice_number']}",
                        f"${invoice['total_cents'] / 100:.2f} paid to {invoice['supplier_name']}.",
                        "/invoices",
                    )
                    email_jobs.append(
                        (
                            invoice["supplier_email"],
                            f"Payment received for {invoice['invoice_number']}",
                            f"Invoice {invoice['invoice_number']} (${invoice['total_cents'] / 100:.2f}) has been marked paid.",
                            "payment_succeeded",
                        )
                    )
            elif event_type in ("payment.failed", "payment_intent.payment_failed"):
                if invoice["status"] not in ("paid", "void"):
                    conn.execute(
                        """
                        UPDATE invoices
                        SET status = 'failed', updated_at = ?
                        WHERE id = ?;
                        """,
                        (now, resolved_inv_id),
                    )
                    processed_status = "failed"
                    create_notification(
                        conn,
                        int(invoice["restaurant_user_id"]),
                        "payment",
                        f"Payment failed for {invoice['invoice_number']}",
                        "Please retry your payment for this invoice.",
                        "/invoices",
                    )

        try:
            conn.execute(
                """
                INSERT INTO webhook_events (
                    event_id, provider, event_type, signature_valid,
                    payload_json, invoice_id, processed_status, received_at
                ) VALUES (?, 'sandbox', ?, 1, ?, ?, ?, ?);
                """,
                (
                    event_id,
                    event_type,
                    raw_body.decode("utf-8"),
                    resolved_inv_id,
                    processed_status,
                    now,
                ),
            )
        except sqlite3.IntegrityError:
            return {
                "received": True,
                "duplicate": True,
                "event_id": event_id,
                "processed_status": processed_status,
            }

    for to_email, subj, txt, cat in email_jobs:
        safe_send_email(integrations, to_email, subj, txt, category=cat)

    return {
        "received": True,
        "duplicate": False,
        "event_id": event_id,
        "invoice_id": resolved_inv_id,
        "processed_status": processed_status,
    }


@router.post("/payments")
async def payment_webhook(request: Request) -> dict:
    content_length = request.headers.get("content-length")
    if content_length is not None:
        try:
            if int(content_length) > MAX_WEBHOOK_BODY_BYTES:
                raise AppError(413, "PAYLOAD_TOO_LARGE", "Webhook body exceeds 1 MiB limit.")
        except ValueError:
            raise AppError(400, "INVALID_CONTENT_LENGTH", "Invalid Content-Length header.")

    chunks: list[bytes] = []
    total_bytes = 0
    async for chunk in request.stream():
        total_bytes += len(chunk)
        if total_bytes > MAX_WEBHOOK_BODY_BYTES:
            raise AppError(413, "PAYLOAD_TOO_LARGE", "Webhook body exceeds 1 MiB limit.")
        chunks.append(chunk)
    raw_body = b"".join(chunks)

    signature_header = request.headers.get("X-PantryBridge-Signature", "")
    return process_signed_payment_webhook(
        db=request.app.state.db,
        integrations=request.app.state.integrations,
        raw_body=raw_body,
        signature_header=signature_header,
    )
