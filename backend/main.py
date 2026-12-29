"""PantryBridge India — Unified HoReCa B2B Marketplace API (FastAPI)."""
from __future__ import annotations

import hashlib
import hmac
import html
import json
import math
import os
import secrets
from contextlib import asynccontextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Literal, Optional
from urllib.parse import urlencode

from fastapi import Depends, FastAPI, Header, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, HTMLResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from db import date_plus, get_db, hash_otp, init_and_seed, now_iso

SANDBOX_MODE = os.environ.get("SANDBOX_MODE", "true").lower() != "false"
WEBHOOK_SECRET = os.environ.get("PAYMENT_WEBHOOK_SECRET", "pb-india-sandbox-secret")
WEB_DIST_DIR = Path(__file__).resolve().parent.parent / "apps" / "web" / "dist"


@asynccontextmanager
async def lifespan(_app: FastAPI):
    init_and_seed()
    yield


app = FastAPI(
    title="PantryBridge India API",
    version="1.0.0",
    description="Amazon Business-style Hybrid B2B Marketplace API for Indian Restaurants, Hotels, Catering & Cafes.",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# ---------------------------------------------------------------------------
# Helpers: Pricing, Geo, Google Maps Navigation, Monetization, Auth
# ---------------------------------------------------------------------------
def resolve_unit_price_paise(base_paise: int, tiers_json: str, qty: int) -> int:
    try:
        tiers = json.loads(tiers_json or "[]")
    except Exception:
        tiers = []
    applicable = [int(t[1]) for t in tiers if len(t) == 2 and int(t[0]) <= qty]
    return min(applicable) if applicable else int(base_paise)


def haversine_km(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    r = 6371.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = math.radians(lat2 - lat1)
    dl = math.radians(lng2 - lng1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return r * 2 * math.atan2(math.sqrt(min(1.0, a)), math.sqrt(max(0.0, 1.0 - a)))


def gmaps_dir_url(origin_lat: float, origin_lng: float, dest_lat: float, dest_lng: float, dest_addr: str) -> str:
    params = {
        "api": "1",
        "origin": f"{origin_lat:.6f},{origin_lng:.6f}",
        "destination": dest_addr.strip() or f"{dest_lat:.6f},{dest_lng:.6f}",
        "travelmode": "driving",
    }
    return f"https://www.google.com/maps/dir/?{urlencode(params)}"


def gmaps_search_url(query: str) -> str:
    return f"https://www.google.com/maps/search/?{urlencode({'api': '1', 'query': query.strip()})}"


def get_monetization(conn) -> dict[str, Any]:
    row = conn.execute("SELECT value_json FROM platform_config WHERE key='monetization'").fetchone()
    return json.loads(row["value_json"]) if row else {"zero_commission_launch_mode": True}


def emit_notification(conn, user_id: Optional[int], channel: str, recipient: str, title: str, body: str, meta: Optional[dict] = None) -> None:
    conn.execute(
        "INSERT INTO outbox_notifications (user_id, channel, recipient, title, body, meta_json, is_read, created_at) VALUES (?,?,?,?,?,?,0,?)",
        (user_id, channel, recipient or "user", title, body, json.dumps(meta or {}), now_iso()),
    )


def get_current_user_optional(authorization: Optional[str] = Header(default=None)) -> Optional[dict[str, Any]]:
    if not authorization or not authorization.startswith("Bearer "):
        return None
    token = authorization[7:].strip()
    if not token:
        return None
    with get_db() as conn:
        row = conn.execute(
            """SELECT u.* FROM sessions s JOIN users u ON u.id = s.user_id
               WHERE s.token = ? AND u.is_active = 1""",
            (token,),
        ).fetchone()
        return dict(row) if row else None


def require_user(user: Optional[dict[str, Any]] = Depends(get_current_user_optional)) -> dict[str, Any]:
    if not user:
        raise HTTPException(status_code=401, detail="Authentication required.")
    return user


def require_roles(*roles: str):
    allowed = set(roles)
    def _dep(user: dict[str, Any] = Depends(require_user)) -> dict[str, Any]:
        if user["role"] not in allowed:
            raise HTTPException(status_code=403, detail="Insufficient permissions for this action.")
        return user
    return _dep


def hydrate_user_payload(conn, user_row: dict[str, Any]) -> dict[str, Any]:
    buyer_org = None
    supplier_org = None
    if user_row.get("buyer_org_id"):
        b = conn.execute("SELECT * FROM buyer_orgs WHERE id=?", (user_row["buyer_org_id"],)).fetchone()
        if b:
            buyer_org = dict(b)
    if user_row.get("supplier_org_id"):
        s = conn.execute("SELECT * FROM supplier_orgs WHERE id=?", (user_row["supplier_org_id"],)).fetchone()
        if s:
            supplier_org = dict(s)
    unread = conn.execute(
        "SELECT COUNT(*) FROM outbox_notifications WHERE user_id=? AND is_read=0",
        (user_row["id"],),
    ).fetchone()[0]
    return {
        "user": user_row,
        "buyer_org": buyer_org,
        "supplier_org": supplier_org,
        "unread_notifications": unread,
    }


def score_offer_for_buybox(offer: dict[str, Any]) -> tuple:
    # Lower tuple wins: in-stock first, effective price + speed + rating + 1P preference
    in_stock = 0 if offer["stock_qty"] >= offer["moq"] else 1
    first_party_bonus = -5000 if offer["is_first_party"] else 0
    speed_penalty = int(offer["lead_hours"]) * 120
    rating_bonus = -int(float(offer.get("avg_rating") or 0) * 600)
    score = int(offer["price_paise"]) + first_party_bonus + speed_penalty + rating_bonus
    return (in_stock, score, int(offer["price_paise"]))


# ---------------------------------------------------------------------------
# Request Models
# ---------------------------------------------------------------------------
class OtpRequestBody(BaseModel):
    phone: str = Field(min_length=10, max_length=16)


class OtpVerifyBody(BaseModel):
    phone: str
    otp: str
    full_name: Optional[str] = None
    role: Literal["buyer", "supplier"] = "buyer"


class GoogleAuthBody(BaseModel):
    email: str
    full_name: str = "HoReCa Member"
    role: Literal["buyer", "supplier"] = "buyer"


class DemoLoginBody(BaseModel):
    user_id: int


class LanguageBody(BaseModel):
    language: Literal["en", "hi"]


class BuyerKycBody(BaseModel):
    business_name: str
    business_type: str = "restaurant"
    fssai_number: str = ""
    fssai_expiry: str = ""
    gst_registered: bool = False
    gstin: str = ""
    pan: str = ""
    address_line: str
    city: str = "Mumbai"
    state: str = "Maharashtra"
    state_code: str = "27"
    postal_code: str = "400050"
    latitude: float = 19.0760
    longitude: float = 72.8777
    dock_instructions: str = ""


class SupplierKycBody(BaseModel):
    business_name: str
    specialty: str = "Wholesale Supplies"
    tagline: str = ""
    fssai_number: str
    fssai_expiry: str = ""
    gstin: str
    pan: str
    bank_account_last4: str
    bank_ifsc: str
    phone: str
    address_line: str
    city: str = "Navi Mumbai"
    state: str = "Maharashtra"
    state_code: str = "27"
    postal_code: str = "400705"
    latitude: float = 19.0748
    longitude: float = 73.0082
    pickup_bay_instructions: str = ""
    pickup_hours: str = "6:00 AM – 8:00 PM"


class KycDecisionBody(BaseModel):
    status: Literal["verified", "rejected", "pending"]
    note: str = ""
    credit_limit_paise: Optional[int] = None
    credit_days: Optional[int] = None


class OfferCreateBody(BaseModel):
    master_product_id: Optional[int] = None
    sku: str
    title_override: str = ""
    price_paise: int = Field(gt=0)
    mrp_paise: Optional[int] = None
    moq: int = Field(default=1, ge=1)
    stock_qty: int = Field(default=10, ge=0)
    warehouse_bin: str = ""
    lead_hours: int = Field(default=18, ge=1)
    delivery_available: bool = True
    pickup_available: bool = True
    price_tiers: list[list[int]] = Field(default_factory=list)
    is_sponsored: bool = False


class OfferPatchBody(BaseModel):
    price_paise: Optional[int] = None
    stock_qty: Optional[int] = None
    delivery_available: Optional[bool] = None
    pickup_available: Optional[bool] = None
    is_sponsored: Optional[bool] = None
    is_active: Optional[bool] = None


class CartItemBody(BaseModel):
    offer_id: int
    qty: int = Field(ge=1)
    fulfillment_mode: Literal["delivery", "pickup"] = "delivery"
    slot_label: str = "Tomorrow 6:00 AM – 9:00 AM"


class CartPatchBody(BaseModel):
    qty: Optional[int] = Field(default=None, ge=0)
    fulfillment_mode: Optional[Literal["delivery", "pickup"]] = None
    slot_label: Optional[str] = None


class CheckoutBody(BaseModel):
    payment_method: Literal["upi", "card", "netbanking", "wallet", "credit", "cod", "cheque", "milestone"] = "upi"
    coupon_code: str = ""
    cheque_ref: str = ""
    advance_pct: int = Field(default=30, ge=10, le=90)
    notes: str = ""


class AssignDriverBody(BaseModel):
    driver_user_id: int


class OrderStatusBody(BaseModel):
    status: Literal["confirmed", "packed", "out_for_delivery", "ready_for_pickup", "cancelled"]
    note: str = ""


class HandoverBody(BaseModel):
    otp: str
    short_qty: int = Field(default=0, ge=0)
    damaged_qty: int = Field(default=0, ge=0)
    credit_note_paise: int = Field(default=0, ge=0)
    pod_note: str = ""
    cod_collected_paise: int = Field(default=0, ge=0)
    cheque_ref: str = ""


class WalletTopupBody(BaseModel):
    amount_paise: int = Field(gt=0, le=100000000)


class PayLedgerBody(BaseModel):
    ledger_id: int
    method: Literal["upi", "card", "netbanking", "wallet"] = "upi"


class RfqCreateBody(BaseModel):
    title: str
    event_type: str = "banquet"
    guest_count: int = 100
    needed_by_date: str
    items: list[dict[str, Any]]


class RfqQuoteBody(BaseModel):
    total_paise: int = Field(gt=0)
    lead_hours: int = Field(default=24, ge=1)
    note: str = ""


class ParListBody(BaseModel):
    name: str
    frequency: str = "daily"
    items: list[dict[str, Any]]


class StandingOrderBody(BaseModel):
    offer_id: int
    qty: int = Field(ge=1)
    cadence: Literal["daily", "weekly", "biweekly", "monthly"] = "daily"
    fulfillment_mode: Literal["delivery", "pickup"] = "delivery"


class MonetizationPatchBody(BaseModel):
    zero_commission_launch_mode: Optional[bool] = None
    launch_promo_until: Optional[str] = None
    pro_monthly_fee_paise: Optional[int] = None
    pro_free_delivery_min_paise: Optional[int] = None
    category_commissions: Optional[dict[str, int]] = None


# ---------------------------------------------------------------------------
# Health & Auth Endpoints
# ---------------------------------------------------------------------------
@app.get("/api/health")
def health():
    return {
        "status": "ok",
        "service": "pantrybridge-india",
        "currency": "INR",
        "sandbox_mode": SANDBOX_MODE,
        "timestamp": now_iso(),
    }


@app.get("/api/auth/demo-accounts")
def demo_accounts():
    with get_db() as conn:
        rows = conn.execute(
            """SELECT u.id, u.full_name, u.phone, u.email, u.role, u.language,
                      b.business_name AS buyer_name, b.gst_registered,
                      s.business_name AS supplier_name, s.is_first_party
               FROM users u
               LEFT JOIN buyer_orgs b ON b.id = u.buyer_org_id
               LEFT JOIN supplier_orgs s ON s.id = u.supplier_org_id
               ORDER BY u.id ASC"""
        ).fetchall()
        return {"accounts": [dict(r) for r in rows]}


@app.post("/api/auth/demo-login")
def demo_login(body: DemoLoginBody):
    if not SANDBOX_MODE:
        raise HTTPException(status_code=403, detail="Demo login disabled in production.")
    with get_db() as conn:
        row = conn.execute("SELECT * FROM users WHERE id=? AND is_active=1", (body.user_id,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Demo account not found.")
        token = secrets.token_urlsafe(32)
        conn.execute("INSERT INTO sessions (token, user_id, created_at) VALUES (?,?,?)", (token, row["id"], now_iso()))
        return {"token": token, **hydrate_user_payload(conn, dict(row))}


@app.post("/api/auth/otp/request")
def request_otp(body: OtpRequestBody):
    phone = body.phone.strip().replace(" ", "")
    otp = "123456" if SANDBOX_MODE else f"{secrets.randbelow(900000) + 100000}"
    expires = (datetime.now(timezone.utc) + timedelta(minutes=10)).strftime("%Y-%m-%dT%H:%M:%SZ")
    with get_db() as conn:
        conn.execute(
            "INSERT INTO otp_challenges (phone, otp_hash, expires_at) VALUES (?,?,?) ON CONFLICT(phone) DO UPDATE SET otp_hash=excluded.otp_hash, expires_at=excluded.expires_at",
            (phone, hash_otp(otp), expires),
        )
        emit_notification(conn, None, "whatsapp", phone, "PantryBridge OTP", f"Your one-time login code is {otp}. Valid for 10 minutes.")
    return {
        "sent": True,
        "phone": phone,
        "channel": "whatsapp_sms",
        "sandbox_otp": otp if SANDBOX_MODE else None,
    }


@app.post("/api/auth/otp/verify")
def verify_otp(body: OtpVerifyBody):
    phone = body.phone.strip().replace(" ", "")
    with get_db() as conn:
        chal = conn.execute("SELECT * FROM otp_challenges WHERE phone=?", (phone,)).fetchone()
        if not chal or chal["otp_hash"] != hash_otp(body.otp.strip()):
            raise HTTPException(status_code=401, detail="Invalid or expired OTP.")
        conn.execute("DELETE FROM otp_challenges WHERE phone=?", (phone,))
        user = conn.execute("SELECT * FROM users WHERE phone=?", (phone,)).fetchone()
        if not user:
            cur = conn.execute(
                "INSERT INTO users (phone, full_name, role, language, created_at) VALUES (?,?,?,?,?)",
                (phone, (body.full_name or "New Partner").strip(), body.role, "en", now_iso()),
            )
            user = conn.execute("SELECT * FROM users WHERE id=?", (cur.lastrowid,)).fetchone()
        token = secrets.token_urlsafe(32)
        conn.execute("INSERT INTO sessions (token, user_id, created_at) VALUES (?,?,?)", (token, user["id"], now_iso()))
        return {"token": token, **hydrate_user_payload(conn, dict(user))}


@app.post("/api/auth/google")
def google_sign_in(body: GoogleAuthBody):
    email = body.email.strip().lower()
    with get_db() as conn:
        user = conn.execute("SELECT * FROM users WHERE email=?", (email,)).fetchone()
        if not user:
            cur = conn.execute(
                "INSERT INTO users (email, full_name, role, language, created_at) VALUES (?,?,?,?,?)",
                (email, body.full_name.strip(), body.role, "en", now_iso()),
            )
            user = conn.execute("SELECT * FROM users WHERE id=?", (cur.lastrowid,)).fetchone()
        token = secrets.token_urlsafe(32)
        conn.execute("INSERT INTO sessions (token, user_id, created_at) VALUES (?,?,?)", (token, user["id"], now_iso()))
        return {"token": token, **hydrate_user_payload(conn, dict(user))}


@app.get("/api/auth/me")
def auth_me(user: dict[str, Any] = Depends(require_user)):
    with get_db() as conn:
        return hydrate_user_payload(conn, user)


@app.patch("/api/auth/language")
def update_language(body: LanguageBody, user: dict[str, Any] = Depends(require_user)):
    with get_db() as conn:
        conn.execute("UPDATE users SET language=? WHERE id=?", (body.language, user["id"]))
        return {"language": body.language}


@app.post("/api/auth/logout")
def logout(authorization: Optional[str] = Header(default=None)):
    if authorization and authorization.startswith("Bearer "):
        token = authorization[7:].strip()
        with get_db() as conn:
            conn.execute("DELETE FROM sessions WHERE token=?", (token,))
    return {"ok": True}


# ---------------------------------------------------------------------------
# KYC Endpoints (Optional GSTIN for small buyers; mandatory for suppliers)
# ---------------------------------------------------------------------------
@app.post("/api/kyc/buyer")
def submit_buyer_kyc(body: BuyerKycBody, user: dict[str, Any] = Depends(require_roles("buyer", "admin"))):
    if body.gst_registered and len(body.gstin.strip()) < 10:
        raise HTTPException(status_code=422, detail="Enter a valid 15-character GSTIN or toggle 'Not GST-registered'.")
    with get_db() as conn:
        if user.get("buyer_org_id"):
            conn.execute(
                """UPDATE buyer_orgs SET business_name=?, business_type=?, fssai_number=?, fssai_expiry=?,
                   gst_registered=?, gstin=?, pan=?, address_line=?, city=?, state=?, state_code=?,
                   postal_code=?, latitude=?, longitude=?, dock_instructions=?, kyc_status='verified'
                   WHERE id=?""",
                (body.business_name, body.business_type, body.fssai_number, body.fssai_expiry,
                 int(body.gst_registered), body.gstin.strip().upper() if body.gst_registered else "",
                 body.pan.strip().upper(), body.address_line, body.city, body.state, body.state_code,
                 body.postal_code, body.latitude, body.longitude, body.dock_instructions, user["buyer_org_id"]),
            )
            org_id = user["buyer_org_id"]
        else:
            cur = conn.execute(
                """INSERT INTO buyer_orgs (
                    owner_user_id, business_name, business_type, fssai_number, fssai_expiry,
                    gst_registered, gstin, pan, address_line, city, state, state_code, postal_code,
                    latitude, longitude, dock_instructions, kyc_status, credit_limit_paise, credit_days, created_at
                ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,'verified',5000000,15,?)""",
                (user["id"], body.business_name, body.business_type, body.fssai_number, body.fssai_expiry,
                 int(body.gst_registered), body.gstin.strip().upper() if body.gst_registered else "",
                 body.pan.strip().upper(), body.address_line, body.city, body.state, body.state_code,
                 body.postal_code, body.latitude, body.longitude, body.dock_instructions, now_iso()),
            )
            org_id = cur.lastrowid
            conn.execute("UPDATE users SET buyer_org_id=? WHERE id=?", (org_id, user["id"]))
        emit_notification(conn, user["id"], "whatsapp", user.get("phone") or user.get("email"), "Buyer KYC Verified", f"{body.business_name} is approved to order ({'GST Registered' if body.gst_registered else 'Non-GST Small Business'}).")
        return {"buyer_org": dict(conn.execute("SELECT * FROM buyer_orgs WHERE id=?", (org_id,)).fetchone())}


@app.post("/api/kyc/supplier")
def submit_supplier_kyc(body: SupplierKycBody, user: dict[str, Any] = Depends(require_roles("supplier", "admin"))):
    if not body.fssai_number.strip() or not body.gstin.strip() or not body.pan.strip():
        raise HTTPException(status_code=422, detail="FSSAI, GSTIN, and PAN are mandatory for suppliers.")
    with get_db() as conn:
        if user.get("supplier_org_id"):
            conn.execute(
                """UPDATE supplier_orgs SET business_name=?, specialty=?, tagline=?, fssai_number=?, fssai_expiry=?,
                   gstin=?, pan=?, bank_account_last4=?, bank_ifsc=?, phone=?, address_line=?, city=?, state=?,
                   state_code=?, postal_code=?, latitude=?, longitude=?, pickup_bay_instructions=?, pickup_hours=?,
                   kyc_status='pending' WHERE id=?""",
                (body.business_name, body.specialty, body.tagline, body.fssai_number, body.fssai_expiry,
                 body.gstin.strip().upper(), body.pan.strip().upper(), body.bank_account_last4[-4:],
                 body.bank_ifsc.strip().upper(), body.phone, body.address_line, body.city, body.state,
                 body.state_code, body.postal_code, body.latitude, body.longitude, body.pickup_bay_instructions,
                 body.pickup_hours, user["supplier_org_id"]),
            )
            sid = user["supplier_org_id"]
        else:
            cur = conn.execute(
                """INSERT INTO supplier_orgs (
                    owner_user_id, business_name, is_first_party, specialty, tagline, fssai_number, fssai_expiry,
                    gstin, pan, bank_account_last4, bank_ifsc, phone, address_line, city, state, state_code, postal_code,
                    latitude, longitude, pickup_bay_instructions, pickup_hours, kyc_status, created_at
                ) VALUES (?,?,0,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,'pending',?)""",
                (user["id"], body.business_name, body.specialty, body.tagline, body.fssai_number, body.fssai_expiry,
                 body.gstin.strip().upper(), body.pan.strip().upper(), body.bank_account_last4[-4:],
                 body.bank_ifsc.strip().upper(), body.phone, body.address_line, body.city, body.state,
                 body.state_code, body.postal_code, body.latitude, body.longitude, body.pickup_bay_instructions,
                 body.pickup_hours, now_iso()),
            )
            sid = cur.lastrowid
            conn.execute("UPDATE users SET supplier_org_id=? WHERE id=?", (sid, user["id"]))
        return {"supplier_org": dict(conn.execute("SELECT * FROM supplier_orgs WHERE id=?", (sid,)).fetchone())}


# ---------------------------------------------------------------------------
# Public Amazon-Style Hybrid Catalog & Buy Box Comparison
# ---------------------------------------------------------------------------
@app.get("/api/categories")
def list_categories():
    with get_db() as conn:
        rows = conn.execute("SELECT * FROM categories ORDER BY sort_order ASC").fetchall()
        return {"items": [dict(r) for r in rows]}


@app.get("/api/suppliers")
def list_suppliers(verified_only: bool = True):
    with get_db() as conn:
        q = "SELECT id, business_name, is_first_party, specialty, tagline, city, state, pickup_bay_instructions, pickup_hours, min_order_paise, delivery_fee_paise, free_delivery_threshold_paise, delivery_enabled, pickup_enabled, kyc_status, avg_rating, review_count FROM supplier_orgs"
        if verified_only:
            q += " WHERE kyc_status='verified'"
        q += " ORDER BY is_first_party DESC, avg_rating DESC"
        return {"items": [dict(r) for r in conn.execute(q).fetchall()]}


@app.get("/api/catalog")
def browse_catalog(
    q: str = "",
    category: str = "",
    is_1p: bool = False,
    pickup_only: bool = False,
    gst_slab: Optional[int] = None,
    sort: str = "featured",
):
    """Returns both standardized Master Catalog cards (Buy Box winner + seller count) AND independent farm/artisan listings."""
    with get_db() as conn:
        mon = get_monetization(conn)
        offers_rows = conn.execute(
            """SELECT o.*, s.business_name AS supplier_name, s.is_first_party, s.city AS supplier_city,
                      s.state AS supplier_state, s.avg_rating, s.review_count, s.kyc_status,
                      s.delivery_enabled, s.pickup_enabled, s.pickup_hours
               FROM seller_offers o
               JOIN supplier_orgs s ON s.id = o.supplier_org_id
               WHERE o.is_active=1 AND s.kyc_status='verified'"""
        ).fetchall()
        offers = [dict(r) for r in offers_rows]

        masters = [
            dict(r) for r in conn.execute(
                """SELECT m.*, c.slug AS category_slug, c.name_en AS category_name_en, c.name_hi AS category_name_hi
                   FROM master_products m JOIN categories c ON c.id = m.category_id"""
            ).fetchall()
        ]

        offers_by_master: dict[int, list[dict[str, Any]]] = {}
        independent: list[dict[str, Any]] = []
        for o in offers:
            o["price_tiers"] = json.loads(o.pop("price_tiers_json") or "[]")
            if o["master_product_id"]:
                offers_by_master.setdefault(o["master_product_id"], []).append(o)
            else:
                independent.append(o)

        items: list[dict[str, Any]] = []
        ql = q.strip().lower()
        cat_l = category.strip().lower()

        for m in masters:
            m_offers = offers_by_master.get(m["id"], [])
            if not m_offers:
                continue
            if cat_l and m["category_slug"].lower() != cat_l:
                continue
            if gst_slab is not None and m["gst_rate_bps"] != gst_slab * 100:
                continue
            if is_1p:
                m_offers = [x for x in m_offers if x["is_first_party"]]
            if pickup_only:
                m_offers = [x for x in m_offers if x["pickup_available"]]
            if not m_offers:
                continue
            if ql and not any(ql in str(m.get(k, "")).lower() for k in ("name_en", "name_hi", "brand", "ean_barcode", "hsn_code", "description")):
                continue
            m_offers.sort(key=score_offer_for_buybox)
            winner = m_offers[0]
            items.append({
                "listing_type": "master",
                "id": f"m-{m['id']}",
                "master_product_id": m["id"],
                "title_en": m["name_en"],
                "title_hi": m["name_hi"],
                "brand": m["brand"],
                "category_slug": m["category_slug"],
                "category_name_en": m["category_name_en"],
                "hsn_code": m["hsn_code"],
                "gst_rate_bps": m["gst_rate_bps"],
                "unit": m["unit"],
                "pack_size": m["pack_size"],
                "emoji": m["emoji"],
                "is_perishable": bool(m["is_perishable"]),
                "is_organic": bool(m["is_organic"]),
                "seller_count": len(m_offers),
                "has_first_party": any(x["is_first_party"] for x in m_offers),
                "is_sponsored": any(x["is_sponsored"] for x in m_offers),
                "buy_box_offer": winner,
            })

        # Independent farm/coastal/specialty listings
        for o in independent:
            if is_1p and not o["is_first_party"]:
                continue
            if pickup_only and not o["pickup_available"]:
                continue
            inferred_cat = "meat-seafood" if "CSC" in o["sku"] else "produce"
            if cat_l and inferred_cat != cat_l:
                continue
            if ql and ql not in o["title_override"].lower() and ql not in o["supplier_name"].lower() and ql not in o["sku"].lower():
                continue
            items.append({
                "listing_type": "independent",
                "id": f"o-{o['id']}",
                "master_product_id": None,
                "title_en": o["title_override"],
                "title_hi": o["title_override"],
                "brand": o["supplier_name"],
                "category_slug": inferred_cat,
                "category_name_en": "Meat, Poultry & Seafood" if inferred_cat == "meat-seafood" else "Fresh Produce & Herbs",
                "hsn_code": "0306" if inferred_cat == "meat-seafood" else "0702",
                "gst_rate_bps": 0,
                "unit": "pack",
                "pack_size": o["sku"],
                "emoji": "🦐" if "PRN" in o["sku"] else ("🍗" if "CHK" in o["sku"] else ("🧅" if "ONI" in o["sku"] else "🍅")),
                "is_perishable": True,
                "is_organic": False,
                "seller_count": 1,
                "has_first_party": bool(o["is_first_party"]),
                "is_sponsored": bool(o["is_sponsored"]),
                "buy_box_offer": o,
            })

        if sort == "price_asc":
            items.sort(key=lambda x: x["buy_box_offer"]["price_paise"])
        elif sort == "price_desc":
            items.sort(key=lambda x: -x["buy_box_offer"]["price_paise"])
        elif sort == "rating":
            items.sort(key=lambda x: -(x["buy_box_offer"]["avg_rating"] or 0))
        else:
            items.sort(key=lambda x: (0 if x["is_sponsored"] else 1, 0 if x["has_first_party"] else 1, x["buy_box_offer"]["price_paise"]))

        return {
            "items": items,
            "total": len(items),
            "zero_commission_launch_mode": mon.get("zero_commission_launch_mode", True),
        }


@app.get("/api/catalog/master/{master_id}")
def master_product_detail(master_id: int):
    with get_db() as conn:
        m = conn.execute(
            """SELECT m.*, c.slug AS category_slug, c.name_en AS category_name_en, c.name_hi AS category_name_hi
               FROM master_products m JOIN categories c ON c.id = m.category_id WHERE m.id=?""",
            (master_id,),
        ).fetchone()
        if not m:
            raise HTTPException(status_code=404, detail="Master product not found.")
        offers = [
            dict(r) for r in conn.execute(
                """SELECT o.*, s.business_name AS supplier_name, s.is_first_party, s.city AS supplier_city,
                          s.state AS supplier_state, s.avg_rating, s.review_count, s.pickup_hours,
                          s.pickup_bay_instructions, s.delivery_fee_paise, s.free_delivery_threshold_paise
                   FROM seller_offers o JOIN supplier_orgs s ON s.id = o.supplier_org_id
                   WHERE o.master_product_id=? AND o.is_active=1 AND s.kyc_status='verified'""",
                (master_id,),
            ).fetchall()
        ]
        for o in offers:
            o["price_tiers"] = json.loads(o.pop("price_tiers_json") or "[]")
        offers.sort(key=score_offer_for_buybox)
        reviews = [
            dict(r) for r in conn.execute(
                "SELECT * FROM reviews WHERE master_product_id=? ORDER BY id DESC", (master_id,)
            ).fetchall()
        ]
        return {
            "product": dict(m),
            "buy_box_offer": offers[0] if offers else None,
            "other_sellers": offers[1:] if len(offers) > 1 else [],
            "all_offers": offers,
            "reviews": reviews,
        }


@app.get("/api/catalog/master-list")
def master_skus_minimal():
    with get_db() as conn:
        rows = conn.execute("SELECT id, brand, name_en, hsn_code, gst_rate_bps, pack_size, ean_barcode FROM master_products ORDER BY id ASC").fetchall()
        return {"items": [dict(r) for r in rows]}


# ---------------------------------------------------------------------------
# Multi-Seller Cart & Split-PO Checkout (Delivery vs Pickup + Full Payments)
# ---------------------------------------------------------------------------
def build_cart(conn, user: dict[str, Any], coupon_code: str = "") -> dict[str, Any]:
    rows = conn.execute(
        """SELECT ci.id AS cart_item_id, ci.qty, ci.fulfillment_mode, ci.slot_label,
                  o.id AS offer_id, o.master_product_id, o.sku, o.title_override, o.price_paise,
                  o.moq, o.stock_qty, o.price_tiers_json, o.delivery_available, o.pickup_available,
                  m.name_en, m.hsn_code, m.gst_rate_bps, m.emoji,
                  s.id AS supplier_org_id, s.business_name AS supplier_name, s.is_first_party,
                  s.state_code AS supplier_state_code, s.city AS supplier_city, s.address_line AS supplier_address,
                  s.pickup_bay_instructions, s.pickup_hours, s.latitude AS s_lat, s.longitude AS s_lng,
                  s.min_order_paise, s.delivery_fee_paise, s.free_delivery_threshold_paise
           FROM cart_items ci
           JOIN seller_offers o ON o.id = ci.offer_id
           JOIN supplier_orgs s ON s.id = o.supplier_org_id
           LEFT JOIN master_products m ON m.id = o.master_product_id
           WHERE ci.user_id=?""",
        (user["id"],),
    ).fetchall()

    buyer = conn.execute("SELECT * FROM buyer_orgs WHERE id=?", (user.get("buyer_org_id"),)).fetchone() if user.get("buyer_org_id") else None
    buyer_state_code = buyer["state_code"] if buyer else "27"
    is_pro = bool(buyer["is_pro_member"]) if buyer else False
    mon = get_monetization(conn)
    pro_min = int(mon.get("pro_free_delivery_min_paise", 100000))

    groups_map: dict[int, dict[str, Any]] = {}
    for r in rows:
        sid = r["supplier_org_id"]
        if sid not in groups_map:
            groups_map[sid] = {
                "supplier_org_id": sid,
                "supplier_name": r["supplier_name"],
                "is_first_party": bool(r["is_first_party"]),
                "supplier_city": r["supplier_city"],
                "supplier_address": r["supplier_address"],
                "pickup_bay_instructions": r["pickup_bay_instructions"],
                "pickup_hours": r["pickup_hours"],
                "fulfillment_mode": r["fulfillment_mode"],
                "slot_label": r["slot_label"],
                "min_order_paise": r["min_order_paise"],
                "base_delivery_fee_paise": r["delivery_fee_paise"],
                "free_delivery_threshold_paise": r["free_delivery_threshold_paise"],
                "is_interstate": r["supplier_state_code"] != buyer_state_code,
                "subtotal_paise": 0,
                "cgst_paise": 0,
                "sgst_paise": 0,
                "igst_paise": 0,
                "delivery_fee_paise": 0,
                "total_paise": 0,
                "items": [],
            }
        g = groups_map[sid]
        unit_price = resolve_unit_price_paise(r["price_paise"], r["price_tiers_json"], r["qty"])
        line_sub = unit_price * r["qty"]
        gst_bps = r["gst_rate_bps"] if r["gst_rate_bps"] is not None else 0
        line_gst = round(line_sub * gst_bps / 10000)
        if g["is_interstate"]:
            g["igst_paise"] += line_gst
        else:
            half = line_gst // 2
            g["cgst_paise"] += half
            g["sgst_paise"] += line_gst - half
        g["subtotal_paise"] += line_sub
        g["items"].append({
            "cart_item_id": r["cart_item_id"],
            "offer_id": r["offer_id"],
            "name": r["name_en"] or r["title_override"],
            "sku": r["sku"],
            "hsn": r["hsn_code"] or "0702",
            "emoji": r["emoji"] or "🥬",
            "qty": r["qty"],
            "moq": r["moq"],
            "stock_qty": r["stock_qty"],
            "base_price_paise": r["price_paise"],
            "unit_price_paise": unit_price,
            "line_subtotal_paise": line_sub,
            "gst_rate_bps": gst_bps,
        })

    subtotal_all = delivery_all = cgst_all = sgst_all = igst_all = 0
    for g in groups_map.values():
        if g["fulfillment_mode"] == "pickup":
            g["delivery_fee_paise"] = 0
        elif is_pro and g["is_first_party"] and g["subtotal_paise"] >= pro_min:
            g["delivery_fee_paise"] = 0
        elif g["subtotal_paise"] >= g["free_delivery_threshold_paise"]:
            g["delivery_fee_paise"] = 0
        else:
            g["delivery_fee_paise"] = g["base_delivery_fee_paise"]
        g["total_paise"] = g["subtotal_paise"] + g["cgst_paise"] + g["sgst_paise"] + g["igst_paise"] + g["delivery_fee_paise"]
        subtotal_all += g["subtotal_paise"]
        delivery_all += g["delivery_fee_paise"]
        cgst_all += g["cgst_paise"]
        sgst_all += g["sgst_paise"]
        igst_all += g["igst_paise"]

    discount_paise = 0
    applied_coupon = None
    code = coupon_code.strip().upper()
    coupons = mon.get("coupons", {})
    if code and code in coupons:
        c = coupons[code]
        if subtotal_all >= c.get("min_order", 0):
            if c["type"] == "flat":
                discount_paise = int(c["value"])
            else:
                discount_paise = min(int(c.get("max_off", 1000000)), round(subtotal_all * int(c["value"]) / 100))
            applied_coupon = {"code": code, "label": c["label"], "discount_paise": discount_paise}

    grand_total = max(0, subtotal_all + delivery_all + cgst_all + sgst_all + igst_all - discount_paise)
    return {
        "groups": list(groups_map.values()),
        "item_count": sum(i["qty"] for g in groups_map.values() for i in g["items"]),
        "subtotal_paise": subtotal_all,
        "delivery_fee_paise": delivery_all,
        "cgst_paise": cgst_all,
        "sgst_paise": sgst_all,
        "igst_paise": igst_all,
        "discount_paise": discount_paise,
        "applied_coupon": applied_coupon,
        "total_paise": grand_total,
        "buyer_gst_registered": bool(buyer["gst_registered"]) if buyer else False,
        "available_coupons": [{"code": k, "label": v["label"]} for k, v in coupons.items()],
    }


@app.get("/api/cart")
def get_cart(coupon: str = "", user: dict[str, Any] = Depends(require_roles("buyer", "admin"))):
    with get_db() as conn:
        return build_cart(conn, user, coupon)


@app.post("/api/cart/items")
def add_to_cart(body: CartItemBody, user: dict[str, Any] = Depends(require_roles("buyer"))):
    with get_db() as conn:
        offer = conn.execute("SELECT * FROM seller_offers WHERE id=? AND is_active=1", (body.offer_id,)).fetchone()
        if not offer:
            raise HTTPException(status_code=404, detail="Offer not found.")
        if body.fulfillment_mode == "pickup" and not offer["pickup_available"]:
            raise HTTPException(status_code=409, detail="Self-pickup unavailable for this offer.")
        qty = max(body.qty, int(offer["moq"]))
        existing = conn.execute("SELECT * FROM cart_items WHERE user_id=? AND offer_id=?", (user["id"], body.offer_id)).fetchone()
        if existing:
            conn.execute(
                "UPDATE cart_items SET qty=?, fulfillment_mode=?, slot_label=? WHERE id=?",
                (existing["qty"] + body.qty, body.fulfillment_mode, body.slot_label, existing["id"]),
            )
        else:
            conn.execute(
                "INSERT INTO cart_items (user_id, offer_id, qty, fulfillment_mode, slot_label) VALUES (?,?,?,?,?)",
                (user["id"], body.offer_id, qty, body.fulfillment_mode, body.slot_label),
            )
        return build_cart(conn, user)


@app.patch("/api/cart/supplier/{supplier_org_id}")
def update_supplier_group_fulfillment(
    supplier_org_id: int,
    body: CartPatchBody,
    user: dict[str, Any] = Depends(require_roles("buyer")),
):
    with get_db() as conn:
        if body.fulfillment_mode:
            conn.execute(
                """UPDATE cart_items SET fulfillment_mode=?
                   WHERE user_id=? AND offer_id IN (SELECT id FROM seller_offers WHERE supplier_org_id=?)""",
                (body.fulfillment_mode, user["id"], supplier_org_id),
            )
        if body.slot_label:
            conn.execute(
                """UPDATE cart_items SET slot_label=?
                   WHERE user_id=? AND offer_id IN (SELECT id FROM seller_offers WHERE supplier_org_id=?)""",
                (body.slot_label, user["id"], supplier_org_id),
            )
        return build_cart(conn, user)


@app.patch("/api/cart/items/{cart_item_id}")
def update_cart_item(cart_item_id: int, body: CartPatchBody, user: dict[str, Any] = Depends(require_roles("buyer"))):
    with get_db() as conn:
        if body.qty == 0:
            conn.execute("DELETE FROM cart_items WHERE id=? AND user_id=?", (cart_item_id, user["id"]))
        elif body.qty is not None:
            conn.execute("UPDATE cart_items SET qty=? WHERE id=? AND user_id=?", (body.qty, cart_item_id, user["id"]))
        return build_cart(conn, user)


@app.post("/api/orders/checkout")
def checkout(body: CheckoutBody, user: dict[str, Any] = Depends(require_roles("buyer"))):
    with get_db() as conn:
        if not user.get("buyer_org_id"):
            raise HTTPException(status_code=403, detail="Complete quick Buyer KYC before ordering (GSTIN is optional).")
        buyer = dict(conn.execute("SELECT * FROM buyer_orgs WHERE id=?", (user["buyer_org_id"],)).fetchone())
        cart = build_cart(conn, user, body.coupon_code)
        if not cart["groups"]:
            raise HTTPException(status_code=400, detail="Your cart is empty.")

        total_order_paise = cart["total_paise"]
        if body.payment_method == "wallet" and buyer["wallet_balance_paise"] < total_order_paise:
            raise HTTPException(status_code=409, detail="Insufficient wallet balance. Top up wallet or choose UPI/Credit.")
        if body.payment_method == "credit":
            avail = buyer["credit_limit_paise"] - buyer["credit_used_paise"]
            if avail < total_order_paise:
                raise HTTPException(status_code=409, detail=f"Available credit limit (₹{avail/100:,.2f}) is lower than order total.")

        mon = get_monetization(conn)
        zero_comm = bool(mon.get("zero_commission_launch_mode", True))
        comm_gst_bps = int(mon.get("commission_gst_bps", 1800))
        tcs_bps = int(mon.get("tcs_rate_bps", 100))
        ts = now_iso()
        created_orders = []
        remaining_discount = cart["discount_paise"]

        for idx, g in enumerate(cart["groups"]):
            sup = dict(conn.execute("SELECT * FROM supplier_orgs WHERE id=?", (g["supplier_org_id"],)).fetchone())
            grp_discount = remaining_discount if idx == 0 else 0
            remaining_discount = 0
            total_paise = max(0, g["total_paise"] - grp_discount)

            comm_bps = 0 if (zero_comm or sup["is_first_party"]) else 400
            comm_paise = round(g["subtotal_paise"] * comm_bps / 10000)
            comm_gst_paise = round(comm_paise * comm_gst_bps / 10000)
            tcs_paise = 0 if (zero_comm or sup["is_first_party"]) else round(g["subtotal_paise"] * tcs_bps / 10000)
            net_payout_paise = max(0, total_paise - comm_paise - comm_gst_paise - tcs_paise)

            otp_plain = f"{secrets.randbelow(900000) + 100000}"
            po_num = f"PO-IN-{ts[:4]}-{secrets.token_hex(3).upper()}"
            inv_num = f"GST-2627-{secrets.token_hex(2).upper()}{secrets.randbelow(90)+10}"

            if body.payment_method in ("upi", "card", "netbanking", "wallet"):
                pay_status = "paid"
                adv = total_paise
                bal = 0
                due = ""
            elif body.payment_method == "milestone":
                adv = round(total_paise * body.advance_pct / 100)
                bal = total_paise - adv
                pay_status = f"advance_{body.advance_pct}pct_paid"
                due = date_plus(7)
            elif body.payment_method == "credit":
                adv = 0
                bal = total_paise
                pay_status = f"credit_net{buyer['credit_days'] or 30}"
                due = date_plus(buyer["credit_days"] or 30)
            else:
                adv = 0
                bal = total_paise
                pay_status = "cheque_due" if body.payment_method == "cheque" else "cod_due"
                due = date_plus(0)

            dest_addr = (
                f"{sup['address_line']}, {sup['city']}, {sup['state']} {sup['postal_code']}"
                if g["fulfillment_mode"] == "pickup"
                else f"{buyer['address_line']}, {buyer['city']}, {buyer['state']} {buyer['postal_code']}"
            )
            dest_lat = sup["latitude"] if g["fulfillment_mode"] == "pickup" else buyer["latitude"]
            dest_lng = sup["longitude"] if g["fulfillment_mode"] == "pickup" else buyer["longitude"]
            init_status = "placed"

            cur = conn.execute(
                """INSERT INTO orders (
                    po_number, buyer_org_id, supplier_org_id, fulfillment_mode, slot_label, status,
                    payment_method, payment_status, subtotal_paise, discount_paise, delivery_fee_paise,
                    cgst_paise, sgst_paise, igst_paise, total_paise, advance_paid_paise, balance_due_paise,
                    commission_bps, commission_paise, commission_gst_paise, tcs_paise, net_payout_paise,
                    payout_status, handover_otp_plain, handover_otp_hash,
                    origin_address, origin_lat, origin_lng, destination_address, destination_lat, destination_lng,
                    cheque_ref, events_json, items_json, due_date, created_at
                ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                (po_num, buyer["id"], sup["id"], g["fulfillment_mode"], g["slot_label"], init_status,
                 body.payment_method, pay_status, g["subtotal_paise"], grp_discount, g["delivery_fee_paise"],
                 g["cgst_paise"], g["sgst_paise"], g["igst_paise"], total_paise, adv, bal,
                 comm_bps, comm_paise, comm_gst_paise, tcs_paise, net_payout_paise,
                 "escrow_hold", otp_plain, hash_otp(otp_plain),
                 f"{sup['address_line']}, {sup['city']}", sup["latitude"], sup["longitude"],
                 dest_addr, dest_lat, dest_lng,
                 body.cheque_ref,
                 json.dumps([{"status": init_status, "note": f"{g['fulfillment_mode'].upper()} order via {body.payment_method.upper()}", "at": ts}]),
                 json.dumps(g["items"]), due, ts),
            )
            order_id = cur.lastrowid

            # Decrement stock
            for it in g["items"]:
                conn.execute("UPDATE seller_offers SET stock_qty = MAX(0, stock_qty - ?) WHERE id=?", (it["qty"], it["offer_id"]))

            # Create GST Tax Invoice (supports non-GSTIN small restaurants!)
            conn.execute(
                """INSERT INTO invoices (
                    invoice_number, order_id, buyer_org_id, supplier_org_id, buyer_name, buyer_gstin,
                    buyer_gst_registered, supplier_name, supplier_gstin, place_of_supply, is_interstate,
                    subtotal_paise, cgst_paise, sgst_paise, igst_paise, delivery_fee_paise, discount_paise,
                    total_paise, status, items_json, created_at
                ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                (inv_num, order_id, buyer["id"], sup["id"], buyer["business_name"], buyer["gstin"],
                 buyer["gst_registered"], sup["business_name"], sup["gstin"],
                 f"{buyer['state']} ({buyer['state_code']})", int(g["is_interstate"]),
                 g["subtotal_paise"], g["cgst_paise"], g["sgst_paise"], g["igst_paise"],
                 g["delivery_fee_paise"], grp_discount, total_paise, pay_status, json.dumps(g["items"]), ts),
            )

            # Ledger postings
            if body.payment_method == "wallet":
                conn.execute("UPDATE buyer_orgs SET wallet_balance_paise = wallet_balance_paise - ? WHERE id=?", (total_paise, buyer["id"]))
                conn.execute("INSERT INTO ledger_entries (buyer_org_id, order_id, entry_type, amount_paise, settled, description, created_at) VALUES (?,?,?,?,1,?,?)",
                             (buyer["id"], order_id, "wallet_debit", total_paise, f"Paid {po_num} from Kitchen Wallet", ts))
            elif body.payment_method == "credit":
                conn.execute("UPDATE buyer_orgs SET credit_used_paise = credit_used_paise + ? WHERE id=?", (total_paise, buyer["id"]))
                conn.execute("INSERT INTO ledger_entries (buyer_org_id, supplier_org_id, order_id, entry_type, amount_paise, due_date, settled, description, created_at) VALUES (?,?,?,?,?,?,0,?,?)",
                             (buyer["id"], sup["id"], order_id, "debit_invoice", total_paise, due, f"Net-{buyer['credit_days'] or 30} invoice {inv_num} ({po_num})", ts))

            # Emit Push + WhatsApp alerts
            emit_notification(
                conn, user["id"], "whatsapp", user.get("phone") or user.get("email"),
                f"Order Confirmed — {po_num}",
                f"Total ₹{total_paise/100:,.2f} ({g['fulfillment_mode']}). Handover OTP: {otp_plain}. Open PantryBridge for Google Maps navigation.",
                {"order_id": order_id},
            )
            emit_notification(
                conn, sup.get("owner_user_id"), "push", sup.get("phone") or sup["business_name"],
                f"New {g['fulfillment_mode'].upper()} Order {po_num}",
                f"{buyer['business_name']} ordered {len(g['items'])} item(s) · ₹{total_paise/100:,.2f}",
                {"order_id": order_id},
            )
            created_orders.append({"id": order_id, "po_number": po_num, "invoice_number": inv_num, "fulfillment_mode": g["fulfillment_mode"], "total_paise": total_paise, "handover_otp": otp_plain})

        conn.execute("DELETE FROM cart_items WHERE user_id=?", (user["id"],))
        return {"orders": created_orders, "order_count": len(created_orders)}


# ---------------------------------------------------------------------------
# Orders, Bidirectional Google Maps Navigation, Driver Handover & GRN
# ---------------------------------------------------------------------------
@app.get("/api/orders")
def list_orders(user: dict[str, Any] = Depends(require_user)):
    with get_db() as conn:
        base = """SELECT o.*, b.business_name AS buyer_name, b.dock_instructions,
                         s.business_name AS supplier_name, s.is_first_party, s.pickup_bay_instructions, s.pickup_hours,
                         u.full_name AS driver_name
                  FROM orders o
                  JOIN buyer_orgs b ON b.id = o.buyer_org_id
                  JOIN supplier_orgs s ON s.id = o.supplier_org_id
                  LEFT JOIN users u ON u.id = o.driver_user_id"""
        params: list[Any] = []
        if user["role"] == "buyer":
            base += " WHERE o.buyer_org_id=?"
            params.append(user.get("buyer_org_id") or -1)
        elif user["role"] == "supplier" or user["role"] == "warehouse_ops":
            base += " WHERE o.supplier_org_id=?"
            params.append(user.get("supplier_org_id") or -1)
        elif user["role"] == "driver":
            base += " WHERE o.driver_user_id=?"
            params.append(user["id"])
        base += " ORDER BY o.id DESC"
        rows = conn.execute(base, params).fetchall()
        out = []
        for r in rows:
            d = dict(r)
            d["items"] = json.loads(d.pop("items_json") or "[]")
            d["events"] = json.loads(d.pop("events_json") or "[]")
            out.append(d)
        return {"items": out}


@app.get("/api/orders/{order_id}")
def get_order(order_id: int, user: dict[str, Any] = Depends(require_user)):
    with get_db() as conn:
        row = conn.execute(
            """SELECT o.*, b.business_name AS buyer_name, b.dock_instructions, b.gst_registered AS buyer_gst_registered, b.gstin AS buyer_gstin,
                      s.business_name AS supplier_name, s.is_first_party, s.pickup_bay_instructions, s.pickup_hours, s.phone AS supplier_phone,
                      u.full_name AS driver_name, i.id AS invoice_id, i.invoice_number
               FROM orders o
               JOIN buyer_orgs b ON b.id = o.buyer_org_id
               JOIN supplier_orgs s ON s.id = o.supplier_org_id
               LEFT JOIN users u ON u.id = o.driver_user_id
               LEFT JOIN invoices i ON i.order_id = o.id
               WHERE o.id=?""",
            (order_id,),
        ).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Order not found.")
        d = dict(row)
        d["items"] = json.loads(d.pop("items_json") or "[]")
        d["events"] = json.loads(d.pop("events_json") or "[]")
        return d


@app.get("/api/orders/{order_id}/navigation")
def order_navigation(
    order_id: int,
    origin_lat: Optional[float] = Query(default=None),
    origin_lng: Optional[float] = Query(default=None),
    user: dict[str, Any] = Depends(require_user),
):
    """Two-way Google Maps Navigation:
    - delivery: Driver navigates from Supplier/1P warehouse (or live GPS) -> Buyer kitchen dock
    - pickup: Buyer navigates from their restaurant/hotel (or live GPS) -> Supplier/1P pickup bay
    """
    with get_db() as conn:
        o = conn.execute(
            """SELECT o.*, b.business_name AS buyer_name, b.address_line AS b_addr, b.city AS b_city, b.latitude AS b_lat, b.longitude AS b_lng, b.dock_instructions,
                      s.business_name AS supplier_name, s.address_line AS s_addr, s.city AS s_city, s.latitude AS s_lat, s.longitude AS s_lng, s.pickup_bay_instructions, s.pickup_hours
               FROM orders o
               JOIN buyer_orgs b ON b.id = o.buyer_org_id
               JOIN supplier_orgs s ON s.id = o.supplier_org_id
               WHERE o.id=?""",
            (order_id,),
        ).fetchone()
        if not o:
            raise HTTPException(status_code=404, detail="Order not found.")

        if o["fulfillment_mode"] == "pickup":
            o_lat = origin_lat if origin_lat is not None else o["b_lat"]
            o_lng = origin_lng if origin_lng is not None else o["b_lng"]
            d_lat, d_lng = o["s_lat"], o["s_lng"]
            d_label = f"{o['s_addr']}, {o['s_city']}"
            o_label = f"{o['b_addr']}, {o['b_city']}"
            instructions = f"Pickup Bay: {o['pickup_bay_instructions']} · Hours: {o['pickup_hours']}"
            nav_mode = "buyer_to_supplier_pickup"
            cta = "Navigate to Supplier Pickup"
        else:
            o_lat = origin_lat if origin_lat is not None else o["s_lat"]
            o_lng = origin_lng if origin_lng is not None else o["s_lng"]
            d_lat, d_lng = o["b_lat"], o["b_lng"]
            d_label = f"{o['b_addr']}, {o['b_city']}"
            o_label = f"{o['s_addr']}, {o['s_city']}"
            instructions = f"Kitchen Dock: {o['dock_instructions'] or 'Standard service entrance'}"
            nav_mode = "driver_to_buyer_dock"
            cta = "Navigate to Kitchen Dock"

        dist_km = round(max(0.5, haversine_km(o_lat, o_lng, d_lat, d_lng) * 1.32), 1)
        eta_min = max(6, round(dist_km / 24.0 * 60))
        return {
            "order_id": o["id"],
            "po_number": o["po_number"],
            "fulfillment_mode": o["fulfillment_mode"],
            "nav_mode": nav_mode,
            "cta_label": cta,
            "origin": {"label": o_label, "lat": o_lat, "lng": o_lng},
            "destination": {"label": d_label, "lat": d_lat, "lng": d_lng},
            "instructions": instructions,
            "distance_km": dist_km,
            "eta_minutes": eta_min,
            "eta_label": f"~{eta_min} min drive ({dist_km:.1f} km)",
            "google_maps_directions_url": gmaps_dir_url(o_lat, o_lng, d_lat, d_lng, d_label),
            "google_maps_search_url": gmaps_search_url(d_label),
        }


@app.post("/api/orders/{order_id}/assign-driver")
def assign_driver(order_id: int, body: AssignDriverBody, user: dict[str, Any] = Depends(require_roles("supplier", "warehouse_ops", "admin"))):
    with get_db() as conn:
        drv = conn.execute("SELECT * FROM users WHERE id=? AND role='driver'", (body.driver_user_id,)).fetchone()
        if not drv:
            raise HTTPException(status_code=404, detail="Driver account not found.")
        o = conn.execute("SELECT * FROM orders WHERE id=?", (order_id,)).fetchone()
        if not o:
            raise HTTPException(status_code=404, detail="Order not found.")
        events = json.loads(o["events_json"] or "[]")
        events.append({"status": "out_for_delivery", "note": f"Assigned to driver {drv['full_name']}", "at": now_iso()})
        conn.execute(
            "UPDATE orders SET driver_user_id=?, status='out_for_delivery', events_json=? WHERE id=?",
            (drv["id"], json.dumps(events), order_id),
        )
        emit_notification(conn, drv["id"], "push", drv["phone"] or drv["full_name"], "New Delivery Assigned", f"PO {o['po_number']} ready for Google Maps navigation.")
        return {"ok": True, "driver_name": drv["full_name"], "status": "out_for_delivery"}


@app.post("/api/orders/{order_id}/status")
def transition_order_status(order_id: int, body: OrderStatusBody, user: dict[str, Any] = Depends(require_roles("supplier", "warehouse_ops", "driver", "admin"))):
    with get_db() as conn:
        o = conn.execute("SELECT * FROM orders WHERE id=?", (order_id,)).fetchone()
        if not o:
            raise HTTPException(status_code=404, detail="Order not found.")
        events = json.loads(o["events_json"] or "[]")
        events.append({"status": body.status, "note": body.note or f"Updated by {user['full_name']}", "at": now_iso()})
        conn.execute("UPDATE orders SET status=?, events_json=? WHERE id=?", (body.status, json.dumps(events), order_id))
        buyer = conn.execute("SELECT owner_user_id FROM buyer_orgs WHERE id=?", (o["buyer_org_id"],)).fetchone()
        if buyer:
            emit_notification(
                conn, buyer["owner_user_id"], "whatsapp", "buyer",
                f"{o['po_number']} → {body.status.replace('_', ' ').title()}",
                f"Status update for your {o['fulfillment_mode']} order. {'Show Pickup OTP ' + o['handover_otp_plain'] + ' at the bay!' if body.status == 'ready_for_pickup' else ''}",
            )
        return {"ok": True, "status": body.status}


@app.post("/api/orders/{order_id}/handover")
def complete_handover(order_id: int, body: HandoverBody, user: dict[str, Any] = Depends(require_roles("driver", "supplier", "warehouse_ops", "admin"))):
    """Completes delivery OR self-pickup handover via OTP, logs PoD/COD/Cheque, records GRN shortages & Credit Note."""
    with get_db() as conn:
        o = conn.execute("SELECT * FROM orders WHERE id=?", (order_id,)).fetchone()
        if not o:
            raise HTTPException(status_code=404, detail="Order not found.")
        if o["handover_otp_hash"] != hash_otp(body.otp.strip()):
            raise HTTPException(status_code=401, detail="Invalid handover OTP. Ask the buyer/pickup clerk for the 6-digit OTP.")

        ts = now_iso()
        new_status = "picked_up" if o["fulfillment_mode"] == "pickup" else "delivered"
        events = json.loads(o["events_json"] or "[]")
        grn_note = ""
        if body.short_qty > 0 or body.damaged_qty > 0:
            grn_note = f"GRN variance: {body.short_qty} short, {body.damaged_qty} damaged. Credit Note ₹{body.credit_note_paise/100:,.2f}"
        events.append({"status": new_status, "note": f"OTP verified by {user['full_name']}. {body.pod_note} {grn_note}".strip(), "at": ts})

        pay_status = o["payment_status"]
        bal_due = o["balance_due_paise"]
        if body.cod_collected_paise > 0 or body.cheque_ref:
            pay_status = "paid" if not body.cheque_ref else "cheque_collected"
            bal_due = max(0, bal_due - body.cod_collected_paise)

        net_payout = max(0, o["net_payout_paise"] - body.credit_note_paise)
        conn.execute(
            """UPDATE orders SET status=?, payment_status=?, balance_due_paise=?, pod_note=?, cheque_ref=?,
               cod_collected_paise=?, grn_short_note=?, credit_note_paise=?, net_payout_paise=?,
               payout_status='released', delivered_at=?, events_json=? WHERE id=?""",
            (new_status, pay_status, bal_due, body.pod_note, body.cheque_ref or o["cheque_ref"],
             body.cod_collected_paise, grn_note, body.credit_note_paise, net_payout, ts, json.dumps(events), order_id),
        )
        if body.credit_note_paise > 0:
            conn.execute(
                "INSERT INTO ledger_entries (buyer_org_id, supplier_org_id, order_id, entry_type, amount_paise, settled, description, created_at) VALUES (?,?,?,?,?,1,?,?)",
                (o["buyer_org_id"], o["supplier_org_id"], order_id, "credit_note", body.credit_note_paise, f"GRN Credit Note for {o['po_number']}", ts),
            )
            conn.execute("UPDATE buyer_orgs SET wallet_balance_paise = wallet_balance_paise + ? WHERE id=?", (body.credit_note_paise, o["buyer_org_id"]))
        conn.execute(
            "INSERT INTO ledger_entries (supplier_org_id, order_id, entry_type, amount_paise, settled, description, created_at) VALUES (?,?,?,?,1,?,?)",
            (o["supplier_org_id"], order_id, "payout_release", net_payout, f"Escrow payout released for {o['po_number']}", ts),
        )
        return {"ok": True, "status": new_status, "payout_status": "released", "credit_note_paise": body.credit_note_paise, "net_payout_paise": net_payout}


# ---------------------------------------------------------------------------
# Invoices (India GST Tax Invoice HTML), Ledger, Wallet & Payments
# ---------------------------------------------------------------------------
@app.get("/api/invoices")
def list_invoices(user: dict[str, Any] = Depends(require_user)):
    with get_db() as conn:
        if user["role"] == "buyer":
            rows = conn.execute("SELECT * FROM invoices WHERE buyer_org_id=? ORDER BY id DESC", (user.get("buyer_org_id") or -1,)).fetchall()
        elif user["role"] in ("supplier", "warehouse_ops"):
            rows = conn.execute("SELECT * FROM invoices WHERE supplier_org_id=? ORDER BY id DESC", (user.get("supplier_org_id") or -1,)).fetchall()
        else:
            rows = conn.execute("SELECT * FROM invoices ORDER BY id DESC").fetchall()
        return {"items": [dict(r) for r in rows]}


@app.get("/api/invoices/{invoice_id}/html", response_class=HTMLResponse)
def invoice_html(invoice_id: int):
    with get_db() as conn:
        inv = conn.execute("SELECT * FROM invoices WHERE id=?", (invoice_id,)).fetchone()
        if not inv:
            raise HTTPException(status_code=404, detail="Invoice not found.")
        items = json.loads(inv["items_json"] or "[]")
        rows_html = "".join(
            f"<tr><td>{html.escape(it['name'])}</td><td>{html.escape(it.get('hsn',''))}</td><td>{it['qty']}</td><td>₹{it['unit_price_paise']/100:,.2f}</td><td>{it.get('gst_rate_bps',0)/100:.0f}%</td><td style='text-align:right'>₹{it['line_subtotal_paise']/100:,.2f}</td></tr>"
            for it in items
        )
        buyer_tax = f"GSTIN: {html.escape(inv['buyer_gstin'])}" if inv["buyer_gst_registered"] else "Unregistered Buyer (Non-GSTIN Small Business)"
        return HTMLResponse(
            f"""<!doctype html><html lang="en"><head><meta charset="utf-8"><title>{html.escape(inv['invoice_number'])}</title>
            <style>body{{font-family:system-ui,sans-serif;max-width:780px;margin:24px auto;padding:24px;color:#1A231E;border:1px solid #E2DDD2;border-radius:12px}}
            table{{width:100%;border-collapse:collapse;margin-top:16px}}th,td{{padding:8px;border-bottom:1px solid #E2DDD2;font-size:13px;text-align:left}}
            .tot{{text-align:right;margin-top:16px;font-size:14px}}.badge{{display:inline-block;padding:4px 10px;background:#E8F3EE;color:#144B37;border-radius:99px;font-size:12px;font-weight:600}}</style></head>
            <body><div style="display:flex;justify-content:space-between"><div><h2 style="margin:0">TAX INVOICE</h2><p style="margin:4px 0;color:#556">{html.escape(inv['invoice_number'])}</p></div>
            <div><span class="badge">{html.escape(inv['status'].upper())}</span></div></div>
            <hr style="border:none;border-top:1px solid #E2DDD2;margin:16px 0"/>
            <div style="display:grid;grid-template-columns:1fr 1fr;gap:16px;font-size:13px">
            <div><strong>Supplier:</strong><br/>{html.escape(inv['supplier_name'])}<br/>GSTIN: {html.escape(inv['supplier_gstin'])}</div>
            <div><strong>Buyer:</strong><br/>{html.escape(inv['buyer_name'])}<br/>{buyer_tax}<br/>Place of Supply: {html.escape(inv['place_of_supply'])}</div></div>
            <table><thead><tr><th>Item</th><th>HSN</th><th>Qty</th><th>Rate</th><th>GST</th><th style="text-align:right">Taxable</th></tr></thead><tbody>{rows_html}</tbody></table>
            <div class="tot"><p>Subtotal: ₹{inv['subtotal_paise']/100:,.2f}</p>
            <p>CGST: ₹{inv['cgst_paise']/100:,.2f} · SGST: ₹{inv['sgst_paise']/100:,.2f} · IGST: ₹{inv['igst_paise']/100:,.2f}</p>
            <p>Delivery: ₹{inv['delivery_fee_paise']/100:,.2f} · Discount: −₹{inv['discount_paise']/100:,.2f}</p>
            <h3 style="color:#144B37">Grand Total: ₹{inv['total_paise']/100:,.2f}</h3></div>
            <p style="font-size:11px;color:#777;margin-top:24px">Computer-generated GST Tax Invoice · PantryBridge India HoReCa Marketplace</p></body></html>"""
        )


@app.get("/api/payments/ledger")
def payments_ledger(user: dict[str, Any] = Depends(require_user)):
    with get_db() as conn:
        buyer = dict(conn.execute("SELECT * FROM buyer_orgs WHERE id=?", (user.get("buyer_org_id") or -1,)).fetchone()) if user.get("buyer_org_id") else None
        if user["role"] == "buyer" and buyer:
            entries = [dict(r) for r in conn.execute("SELECT * FROM ledger_entries WHERE buyer_org_id=? ORDER BY id DESC", (buyer["id"],)).fetchall()]
        elif user["role"] in ("supplier", "warehouse_ops"):
            entries = [dict(r) for r in conn.execute("SELECT * FROM ledger_entries WHERE supplier_org_id=? ORDER BY id DESC", (user.get("supplier_org_id") or -1,)).fetchall()]
        else:
            entries = [dict(r) for r in conn.execute("SELECT * FROM ledger_entries ORDER BY id DESC").fetchall()]
        today = date_plus(0)
        b_0_7 = sum(e["amount_paise"] for e in entries if e["entry_type"] == "debit_invoice" and not e["settled"] and e["due_date"] and e["due_date"] <= date_plus(7))
        b_8_30 = sum(e["amount_paise"] for e in entries if e["entry_type"] == "debit_invoice" and not e["settled"] and e["due_date"] and e["due_date"] > date_plus(7))
        return {
            "buyer_account": {
                "credit_limit_paise": buyer["credit_limit_paise"],
                "credit_used_paise": buyer["credit_used_paise"],
                "available_credit_paise": max(0, buyer["credit_limit_paise"] - buyer["credit_used_paise"]),
                "credit_days": buyer["credit_days"],
                "wallet_balance_paise": buyer["wallet_balance_paise"],
                "is_pro_member": bool(buyer["is_pro_member"]),
            } if buyer else None,
            "aging": {"due_0_7_paise": b_0_7, "due_8_30_paise": b_8_30, "as_of": today},
            "entries": entries,
        }


@app.post("/api/payments/wallet/topup")
def wallet_topup(body: WalletTopupBody, user: dict[str, Any] = Depends(require_roles("buyer"))):
    with get_db() as conn:
        conn.execute("UPDATE buyer_orgs SET wallet_balance_paise = wallet_balance_paise + ? WHERE id=?", (body.amount_paise, user["buyer_org_id"]))
        conn.execute("INSERT INTO ledger_entries (buyer_org_id, entry_type, amount_paise, settled, description, created_at) VALUES (?,?,?,1,?,?)",
                     (user["buyer_org_id"], "wallet_topup", body.amount_paise, f"UPI wallet top-up ₹{body.amount_paise/100:,.2f}", now_iso()))
        bal = conn.execute("SELECT wallet_balance_paise FROM buyer_orgs WHERE id=?", (user["buyer_org_id"],)).fetchone()[0]
        return {"wallet_balance_paise": bal}


@app.post("/api/payments/ledger/settle")
def settle_ledger_entry(body: PayLedgerBody, user: dict[str, Any] = Depends(require_roles("buyer"))):
    with get_db() as conn:
        e = conn.execute("SELECT * FROM ledger_entries WHERE id=? AND buyer_org_id=? AND settled=0", (body.ledger_id, user["buyer_org_id"])).fetchone()
        if not e:
            raise HTTPException(status_code=404, detail="Open credit invoice not found.")
        buyer = conn.execute("SELECT wallet_balance_paise FROM buyer_orgs WHERE id=?", (user["buyer_org_id"],)).fetchone()
        if body.method == "wallet":
            if buyer["wallet_balance_paise"] < e["amount_paise"]:
                raise HTTPException(status_code=409, detail="Insufficient wallet balance.")
            conn.execute("UPDATE buyer_orgs SET wallet_balance_paise = wallet_balance_paise - ? WHERE id=?", (e["amount_paise"], user["buyer_org_id"]))
        conn.execute("UPDATE ledger_entries SET settled=1 WHERE id=?", (e["id"],))
        conn.execute("UPDATE buyer_orgs SET credit_used_paise = MAX(0, credit_used_paise - ?) WHERE id=?", (e["amount_paise"], user["buyer_org_id"]))
        conn.execute("INSERT INTO ledger_entries (buyer_org_id, order_id, entry_type, amount_paise, settled, description, created_at) VALUES (?,?,?,?,1,?,?)",
                     (user["buyer_org_id"], e["order_id"], "credit_payment", e["amount_paise"], f"Settled via {body.method.upper()}: {e['description']}", now_iso()))
        return {"ok": True}


# ---------------------------------------------------------------------------
# RFQs, Par Lists, Standing Orders, Supplier Offers, Warehouse & Admin
# ---------------------------------------------------------------------------
@app.get("/api/rfqs")
def list_rfqs(user: dict[str, Any] = Depends(require_user)):
    with get_db() as conn:
        rows = conn.execute("SELECT r.*, b.business_name AS buyer_name FROM rfqs r JOIN buyer_orgs b ON b.id = r.buyer_org_id ORDER BY r.id DESC").fetchall()
        out = []
        for r in rows:
            d = dict(r)
            d["items"] = json.loads(d.pop("items_json") or "[]")
            quotes = json.loads(d.pop("quotes_json") or "[]")
            if user["role"] == "buyer" and d["buyer_org_id"] != user.get("buyer_org_id"):
                continue
            if user["role"] == "supplier":
                # Enforce supplier bid privacy!
                quotes = [q for q in quotes if q["supplier_org_id"] == user.get("supplier_org_id")]
            d["quotes"] = quotes
            out.append(d)
        return {"items": out}


@app.post("/api/rfqs")
def create_rfq(body: RfqCreateBody, user: dict[str, Any] = Depends(require_roles("buyer"))):
    with get_db() as conn:
        rfq_num = f"RFQ-IN-{secrets.token_hex(2).upper()}"
        cur = conn.execute(
            "INSERT INTO rfqs (rfq_number, buyer_org_id, title, event_type, guest_count, needed_by_date, status, items_json, quotes_json, created_at) VALUES (?,?,?,?,?,?,'open',?,'[]',?)",
            (rfq_num, user["buyer_org_id"], body.title, body.event_type, body.guest_count, body.needed_by_date, json.dumps(body.items), now_iso()),
        )
        return {"id": cur.lastrowid, "rfq_number": rfq_num}


@app.post("/api/rfqs/{rfq_id}/quotes")
def submit_rfq_quote(rfq_id: int, body: RfqQuoteBody, user: dict[str, Any] = Depends(require_roles("supplier", "warehouse_ops"))):
    with get_db() as conn:
        r = conn.execute("SELECT * FROM rfqs WHERE id=? AND status='open'", (rfq_id,)).fetchone()
        if not r:
            raise HTTPException(status_code=404, detail="Open RFQ not found.")
        sup = conn.execute("SELECT id, business_name FROM supplier_orgs WHERE id=?", (user["supplier_org_id"],)).fetchone()
        quotes = [q for q in json.loads(r["quotes_json"] or "[]") if q["supplier_org_id"] != sup["id"]]
        quotes.append({"id": len(quotes) + 1, "supplier_org_id": sup["id"], "supplier_name": sup["business_name"], "total_paise": body.total_paise, "lead_hours": body.lead_hours, "note": body.note})
        conn.execute("UPDATE rfqs SET quotes_json=? WHERE id=?", (json.dumps(quotes), rfq_id))
        return {"ok": True}


@app.get("/api/par-lists")
def get_par_lists(user: dict[str, Any] = Depends(require_roles("buyer"))):
    with get_db() as conn:
        rows = conn.execute("SELECT * FROM par_lists WHERE buyer_org_id=? ORDER BY id DESC", (user.get("buyer_org_id") or -1,)).fetchall()
        out = []
        for r in rows:
            d = dict(r)
            d["items"] = json.loads(d.pop("items_json") or "[]")
            out.append(d)
        return {"items": out}


@app.post("/api/par-lists/{list_id}/load-to-cart")
def load_par_to_cart(list_id: int, user: dict[str, Any] = Depends(require_roles("buyer"))):
    with get_db() as conn:
        r = conn.execute("SELECT * FROM par_lists WHERE id=? AND buyer_org_id=?", (list_id, user["buyer_org_id"])).fetchone()
        if not r:
            raise HTTPException(status_code=404, detail="Par list not found.")
        for it in json.loads(r["items_json"] or "[]"):
            delta = max(0, int(it.get("par_qty", 0)) - int(it.get("on_hand_qty", 0)))
            if delta > 0:
                conn.execute(
                    "INSERT INTO cart_items (user_id, offer_id, qty, fulfillment_mode, slot_label) VALUES (?,?,?,'delivery','Tomorrow 6:00 AM – 9:00 AM') ON CONFLICT(user_id, offer_id) DO UPDATE SET qty = qty + excluded.qty",
                    (user["id"], it["offer_id"], delta),
                )
        return build_cart(conn, user)


@app.get("/api/standing-orders")
def list_standing_orders(user: dict[str, Any] = Depends(require_roles("buyer"))):
    with get_db() as conn:
        rows = conn.execute(
            """SELECT st.*, o.price_paise, o.title_override, m.name_en, s.business_name AS supplier_name
               FROM standing_orders st
               JOIN seller_offers o ON o.id = st.offer_id
               JOIN supplier_orgs s ON s.id = o.supplier_org_id
               LEFT JOIN master_products m ON m.id = o.master_product_id
               WHERE st.buyer_org_id=? ORDER BY st.id DESC""",
            (user.get("buyer_org_id") or -1,),
        ).fetchall()
        return {"items": [dict(r) for r in rows]}


@app.post("/api/standing-orders")
def create_standing_order(body: StandingOrderBody, user: dict[str, Any] = Depends(require_roles("buyer"))):
    with get_db() as conn:
        cur = conn.execute(
            "INSERT INTO standing_orders (buyer_org_id, offer_id, qty, cadence, fulfillment_mode, next_run_date, is_active, created_at) VALUES (?,?,?,?,?,?,1,?)",
            (user["buyer_org_id"], body.offer_id, body.qty, body.cadence, body.fulfillment_mode, date_plus(1 if body.cadence == "daily" else 7), now_iso()),
        )
        return {"id": cur.lastrowid}


@app.get("/api/supplier/offers")
def supplier_offers(user: dict[str, Any] = Depends(require_roles("supplier", "warehouse_ops", "admin"))):
    sid = user.get("supplier_org_id") or 1
    with get_db() as conn:
        rows = conn.execute(
            """SELECT o.*, m.name_en AS master_name, m.hsn_code, m.gst_rate_bps
               FROM seller_offers o LEFT JOIN master_products m ON m.id = o.master_product_id
               WHERE o.supplier_org_id=? ORDER BY o.id DESC""",
            (sid,),
        ).fetchall()
        drivers = [dict(r) for r in conn.execute("SELECT id, full_name, phone FROM users WHERE role='driver' AND supplier_org_id=?", (sid,)).fetchall()]
        return {"items": [dict(r) for r in rows], "drivers": drivers}


@app.post("/api/supplier/offers")
def create_supplier_offer(body: OfferCreateBody, user: dict[str, Any] = Depends(require_roles("supplier", "warehouse_ops"))):
    sid = user.get("supplier_org_id")
    if not sid:
        raise HTTPException(status_code=403, detail="Submit Supplier KYC first.")
    with get_db() as conn:
        cur = conn.execute(
            """INSERT INTO seller_offers (
                master_product_id, supplier_org_id, sku, title_override, price_paise, mrp_paise,
                moq, stock_qty, warehouse_bin, lead_hours, delivery_available, pickup_available,
                price_tiers_json, is_sponsored, is_active, created_at
            ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,1,?)""",
            (body.master_product_id, sid, body.sku.upper(), body.title_override, body.price_paise,
             body.mrp_paise or body.price_paise, body.moq, body.stock_qty, body.warehouse_bin,
             body.lead_hours, int(body.delivery_available), int(body.pickup_available),
             json.dumps(body.price_tiers), int(body.is_sponsored), now_iso()),
        )
        return {"id": cur.lastrowid}


@app.patch("/api/supplier/offers/{offer_id}")
def patch_supplier_offer(offer_id: int, body: OfferPatchBody, user: dict[str, Any] = Depends(require_roles("supplier", "warehouse_ops", "admin"))):
    with get_db() as conn:
        o = conn.execute("SELECT * FROM seller_offers WHERE id=?", (offer_id,)).fetchone()
        if not o:
            raise HTTPException(status_code=404, detail="Offer not found.")
        if user["role"] != "admin" and o["supplier_org_id"] != user.get("supplier_org_id"):
            raise HTTPException(status_code=403, detail="Not your offer.")
        updates = body.model_dump(exclude_none=True)
        if updates:
            cols = ", ".join(f"{k}=?" for k in updates.keys())
            conn.execute(f"UPDATE seller_offers SET {cols} WHERE id=?", (*[int(v) if isinstance(v, bool) else v for v in updates.values()], offer_id))
        return dict(conn.execute("SELECT * FROM seller_offers WHERE id=?", (offer_id,)).fetchone())


@app.get("/api/warehouse/overview")
def warehouse_overview(user: dict[str, Any] = Depends(require_roles("warehouse_ops", "admin"))):
    with get_db() as conn:
        wh = dict(conn.execute("SELECT * FROM supplier_orgs WHERE is_first_party=1 LIMIT 1").fetchone())
        bins = [dict(r) for r in conn.execute(
            """SELECT o.id, o.sku, o.warehouse_bin, o.stock_qty, o.price_paise, m.name_en, m.pack_size
               FROM seller_offers o LEFT JOIN master_products m ON m.id = o.master_product_id
               WHERE o.supplier_org_id=? ORDER BY o.stock_qty ASC""",
            (wh["id"],),
        ).fetchall()]
        pickup_bay = [dict(r) for r in conn.execute(
            """SELECT o.id, o.po_number, o.status, o.slot_label, o.handover_otp_plain, b.business_name AS buyer_name
               FROM orders o JOIN buyer_orgs b ON b.id = o.buyer_org_id
               WHERE o.supplier_org_id=? AND o.fulfillment_mode='pickup' ORDER BY o.id DESC""",
            (wh["id"],),
        ).fetchall()]
        return {"warehouse": wh, "inventory_bins": bins, "pickup_bay_orders": pickup_bay}


@app.get("/api/notifications")
def my_notifications(user: dict[str, Any] = Depends(require_user)):
    with get_db() as conn:
        rows = conn.execute("SELECT * FROM outbox_notifications WHERE user_id=? ORDER BY id DESC LIMIT 40", (user["id"],)).fetchall()
        return {"items": [dict(r) for r in rows]}


@app.get("/api/admin/overview")
def admin_overview(user: dict[str, Any] = Depends(require_roles("admin"))):
    with get_db() as conn:
        gmv = conn.execute("SELECT COALESCE(SUM(total_paise),0) FROM orders WHERE status!='cancelled'").fetchone()[0]
        order_cnt = conn.execute("SELECT COUNT(*) FROM orders").fetchone()[0]
        sup_pending = [dict(r) for r in conn.execute("SELECT * FROM supplier_orgs WHERE kyc_status='pending'").fetchall()]
        all_sups = [dict(r) for r in conn.execute("SELECT * FROM supplier_orgs ORDER BY is_first_party DESC, id ASC").fetchall()]
        all_buyers = [dict(r) for r in conn.execute("SELECT * FROM buyer_orgs ORDER BY id ASC").fetchall()]
        cats = [dict(r) for r in conn.execute("SELECT * FROM categories ORDER BY sort_order ASC").fetchall()]
        outbox = [dict(r) for r in conn.execute("SELECT * FROM outbox_notifications ORDER BY id DESC LIMIT 30").fetchall()]
        mon = get_monetization(conn)
        return {
            "kpis": {
                "gmv_paise": gmv,
                "order_count": order_cnt,
                "pending_kyc_count": len(sup_pending),
                "verified_suppliers": sum(1 for s in all_sups if s["kyc_status"] == "verified"),
                "registered_buyers": len(all_buyers),
            },
            "monetization": mon,
            "categories": cats,
            "pending_suppliers": sup_pending,
            "suppliers": all_sups,
            "buyers": all_buyers,
            "outbox": outbox,
        }


@app.post("/api/admin/kyc/{entity_type}/{entity_id}/decision")
def admin_kyc_decision(entity_type: Literal["supplier", "buyer"], entity_id: int, body: KycDecisionBody, user: dict[str, Any] = Depends(require_roles("admin"))):
    with get_db() as conn:
        if entity_type == "supplier":
            conn.execute("UPDATE supplier_orgs SET kyc_status=?, kyc_note=? WHERE id=?", (body.status, body.note, entity_id))
        else:
            conn.execute("UPDATE buyer_orgs SET kyc_status=?, kyc_note=? WHERE id=?", (body.status, body.note, entity_id))
            if body.credit_limit_paise is not None:
                conn.execute("UPDATE buyer_orgs SET credit_limit_paise=? WHERE id=?", (body.credit_limit_paise, entity_id))
            if body.credit_days is not None:
                conn.execute("UPDATE buyer_orgs SET credit_days=? WHERE id=?", (body.credit_days, entity_id))
        return {"ok": True}


@app.patch("/api/admin/monetization")
def update_monetization(body: MonetizationPatchBody, user: dict[str, Any] = Depends(require_roles("admin"))):
    with get_db() as conn:
        mon = get_monetization(conn)
        if body.zero_commission_launch_mode is not None:
            mon["zero_commission_launch_mode"] = body.zero_commission_launch_mode
        if body.launch_promo_until is not None:
            mon["launch_promo_until"] = body.launch_promo_until
        if body.pro_monthly_fee_paise is not None:
            mon["pro_monthly_fee_paise"] = body.pro_monthly_fee_paise
        if body.pro_free_delivery_min_paise is not None:
            mon["pro_free_delivery_min_paise"] = body.pro_free_delivery_min_paise
        conn.execute("UPDATE platform_config SET value_json=?, updated_at=? WHERE key='monetization'", (json.dumps(mon), now_iso()))
        if body.category_commissions:
            for slug, bps in body.category_commissions.items():
                conn.execute("UPDATE categories SET commission_bps=? WHERE slug=?", (max(0, min(2500, int(bps))), slug))
        return {"monetization": mon}


# Serve built React Web App in production / combined mode
if WEB_DIST_DIR.exists():
    app.mount("/assets", StaticFiles(directory=str(WEB_DIST_DIR / "assets")), name="assets")

    @app.get("/{full_path:path}")
    def serve_spa(full_path: str):
        if full_path.startswith("api/"):
            raise HTTPException(status_code=404, detail="API endpoint not found.")
        candidate = WEB_DIST_DIR / full_path
        if full_path and candidate.is_file():
            return FileResponse(str(candidate))
        return FileResponse(str(WEB_DIST_DIR / "index.html"))
