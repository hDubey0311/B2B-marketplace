"""Supplier discovery, storefront details, and supplier self-service endpoints."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, Query, Request

from backend.db import Database, utc_now_iso
from backend.errors import AppError
from backend.models import SupplierProfileUpdateRequest
from backend.routers.catalog import _attach_tiers, _load_restaurant_coords
from backend.security import AuthUser, get_optional_user, require_role
from backend.services.analytics import get_supplier_dashboard

router = APIRouter(prefix="/api/suppliers", tags=["suppliers"])


@router.get("/me/dashboard")
def supplier_dashboard(
    request: Request,
    user: AuthUser = Depends(require_role("supplier")),
) -> dict:
    if user.supplier_id is None:
        raise AppError(403, "FORBIDDEN", "Supplier profile not found.")
    db: Database = request.app.state.db
    with db.read() as conn:
        return get_supplier_dashboard(conn, user.supplier_id)


@router.get("/me/products")
def supplier_my_products(
    request: Request,
    include_inactive: bool = Query(default=True),
    user: AuthUser = Depends(require_role("supplier")),
) -> dict:
    if user.supplier_id is None:
        raise AppError(403, "FORBIDDEN", "Supplier profile not found.")
    db: Database = request.app.state.db
    clause = "p.supplier_id = ?"
    if not include_inactive:
        clause += " AND p.is_active = 1"
    with db.read() as conn:
        rows = [
            dict(r)
            for r in conn.execute(
                f"""
                SELECT p.*, c.name AS category_name, c.slug AS category_slug,
                       c.illustration_file AS category_illustration
                FROM products p
                JOIN categories c ON c.id = p.category_id
                WHERE {clause}
                ORDER BY p.is_active DESC, p.updated_at DESC, p.name ASC;
                """,
                (user.supplier_id,),
            ).fetchall()
        ]
        _attach_tiers(conn, rows)
    return {"items": rows, "total": len(rows)}


@router.patch("/me/profile")
def update_supplier_profile(
    payload: SupplierProfileUpdateRequest,
    request: Request,
    user: AuthUser = Depends(require_role("supplier")),
) -> dict:
    if user.supplier_id is None:
        raise AppError(403, "FORBIDDEN", "Supplier profile not found.")
    db: Database = request.app.state.db
    integrations = request.app.state.integrations
    data = payload.model_dump(exclude_unset=True)
    if not data:
        with db.read() as conn:
            row = conn.execute("SELECT * FROM suppliers WHERE id = ?;", (user.supplier_id,)).fetchone()
            return dict(row)

    with db.write() as conn:
        current = conn.execute("SELECT * FROM suppliers WHERE id = ?;", (user.supplier_id,)).fetchone()
        sets: list[str] = []
        values: list[Any] = []
        for field in (
            "business_name",
            "tagline",
            "description",
            "specialty",
            "phone",
            "address_line",
            "city",
            "state",
            "postal_code",
            "service_radius_miles",
            "base_lead_days",
            "min_order_cents",
            "delivery_fee_cents",
            "free_delivery_threshold_cents",
        ):
            if field in data:
                sets.append(f"{field} = ?")
                values.append(data[field])

        if any(k in data for k in ("city", "state", "postal_code")):
            geo = integrations.geocoding.geocode(
                data.get("city") or current["city"],
                data.get("state") or current["state"],
                data.get("postal_code") or current["postal_code"],
            )
            sets.extend(["latitude = ?", "longitude = ?"])
            values.extend([geo.lat, geo.lng])

        sets.append("updated_at = ?")
        values.append(utc_now_iso())
        values.append(user.supplier_id)
        conn.execute(f"UPDATE suppliers SET {', '.join(sets)} WHERE id = ?;", values)
        updated = conn.execute("SELECT * FROM suppliers WHERE id = ?;", (user.supplier_id,)).fetchone()
    return dict(updated)


@router.get("")
def list_suppliers(
    request: Request,
    q: str = Query(default="", max_length=120),
    verified_only: bool = Query(default=True),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    user: AuthUser | None = Depends(get_optional_user),
) -> dict:
    import math

    db: Database = request.app.state.db
    integrations = request.app.state.integrations
    where: list[str] = []
    params: list[Any] = []
    if verified_only:
        where.append("s.verification_status = 'verified'")
    if q.strip():
        like = f"%{q.strip()}%"
        where.append("(s.business_name LIKE ? OR s.specialty LIKE ? OR s.city LIKE ? OR s.tagline LIKE ?)")
        params.extend([like, like, like, like])
    where_sql = f"WHERE {' AND '.join(where)}" if where else ""
    offset = (page - 1) * page_size

    with db.read() as conn:
        total = int(
            conn.execute(
                f"SELECT COUNT(*) AS cnt FROM suppliers s {where_sql};",
                params,
            ).fetchone()["cnt"]
        )
        rows = [
            dict(r)
            for r in conn.execute(
                f"""
                SELECT s.id, s.business_name, s.slug, s.tagline, s.description, s.specialty,
                       s.city, s.state, s.postal_code, s.latitude, s.longitude,
                       s.service_radius_miles, s.base_lead_days, s.min_order_cents,
                       s.delivery_fee_cents, s.free_delivery_threshold_cents,
                       s.verification_status, s.avg_rating, s.review_count,
                       COUNT(CASE WHEN p.is_active = 1 THEN 1 END) AS product_count
                FROM suppliers s
                LEFT JOIN products p ON p.supplier_id = s.id
                {where_sql}
                GROUP BY s.id
                ORDER BY s.avg_rating DESC, s.business_name ASC
                LIMIT ? OFFSET ?;
                """,
                [*params, page_size, offset],
            ).fetchall()
        ]
        buyer_coords = _load_restaurant_coords(conn, user)

    from integrations.types import GeoPoint

    buyer_pt = (
        GeoPoint(lat=buyer_coords[0], lng=buyer_coords[1], city="", state="", postal_code="", source="db")
        if buyer_coords
        else None
    )
    for row in rows:
        dist_mi = None
        eta_days = int(row["base_lead_days"])
        if buyer_pt and row["latitude"] is not None and row["longitude"] is not None:
            sup_pt = GeoPoint(
                lat=float(row["latitude"]),
                lng=float(row["longitude"]),
                city=row["city"],
                state=row["state"],
                postal_code=row["postal_code"],
                source="db",
            )
            dist_mi = round(integrations.geocoding.distance_miles(buyer_pt, sup_pt), 1)
            est = integrations.geocoding.estimate_delivery(
                dist_mi, int(row["service_radius_miles"]), int(row["base_lead_days"])
            )
            eta_days = est.eta_days
            row["in_service_radius"] = est.in_service_area
        else:
            row["in_service_radius"] = True
        row["distance_miles"] = dist_mi
        row["estimated_delivery_days"] = eta_days
        row.pop("latitude", None)
        row.pop("longitude", None)

    total_pages = max(1, math.ceil(total / page_size))
    return {
        "items": rows,
        "total": total,
        "page": page,
        "page_size": page_size,
        "total_pages": total_pages,
    }


@router.get("/{supplier_id}")
def get_supplier_storefront(
    supplier_id: int,
    request: Request,
    user: AuthUser | None = Depends(get_optional_user),
) -> dict:
    db: Database = request.app.state.db
    integrations = request.app.state.integrations
    with db.read() as conn:
        row = conn.execute(
            """
            SELECT s.id, s.business_name, s.slug, s.tagline, s.description, s.specialty,
                   s.phone, s.address_line, s.city, s.state, s.postal_code,
                   s.latitude, s.longitude, s.service_radius_miles, s.base_lead_days,
                   s.min_order_cents, s.delivery_fee_cents, s.free_delivery_threshold_cents,
                   s.verification_status, s.avg_rating, s.review_count, s.created_at
            FROM suppliers s
            WHERE s.id = ?;
            """,
            (supplier_id,),
        ).fetchone()
        if not row:
            raise AppError(404, "SUPPLIER_NOT_FOUND", "Supplier not found.")
        supplier = dict(row)
        buyer_coords = _load_restaurant_coords(conn, user)

        if buyer_coords and supplier["latitude"] is not None and supplier["longitude"] is not None:
            from integrations.types import GeoPoint

            dist_mi = round(
                integrations.geocoding.distance_miles(
                    GeoPoint(lat=buyer_coords[0], lng=buyer_coords[1], city="", state="", postal_code="", source="db"),
                    GeoPoint(
                        lat=float(supplier["latitude"]),
                        lng=float(supplier["longitude"]),
                        city=supplier["city"],
                        state=supplier["state"],
                        postal_code=supplier["postal_code"],
                        source="db",
                    ),
                ),
                1,
            )
            est = integrations.geocoding.estimate_delivery(
                dist_mi, int(supplier["service_radius_miles"]), int(supplier["base_lead_days"])
            )
            supplier["distance_miles"] = dist_mi
            supplier["estimated_delivery_days"] = est.eta_days
            supplier["in_service_radius"] = est.in_service_area
        else:
            supplier["distance_miles"] = None
            supplier["estimated_delivery_days"] = int(supplier["base_lead_days"])
            supplier["in_service_radius"] = True
        supplier.pop("latitude", None)
        supplier.pop("longitude", None)

        products = [
            dict(p)
            for p in conn.execute(
                """
                SELECT p.*, c.name AS category_name, c.slug AS category_slug,
                       c.illustration_file AS category_illustration
                FROM products p
                JOIN categories c ON c.id = p.category_id
                WHERE p.supplier_id = ? AND p.is_active = 1
                ORDER BY c.sort_order ASC, p.name ASC;
                """,
                (supplier_id,),
            ).fetchall()
        ]
        _attach_tiers(conn, products)

        reviews = [
            dict(rev)
            for rev in conn.execute(
                """
                SELECT rv.id, rv.rating, rv.quality_rating, rv.delivery_rating, rv.value_rating,
                       rv.comment, rv.supplier_reply, rv.supplier_replied_at, rv.created_at,
                       r.business_name AS restaurant_name, po.po_number
                FROM reviews rv
                JOIN restaurants r ON r.id = rv.restaurant_id
                JOIN purchase_orders po ON po.id = rv.order_id
                WHERE rv.supplier_id = ? AND rv.is_hidden = 0
                ORDER BY rv.created_at DESC
                LIMIT 20;
                """,
                (supplier_id,),
            ).fetchall()
        ]

    return {
        "supplier": supplier,
        "products": products,
        "reviews": reviews,
    }
