"""Restaurant shopping cart endpoints grouped by supplier."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Request

from backend.db import Database, utc_now_iso
from backend.errors import AppError
from backend.models import CartItemAddRequest, CartItemUpdateRequest
from backend.security import AuthUser, require_role
from backend.services.orders import build_cart_summary

router = APIRouter(prefix="/api/cart", tags=["cart"])


def _require_restaurant_id(user: AuthUser) -> int:
    if user.restaurant_id is None:
        raise AppError(403, "FORBIDDEN", "Restaurant profile required.")
    return user.restaurant_id


@router.get("")
def get_cart(
    request: Request,
    user: AuthUser = Depends(require_role("restaurant")),
) -> dict:
    restaurant_id = _require_restaurant_id(user)
    db: Database = request.app.state.db
    with db.read() as conn:
        return build_cart_summary(conn, restaurant_id)


@router.post("/items")
def add_cart_item(
    payload: CartItemAddRequest,
    request: Request,
    user: AuthUser = Depends(require_role("restaurant")),
) -> dict:
    restaurant_id = _require_restaurant_id(user)
    db: Database = request.app.state.db
    now = utc_now_iso()

    with db.write() as conn:
        product = conn.execute(
            """
            SELECT p.id, p.name, p.stock_qty, p.moq, p.is_active, s.verification_status
            FROM products p
            JOIN suppliers s ON s.id = p.supplier_id
            WHERE p.id = ?;
            """,
            (payload.product_id,),
        ).fetchone()
        if not product or not product["is_active"]:
            raise AppError(404, "PRODUCT_NOT_FOUND", "Product not found or unavailable.")
        if product["verification_status"] != "verified":
            raise AppError(409, "SUPPLIER_UNVERIFIED", "This supplier is not verified for ordering.")

        existing = conn.execute(
            "SELECT qty FROM cart_items WHERE restaurant_id = ? AND product_id = ?;",
            (restaurant_id, payload.product_id),
        ).fetchone()
        new_qty = (int(existing["qty"]) if existing else 0) + payload.qty
        if new_qty > int(product["stock_qty"]):
            raise AppError(
                409,
                "INSUFFICIENT_STOCK",
                f"Only {product['stock_qty']} available for {product['name']}.",
                {"stock_qty": int(product["stock_qty"])},
            )

        conn.execute(
            """
            INSERT INTO cart_items (restaurant_id, product_id, qty, note, updated_at)
            VALUES (?, ?, ?, ?, ?)
            ON CONFLICT(restaurant_id, product_id) DO UPDATE SET
                qty = excluded.qty,
                note = CASE WHEN excluded.note != '' THEN excluded.note ELSE cart_items.note END,
                updated_at = excluded.updated_at;
            """,
            (restaurant_id, payload.product_id, new_qty, payload.note, now),
        )
        return build_cart_summary(conn, restaurant_id)


@router.patch("/items/{product_id}")
def update_cart_item(
    product_id: int,
    payload: CartItemUpdateRequest,
    request: Request,
    user: AuthUser = Depends(require_role("restaurant")),
) -> dict:
    restaurant_id = _require_restaurant_id(user)
    db: Database = request.app.state.db
    now = utc_now_iso()

    with db.write() as conn:
        existing = conn.execute(
            "SELECT id, note FROM cart_items WHERE restaurant_id = ? AND product_id = ?;",
            (restaurant_id, product_id),
        ).fetchone()
        if not existing:
            raise AppError(404, "CART_ITEM_NOT_FOUND", "Item is not in your cart.")

        if payload.qty == 0:
            conn.execute(
                "DELETE FROM cart_items WHERE restaurant_id = ? AND product_id = ?;",
                (restaurant_id, product_id),
            )
        else:
            product = conn.execute(
                "SELECT name, stock_qty, is_active FROM products WHERE id = ?;",
                (product_id,),
            ).fetchone()
            if not product or not product["is_active"]:
                raise AppError(409, "PRODUCT_UNAVAILABLE", "Product is no longer active.")
            if payload.qty > int(product["stock_qty"]):
                raise AppError(
                    409,
                    "INSUFFICIENT_STOCK",
                    f"Only {product['stock_qty']} available for {product['name']}.",
                )
            new_note = payload.note if payload.note is not None else existing["note"]
            conn.execute(
                """
                UPDATE cart_items
                SET qty = ?, note = ?, updated_at = ?
                WHERE restaurant_id = ? AND product_id = ?;
                """,
                (payload.qty, new_note, now, restaurant_id, product_id),
            )
        return build_cart_summary(conn, restaurant_id)


@router.delete("/items/{product_id}")
def remove_cart_item(
    product_id: int,
    request: Request,
    user: AuthUser = Depends(require_role("restaurant")),
) -> dict:
    restaurant_id = _require_restaurant_id(user)
    db: Database = request.app.state.db
    with db.write() as conn:
        conn.execute(
            "DELETE FROM cart_items WHERE restaurant_id = ? AND product_id = ?;",
            (restaurant_id, product_id),
        )
        return build_cart_summary(conn, restaurant_id)


@router.delete("")
def clear_cart(
    request: Request,
    user: AuthUser = Depends(require_role("restaurant")),
) -> dict:
    restaurant_id = _require_restaurant_id(user)
    db: Database = request.app.state.db
    with db.write() as conn:
        conn.execute("DELETE FROM cart_items WHERE restaurant_id = ?;", (restaurant_id,))
        return build_cart_summary(conn, restaurant_id)
