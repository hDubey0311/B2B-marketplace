"""Catalog discovery endpoints and supplier product CRUD."""

from __future__ import annotations

import math
from typing import Any

from fastapi import APIRouter, Depends, Query, Request

from backend.db import Database, require_lastrowid, utc_now_iso
from backend.errors import AppError
from backend.models import ProductCreateRequest, ProductUpdateRequest
from backend.security import AuthUser, get_optional_user, require_role
from backend.services.pricing import validate_price_tiers

router = APIRouter(prefix="/api", tags=["catalog"])


def _attach_tiers(conn, products: list[dict[str, Any]]) -> list[dict[str, Any]]:
    if not products:
        return products
    ids = [int(p["id"]) for p in products]
    placeholders = ",".join("?" for _ in ids)
    tier_rows = conn.execute(
        f"""
        SELECT product_id, min_qty, unit_price_cents
        FROM price_tiers
        WHERE product_id IN ({placeholders})
        ORDER BY min_qty ASC;
        """,
        ids,
    ).fetchall()
    tier_map: dict[int, list[dict[str, int]]] = {}
    for tr in tier_rows:
        tier_map.setdefault(int(tr["product_id"]), []).append(
            {"min_qty": int(tr["min_qty"]), "unit_price_cents": int(tr["unit_price_cents"])}
        )
    for p in products:
        p["is_organic"] = bool(p["is_organic"])
        p["is_local"] = bool(p["is_local"])
        p["is_active"] = bool(p["is_active"])
        p["tags"] = [t for t in (p.get("tags") or "").split(",") if t]
        p["price_tiers"] = tier_map.get(int(p["id"]), [])
    return products


def _load_restaurant_coords(conn, user: AuthUser | None) -> tuple[float, float] | None:
    if not user or user.restaurant_id is None:
        return None
    row = conn.execute(
        "SELECT latitude, longitude FROM restaurants WHERE id = ?;",
        (user.restaurant_id,),
    ).fetchone()
    if row and row["latitude"] is not None and row["longitude"] is not None:
        return float(row["latitude"]), float(row["longitude"])
    return None


@router.get("/categories")
def list_categories(request: Request) -> dict:
    db: Database = request.app.state.db
    with db.read() as conn:
        rows = conn.execute(
            """
            SELECT c.*,
                   COUNT(CASE WHEN p.is_active = 1 AND s.verification_status = 'verified' THEN 1 END) AS product_count
            FROM categories c
            LEFT JOIN products p ON p.category_id = c.id
            LEFT JOIN suppliers s ON s.id = p.supplier_id
            GROUP BY c.id
            ORDER BY c.sort_order ASC, c.name ASC;
            """
        ).fetchall()
    return {"items": [dict(r) for r in rows]}


