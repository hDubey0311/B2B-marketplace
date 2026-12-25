"""Invoices, payment intents, sandbox payment confirmation (via webhook verifier), and downloads."""

from __future__ import annotations

import csv
import io
import re
from typing import Any

from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import Response

from backend.config import AppConfig
from backend.db import Database, utc_now_iso
from backend.errors import AppError
from backend.routers.webhooks import process_signed_payment_webhook
from backend.security import AuthUser, get_current_user, require_role, sanitize_csv_cell

router = APIRouter(prefix="/api/invoices", tags=["invoices"])


def _safe_filename(name: str, ext: str) -> str:
    cleaned = re.sub(r"[^A-Za-z0-9._-]+", "-", name).strip("-") or "invoice"
    return f"{cleaned}.{ext}"


def _fetch_invoice_full(conn, invoice_id: int) -> dict[str, Any]:
    row = conn.execute(
        """
        SELECT inv.*,
               po.po_number,
               po.status AS order_status,
               po.delivery_address,
               po.requested_delivery_date,
               r.business_name AS restaurant_name,
               r.city AS restaurant_city,
               r.state AS restaurant_state,
               r.postal_code AS restaurant_postal,
               s.business_name AS supplier_name,
               s.city AS supplier_city,
               s.state AS supplier_state,
               s.postal_code AS supplier_postal
        FROM invoices inv
        JOIN purchase_orders po ON po.id = inv.order_id
        JOIN restaurants r ON r.id = inv.restaurant_id
        JOIN suppliers s ON s.id = inv.supplier_id
        WHERE inv.id = ?;
        """,
        (invoice_id,),
    ).fetchone()
    if not row:
        raise AppError(404, "INVOICE_NOT_FOUND", "Invoice not found.")
    items = [
        dict(it)
        for it in conn.execute(
            "SELECT * FROM order_items WHERE order_id = ? ORDER BY id ASC;",
            (int(row["order_id"]),),
        ).fetchall()
    ]
    data = dict(row)
    data["items"] = items
    return data


def _assert_invoice_access(invoice: dict[str, Any], user: AuthUser) -> None:
    if user.role == "admin":
        return
    if user.role == "restaurant" and int(invoice["restaurant_id"]) == user.restaurant_id:
        return
    if user.role == "supplier" and int(invoice["supplier_id"]) == user.supplier_id:
        return
    raise AppError(403, "FORBIDDEN", "You do not have access to this invoice.")


@router.get("")
def list_invoices(
    request: Request,
    status: str = Query(default="", max_length=32),
    user: AuthUser = Depends(get_current_user),
) -> dict:
    db: Database = request.app.state.db
    where: list[str] = []
    params: list[Any] = []
    if user.role == "restaurant":
        where.append("inv.restaurant_id = ?")
        params.append(user.restaurant_id)
    elif user.role == "supplier":
        where.append("inv.supplier_id = ?")
        params.append(user.supplier_id)
    if status.strip():
        where.append("inv.status = ?")
        params.append(status.strip())
    where_sql = f"WHERE {' AND '.join(where)}" if where else ""

    with db.read() as conn:
        rows = [
            dict(r)
            for r in conn.execute(
                f"""
                SELECT inv.*,
                       po.po_number,
                       po.status AS order_status,
                       r.business_name AS restaurant_name,
                       s.business_name AS supplier_name
                FROM invoices inv
                JOIN purchase_orders po ON po.id = inv.order_id
                JOIN restaurants r ON r.id = inv.restaurant_id
                JOIN suppliers s ON s.id = inv.supplier_id
                {where_sql}
                ORDER BY inv.created_at DESC, inv.id DESC;
                """,
                params,
            ).fetchall()
        ]
    return {"items": rows, "total": len(rows)}


@router.get("/{invoice_id}")
def get_invoice(
    invoice_id: int,
    request: Request,
    user: AuthUser = Depends(get_current_user),
) -> dict:
    db: Database = request.app.state.db
    with db.read() as conn:
        inv = _fetch_invoice_full(conn, invoice_id)
    _assert_invoice_access(inv, user)
    return inv


@router.post("/{invoice_id}/pay-intent")
def create_pay_intent(
    invoice_id: int,
    request: Request,
    user: AuthUser = Depends(require_role("restaurant")),
) -> dict:
    db: Database = request.app.state.db
    integrations = request.app.state.integrations

    with db.read() as conn:
        inv = _fetch_invoice_full(conn, invoice_id)
    _assert_invoice_access(inv, user)

    if inv["status"] == "paid":
        raise AppError(409, "INVOICE_ALREADY_PAID", "This invoice is already paid.")
    if inv["status"] == "void":
        raise AppError(409, "INVOICE_VOID", "Voided invoices cannot be paid.")

    intent = integrations.payments.create_payment_intent(
        invoice_id=str(inv["id"]),
        amount_cents=int(inv["total_cents"]),
        currency=inv["currency"].lower(),
        metadata={
            "invoice_number": inv["invoice_number"],
            "po_number": inv["po_number"],
            "restaurant_id": str(inv["restaurant_id"]),
        },
    )
    with db.write() as conn:
        cur = conn.execute(
            """
            UPDATE invoices
            SET payment_intent_id = ?,
                status = CASE WHEN status = 'unpaid' OR status = 'failed' THEN 'pending' ELSE status END,
                updated_at = ?
            WHERE id = ? AND status IN ('unpaid', 'pending', 'failed');
            """,
            (intent.payment_intent_id, utc_now_iso(), invoice_id),
        )
        if cur.rowcount != 1:
            raise AppError(
                409,
                "INVOICE_STATUS_CONFLICT",
                "Invoice status changed concurrently; please refresh and try again.",
            )

    return {
        "invoice_id": invoice_id,
        "invoice_number": inv["invoice_number"],
        "payment_intent_id": intent.payment_intent_id,
        "client_token": intent.client_token,
        "amount_cents": intent.amount_cents,
        "currency": intent.currency.upper(),
        "provider": intent.provider,
        "status": intent.status,
    }


