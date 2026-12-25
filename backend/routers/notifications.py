"""In-app notification feed endpoints."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query, Request

from backend.db import Database
from backend.errors import AppError
from backend.security import AuthUser, get_current_user

router = APIRouter(prefix="/api/notifications", tags=["notifications"])


@router.get("")
def list_notifications(
    request: Request,
    limit: int = Query(default=30, ge=1, le=100),
    unread_only: bool = Query(default=False),
    user: AuthUser = Depends(get_current_user),
) -> dict:
    db: Database = request.app.state.db
    clause = "user_id = ?"
    if unread_only:
        clause += " AND is_read = 0"
    with db.read() as conn:
        rows = [
            dict(r)
            for r in conn.execute(
                f"""
                SELECT * FROM notifications
                WHERE {clause}
                ORDER BY created_at DESC, id DESC
                LIMIT ?;
                """,
                (user.id, limit),
            ).fetchall()
        ]
        unread_count = int(
            conn.execute(
                "SELECT COUNT(*) AS cnt FROM notifications WHERE user_id = ? AND is_read = 0;",
                (user.id,),
            ).fetchone()["cnt"]
        )
    for r in rows:
        r["is_read"] = bool(r["is_read"])
    return {"items": rows, "unread_count": unread_count}


@router.post("/{notification_id}/read")
def mark_notification_read(
    notification_id: int,
    request: Request,
    user: AuthUser = Depends(get_current_user),
) -> dict:
    db: Database = request.app.state.db
    with db.write() as conn:
        row = conn.execute(
            "SELECT user_id FROM notifications WHERE id = ?;", (notification_id,)
        ).fetchone()
        if not row:
            raise AppError(404, "NOTIFICATION_NOT_FOUND", "Notification not found.")
        if int(row["user_id"]) != user.id:
            raise AppError(403, "FORBIDDEN", "Cannot modify another user's notification.")
        conn.execute(
            "UPDATE notifications SET is_read = 1 WHERE id = ?;", (notification_id,)
        )
        unread_count = int(
            conn.execute(
                "SELECT COUNT(*) AS cnt FROM notifications WHERE user_id = ? AND is_read = 0;",
                (user.id,),
            ).fetchone()["cnt"]
        )
    return {"id": notification_id, "is_read": True, "unread_count": unread_count}


@router.post("/read-all")
def mark_all_notifications_read(
    request: Request,
    user: AuthUser = Depends(get_current_user),
) -> dict:
    db: Database = request.app.state.db
    with db.write() as conn:
        conn.execute(
            "UPDATE notifications SET is_read = 1 WHERE user_id = ? AND is_read = 0;",
            (user.id,),
        )
    return {"unread_count": 0}
