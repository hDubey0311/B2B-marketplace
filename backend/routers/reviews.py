"""Verified-order reviews and single supplier replies."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Request

from backend.db import Database, require_lastrowid, utc_now_iso
from backend.errors import AppError
from backend.models import ReviewCreateRequest, ReviewReplyRequest
from backend.security import AuthUser, require_role
from backend.services.notifications import create_notification

router = APIRouter(prefix="/api", tags=["reviews"])


def recompute_supplier_rating(conn, supplier_id: int) -> tuple[float, int]:
    row = conn.execute(
        """
        SELECT COUNT(*) AS cnt, COALESCE(AVG(rating), 0.0) AS avg_rating
        FROM reviews
        WHERE supplier_id = ? AND is_hidden = 0;
        """,
        (supplier_id,),
    ).fetchone()
    cnt = int(row["cnt"] or 0)
    avg = round(float(row["avg_rating"] or 0.0), 2) if cnt > 0 else 0.0
    conn.execute(
        "UPDATE suppliers SET avg_rating = ?, review_count = ?, updated_at = ? WHERE id = ?;",
        (avg, cnt, utc_now_iso(), supplier_id),
    )
    return avg, cnt


@router.post("/orders/{order_id}/review", status_code=201)
def create_review(
    order_id: int,
    payload: ReviewCreateRequest,
    request: Request,
    user: AuthUser = Depends(require_role("restaurant")),
) -> dict:
    db: Database = request.app.state.db
    now = utc_now_iso()

    with db.write() as conn:
        order = conn.execute(
            """
            SELECT po.id, po.po_number, po.restaurant_id, po.supplier_id, po.status,
                   s.user_id AS supplier_user_id
            FROM purchase_orders po
            JOIN suppliers s ON s.id = po.supplier_id
            WHERE po.id = ?;
            """,
            (order_id,),
        ).fetchone()
        if not order:
            raise AppError(404, "ORDER_NOT_FOUND", "Purchase order not found.")
        if int(order["restaurant_id"]) != user.restaurant_id:
            raise AppError(403, "FORBIDDEN", "You can only review your own delivered orders.")
        if order["status"] != "delivered":
            raise AppError(
                409,
                "ORDER_NOT_DELIVERED",
                "Reviews can only be submitted for delivered purchase orders.",
            )
        existing = conn.execute(
            "SELECT id FROM reviews WHERE order_id = ?;", (order_id,)
        ).fetchone()
        if existing:
            raise AppError(409, "REVIEW_EXISTS", "This order has already been reviewed.")

        cur = conn.execute(
            """
            INSERT INTO reviews (
                order_id, restaurant_id, supplier_id,
                rating, quality_rating, delivery_rating, value_rating,
                comment, is_hidden, created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 0, ?, ?);
            """,
            (
                order_id,
                int(order["restaurant_id"]),
                int(order["supplier_id"]),
                payload.rating,
                payload.quality_rating,
                payload.delivery_rating,
                payload.value_rating,
                payload.comment,
                now,
                now,
            ),
        )
        review_id = require_lastrowid(cur.lastrowid)
        avg, cnt = recompute_supplier_rating(conn, int(order["supplier_id"]))

        create_notification(
            conn,
            int(order["supplier_user_id"]),
            "review",
            f"New {payload.rating}-star review on {order['po_number']}",
            payload.comment[:140] or "A buyer left a verified rating on your order.",
            f"/orders/{order_id}",
        )

        row = dict(conn.execute("SELECT * FROM reviews WHERE id = ?;", (review_id,)).fetchone())
        row["is_hidden"] = bool(row["is_hidden"])
        row["supplier_avg_rating"] = avg
        row["supplier_review_count"] = cnt
        return row


@router.post("/reviews/{review_id}/reply")
def reply_to_review(
    review_id: int,
    payload: ReviewReplyRequest,
    request: Request,
    user: AuthUser = Depends(require_role("supplier")),
) -> dict:
    db: Database = request.app.state.db
    now = utc_now_iso()

    with db.write() as conn:
        rev = conn.execute("SELECT * FROM reviews WHERE id = ?;", (review_id,)).fetchone()
        if not rev:
            raise AppError(404, "REVIEW_NOT_FOUND", "Review not found.")
        if int(rev["supplier_id"]) != user.supplier_id:
            raise AppError(403, "FORBIDDEN", "You can only reply to reviews for your own storefront.")
        if rev["supplier_reply"]:
            raise AppError(409, "REPLY_ALREADY_EXISTS", "A supplier reply has already been posted.")

        conn.execute(
            """
            UPDATE reviews
            SET supplier_reply = ?, supplier_replied_at = ?, updated_at = ?
            WHERE id = ?;
            """,
            (payload.reply, now, now, review_id),
        )
        updated = dict(conn.execute("SELECT * FROM reviews WHERE id = ?;", (review_id,)).fetchone())
        updated["is_hidden"] = bool(updated["is_hidden"])
    return updated