@router.get("/products")
def list_products(
    request: Request,
    q: str = Query(default="", max_length=120),
    category: str = Query(default="", max_length=80),
    supplier_id: int | None = Query(default=None, gt=0),
    tag: str = Query(default="", max_length=60),
    organic: bool | None = Query(default=None),
    local: bool | None = Query(default=None),
    in_stock: bool = Query(default=False),
    verified_only: bool = Query(default=True),
    max_moq: int | None = Query(default=None, ge=1),
    min_price_cents: int | None = Query(default=None, ge=0),
    max_price_cents: int | None = Query(default=None, ge=0),
    sort: str = Query(default="featured", pattern="^(featured|price_asc|price_desc|rating|distance|newest)$"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    user: AuthUser | None = Depends(get_optional_user),
) -> dict:
    db: Database = request.app.state.db
    integrations = request.app.state.integrations

    where = ["p.is_active = 1"]
    params: list[Any] = []

    if verified_only:
        where.append("s.verification_status = 'verified'")
    if q.strip():
        like = f"%{q.strip()}%"
        where.append("(p.name LIKE ? OR p.description LIKE ? OR p.sku LIKE ? OR s.business_name LIKE ? OR p.tags LIKE ?)")
        params.extend([like, like, like, like, like])
    if category.strip():
        cat = category.strip()
        if cat.isdigit():
            where.append("p.category_id = ?")
            params.append(int(cat))
        else:
            where.append("c.slug = ?")
            params.append(cat)
    if supplier_id is not None:
        where.append("p.supplier_id = ?")
        params.append(supplier_id)
    if tag.strip():
        where.append("LOWER(p.tags) LIKE ?")
        params.append(f"%{tag.strip().lower()}%")
    if organic is True:
        where.append("p.is_organic = 1")
    if local is True:
        where.append("p.is_local = 1")
    if in_stock:
        where.append("p.stock_qty >= p.moq")
    if max_moq is not None:
        where.append("p.moq <= ?")
        params.append(max_moq)
    if min_price_cents is not None:
        where.append("p.base_price_cents >= ?")
        params.append(min_price_cents)
    if max_price_cents is not None:
        where.append("p.base_price_cents <= ?")
        params.append(max_price_cents)

    where_sql = " AND ".join(where)

    with db.read() as conn:
        rows = [
            dict(r)
            for r in conn.execute(
                f"""
                SELECT p.*,
                       c.name AS category_name,
                       c.slug AS category_slug,
                       c.illustration_file AS category_illustration,
                       s.business_name AS supplier_name,
                       s.slug AS supplier_slug,
                       s.city AS supplier_city,
                       s.state AS supplier_state,
                       s.latitude AS supplier_lat,
                       s.longitude AS supplier_lng,
                       s.service_radius_miles,
                       s.base_lead_days,
                       s.avg_rating AS supplier_rating,
                       s.review_count AS supplier_review_count,
                       s.verification_status AS supplier_verification_status
                FROM products p
                JOIN categories c ON c.id = p.category_id
                JOIN suppliers s ON s.id = p.supplier_id
                WHERE {where_sql};
                """,
                params,
            ).fetchall()
        ]
        buyer_coords = _load_restaurant_coords(conn, user)

        # Compute distance & ETA using geocoding adapter
        from integrations.types import GeoPoint

        buyer_pt = (
            GeoPoint(lat=buyer_coords[0], lng=buyer_coords[1], city="", state="", postal_code="", source="db")
            if buyer_coords
            else None
        )
        for row in rows:
            dist_mi = None
            eta_days = int(row["lead_time_days"])
            if buyer_pt and row["supplier_lat"] is not None and row["supplier_lng"] is not None:
                sup_pt = GeoPoint(
                    lat=float(row["supplier_lat"]),
                    lng=float(row["supplier_lng"]),
                    city=row["supplier_city"],
                    state=row["supplier_state"],
                    postal_code="",
                    source="db",
                )
                dist_mi = round(integrations.geocoding.distance_miles(buyer_pt, sup_pt), 1)
                est = integrations.geocoding.estimate_delivery(
                    dist_mi,
                    int(row["service_radius_miles"]),
                    int(row["lead_time_days"]),
                )
                eta_days = est.eta_days
            row["distance_miles"] = dist_mi
            row["estimated_delivery_days"] = eta_days
            row.pop("supplier_lat", None)
            row.pop("supplier_lng", None)

        # Sort in Python so distance sorting works accurately without SQL trig extensions
        if sort == "price_asc":
            rows.sort(key=lambda r: (r["base_price_cents"], r["name"]))
        elif sort == "price_desc":
            rows.sort(key=lambda r: (-r["base_price_cents"], r["name"]))
        elif sort == "rating":
            rows.sort(key=lambda r: (-r["supplier_rating"], -r["supplier_review_count"], r["name"]))
        elif sort == "distance":
            rows.sort(key=lambda r: (r["distance_miles"] if r["distance_miles"] is not None else 99999.0, r["name"]))
        elif sort == "newest":
            rows.sort(key=lambda r: r["created_at"], reverse=True)
        else:
            rows.sort(key=lambda r: (-int(r["is_local"]), -r["supplier_rating"], r["id"]))
            # Round-robin by category so featured highlights span diverse aisles
            by_cat: dict[str, list[dict[str, Any]]] = {}
            for r in rows:
                by_cat.setdefault(str(r.get("category_slug") or ""), []).append(r)
            interleaved: list[dict[str, Any]] = []
            cat_lists = list(by_cat.values())
            depth = 0
            while len(interleaved) < len(rows):
                added = False
                for items in cat_lists:
                    if depth < len(items):
                        interleaved.append(items[depth])
                        added = True
                if not added:
                    break
                depth += 1
            rows = interleaved

        total = len(rows)
        total_pages = max(1, math.ceil(total / page_size))
        start = (page - 1) * page_size
        page_items = rows[start : start + page_size]
        _attach_tiers(conn, page_items)

    return {
        "items": page_items,
        "total": total,
        "page": page,
        "page_size": page_size,
        "total_pages": total_pages,
    }


@router.get("/products/{product_id}")
def get_product(
    product_id: int,
    request: Request,
    user: AuthUser | None = Depends(get_optional_user),
) -> dict:
    db: Database = request.app.state.db
    with db.read() as conn:
        row = conn.execute(
            """
            SELECT p.*,
                   c.name AS category_name,
                   c.slug AS category_slug,
                   c.illustration_file AS category_illustration,
                   s.business_name AS supplier_name,
                   s.slug AS supplier_slug,
                   s.tagline AS supplier_tagline,
                   s.city AS supplier_city,
                   s.state AS supplier_state,
                   s.min_order_cents,
                   s.delivery_fee_cents,
                   s.free_delivery_threshold_cents,
                   s.avg_rating AS supplier_rating,
                   s.review_count AS supplier_review_count,
                   s.verification_status AS supplier_verification_status
            FROM products p
            JOIN categories c ON c.id = p.category_id
            JOIN suppliers s ON s.id = p.supplier_id
            WHERE p.id = ?;
            """,
            (product_id,),
        ).fetchone()
        if not row:
            raise AppError(404, "PRODUCT_NOT_FOUND", "Product not found.")
        item = dict(row)
        if not item["is_active"]:
            is_owner = user and user.role == "supplier" and user.supplier_id == int(item["supplier_id"])
            is_admin = user and user.role == "admin"
            if not (is_owner or is_admin):
                raise AppError(404, "PRODUCT_NOT_FOUND", "Product not found.")
        _attach_tiers(conn, [item])
    return item


@router.post("/suppliers/me/products", status_code=201)
def create_supplier_product(
    payload: ProductCreateRequest,
    request: Request,
    user: AuthUser = Depends(require_role("supplier")),
) -> dict:
    if user.supplier_id is None:
        raise AppError(403, "FORBIDDEN", "Supplier profile not found.")
    db: Database = request.app.state.db
    validated_tiers = validate_price_tiers(
        payload.base_price_cents,
        [t.model_dump() for t in payload.price_tiers],
    )
    now = utc_now_iso()
    tags_str = ",".join(t.strip().lower() for t in payload.tags if t.strip())

    with db.write() as conn:
        cat = conn.execute(
            "SELECT id FROM categories WHERE id = ?;", (payload.category_id,)
        ).fetchone()
        if not cat:
            raise AppError(400, "INVALID_CATEGORY", "Selected category does not exist.")
        dup = conn.execute(
            "SELECT id FROM products WHERE supplier_id = ? AND sku = ?;",
            (user.supplier_id, payload.sku),
        ).fetchone()
        if dup:
            raise AppError(409, "SKU_EXISTS", f"SKU '{payload.sku}' already exists in your catalog.")

        cur = conn.execute(
            """
            INSERT INTO products (
                supplier_id, category_id, sku, name, description, unit, pack_size,
                base_price_cents, tax_rate_bps, moq, stock_qty, lead_time_days,
                origin_region, tags, is_organic, is_local, is_active, image_url,
                created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?);
            """,
            (
                user.supplier_id,
                payload.category_id,
                payload.sku,
                payload.name,
                payload.description,
                payload.unit,
                payload.pack_size,
                payload.base_price_cents,
                payload.tax_rate_bps,
                payload.moq,
                payload.stock_qty,
                payload.lead_time_days,
                payload.origin_region,
                tags_str,
                1 if payload.is_organic else 0,
                1 if payload.is_local else 0,
                1 if payload.is_active else 0,
                payload.image_url,
                now,
                now,
            ),
        )
        product_id = require_lastrowid(cur.lastrowid)
        for tier in validated_tiers:
            conn.execute(
                "INSERT INTO price_tiers (product_id, min_qty, unit_price_cents) VALUES (?, ?, ?);",
                (product_id, tier["min_qty"], tier["unit_price_cents"]),
            )
        row = dict(
            conn.execute(
                """
                SELECT p.*, c.name AS category_name, c.slug AS category_slug
                FROM products p
                JOIN categories c ON c.id = p.category_id
                WHERE p.id = ?;
                """,
                (product_id,),
            ).fetchone()
        )
        _attach_tiers(conn, [row])
    return row


@router.patch("/suppliers/me/products/{product_id}")
def update_supplier_product(
    product_id: int,
    payload: ProductUpdateRequest,
    request: Request,
    user: AuthUser = Depends(require_role("supplier")),
) -> dict:
    if user.supplier_id is None:
        raise AppError(403, "FORBIDDEN", "Supplier profile not found.")
    db: Database = request.app.state.db
    data = payload.model_dump(exclude_unset=True)
    now = utc_now_iso()

    with db.write() as conn:
        existing = conn.execute(
            "SELECT * FROM products WHERE id = ?;", (product_id,)
        ).fetchone()
        if not existing:
            raise AppError(404, "PRODUCT_NOT_FOUND", "Product not found.")
        if int(existing["supplier_id"]) != user.supplier_id:
            raise AppError(403, "FORBIDDEN", "You can only update your own products.")

        if "category_id" in data and data["category_id"] is not None:
            cat = conn.execute(
                "SELECT id FROM categories WHERE id = ?;", (data["category_id"],)
            ).fetchone()
            if not cat:
                raise AppError(400, "INVALID_CATEGORY", "Selected category does not exist.")
        if "sku" in data and data["sku"] != existing["sku"]:
            dup = conn.execute(
                "SELECT id FROM products WHERE supplier_id = ? AND sku = ? AND id != ?;",
                (user.supplier_id, data["sku"], product_id),
            ).fetchone()
            if dup:
                raise AppError(409, "SKU_EXISTS", f"SKU '{data['sku']}' already exists.")

        new_base_price = int(data.get("base_price_cents", existing["base_price_cents"]))
        validated_tiers = None
        if "price_tiers" in data and data["price_tiers"] is not None:
            validated_tiers = validate_price_tiers(new_base_price, data["price_tiers"])

        updatable_fields = (
            "category_id",
            "sku",
            "name",
            "description",
            "unit",
            "pack_size",
            "base_price_cents",
            "tax_rate_bps",
            "moq",
            "stock_qty",
            "lead_time_days",
            "origin_region",
            "image_url",
        )
        sets: list[str] = []
        values: list[Any] = []
        for field in updatable_fields:
            if field in data and data[field] is not None:
                sets.append(f"{field} = ?")
                values.append(data[field])
        if "tags" in data and data["tags"] is not None:
            sets.append("tags = ?")
            values.append(",".join(t.strip().lower() for t in data["tags"] if t.strip()))
        for bool_field in ("is_organic", "is_local", "is_active"):
            if bool_field in data and data[bool_field] is not None:
                sets.append(f"{bool_field} = ?")
                values.append(1 if data[bool_field] else 0)

        sets.append("updated_at = ?")
        values.append(now)
        values.append(product_id)

        conn.execute(f"UPDATE products SET {', '.join(sets)} WHERE id = ?;", values)

        if validated_tiers is not None:
            conn.execute("DELETE FROM price_tiers WHERE product_id = ?;", (product_id,))
            for tier in validated_tiers:
                conn.execute(
                    "INSERT INTO price_tiers (product_id, min_qty, unit_price_cents) VALUES (?, ?, ?);",
                    (product_id, tier["min_qty"], tier["unit_price_cents"]),
                )

        row = dict(
            conn.execute(
                """
                SELECT p.*, c.name AS category_name, c.slug AS category_slug
                FROM products p
                JOIN categories c ON c.id = p.category_id
                WHERE p.id = ?;
                """,
                (product_id,),
            ).fetchone()
        )
        _attach_tiers(conn, [row])
    return row


@router.delete("/suppliers/me/products/{product_id}")
def delete_supplier_product(
    product_id: int,
    request: Request,
    user: AuthUser = Depends(require_role("supplier")),
) -> dict:
    """Hard-delete unreferenced products; soft-deactivate products referenced by orders or RFQ quotes."""
    if user.supplier_id is None:
        raise AppError(403, "FORBIDDEN", "Supplier profile not found.")
    db: Database = request.app.state.db
    with db.write() as conn:
        existing = conn.execute(
            "SELECT id, supplier_id FROM products WHERE id = ?;", (product_id,)
        ).fetchone()
        if not existing:
            raise AppError(404, "PRODUCT_NOT_FOUND", "Product not found.")
        if int(existing["supplier_id"]) != user.supplier_id:
            raise AppError(403, "FORBIDDEN", "You can only remove your own products.")
        order_ref = conn.execute(
            "SELECT 1 FROM order_items WHERE product_id = ? LIMIT 1;", (product_id,)
        ).fetchone()
        rfq_ref = conn.execute(
            "SELECT 1 FROM rfq_quote_items WHERE product_id = ? LIMIT 1;", (product_id,)
        ).fetchone()
        if order_ref is None and rfq_ref is None:
            conn.execute("DELETE FROM price_tiers WHERE product_id = ?;", (product_id,))
            conn.execute("DELETE FROM cart_items WHERE product_id = ?;", (product_id,))
            conn.execute("DELETE FROM par_list_items WHERE product_id = ?;", (product_id,))
            conn.execute("DELETE FROM products WHERE id = ?;", (product_id,))
            return {"deleted": True, "soft": False, "id": product_id}
        conn.execute(
            "UPDATE products SET is_active = 0, updated_at = ? WHERE id = ?;",
            (utc_now_iso(), product_id),
        )
    return {"deleted": True, "soft": True, "id": product_id, "is_active": False}
