"""Authentication and demo account directory endpoints."""

from __future__ import annotations

import re

from fastapi import APIRouter, Depends, Request, Response

from backend.config import AppConfig
from backend.db import Database, require_lastrowid, utc_now_iso
from backend.errors import AppError
from backend.models import LoginRequest, RegisterRequest
from backend.security import (
    AuthUser,
    clear_session_cookie,
    create_session,
    enforce_auth_rate_limit,
    get_current_user,
    hash_password,
    hash_session_token,
    set_session_cookie,
    verify_password,
)

router = APIRouter(prefix="/api/auth", tags=["auth"])


def _slugify(value: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", value.lower()).strip("-")
    return slug or "supplier"


def _serialize_user_profile(conn, user_id: int) -> dict:
    row = conn.execute(
        """
        SELECT u.id, u.email, u.full_name, u.role, u.is_active, u.created_at,
               r.id AS restaurant_id, r.business_name AS restaurant_name,
               r.cuisine_type, r.phone AS restaurant_phone,
               r.address_line AS restaurant_address, r.city AS restaurant_city,
               r.state AS restaurant_state, r.postal_code AS restaurant_postal,
               r.verification_status AS restaurant_verification,
               s.id AS supplier_id, s.business_name AS supplier_name, s.slug AS supplier_slug,
               s.specialty, s.phone AS supplier_phone,
               s.address_line AS supplier_address, s.city AS supplier_city,
               s.state AS supplier_state, s.postal_code AS supplier_postal,
               s.verification_status AS supplier_verification
        FROM users u
        LEFT JOIN restaurants r ON r.user_id = u.id
        LEFT JOIN suppliers s ON s.user_id = u.id
        WHERE u.id = ?;
        """,
        (user_id,),
    ).fetchone()
    if not row:
        raise AppError(404, "USER_NOT_FOUND", "User not found.")

    profile = None
    if row["role"] == "restaurant" and row["restaurant_id"] is not None:
        profile = {
            "type": "restaurant",
            "id": int(row["restaurant_id"]),
            "business_name": row["restaurant_name"],
            "cuisine_type": row["cuisine_type"],
            "phone": row["restaurant_phone"],
            "address_line": row["restaurant_address"],
            "city": row["restaurant_city"],
            "state": row["restaurant_state"],
            "postal_code": row["restaurant_postal"],
            "verification_status": row["restaurant_verification"],
        }
    elif row["role"] == "supplier" and row["supplier_id"] is not None:
        profile = {
            "type": "supplier",
            "id": int(row["supplier_id"]),
            "business_name": row["supplier_name"],
            "slug": row["supplier_slug"],
            "specialty": row["specialty"],
            "phone": row["supplier_phone"],
            "address_line": row["supplier_address"],
            "city": row["supplier_city"],
            "state": row["supplier_state"],
            "postal_code": row["supplier_postal"],
            "verification_status": row["supplier_verification"],
        }

    return {
        "id": int(row["id"]),
        "email": row["email"],
        "full_name": row["full_name"],
        "role": row["role"],
        "is_active": bool(row["is_active"]),
        "created_at": row["created_at"],
        "profile": profile,
    }


@router.post("/register", status_code=201)
def register(payload: RegisterRequest, request: Request, response: Response) -> dict:
    enforce_auth_rate_limit(request, "register")
    db: Database = request.app.state.db
    config: AppConfig = request.app.state.config
    integrations = request.app.state.integrations

    pw_hash = hash_password(payload.password)
    geo = integrations.geocoding.geocode(payload.city, payload.state, payload.postal_code)
    now = utc_now_iso()

    with db.write() as conn:
        existing = conn.execute(
            "SELECT id FROM users WHERE email = ?;", (payload.email,)
        ).fetchone()
        if existing:
            raise AppError(409, "EMAIL_EXISTS", "An account with this email already exists.")

        cur = conn.execute(
            """
            INSERT INTO users (email, password_hash, full_name, role, is_active, created_at, updated_at)
            VALUES (?, ?, ?, ?, 1, ?, ?);
            """,
            (payload.email, pw_hash, payload.full_name, payload.role, now, now),
        )
        user_id = require_lastrowid(cur.lastrowid)

        if payload.role == "restaurant":
            conn.execute(
                """
                INSERT INTO restaurants (
                    user_id, business_name, cuisine_type, phone, address_line,
                    city, state, postal_code, latitude, longitude,
                    verification_status, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'verified', ?, ?);
                """,
                (
                    user_id,
                    payload.business_name,
                    payload.cuisine_type or "Contemporary",
                    payload.phone,
                    payload.address_line,
                    payload.city,
                    payload.state,
                    payload.postal_code,
                    geo.lat,
                    geo.lng,
                    now,
                    now,
                ),
            )
        else:
            base_slug = _slugify(payload.business_name)
            slug = base_slug
            suffix = 2
            while conn.execute("SELECT 1 FROM suppliers WHERE slug = ?;", (slug,)).fetchone():
                slug = f"{base_slug}-{suffix}"
                suffix += 1
            # New suppliers start pending verification until admin approval
            conn.execute(
                """
                INSERT INTO suppliers (
                    user_id, business_name, slug, specialty, phone, address_line,
                    city, state, postal_code, latitude, longitude,
                    verification_status, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'pending', ?, ?);
                """,
                (
                    user_id,
                    payload.business_name,
                    slug,
                    payload.specialty or "Specialty Wholesale",
                    payload.phone,
                    payload.address_line,
                    payload.city,
                    payload.state,
                    payload.postal_code,
                    geo.lat,
                    geo.lng,
                    now,
                    now,
                ),
            )

        raw_token, _ = create_session(
            conn,
            user_id,
            config.session_ttl_hours,
            request.headers.get("User-Agent", ""),
        )
        user_data = _serialize_user_profile(conn, user_id)

    set_session_cookie(response, config, raw_token)
    return {"user": user_data}


@router.post("/login")
def login(payload: LoginRequest, request: Request, response: Response) -> dict:
    enforce_auth_rate_limit(request, "login")
    db: Database = request.app.state.db
    config: AppConfig = request.app.state.config
    email = payload.email.strip().lower()

    with db.read() as conn:
        user_row = conn.execute(
            "SELECT id, password_hash, is_active, role FROM users WHERE email = ?;",
            (email,),
        ).fetchone()

    if not user_row or not verify_password(payload.password, user_row["password_hash"]):
        raise AppError(401, "INVALID_CREDENTIALS", "Invalid email or password.")
    if not user_row["is_active"]:
        raise AppError(403, "ACCOUNT_DISABLED", "This account has been deactivated.")

    with db.write() as conn:
        if user_row["role"] == "supplier":
            sup_row = conn.execute(
                "SELECT verification_status FROM suppliers WHERE user_id = ?;",
                (int(user_row["id"]),),
            ).fetchone()
            if sup_row and sup_row["verification_status"] == "suspended":
                raise AppError(
                    403,
                    "ACCOUNT_SUSPENDED",
                    "Your supplier account is currently suspended.",
                )
        raw_token, _ = create_session(
            conn,
            int(user_row["id"]),
            config.session_ttl_hours,
            request.headers.get("User-Agent", ""),
        )
        user_data = _serialize_user_profile(conn, int(user_row["id"]))

    set_session_cookie(response, config, raw_token)
    return {"user": user_data}


@router.post("/logout")
def logout(request: Request, response: Response) -> dict:
    config: AppConfig = request.app.state.config
    db: Database = request.app.state.db
    raw_token = request.cookies.get(config.cookie_name)
    if raw_token:
        # Enforce CSRF if session cookie is present
        from backend.security import verify_csrf

        verify_csrf(request, config)
        token_hash = hash_session_token(raw_token)
        with db.write() as conn:
            conn.execute("DELETE FROM sessions WHERE token_hash = ?;", (token_hash,))
    clear_session_cookie(response, config)
    return {"logged_out": True}


@router.get("/me")
def get_me(request: Request, user: AuthUser = Depends(get_current_user)) -> dict:
    db: Database = request.app.state.db
    with db.read() as conn:
        user_data = _serialize_user_profile(conn, user.id)
    return {"user": user_data}


@router.get("/demo-accounts")
def list_demo_accounts(request: Request) -> dict:
    """List seeded sandbox demo account identifiers without exposing passwords."""
    config: AppConfig = request.app.state.config
    if not config.sandbox_mode:
        raise AppError(404, "NOT_FOUND", "Demo accounts are disabled outside sandbox mode.")

    db: Database = request.app.state.db
    with db.read() as conn:
        rows = conn.execute(
            """
            SELECT u.email, u.full_name, u.role,
                   COALESCE(r.business_name, s.business_name, 'PantryBridge Ops') AS business_name,
                   COALESCE(r.verification_status, s.verification_status, 'verified') AS verification_status
            FROM users u
            LEFT JOIN restaurants r ON r.user_id = u.id
            LEFT JOIN suppliers s ON s.user_id = u.id
            WHERE u.email LIKE '%@%.local'
            ORDER BY
                CASE u.role WHEN 'restaurant' THEN 1 WHEN 'supplier' THEN 2 ELSE 3 END,
                u.id ASC;
            """
        ).fetchall()

    accounts = [
        {
            "role": r["role"],
            "label": f"{r['full_name']} ({r['business_name']})",
            "email": r["email"],
            "business_name": r["business_name"],
            "verification_status": r["verification_status"],
        }
        for r in rows
    ]
    return {"sandbox_mode": True, "accounts": accounts}
