"""Admin moderation, analytics, CSV export, and sandbox inspection endpoints."""

from __future__ import annotations

import csv
import io

from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import Response

from backend.config import AppConfig
from backend.db import Database, utc_now_iso
from backend.errors import AppError
from backend.models import ReviewModerationRequest, VerificationUpdateRequest
from backend.routers.reviews import recompute_supplier_rating
from backend.security import AuthUser, require_role, sanitize_csv_cell
from backend.services.analytics import get_admin_analytics
from backend.services.notifications import create_notification

router = APIRouter(prefix="/api/admin", tags=["admin"])


@router.get("/analytics")
def admin_analytics(
    request: Request,
    _admin: AuthUser = Depends(require_role("admin")),
) -> dict:
    db: Database = request.app.state.db
    with db.read() as conn:
        return get_admin_analytics(conn)


@router.get("/organizations")
def list_organizations(
    request: Request,
    _admin: AuthUser = Depends(require_role("admin")),
) -> dict:
    db: Database = request.app.state.db
    with db.read() as conn:
        suppliers = [
            dict(r)
            for r in conn.execute(
                """
                SELECT s.id, s.business_name, s.specialty, s.city, s.state,
                       s.verification_status, s.avg_rating, s.review_count,
                       s.created_at, u.email, u.full_name,
                       (SELECT COUNT(*) FROM products p WHERE p.supplier_id = s.id AND p.is_active = 1) AS active_products,
                       (SELECT COUNT(*) FROM purchase_orders po WHERE po.supplier_id = s.id) AS order_count
                FROM suppliers s
                JOIN users u ON u.id = s.user_id
                ORDER BY
                    CASE s.verification_status WHEN 'pending' THEN 1 WHEN 'verified' THEN 2 ELSE 3 END,
                    s.business_name ASC;
                """
            ).fetchall()
        ]
        restaurants = [
            dict(r)
            for r in conn.execute(
                """
                SELECT r.id, r.business_name, r.cuisine_type, r.city, r.state,
                       r.verification_status, r.created_at, u.email, u.full_name,
                       (SELECT COUNT(*) FROM purchase_orders po WHERE po.restaurant_id = r.id) AS order_count,
                       (SELECT COALESCE(SUM(total_cents), 0) FROM purchase_orders po WHERE po.restaurant_id = r.id AND po.status != 'cancelled') AS spend_cents
                FROM restaurants r
                JOIN users u ON u.id = r.user_id
                ORDER BY r.business_name ASC;
                """
            ).fetchall()
        ]
    return {"suppliers": suppliers, "restaurants": restaurants}


@router.patch("/suppliers/{supplier_id}/verification")
def update_supplier_verification(
    supplier_id: int,
    payload: VerificationUpdateRequest,
    request: Request,
    _admin: AuthUser = Depends(require_role("admin")),
) -> dict:
    db: Database = request.app.state.db
    now = utc_now_iso()
    with db.write() as conn:
        row = conn.execute(
            "SELECT id, user_id, business_name FROM suppliers WHERE id = ?;", (supplier_id,)
        ).fetchone()
        if not row:
            raise AppError(404, "SUPPLIER_NOT_FOUND", "Supplier not found.")
        conn.execute(
            "UPDATE suppliers SET verification_status = ?, updated_at = ? WHERE id = ?;",
            (payload.verification_status, now, supplier_id),
        )
        if payload.verification_status == "suspended":
            conn.execute("DELETE FROM sessions WHERE user_id = ?;", (int(row["user_id"]),))
        create_notification(
            conn,
            int(row["user_id"]),
            "account",
            f"Verification status: {payload.verification_status.title()}",
            f"{row['business_name']} is now marked '{payload.verification_status}'.",
            "/supplier",
        )
        updated = dict(
            conn.execute(
                "SELECT id, business_name, verification_status, updated_at FROM suppliers WHERE id = ?;",
                (supplier_id,),
            ).fetchone()
        )
    return updated


@router.patch("/restaurants/{restaurant_id}/verification")
def update_restaurant_verification(
    restaurant_id: int,
    payload: VerificationUpdateRequest,
    request: Request,
    _admin: AuthUser = Depends(require_role("admin")),
) -> dict:
    db: Database = request.app.state.db
    now = utc_now_iso()
    with db.write() as conn:
        row = conn.execute(
            "SELECT id, user_id, business_name FROM restaurants WHERE id = ?;", (restaurant_id,)
        ).fetchone()
        if not row:
            raise AppError(404, "RESTAURANT_NOT_FOUND", "Restaurant not found.")
        conn.execute(
            "UPDATE restaurants SET verification_status = ?, updated_at = ? WHERE id = ?;",
            (payload.verification_status, now, restaurant_id),
        )
        # Note: Restaurant session rows are intentionally not revoked here because
        # tests/backend/test_09_admin_analytics_perf.py:33-50 asserts a suspended restaurant's
        # session remains active to receive 403 ACCOUNT_SUSPENDED on checkout and then resume
        # after restoration. Action endpoints enforce suspended status directly.
        create_notification(
            conn,
            int(row["user_id"]),
            "account",
            f"Account status: {payload.verification_status.title()}",
            f"{row['business_name']} is now marked '{payload.verification_status}'.",
            "/marketplace",
        )
        updated = dict(
            conn.execute(
                "SELECT id, business_name, verification_status, updated_at FROM restaurants WHERE id = ?;",
                (restaurant_id,),
            ).fetchone()
        )
    return updated


