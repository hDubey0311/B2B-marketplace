"""Purchase order checkout, listing, detail, status transitions, and reorder endpoints."""

from __future__ import annotations

import math
from typing import Any

from fastapi import APIRouter, Depends, Header, Query, Request, Response

from backend.db import Database
from backend.errors import AppError
from backend.models import CheckoutRequest, OrderStatusUpdateRequest
from backend.security import AuthUser, get_current_user, require_role
from backend.services.orders import (
    checkout_cart,
    fetch_order_detail,
    reorder_into_cart,
    transition_order_status,
)

router = APIRouter(prefix="/api/orders", tags=["orders"])


@router.post("/checkout", status_code=201)
def checkout(
    payload: CheckoutRequest,
    request: Request,
    response: Response,
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    user: AuthUser = Depends(require_role("restaurant")),
) -> dict:
    if user.restaurant_id is None:
        raise AppError(403, "FORBIDDEN", "Restaurant profile required.")
    db: Database = request.app.state.db
    integrations = request.app.state.integrations

    with db.write() as conn:
        restaurant = conn.execute(
            "SELECT * FROM restaurants WHERE id = ?;", (user.restaurant_id,)
        ).fetchone()
        if not restaurant:
            raise AppError(404, "RESTAURANT_NOT_FOUND", "Restaurant profile not found.")
        if restaurant["verification_status"] == "suspended":
            raise AppError(403, "ACCOUNT_SUSPENDED", "Your restaurant account is currently suspended.")
        status_code, body, replayed = checkout_cart(
            conn=conn,
            integrations=integrations,
            user=user,
            restaurant=restaurant,
            payload=payload.model_dump(),
            idempotency_key=idempotency_key,
        )
    response.status_code = status_code
    if replayed:
        body["replayed"] = True
        response.headers["X-Idempotent-Replay"] = "true"
    return body


@router.get("")
def list_orders(
    request: Request,
    status: str = Query(default="", max_length=32),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    user: AuthUser = Depends(get_current_user),
) -> dict:
    db: Database = request.app.state.db
    where: list[str] = []
    params: list[Any] = []

    if user.role == "restaurant":
        where.append("po.restaurant_id = ?")
        params.append(user.restaurant_id)
    elif user.role == "supplier":
        where.append("po.supplier_id = ?")
        params.append(user.supplier_id)

    if status.strip():
        where.append("po.status = ?")
        params.append(status.strip())

    where_sql = f"WHERE {' AND '.join(where)}" if where else ""
    offset = (page - 1) * page_size

    with db.read() as conn:
        total = int(
            conn.execute(
                f"SELECT COUNT(*) AS cnt FROM purchase_orders po {where_sql};", params
            ).fetchone()["cnt"]
        )
        rows = [
            dict(r)
            for r in conn.execute(
                f"""
                SELECT po.*,
                       inv.id AS invoice_id,
                       inv.invoice_number,
                       inv.status AS invoice_status,
                       (SELECT COUNT(*) FROM order_items oi WHERE oi.order_id = po.id) AS item_count,
                       (SELECT id FROM reviews rv WHERE rv.order_id = po.id) AS review_id
                FROM purchase_orders po
                LEFT JOIN invoices inv ON inv.order_id = po.id
                {where_sql}
                ORDER BY po.created_at DESC, po.id DESC
                LIMIT ? OFFSET ?;
                """,
                [*params, page_size, offset],
            ).fetchall()
        ]

    return {
        "items": rows,
        "total": total,
        "page": page,
        "page_size": page_size,
        "total_pages": max(1, math.ceil(total / page_size)),
    }


@router.get("/{order_id}")
def get_order(
    order_id: int,
    request: Request,
    user: AuthUser = Depends(get_current_user),
) -> dict:
    db: Database = request.app.state.db
    with db.read() as conn:
        detail = fetch_order_detail(conn, order_id)
    if user.role == "restaurant" and int(detail["restaurant_id"]) != user.restaurant_id:
        raise AppError(403, "FORBIDDEN", "You can only view your own purchase orders.")
    if user.role == "supplier" and int(detail["supplier_id"]) != user.supplier_id:
        raise AppError(403, "FORBIDDEN", "You can only view purchase orders assigned to you.")
    return detail


@router.post("/{order_id}/status")
def update_order_status(
    order_id: int,
    payload: OrderStatusUpdateRequest,
    request: Request,
    user: AuthUser = Depends(get_current_user),
) -> dict:
    db: Database = request.app.state.db
    integrations = request.app.state.integrations
    with db.write() as conn:
        return transition_order_status(
            conn=conn,
            integrations=integrations,
            order_id=order_id,
            user=user,
            next_status=payload.status,
            note=payload.note,
            tracking_note=payload.tracking_note,
            cancel_reason=payload.cancel_reason,
        )


@router.post("/{order_id}/reorder")
def reorder(
    order_id: int,
    request: Request,
    user: AuthUser = Depends(require_role("restaurant")),
) -> dict:
    if user.restaurant_id is None:
        raise AppError(403, "FORBIDDEN", "Restaurant profile required.")
    db: Database = request.app.state.db
    with db.write() as conn:
        return reorder_into_cart(conn, order_id, user.restaurant_id)
