"""Recurring prep par lists and 1-click delta cart loader."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, Request

from backend.db import Database, require_lastrowid, utc_now_iso
from backend.errors import AppError
from backend.models import (
    ParListCreateRequest,
    ParListLoadRequest,
    ParListUpdateRequest,
)
from backend.security import AuthUser, require_role
from backend.services.orders import build_cart_summary
from backend.services.pricing import compute_par_delta

router = APIRouter(prefix="/api/par-lists", tags=["par-lists"])


def _fetch_par_list(conn, par_list_id: int) -> dict[str, Any]:
    pl = conn.execute("SELECT * FROM par_lists WHERE id = ?;", (par_list_id,)).fetchone()
    if not pl:
        raise AppError(404, "PAR_LIST_NOT_FOUND", "Par list not found.")
    items = [
        dict(r)
        for r in conn.execute(
            """
            SELECT pli.*,
                   p.name AS product_name,
                   p.sku,
                   p.unit,
                   p.base_price_cents,
                   p.moq,
                   p.stock_qty,
                   p.is_active,
                   s.business_name AS supplier_name,
                   s.id AS supplier_id
            FROM par_list_items pli
            JOIN products p ON p.id = pli.product_id
            JOIN suppliers s ON s.id = p.supplier_id
            WHERE pli.par_list_id = ?
            ORDER BY s.business_name ASC, p.name ASC;
            """,
            (par_list_id,),
        ).fetchall()
    ]
    for it in items:
        it["is_active"] = bool(it["is_active"])
        it["order_qty"] = compute_par_delta(int(it["par_qty"]), int(it["on_hand_qty"]))
    result = dict(pl)
    result["items"] = items
    result["estimated_subtotal_cents"] = sum(
        it["order_qty"] * int(it["base_price_cents"]) for it in items if it["is_active"]
    )
    return result


@router.get("")
def list_par_lists(
    request: Request,
    user: AuthUser = Depends(require_role("restaurant")),
) -> dict:
    if user.restaurant_id is None:
        raise AppError(403, "FORBIDDEN", "Restaurant profile required.")
    db: Database = request.app.state.db
    with db.read() as conn:
        ids = [
            int(r["id"])
            for r in conn.execute(
                "SELECT id FROM par_lists WHERE restaurant_id = ? ORDER BY updated_at DESC, id DESC;",
                (user.restaurant_id,),
            ).fetchall()
        ]
        items = [_fetch_par_list(conn, pid) for pid in ids]
    return {"items": items, "total": len(items)}


@router.post("", status_code=201)
def create_par_list(
    payload: ParListCreateRequest,
    request: Request,
    user: AuthUser = Depends(require_role("restaurant")),
) -> dict:
    if user.restaurant_id is None:
        raise AppError(403, "FORBIDDEN", "Restaurant profile required.")
    db: Database = request.app.state.db
    now = utc_now_iso()
    with db.write() as conn:
        cur = conn.execute(
            """
            INSERT INTO par_lists (restaurant_id, name, description, frequency, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, ?);
            """,
            (user.restaurant_id, payload.name, payload.description, payload.frequency, now, now),
        )
        par_list_id = require_lastrowid(cur.lastrowid)
        for item in payload.items:
            prod = conn.execute("SELECT id FROM products WHERE id = ?;", (item.product_id,)).fetchone()
            if not prod:
                raise AppError(400, "INVALID_PRODUCT", f"Product {item.product_id} not found.")
            conn.execute(
                """
                INSERT INTO par_list_items (par_list_id, product_id, par_qty, on_hand_qty, notes)
                VALUES (?, ?, ?, ?, ?)
                ON CONFLICT(par_list_id, product_id) DO UPDATE SET
                    par_qty = excluded.par_qty,
                    on_hand_qty = excluded.on_hand_qty,
                    notes = excluded.notes;
                """,
                (par_list_id, item.product_id, item.par_qty, item.on_hand_qty, item.notes),
            )
        return _fetch_par_list(conn, par_list_id)


@router.patch("/{par_list_id}")
def update_par_list(
    par_list_id: int,
    payload: ParListUpdateRequest,
    request: Request,
    user: AuthUser = Depends(require_role("restaurant")),
) -> dict:
    if user.restaurant_id is None:
        raise AppError(403, "FORBIDDEN", "Restaurant profile required.")
    db: Database = request.app.state.db
    data = payload.model_dump(exclude_unset=True)
    now = utc_now_iso()

    with db.write() as conn:
        existing = conn.execute(
            "SELECT * FROM par_lists WHERE id = ?;", (par_list_id,)
        ).fetchone()
        if not existing:
            raise AppError(404, "PAR_LIST_NOT_FOUND", "Par list not found.")
        if int(existing["restaurant_id"]) != user.restaurant_id:
            raise AppError(403, "FORBIDDEN", "You can only update your own par lists.")

        conn.execute(
            """
            UPDATE par_lists
            SET name = ?, description = ?, frequency = ?, updated_at = ?
            WHERE id = ?;
            """,
            (
                data.get("name", existing["name"]),
                data.get("description", existing["description"]),
                data.get("frequency", existing["frequency"]),
                now,
                par_list_id,
            ),
        )
        if "items" in data and data["items"] is not None:
            conn.execute("DELETE FROM par_list_items WHERE par_list_id = ?;", (par_list_id,))
            for item in data["items"]:
                prod = conn.execute(
                    "SELECT id FROM products WHERE id = ?;", (int(item["product_id"]),)
                ).fetchone()
                if not prod:
                    raise AppError(400, "INVALID_PRODUCT", f"Product {item['product_id']} not found.")
                conn.execute(
                    """
                    INSERT INTO par_list_items (par_list_id, product_id, par_qty, on_hand_qty, notes)
                    VALUES (?, ?, ?, ?, ?)
                    ON CONFLICT(par_list_id, product_id) DO UPDATE SET
                        par_qty = excluded.par_qty,
                        on_hand_qty = excluded.on_hand_qty,
                        notes = excluded.notes;
                    """,
                    (
                        par_list_id,
                        int(item["product_id"]),
                        int(item["par_qty"]),
                        int(item.get("on_hand_qty", 0)),
                        item.get("notes", ""),
                    ),
                )
        return _fetch_par_list(conn, par_list_id)


@router.delete("/{par_list_id}")
def delete_par_list(
    par_list_id: int,
    request: Request,
    user: AuthUser = Depends(require_role("restaurant")),
) -> dict:
    if user.restaurant_id is None:
        raise AppError(403, "FORBIDDEN", "Restaurant profile required.")
    db: Database = request.app.state.db
    with db.write() as conn:
        existing = conn.execute(
            "SELECT restaurant_id FROM par_lists WHERE id = ?;", (par_list_id,)
        ).fetchone()
        if not existing:
            raise AppError(404, "PAR_LIST_NOT_FOUND", "Par list not found.")
        if int(existing["restaurant_id"]) != user.restaurant_id:
            raise AppError(403, "FORBIDDEN", "You can only delete your own par lists.")
        conn.execute("DELETE FROM par_lists WHERE id = ?;", (par_list_id,))
    return {"deleted": True, "id": par_list_id}


@router.post("/{par_list_id}/load-to-cart")
def load_par_list_to_cart(
    par_list_id: int,
    request: Request,
    payload: ParListLoadRequest | None = None,
    user: AuthUser = Depends(require_role("restaurant")),
) -> dict:
    if user.restaurant_id is None:
        raise AppError(403, "FORBIDDEN", "Restaurant profile required.")
    db: Database = request.app.state.db
    overrides = payload.on_hand_overrides if payload else {}
    now = utc_now_iso()

    with db.write() as conn:
        pl = conn.execute(
            "SELECT restaurant_id FROM par_lists WHERE id = ?;", (par_list_id,)
        ).fetchone()
        if not pl:
            raise AppError(404, "PAR_LIST_NOT_FOUND", "Par list not found.")
        if int(pl["restaurant_id"]) != user.restaurant_id:
            raise AppError(403, "FORBIDDEN", "You can only load your own par lists.")

        items = conn.execute(
            """
            SELECT pli.*, p.name AS product_name, p.is_active, p.stock_qty, p.moq
            FROM par_list_items pli
            JOIN products p ON p.id = pli.product_id
            WHERE pli.par_list_id = ?;
            """,
            (par_list_id,),
        ).fetchall()

        added: list[dict[str, Any]] = []
        skipped: list[dict[str, Any]] = []
        for it in items:
            pid = int(it["product_id"])
            on_hand = int(overrides.get(str(pid), it["on_hand_qty"]))
            on_hand = max(0, on_hand)
            delta = compute_par_delta(int(it["par_qty"]), on_hand)
            # Persist updated on_hand count for convenience
            if str(pid) in overrides:
                conn.execute(
                    "UPDATE par_list_items SET on_hand_qty = ? WHERE id = ?;",
                    (on_hand, int(it["id"])),
                )
            if delta == 0:
                continue
            if not it["is_active"]:
                skipped.append({"product_id": pid, "name": it["product_name"], "reason": "Product inactive."})
                continue
            stock = int(it["stock_qty"])
            moq = int(it["moq"])
            target_qty = max(delta, moq)
            if stock < moq:
                skipped.append({"product_id": pid, "name": it["product_name"], "reason": "Insufficient stock."})
                continue
            qty_to_load = min(target_qty, stock)
            existing = conn.execute(
                "SELECT qty FROM cart_items WHERE restaurant_id = ? AND product_id = ?;",
                (user.restaurant_id, pid),
            ).fetchone()
            new_qty = min(stock, (int(existing["qty"]) if existing else 0) + qty_to_load)
            conn.execute(
                """
                INSERT INTO cart_items (restaurant_id, product_id, qty, note, updated_at)
                VALUES (?, ?, ?, '', ?)
                ON CONFLICT(restaurant_id, product_id) DO UPDATE SET qty = excluded.qty, updated_at = excluded.updated_at;
                """,
                (user.restaurant_id, pid, new_qty, now),
            )
            added.append({"product_id": pid, "name": it["product_name"], "qty_added": qty_to_load, "cart_qty": new_qty})

        conn.execute("UPDATE par_lists SET updated_at = ? WHERE id = ?;", (now, par_list_id))
        cart = build_cart_summary(conn, user.restaurant_id)

    return {"added": added, "skipped": skipped, "cart": cart}
