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


def _format_address(
    address_line: str | None,
    city: str | None,
    state: str | None,
    postal_code: str | None,
) -> str:
    street = (address_line or "").strip()
    city_part = (city or "").strip()
    state_zip = " ".join(part for part in ((state or "").strip(), (postal_code or "").strip()) if part)
    locality = ", ".join(part for part in (city_part, state_zip) if part)
    return ", ".join(part for part in (street, locality) if part)


@router.get("/{order_id}/navigation")
def get_order_navigation(
    order_id: int,
    request: Request,
    origin_lat: float | None = Query(default=None, ge=-90.0, le=90.0),
    origin_lng: float | None = Query(default=None, ge=-180.0, le=180.0),
    user: AuthUser = Depends(get_current_user),
) -> dict:
    """Return Google Maps turn-by-turn navigation URLs and driving ETA for an order."""
    if (origin_lat is None) != (origin_lng is None):
        raise AppError(
            422,
            "INVALID_ORIGIN_COORDS",
            "Both origin_lat and origin_lng must be provided together.",
        )

    db: Database = request.app.state.db
    integrations = request.app.state.integrations

    with db.read() as conn:
        row = conn.execute(
            """
            SELECT
                po.id, po.po_number, po.status, po.restaurant_id, po.supplier_id,
                po.delivery_address, po.requested_delivery_date, po.tracking_note,
                po.supplier_snapshot_name, po.restaurant_snapshot_name,
                s.address_line AS sup_address_line, s.city AS sup_city,
                s.state AS sup_state, s.postal_code AS sup_postal_code,
                s.latitude AS sup_lat, s.longitude AS sup_lng,
                r.address_line AS rest_address_line, r.city AS rest_city,
                r.state AS rest_state, r.postal_code AS rest_postal_code,
                r.latitude AS rest_lat, r.longitude AS rest_lng,
                r.delivery_instructions AS rest_delivery_instructions
            FROM purchase_orders po
            JOIN suppliers s ON s.id = po.supplier_id
            JOIN restaurants r ON r.id = po.restaurant_id
            WHERE po.id = ?;
            """,
            (order_id,),
        ).fetchone()

    if not row:
        raise AppError(404, "ORDER_NOT_FOUND", "Purchase order not found.")
    if user.role == "restaurant" and int(row["restaurant_id"]) != user.restaurant_id:
        raise AppError(403, "FORBIDDEN", "You can only view navigation for your own purchase orders.")
    if user.role == "supplier" and int(row["supplier_id"]) != user.supplier_id:
        raise AppError(403, "FORBIDDEN", "You can only view navigation for purchase orders assigned to you.")

    supplier_addr = _format_address(
        row["sup_address_line"], row["sup_city"], row["sup_state"], row["sup_postal_code"]
    )
    restaurant_profile_addr = _format_address(
        row["rest_address_line"], row["rest_city"], row["rest_state"], row["rest_postal_code"]
    )
    destination_addr = (row["delivery_address"] or "").strip() or restaurant_profile_addr

    resolved_o_lat: float | None
    resolved_o_lng: float | None
    if origin_lat is not None and origin_lng is not None:
        resolved_origin_addr = ""
        resolved_o_lat = origin_lat
        resolved_o_lng = origin_lng
    else:
        resolved_origin_addr = supplier_addr
        resolved_o_lat = float(row["sup_lat"]) if row["sup_lat"] is not None else None
        resolved_o_lng = float(row["sup_lng"]) if row["sup_lng"] is not None else None
        if (resolved_o_lat is None or resolved_o_lng is None) and (row["sup_city"] or row["sup_postal_code"]):
            geo_s = integrations.geocoding.geocode(
                row["sup_city"] or "", row["sup_state"] or "", row["sup_postal_code"] or ""
            )
            resolved_o_lat, resolved_o_lng = geo_s.lat, geo_s.lng

    resolved_d_lat = float(row["rest_lat"]) if row["rest_lat"] is not None else None
    resolved_d_lng = float(row["rest_lng"]) if row["rest_lng"] is not None else None
    if (resolved_d_lat is None or resolved_d_lng is None) and (row["rest_city"] or row["rest_postal_code"]):
        geo_r = integrations.geocoding.geocode(
            row["rest_city"] or "", row["rest_state"] or "", row["rest_postal_code"] or ""
        )
        resolved_d_lat, resolved_d_lng = geo_r.lat, geo_r.lng

    route = integrations.navigation.build_route(
        origin_address=resolved_origin_addr,
        destination_address=destination_addr,
        origin_lat=resolved_o_lat,
        origin_lng=resolved_o_lng,
        destination_lat=resolved_d_lat,
        destination_lng=resolved_d_lng,
    )

    return {
        "order_id": int(row["id"]),
        "po_number": row["po_number"],
        "status": row["status"],
        "supplier_name": row["supplier_snapshot_name"],
        "restaurant_name": row["restaurant_snapshot_name"],
        "requested_delivery_date": row["requested_delivery_date"],
        "delivery_instructions": row["rest_delivery_instructions"] or "",
        "origin": {
            "label": route.origin_label,
            "lat": route.origin_lat,
            "lng": route.origin_lng,
            "using_live_origin": origin_lat is not None and origin_lng is not None,
        },
        "destination": {
            "label": route.destination_label,
            "lat": route.destination_lat,
            "lng": route.destination_lng,
        },
        "distance_miles": route.distance_miles,
        "duration_minutes": route.duration_minutes,
        "eta_label": route.eta_label,
        "provider": route.provider,
        "live_traffic_enabled": route.live_traffic_enabled,
        "google_maps_directions_url": route.google_maps_directions_url,
        "google_maps_search_url": route.google_maps_search_url,
    }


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