@router.post("/{invoice_id}/sandbox-confirm")
def sandbox_confirm_payment(
    invoice_id: int,
    request: Request,
    user: AuthUser = Depends(require_role("restaurant", "admin")),
) -> dict:
    """Confirm a sandbox payment by building a real HMAC-signed webhook event and verifying it."""
    config: AppConfig = request.app.state.config
    if not config.sandbox_mode:
        raise AppError(403, "SANDBOX_DISABLED", "Sandbox payment confirmation is disabled.")

    db: Database = request.app.state.db
    integrations = request.app.state.integrations

    with db.read() as conn:
        inv = _fetch_invoice_full(conn, invoice_id)
    _assert_invoice_access(inv, user)

    if inv["status"] == "paid":
        return {"invoice": inv, "webhook_result": {"received": True, "duplicate": True, "processed_status": "paid"}}
    if inv["status"] == "void":
        raise AppError(409, "INVOICE_VOID", "Voided invoices cannot be paid.")

    payment_intent_id = inv["payment_intent_id"]
    if not payment_intent_id:
        intent = integrations.payments.create_payment_intent(
            invoice_id=str(inv["id"]),
            amount_cents=int(inv["total_cents"]),
            currency=inv["currency"].lower(),
            metadata={"invoice_number": inv["invoice_number"]},
        )
        payment_intent_id = intent.payment_intent_id
        with db.write() as conn:
            cur = conn.execute(
                """
                UPDATE invoices
                SET payment_intent_id = ?, updated_at = ?
                WHERE id = ? AND status IN ('unpaid', 'pending', 'failed');
                """,
                (payment_intent_id, utc_now_iso(), invoice_id),
            )
            if cur.rowcount != 1:
                raise AppError(
                    409,
                    "INVOICE_STATUS_CONFLICT",
                    "Invoice status changed concurrently; please refresh and try again.",
                )

    raw_body, sig_header = integrations.payments.build_signed_event(
        event_type="payment.succeeded",
        payment_intent_id=payment_intent_id,
        invoice_id=str(inv["id"]),
        amount_cents=int(inv["total_cents"]),
    )
    webhook_result = process_signed_payment_webhook(
        db=db,
        integrations=integrations,
        raw_body=raw_body,
        signature_header=sig_header,
    )
    with db.read() as conn:
        updated_inv = _fetch_invoice_full(conn, invoice_id)
    return {"invoice": updated_inv, "webhook_result": webhook_result}


@router.get("/{invoice_id}/download")
def download_invoice(
    invoice_id: int,
    request: Request,
    format: str = Query(default="html", pattern="^(html|csv)$"),
    user: AuthUser = Depends(get_current_user),
) -> Response:
    db: Database = request.app.state.db
    integrations = request.app.state.integrations

    with db.read() as conn:
        inv = _fetch_invoice_full(conn, invoice_id)
    _assert_invoice_access(inv, user)

    if format == "csv":
        buf = io.StringIO()
        writer = csv.writer(buf)
        writer.writerow([
            "invoice_number",
            "po_number",
            "status",
            "supplier",
            "restaurant",
            "sku",
            "item_name",
            "unit",
            "qty",
            "unit_price_cents",
            "line_subtotal_cents",
            "tax_cents",
            "line_total_cents",
        ])
        for it in inv["items"]:
            writer.writerow([
                sanitize_csv_cell(inv["invoice_number"]),
                sanitize_csv_cell(inv["po_number"]),
                sanitize_csv_cell(inv["status"]),
                sanitize_csv_cell(inv["supplier_name"]),
                sanitize_csv_cell(inv["restaurant_name"]),
                sanitize_csv_cell(it["sku_snapshot"]),
                sanitize_csv_cell(it["name_snapshot"]),
                sanitize_csv_cell(it["unit_snapshot"]),
                it["qty"],
                it["unit_price_cents"],
                it["line_subtotal_cents"],
                it["tax_cents"],
                it["line_total_cents"],
            ])
        filename = _safe_filename(inv["invoice_number"], "csv")
        return Response(
            content=buf.getvalue().encode("utf-8"),
            media_type="text/csv; charset=utf-8",
            headers={
                "Content-Disposition": f'attachment; filename="{filename}"',
                "X-Content-Type-Options": "nosniff",
            },
        )

    invoice_payload = {
        **inv,
        "supplier_address": ", ".join(
            p for p in (inv.get("supplier_city"), inv.get("supplier_state"), inv.get("supplier_postal")) if p
        ),
        "restaurant_address": inv.get("delivery_address")
        or ", ".join(
            p for p in (inv.get("restaurant_city"), inv.get("restaurant_state"), inv.get("restaurant_postal")) if p
        ),
        "items": [
            {
                "product_name": it["name_snapshot"],
                "sku": it["sku_snapshot"],
                "unit": it["unit_snapshot"],
                "quantity": it["qty"],
                "unit_price_cents": it["unit_price_cents"],
                "line_total_cents": it["line_total_cents"],
            }
            for it in inv["items"]
        ],
    }
    rendered = integrations.storage.render_invoice_html(invoice_payload)
    filename = _safe_filename(inv["invoice_number"], "html")
    return Response(
        content=rendered.encode("utf-8"),
        media_type="text/html; charset=utf-8",
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"',
            "X-Content-Type-Options": "nosniff",
            "Content-Security-Policy": "default-src 'none'; style-src 'unsafe-inline';",
        },
    )
