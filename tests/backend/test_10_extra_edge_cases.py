"""Additional edge cases: supplier profile/dashboard, confirmed PO cancel, expired session, valid-sig bad-JSON webhook, unicode, extra spoofed fields."""

from __future__ import annotations

import hashlib
import hmac
import time
from datetime import datetime, timedelta, timezone

from tests.backend.conftest import REST_SOLSTICE, WEBHOOK_SECRET, ApiClient, LiveServer


def _sign(raw_body: bytes) -> str:
    stamp = int(time.time())
    sig = hmac.new(WEBHOOK_SECRET.encode("utf-8"), f"{stamp}.".encode("utf-8") + raw_body, hashlib.sha256).hexdigest()
    return f"t={stamp},v1={sig}"


def test_supplier_profile_update_dashboard_and_extra_spoofed_fields(
    logged_in_clients: dict[str, ApiClient],
) -> None:
    sup = logged_in_clients["sup_valley"]
    dash = sup.get("/api/suppliers/me/dashboard")
    assert dash.status == 200
    ddata = dash.json()
    assert "kpis" in ddata
    assert "revenue_series" in ddata
    assert len(ddata["revenue_series"]) == 14

    orig = sup.get("/api/suppliers/me/profile")
    # Note: GET /api/suppliers/me/profile is not in contract; PATCH {} returns current profile
    curr = sup.patch("/api/suppliers/me/profile", {})
    assert curr.status == 200
    orig_tagline = curr.json()["tagline"]
    orig_status = curr.json()["verification_status"]
    orig_rating = curr.json()["avg_rating"]

    # Attempt to spoof verification_status and avg_rating via extra fields
    updated = sup.patch(
        "/api/suppliers/me/profile",
        {
            "tagline": "Farm-direct seasonal crates — updated",
            "verification_status": "suspended",
            "avg_rating": 5.0,
        },
    )
    assert updated.status == 200
    udata = updated.json()
    assert udata["tagline"] == "Farm-direct seasonal crates — updated"
    assert udata["verification_status"] == orig_status
    assert udata["avg_rating"] == orig_rating

    # Restore tagline
    assert sup.patch("/api/suppliers/me/profile", {"tagline": orig_tagline}).status == 200


def test_supplier_cancel_confirmed_order_restores_stock(
    logged_in_clients: dict[str, ApiClient],
) -> None:
    rest = logged_in_clients["rest_mariposa"]
    sup = logged_in_clients["sup_valley"]

    assert rest.delete("/api/cart").status == 200
    prod = next(it for it in rest.get("/api/products?q=VCF-AVO-48").json()["items"] if it["sku"] == "VCF-AVO-48")
    stock_before = prod["stock_qty"]

    assert rest.post("/api/cart/items", {"product_id": prod["id"], "qty": 2}).status == 200
    co = rest.post("/api/orders/checkout", {"notes": "cancel after confirm"})
    assert co.status == 201
    oid = co.json()["orders"][0]["id"]

    assert sup.post(f"/api/orders/{oid}/status", {"status": "confirmed"}).status == 200
    # Restaurant cannot cancel a confirmed order -> 403
    assert rest.post(f"/api/orders/{oid}/status", {"status": "cancelled"}).status == 403
    # Supplier CAN cancel confirmed order -> stock restored, invoice void
    c_resp = sup.post(f"/api/orders/{oid}/status", {"status": "cancelled", "cancel_reason": "Crop frost"})
    assert c_resp.status == 200
    assert c_resp.json()["status"] == "cancelled"
    assert c_resp.json()["invoice_status"] == "void"

    stock_after = next(it for it in rest.get("/api/products?q=VCF-AVO-48").json()["items"] if it["sku"] == "VCF-AVO-48")["stock_qty"]
    assert stock_after == stock_before


def test_expired_session_rejected_and_malformed_signed_webhook_returns_400(
    server: LiveServer,
    logged_in_clients: dict[str, ApiClient],
) -> None:
    # Insert an expired session directly into DB
    raw_token = f"expired-token-{time.time_ns()}"
    token_hash = hashlib.sha256(raw_token.encode("utf-8")).hexdigest()
    past = (datetime.now(timezone.utc) - timedelta(hours=2)).strftime("%Y-%m-%dT%H:%M:%SZ")
    now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

    conn = server.connect_db()
    try:
        uid = conn.execute("SELECT id FROM users WHERE email = ?;", (REST_SOLSTICE[0],)).fetchone()["id"]
        conn.execute(
            "INSERT INTO sessions (user_id, token_hash, expires_at, created_at, last_seen_at, user_agent) VALUES (?, ?, ?, ?, ?, 'test');",
            (uid, token_hash, past, now, now),
        )
        conn.commit()
    finally:
        conn.close()

    resp = server.new_client().get("/api/auth/me", headers={"Cookie": f"pb_session={raw_token}"})
    assert resp.status == 401
    assert resp.json()["error"]["code"] == "INVALID_SESSION"

    # Valid HMAC signature over invalid JSON body -> 400 (never 500)
    bad_json = b"{broken-json"
    wh = server.new_client().post(
        "/api/webhooks/payments",
        raw_body=bad_json,
        content_type="application/json",
        headers={"X-PantryBridge-Signature": _sign(bad_json)},
    )
    assert wh.status == 400
    assert wh.json()["error"]["code"] == "INVALID_JSON"

    # Valid HMAC signature missing event_id/event_type -> 400
    missing_fields = b'{"hello":"world"}'
    wh2 = server.new_client().post(
        "/api/webhooks/payments",
        raw_body=missing_fields,
        content_type="application/json",
        headers={"X-PantryBridge-Signature": _sign(missing_fields)},
    )
    assert wh2.status == 400
    assert wh2.json()["error"]["code"] == "INVALID_WEBHOOK_PAYLOAD"


def test_unicode_and_special_characters_roundtrip(logged_in_clients: dict[str, ApiClient]) -> None:
    rest = logged_in_clients["rest_olive"]
    sup = logged_in_clients["sup_valley"]
    sup_id = sup.get("/api/auth/me").json()["user"]["profile"]["id"]

    subject = "Crème fraîche & jalapeños — 日本語 🍅"
    body = "Need 5× 10lb flats of ‘heirloom’ tomatoes; café drop @ 6:30am."
    t = rest.post(
        "/api/messages/threads",
        {"subject": subject, "supplier_id": sup_id, "body": body},
    )
    assert t.status == 201
    data = t.json()
    assert data["subject"] == subject
    assert data["messages"][0]["body"] == body


def test_server_logs_have_zero_tracebacks_or_leaked_secrets(server: LiveServer) -> None:
    logs = server.read_logs()
    assert "Traceback (most recent call last)" not in logs
    assert "PantryAdmin!2026" not in logs
    assert "SolsticeChef!2026" not in logs
    assert WEBHOOK_SECRET not in logs