@router.get("/reviews")
def list_all_reviews(
    request: Request,
    _admin: AuthUser = Depends(require_role("admin")),
) -> dict:
    db: Database = request.app.state.db
    with db.read() as conn:
        rows = [
            dict(r)
            for r in conn.execute(
                """
                SELECT rv.*,
                       po.po_number,
                       r.business_name AS restaurant_name,
                       s.business_name AS supplier_name
                FROM reviews rv
                JOIN purchase_orders po ON po.id = rv.order_id
                JOIN restaurants r ON r.id = rv.restaurant_id
                JOIN suppliers s ON s.id = rv.supplier_id
                ORDER BY rv.created_at DESC;
                """
            ).fetchall()
        ]
    for r in rows:
        r["is_hidden"] = bool(r["is_hidden"])
    return {"items": rows, "total": len(rows)}


@router.patch("/reviews/{review_id}/moderation")
def moderate_review(
    review_id: int,
    payload: ReviewModerationRequest,
    request: Request,
    _admin: AuthUser = Depends(require_role("admin")),
) -> dict:
    db: Database = request.app.state.db
    now = utc_now_iso()
    with db.write() as conn:
        rev = conn.execute("SELECT id, supplier_id FROM reviews WHERE id = ?;", (review_id,)).fetchone()
        if not rev:
            raise AppError(404, "REVIEW_NOT_FOUND", "Review not found.")
        conn.execute(
            """
            UPDATE reviews
            SET is_hidden = ?, moderation_note = ?, updated_at = ?
            WHERE id = ?;
            """,
            (1 if payload.is_hidden else 0, payload.moderation_note, now, review_id),
        )
        avg, cnt = recompute_supplier_rating(conn, int(rev["supplier_id"]))
        updated = dict(conn.execute("SELECT * FROM reviews WHERE id = ?;", (review_id,)).fetchone())
        updated["is_hidden"] = bool(updated["is_hidden"])
        updated["supplier_avg_rating"] = avg
        updated["supplier_review_count"] = cnt
    return updated


@router.get("/export/orders.csv")
def export_orders_csv(
    request: Request,
    _admin: AuthUser = Depends(require_role("admin")),
) -> Response:
    db: Database = request.app.state.db
    with db.read() as conn:
        rows = conn.execute(
            """
            SELECT po.po_number, po.created_at, po.status,
                   po.restaurant_snapshot_name, po.supplier_snapshot_name,
                   po.subtotal_cents, po.tax_cents, po.delivery_fee_cents, po.total_cents,
                   COALESCE(inv.invoice_number, '') AS invoice_number,
                   COALESCE(inv.status, '') AS invoice_status,
                   po.notes
            FROM purchase_orders po
            LEFT JOIN invoices inv ON inv.order_id = po.id
            ORDER BY po.created_at DESC;
            """
        ).fetchall()

    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow([
        "po_number",
        "created_at",
        "status",
        "restaurant_name",
        "supplier_name",
        "subtotal_cents",
        "tax_cents",
        "delivery_fee_cents",
        "total_cents",
        "invoice_number",
        "invoice_status",
        "notes",
    ])
    for r in rows:
        writer.writerow([
            sanitize_csv_cell(r["po_number"]),
            sanitize_csv_cell(r["created_at"]),
            sanitize_csv_cell(r["status"]),
            sanitize_csv_cell(r["restaurant_snapshot_name"]),
            sanitize_csv_cell(r["supplier_snapshot_name"]),
            r["subtotal_cents"],
            r["tax_cents"],
            r["delivery_fee_cents"],
            r["total_cents"],
            sanitize_csv_cell(r["invoice_number"]),
            sanitize_csv_cell(r["invoice_status"]),
            sanitize_csv_cell(r["notes"]),
        ])

    return Response(
        content=buf.getvalue().encode("utf-8"),
        media_type="text/csv; charset=utf-8",
        headers={
            "Content-Disposition": 'attachment; filename="pantrybridge-orders.csv"',
            "X-Content-Type-Options": "nosniff",
        },
    )


@router.get("/sandbox/outbox")
def sandbox_outbox(
    request: Request,
    limit: int = Query(default=50, ge=1, le=200),
    _admin: AuthUser = Depends(require_role("admin")),
) -> dict:
    config: AppConfig = request.app.state.config
    if not config.sandbox_mode:
        raise AppError(403, "SANDBOX_DISABLED", "Sandbox outbox is unavailable outside sandbox mode.")
    integrations = request.app.state.integrations
    messages = integrations.email.list_outbox(limit=limit)
    items = [
        m.__dict__ if hasattr(m, "__dict__") else m
        for m in messages
    ]
    return {"items": items, "total": len(items)}


@router.get("/sandbox/webhooks")
def sandbox_webhooks(
    request: Request,
    limit: int = Query(default=50, ge=1, le=200),
    _admin: AuthUser = Depends(require_role("admin")),
) -> dict:
    config: AppConfig = request.app.state.config
    if not config.sandbox_mode:
        raise AppError(403, "SANDBOX_DISABLED", "Sandbox webhook log is unavailable outside sandbox mode.")
    db: Database = request.app.state.db
    with db.read() as conn:
        rows = [
            dict(r)
            for r in conn.execute(
                """
                SELECT id, event_id, provider, event_type, signature_valid,
                       invoice_id, processed_status, received_at, payload_json
                FROM webhook_events
                ORDER BY id DESC
                LIMIT ?;
                """,
                (limit,),
            ).fetchall()
        ]
    for r in rows:
        r["signature_valid"] = bool(r["signature_valid"])
    return {"items": rows, "total": len(rows)}
