"""Request for Quote (RFQ) endpoints."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, Query, Request

from backend.config import AppConfig
from backend.db import Database, require_lastrowid, utc_now_iso
from backend.errors import AppError
from backend.models import RfqCreateRequest, RfqQuoteCreateRequest
from backend.security import AuthUser, get_current_user, require_role
from backend.services.notifications import create_notification
from backend.services.orders import generate_doc_number
from backend.services.rfq import accept_quote, fetch_rfq_detail, submit_quote

router = APIRouter(prefix="/api/rfqs", tags=["rfqs"])


@router.get("")
def list_rfqs(
    request: Request,
    status: str = Query(default="", max_length=32),
    user: AuthUser = Depends(get_current_user),
) -> dict:
    db: Database = request.app.state.db
    where: list[str] = []
    params: list[Any] = []

    if user.role == "restaurant":
        where.append("q.restaurant_id = ?")
        params.append(user.restaurant_id)
    elif user.role == "supplier":
        where.append("(q.target_supplier_id IS NULL OR q.target_supplier_id = ?)")
        params.append(user.supplier_id)

    if status.strip():
        where.append("q.status = ?")
        params.append(status.strip())

    where_sql = f"WHERE {' AND '.join(where)}" if where else ""

    if user.role == "supplier":
        quote_count_sql = "(SELECT COUNT(*) FROM rfq_quotes rq WHERE rq.rfq_id = q.id AND rq.supplier_id = ?) AS quote_count"
        lowest_quote_sql = "NULL AS lowest_quote_cents"
        select_params: list[Any] = [user.supplier_id]
    else:
        quote_count_sql = "(SELECT COUNT(*) FROM rfq_quotes rq WHERE rq.rfq_id = q.id) AS quote_count"
        lowest_quote_sql = "(SELECT MIN(rq.total_cents) FROM rfq_quotes rq WHERE rq.rfq_id = q.id AND rq.status IN ('submitted', 'accepted')) AS lowest_quote_cents"
        select_params = []

    with db.read() as conn:
        rows = [
            dict(r)
            for r in conn.execute(
                f"""
                SELECT q.*,
                       r.business_name AS restaurant_name,
                       ts.business_name AS target_supplier_name,
                       (SELECT COUNT(*) FROM rfq_items ri WHERE ri.rfq_id = q.id) AS item_count,
                       {quote_count_sql},
                       {lowest_quote_sql}
                FROM rfqs q
                JOIN restaurants r ON r.id = q.restaurant_id
                LEFT JOIN suppliers ts ON ts.id = q.target_supplier_id
                {where_sql}
                ORDER BY q.created_at DESC, q.id DESC;
                """,
                [*select_params, *params],
            ).fetchall()
        ]
    return {"items": rows, "total": len(rows)}


@router.post("", status_code=201)
def create_rfq(
    payload: RfqCreateRequest,
    request: Request,
    user: AuthUser = Depends(require_role("restaurant")),
) -> dict:
    if user.restaurant_id is None:
        raise AppError(403, "FORBIDDEN", "Restaurant profile required.")
    db: Database = request.app.state.db
    now = utc_now_iso()
    rfq_number = generate_doc_number("RFQ")

    with db.write() as conn:
        rest = conn.execute(
            "SELECT verification_status FROM restaurants WHERE id = ?;",
            (user.restaurant_id,),
        ).fetchone()
        if not rest:
            raise AppError(404, "RESTAURANT_NOT_FOUND", "Restaurant profile not found.")
        if rest["verification_status"] == "suspended":
            raise AppError(403, "ACCOUNT_SUSPENDED", "Your restaurant account is currently suspended.")

        if payload.target_supplier_id is not None:
            sup = conn.execute(
                "SELECT id, user_id, business_name FROM suppliers WHERE id = ?;",
                (payload.target_supplier_id,),
            ).fetchone()
            if not sup:
                raise AppError(404, "SUPPLIER_NOT_FOUND", "Target supplier not found.")
        else:
            sup = None

        cur = conn.execute(
            """
            INSERT INTO rfqs (
                rfq_number, restaurant_id, target_supplier_id, title, description,
                needed_by_date, status, created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, 'open', ?, ?);
            """,
            (
                rfq_number,
                user.restaurant_id,
                payload.target_supplier_id,
                payload.title,
                payload.description,
                payload.needed_by_date,
                now,
                now,
            ),
        )
        rfq_id = require_lastrowid(cur.lastrowid)

        for item in payload.items:
            if item.category_id is not None:
                cat = conn.execute(
                    "SELECT id FROM categories WHERE id = ?;", (item.category_id,)
                ).fetchone()
                if not cat:
                    raise AppError(400, "INVALID_CATEGORY", f"Category {item.category_id} not found.")
            conn.execute(
                """
                INSERT INTO rfq_items (
                    rfq_id, product_name, category_id, unit, qty, target_unit_price_cents, notes
                ) VALUES (?, ?, ?, ?, ?, ?, ?);
                """,
                (
                    rfq_id,
                    item.product_name,
                    item.category_id,
                    item.unit,
                    item.qty,
                    item.target_unit_price_cents,
                    item.notes,
                ),
            )

        if sup is not None:
            create_notification(
                conn,
                int(sup["user_id"]),
                "rfq",
                f"New targeted RFQ {rfq_number}",
                f"{user.business_name or 'A restaurant'} requested a quote for '{payload.title}'.",
                f"/rfqs/{rfq_id}",
            )
        else:
            verified_suppliers = conn.execute(
                "SELECT user_id FROM suppliers WHERE verification_status = 'verified';"
            ).fetchall()
            for vs in verified_suppliers:
                create_notification(
                    conn,
                    int(vs["user_id"]),
                    "rfq",
                    f"New open RFQ {rfq_number}",
                    f"{user.business_name or 'A restaurant'} posted '{payload.title}'.",
                    f"/rfqs/{rfq_id}",
                )

        return fetch_rfq_detail(conn, rfq_id, user)


@router.get("/{rfq_id}")
def get_rfq(
    rfq_id: int,
    request: Request,
    user: AuthUser = Depends(get_current_user),
) -> dict:
    db: Database = request.app.state.db
    with db.read() as conn:
        return fetch_rfq_detail(conn, rfq_id, user)


@router.post("/{rfq_id}/quotes", status_code=201)
def create_or_update_quote(
    rfq_id: int,
    payload: RfqQuoteCreateRequest,
    request: Request,
    user: AuthUser = Depends(require_role("supplier")),
) -> dict:
    db: Database = request.app.state.db
    config: AppConfig = request.app.state.config
    integrations = request.app.state.integrations
    with db.write() as conn:
        return submit_quote(
            conn=conn,
            integrations=integrations,
            rfq_id=rfq_id,
            user=user,
            payload=payload.model_dump(),
            tax_rate_bps=config.default_tax_rate_bps,
        )


@router.post("/{rfq_id}/quotes/{quote_id}/accept")
def accept_rfq_quote(
    rfq_id: int,
    quote_id: int,
    request: Request,
    user: AuthUser = Depends(require_role("restaurant")),
) -> dict:
    db: Database = request.app.state.db
    config: AppConfig = request.app.state.config
    integrations = request.app.state.integrations
    with db.write() as conn:
        return accept_quote(
            conn=conn,
            integrations=integrations,
            rfq_id=rfq_id,
            quote_id=quote_id,
            user=user,
            tax_rate_bps=config.default_tax_rate_bps,
        )


@router.post("/{rfq_id}/cancel")
def cancel_rfq(
    rfq_id: int,
    request: Request,
    user: AuthUser = Depends(require_role("restaurant", "admin")),
) -> dict:
    db: Database = request.app.state.db
    now = utc_now_iso()
    with db.write() as conn:
        rfq = conn.execute("SELECT * FROM rfqs WHERE id = ?;", (rfq_id,)).fetchone()
        if not rfq:
            raise AppError(404, "RFQ_NOT_FOUND", "RFQ not found.")
        if user.role == "restaurant" and int(rfq["restaurant_id"]) != user.restaurant_id:
            raise AppError(403, "FORBIDDEN", "You can only cancel your own RFQs.")
        if rfq["status"] not in ("open", "quoted"):
            raise AppError(
                409,
                "INVALID_STATUS_TRANSITION",
                f"Cannot cancel RFQ in status '{rfq['status']}'.",
            )
        conn.execute(
            "UPDATE rfqs SET status = 'cancelled', updated_at = ? WHERE id = ?;",
            (now, rfq_id),
        )
        conn.execute(
            "UPDATE rfq_quotes SET status = 'rejected', updated_at = ? WHERE rfq_id = ? AND status = 'submitted';",
            (now, rfq_id),
        )
        return fetch_rfq_detail(conn, rfq_id, user)
