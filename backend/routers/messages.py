"""Participant-scoped threaded messaging endpoints."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Request

from backend.db import Database, require_lastrowid, utc_now_iso
from backend.errors import AppError
from backend.models import MessageCreateRequest, ThreadCreateRequest
from backend.security import AuthUser, get_current_user
from backend.services.notifications import create_notification

router = APIRouter(prefix="/api/messages", tags=["messages"])


def _assert_thread_participant(thread, user: AuthUser) -> None:
    if user.role == "admin":
        return
    if user.role == "restaurant" and int(thread["restaurant_id"]) == user.restaurant_id:
        return
    if user.role == "supplier" and int(thread["supplier_id"]) == user.supplier_id:
        return
    raise AppError(403, "FORBIDDEN", "You are not a participant in this conversation.")


@router.get("/threads")
def list_threads(
    request: Request,
    user: AuthUser = Depends(get_current_user),
) -> dict:
    db: Database = request.app.state.db
    with db.read() as conn:
        params: tuple[int | None, ...]
        if user.role == "restaurant":
            unread_expr = "SUM(CASE WHEN m.read_by_restaurant = 0 THEN 1 ELSE 0 END)"
            where_sql = "WHERE t.restaurant_id = ?"
            params = (user.restaurant_id,)
        elif user.role == "supplier":
            unread_expr = "SUM(CASE WHEN m.read_by_supplier = 0 THEN 1 ELSE 0 END)"
            where_sql = "WHERE t.supplier_id = ?"
            params = (user.supplier_id,)
        else:
            unread_expr = "0"
            where_sql = ""
            params = ()

        rows = [
            dict(r)
            for r in conn.execute(
                f"""
                SELECT t.*,
                       r.business_name AS restaurant_name,
                       s.business_name AS supplier_name,
                       po.po_number,
                       q.rfq_number,
                       COALESCE(({unread_expr}), 0) AS unread_count,
                       (SELECT body FROM messages lm WHERE lm.thread_id = t.id ORDER BY lm.id DESC LIMIT 1) AS last_message_body
                FROM message_threads t
                JOIN restaurants r ON r.id = t.restaurant_id
                JOIN suppliers s ON s.id = t.supplier_id
                LEFT JOIN purchase_orders po ON po.id = t.order_id
                LEFT JOIN rfqs q ON q.id = t.rfq_id
                LEFT JOIN messages m ON m.thread_id = t.id
                {where_sql}
                GROUP BY t.id
                ORDER BY t.last_message_at DESC, t.id DESC;
                """,
                params,
            ).fetchall()
        ]
    return {"items": rows, "total": len(rows)}


@router.post("/threads", status_code=201)
def create_thread(
    payload: ThreadCreateRequest,
    request: Request,
    user: AuthUser = Depends(get_current_user),
) -> dict:
    if user.role not in ("restaurant", "supplier"):
        raise AppError(403, "FORBIDDEN", "Only restaurants and suppliers can start message threads.")
    db: Database = request.app.state.db
    now = utc_now_iso()

    with db.write() as conn:
        if user.role == "restaurant":
            if payload.supplier_id is None:
                raise AppError(400, "MISSING_SUPPLIER", "supplier_id is required.")
            if user.restaurant_id is None:
                raise AppError(403, "FORBIDDEN", "Restaurant profile is required.")
            restaurant_id = user.restaurant_id
            supplier_id = payload.supplier_id
        else:
            if payload.restaurant_id is None:
                raise AppError(400, "MISSING_RESTAURANT", "restaurant_id is required.")
            if user.supplier_id is None:
                raise AppError(403, "FORBIDDEN", "Supplier profile is required.")
            restaurant_id = payload.restaurant_id
            supplier_id = user.supplier_id

        rest = conn.execute(
            "SELECT id, user_id, business_name FROM restaurants WHERE id = ?;", (restaurant_id,)
        ).fetchone()
        sup = conn.execute(
            "SELECT id, user_id, business_name FROM suppliers WHERE id = ?;", (supplier_id,)
        ).fetchone()
        if not rest or not sup:
            raise AppError(404, "PARTICIPANT_NOT_FOUND", "Restaurant or supplier not found.")

        if payload.order_id is not None:
            po = conn.execute(
                "SELECT id, restaurant_id, supplier_id FROM purchase_orders WHERE id = ?;",
                (payload.order_id,),
            ).fetchone()
            if not po or int(po["restaurant_id"]) != restaurant_id or int(po["supplier_id"]) != supplier_id:
                raise AppError(400, "INVALID_ORDER_LINK", "Order does not match thread participants.")

        if payload.rfq_id is not None:
            rfq = conn.execute(
                "SELECT id, restaurant_id, target_supplier_id FROM rfqs WHERE id = ?;",
                (payload.rfq_id,),
            ).fetchone()
            if not rfq or int(rfq["restaurant_id"]) != restaurant_id:
                raise AppError(400, "INVALID_RFQ_LINK", "RFQ does not belong to this restaurant.")
            if (
                user.role == "supplier"
                and rfq["target_supplier_id"] is not None
                and int(rfq["target_supplier_id"]) != user.supplier_id
            ):
                raise AppError(403, "FORBIDDEN", "This RFQ is targeted to another supplier.")

        cur = conn.execute(
            """
            INSERT INTO message_threads (
                subject, restaurant_id, supplier_id, order_id, rfq_id, last_message_at, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?);
            """,
            (payload.subject, restaurant_id, supplier_id, payload.order_id, payload.rfq_id, now, now),
        )
        thread_id = require_lastrowid(cur.lastrowid)

        conn.execute(
            """
            INSERT INTO messages (
                thread_id, sender_user_id, sender_role, body,
                read_by_restaurant, read_by_supplier, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?);
            """,
            (
                thread_id,
                user.id,
                user.role,
                payload.body,
                1 if user.role == "restaurant" else 0,
                1 if user.role == "supplier" else 0,
                now,
            ),
        )

        target_user_id = int(sup["user_id"]) if user.role == "restaurant" else int(rest["user_id"])
        create_notification(
            conn,
            target_user_id,
            "message",
            f"New message: {payload.subject}",
            payload.body[:140],
            f"/messages?thread={thread_id}",
        )

        return _load_thread_detail(conn, thread_id)


def _load_thread_detail(conn, thread_id: int) -> dict:
    thread = conn.execute(
        """
        SELECT t.*,
               r.business_name AS restaurant_name,
               s.business_name AS supplier_name,
               po.po_number,
               q.rfq_number
        FROM message_threads t
        JOIN restaurants r ON r.id = t.restaurant_id
        JOIN suppliers s ON s.id = t.supplier_id
        LEFT JOIN purchase_orders po ON po.id = t.order_id
        LEFT JOIN rfqs q ON q.id = t.rfq_id
        WHERE t.id = ?;
        """,
        (thread_id,),
    ).fetchone()
    if not thread:
        raise AppError(404, "THREAD_NOT_FOUND", "Message thread not found.")
    msgs = [
        dict(m)
        for m in conn.execute(
            """
            SELECT m.*, u.full_name AS sender_name
            FROM messages m
            JOIN users u ON u.id = m.sender_user_id
            WHERE m.thread_id = ?
            ORDER BY m.id ASC;
            """,
            (thread_id,),
        ).fetchall()
    ]
    result = dict(thread)
    result["messages"] = msgs
    return result


@router.get("/threads/{thread_id}")
def get_thread(
    thread_id: int,
    request: Request,
    user: AuthUser = Depends(get_current_user),
) -> dict:
    db: Database = request.app.state.db
    with db.write() as conn:
        thread = conn.execute(
            "SELECT * FROM message_threads WHERE id = ?;", (thread_id,)
        ).fetchone()
        if not thread:
            raise AppError(404, "THREAD_NOT_FOUND", "Message thread not found.")
        _assert_thread_participant(thread, user)

        if user.role == "restaurant":
            conn.execute(
                "UPDATE messages SET read_by_restaurant = 1 WHERE thread_id = ? AND read_by_restaurant = 0;",
                (thread_id,),
            )
        elif user.role == "supplier":
            conn.execute(
                "UPDATE messages SET read_by_supplier = 1 WHERE thread_id = ? AND read_by_supplier = 0;",
                (thread_id,),
            )
        return _load_thread_detail(conn, thread_id)


@router.post("/threads/{thread_id}/messages", status_code=201)
def post_message(
    thread_id: int,
    payload: MessageCreateRequest,
    request: Request,
    user: AuthUser = Depends(get_current_user),
) -> dict:
    db: Database = request.app.state.db
    now = utc_now_iso()
    with db.write() as conn:
        thread = conn.execute(
            """
            SELECT t.*, r.user_id AS restaurant_user_id, s.user_id AS supplier_user_id
            FROM message_threads t
            JOIN restaurants r ON r.id = t.restaurant_id
            JOIN suppliers s ON s.id = t.supplier_id
            WHERE t.id = ?;
            """,
            (thread_id,),
        ).fetchone()
        if not thread:
            raise AppError(404, "THREAD_NOT_FOUND", "Message thread not found.")
        _assert_thread_participant(thread, user)

        cur = conn.execute(
            """
            INSERT INTO messages (
                thread_id, sender_user_id, sender_role, body,
                read_by_restaurant, read_by_supplier, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?);
            """,
            (
                thread_id,
                user.id,
                user.role,
                payload.body,
                1 if user.role in ("restaurant", "admin") else 0,
                1 if user.role in ("supplier", "admin") else 0,
                now,
            ),
        )
        conn.execute(
            "UPDATE message_threads SET last_message_at = ? WHERE id = ?;",
            (now, thread_id),
        )

        if user.role == "restaurant":
            create_notification(
                conn,
                int(thread["supplier_user_id"]),
                "message",
                f"Reply on: {thread['subject']}",
                payload.body[:140],
                f"/messages?thread={thread_id}",
            )
        elif user.role == "supplier":
            create_notification(
                conn,
                int(thread["restaurant_user_id"]),
                "message",
                f"Reply on: {thread['subject']}",
                payload.body[:140],
                f"/messages?thread={thread_id}",
            )

        msg = conn.execute(
            """
            SELECT m.*, u.full_name AS sender_name
            FROM messages m
            JOIN users u ON u.id = m.sender_user_id
            WHERE m.id = ?;
            """,
            (require_lastrowid(cur.lastrowid),),
        ).fetchone()
    return dict(msg)
