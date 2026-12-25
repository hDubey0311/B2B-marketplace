"""Layer 8: Payment intents, sandbox confirm HMAC flow, webhook signature/replay guards, safe HTML/CSV downloads."""

from __future__ import annotations

import hashlib
import hmac
import json
import time

from tests.backend.conftest import WEBHOOK_SECRET, ApiClient, LiveServer


def _sign(raw_body: bytes, secret: str = WEBHOOK_SECRET, ts: int | None = None) -> str:
    stamp = int(time.time()) if ts is None else ts
    sig = hmac.new(secret.encode("utf-8"), f"{stamp}.".encode("utf-8") + raw_body, hashlib.sha256).hexdigest()
    return f"t={stamp},v1={sig}"


def _create_order_and_invoice(rest: ApiClient) -> dict:
    assert rest.delete("/api/cart").status == 200
    item = next(it for it in rest.get("/api/products?q=VCF-TOM-10").json()["items"] if it["sku"] == "VCF-TOM-10")
    assert rest.post("/api/cart/items", {"product_id": item["id"], "qty": 3}).status == 200
    co = rest.post("/api/orders/checkout", {"notes": "payment test"})
    assert co.status == 201
    return co.json()["orders"][0]


def test_pay_intent_and_sandbox_confirm_triggers_hmac_webhook_and_outbox(
    logged_in_clients: dict[str, ApiClient],
) -> None:
    rest = logged_in_clients["rest_solstice"]
    admin = logged_in_clients["admin"]
    order = _create_order_and_invoice(rest)
    inv_id = order["invoice_id"]

    intent = rest.post(f"/api/invoices/{inv_id}/pay-intent")
    assert intent.status == 200
    idata = intent.json()
    assert idata["payment_intent_id"]
    assert idata["amount_cents"] == order["total_cents"]

    confirmed = rest.post(f"/api/invoices/{inv_id}/sandbox-confirm")
    assert confirmed.status == 200
    cdata = confirmed.json()
    assert cdata["invoice"]["status"] == "paid"
    assert cdata["invoice"]["paid_at"] is not None
    assert cdata["webhook_result"]["received"] is True
    assert cdata["webhook_result"]["processed_status"] == "paid"

    # Admin webhook log records valid signature
    wh_log = admin.get("/api/admin/sandbox/webhooks").json()["items"]
    assert any(w["invoice_id"] == inv_id and w["signature_valid"] is True and w["processed_status"] == "paid" for w in wh_log)

    # Sandbox email outbox received payment confirmation email
    outbox = admin.get("/api/admin/sandbox/outbox").json()["items"]
    assert any(order["invoice_number"] in str(m) for m in outbox)

    # Paying already-paid invoice returns 409
    assert rest.post(f"/api/invoices/{inv_id}/pay-intent").status == 409


def test_direct_webhook_signature_guards_and_duplicate_replay(
    server: LiveServer,
    logged_in_clients: dict[str, ApiClient],
) -> None:
    rest = logged_in_clients["rest_solstice"]
    order = _create_order_and_invoice(rest)
    inv_id = order["invoice_id"]

    anon = server.new_client()
    event_id = f"evt_test_{time.time_ns()}"
    body = json.dumps(
        {
            "event_id": event_id,
            "event_type": "payment.succeeded",
            "data": {
                "invoice_id": inv_id,
                "payment_intent_id": f"pi_direct_{time.time_ns()}",
                "amount_cents": order["total_cents"],
            },
        },
        separators=(",", ":"),
    ).encode("utf-8")

    # Missing signature -> 401
    r_missing = anon.post("/api/webhooks/payments", raw_body=body, content_type="application/json")
    assert r_missing.status == 401

    # Invalid signature -> 401
    r_bad = anon.post(
        "/api/webhooks/payments",
        raw_body=body,
        content_type="application/json",
        headers={"X-PantryBridge-Signature": _sign(body, secret="wrong_secret")},
    )
    assert r_bad.status == 401

    # Stale timestamp (> 300s old) -> 401
    r_stale = anon.post(
        "/api/webhooks/payments",
        raw_body=body,
        content_type="application/json",
        headers={"X-PantryBridge-Signature": _sign(body, ts=int(time.time()) - 400)},
    )
    assert r_stale.status == 401

    # Future timestamp (> 300s ahead) -> 401
    r_future = anon.post(
        "/api/webhooks/payments",
        raw_body=body,
        content_type="application/json",
        headers={"X-PantryBridge-Signature": _sign(body, ts=int(time.time()) + 400)},
    )
    assert r_future.status == 401

    # Tampered body (whitespace or amount change) -> 401
    valid_sig = _sign(body)
    tampered = body.replace(b"payment.succeeded", b"payment.tampered ")
    r_tamper = anon.post(
        "/api/webhooks/payments",
        raw_body=tampered,
        content_type="application/json",
        headers={"X-PantryBridge-Signature": valid_sig},
    )
    assert r_tamper.status == 401

    # Invoice must still be unpaid after all invalid webhook attempts
    assert rest.get(f"/api/invoices/{inv_id}").json()["status"] == "unpaid"

    # Valid signed event -> 200 & marks paid
    r_ok = anon.post(
        "/api/webhooks/payments",
        raw_body=body,
        content_type="application/json",
        headers={"X-PantryBridge-Signature": valid_sig},
    )
    assert r_ok.status == 200
    assert r_ok.json()["duplicate"] is False
    assert r_ok.json()["processed_status"] == "paid"
    assert rest.get(f"/api/invoices/{inv_id}").json()["status"] == "paid"

    # Duplicate replay with same event_id -> 200 {"duplicate": true}, no double notification
    conn = server.connect_db()
    try:
        wh_count_before = conn.execute(
            "SELECT COUNT(*) FROM webhook_events WHERE event_id = ?;", (event_id,)
        ).fetchone()[0]
        notif_count_before = conn.execute(
            "SELECT COUNT(*) FROM notifications WHERE body LIKE ?;", (f"%{order['invoice_number']}%",)
        ).fetchone()[0]
    finally:
        conn.close()

    r_dup = anon.post(
        "/api/webhooks/payments",
        raw_body=body,
        content_type="application/json",
        headers={"X-PantryBridge-Signature": _sign(body)},
    )
    assert r_dup.status == 200
    assert r_dup.json()["duplicate"] is True

    conn = server.connect_db()
    try:
        wh_count_after = conn.execute(
            "SELECT COUNT(*) FROM webhook_events WHERE event_id = ?;", (event_id,)
        ).fetchone()[0]
        notif_count_after = conn.execute(
            "SELECT COUNT(*) FROM notifications WHERE body LIKE ?;", (f"%{order['invoice_number']}%",)
        ).fetchone()[0]
    finally:
        conn.close()
    assert wh_count_after == wh_count_before == 1
    assert notif_count_after == notif_count_before


def test_invoice_html_escapes_xss_and_csv_neutralizes_formulas(
    logged_in_clients: dict[str, ApiClient],
) -> None:
    sup = logged_in_clients["sup_valley"]
    rest = logged_in_clients["rest_solstice"]
    cat_id = sup.get("/api/categories").json()["items"][0]["id"]

    # Create product with XSS payload & formula prefix in name
    xss_name = "=SUM(1,2)<script>alert('xss')</script>"
    prod = sup.post(
        "/api/suppliers/me/products",
        {
            "category_id": cat_id,
            "sku": f"=XSS-{time.time_ns()}",
            "name": xss_name,
            "unit": "case",
            "base_price_cents": 9500,
            "stock_qty": 5,
        },
    )
    assert prod.status == 201
    pid = prod.json()["id"]

    assert rest.delete("/api/cart").status == 200
    assert rest.post("/api/cart/items", {"product_id": pid, "qty": 1}).status == 200
    co = rest.post("/api/orders/checkout", {"notes": "+malicious-formula"})
    assert co.status == 201
    inv_id = co.json()["orders"][0]["invoice_id"]

    # HTML download: attachment header, restrictive CSP, escaped <script>
    html_resp = rest.get(f"/api/invoices/{inv_id}/download?format=html")
    assert html_resp.status == 200
    assert "attachment;" in html_resp.header("Content-Disposition").lower()
    assert "default-src 'none'" in html_resp.header("Content-Security-Policy")
    assert "<script>alert" not in html_resp.text.lower()
    assert "&lt;script&gt;" in html_resp.text.lower()

    # CSV download: attachment header, formula injection neutralized with leading single quote
    csv_resp = rest.get(f"/api/invoices/{inv_id}/download?format=csv")
    assert csv_resp.status == 200
    assert "attachment;" in csv_resp.header("Content-Disposition").lower()
    assert "'=XSS-" in csv_resp.text
    assert "'=SUM(1,2)" in csv_resp.text

    # Clean up product from active catalog
    assert sup.delete(f"/api/suppliers/me/products/{pid}").status == 200


def test_webhook_rejects_float_invoice_id_and_explicit_null_fields(
    server: LiveServer,
    logged_in_clients: dict[str, ApiClient],
) -> None:
    rest = logged_in_clients["rest_solstice"]
    order = _create_order_and_invoice(rest)
    inv_id = order["invoice_id"]
    anon = server.new_client()

    # Float invoice_id (would previously truncate 1.9 -> 1) and non-digit string -> 400
    for bad_id in (float(inv_id) + 0.9, "1.9", " -1 ", "12abc", True):
        raw = json.dumps(
            {
                "event_id": f"evt_bad_id_{time.time_ns()}",
                "event_type": "payment.succeeded",
                "data": {"invoice_id": bad_id},
            },
            separators=(",", ":"),
        ).encode("utf-8")
        resp = anon.post(
            "/api/webhooks/payments",
            raw_body=raw,
            content_type="application/json",
            headers={"X-PantryBridge-Signature": _sign(raw)},
        )
        assert resp.status == 400, f"Expected 400 for invoice_id={bad_id!r}, got {resp.status} {resp.text}"
        assert resp.json()["error"]["code"] == "INVALID_WEBHOOK_PAYLOAD"

    # Explicit JSON null for optional verification keys must trigger mismatch, never mark paid
    null_cases = [
        ({"invoice_id": inv_id, "amount_cents": None}, "ignored_amount_mismatch"),
        ({"invoice_id": inv_id, "currency": None}, "ignored_currency_mismatch"),
        ({"invoice_id": inv_id, "currency": 123}, "ignored_currency_mismatch"),
        ({"invoice_id": inv_id, "payment_intent_id": None}, "ignored_intent_mismatch"),
    ]
    for data_payload, expected_status in null_cases:
        raw = json.dumps(
            {
                "event_id": f"evt_null_{time.time_ns()}",
                "event_type": "payment.succeeded",
                "data": data_payload,
            },
            separators=(",", ":"),
        ).encode("utf-8")
        resp = anon.post(
            "/api/webhooks/payments",
            raw_body=raw,
            content_type="application/json",
            headers={"X-PantryBridge-Signature": _sign(raw)},
        )
        assert resp.status == 200
        assert resp.json()["processed_status"] == expected_status, (
            f"Expected {expected_status} for {data_payload}, got {resp.json()}"
        )
        assert rest.get(f"/api/invoices/{inv_id}").json()["status"] == "unpaid"

    # Strict digit string invoice_id still works when valid
    ok_raw = json.dumps(
        {
            "event_id": f"evt_str_id_{time.time_ns()}",
            "event_type": "payment.succeeded",
            "data": {
                "invoice_id": str(inv_id),
                "amount_cents": order["total_cents"],
                "currency": "usd",
                "payment_intent_id": f"pi_str_{time.time_ns()}",
            },
        },
        separators=(",", ":"),
    ).encode("utf-8")
    ok_resp = anon.post(
        "/api/webhooks/payments",
        raw_body=ok_raw,
        content_type="application/json",
        headers={"X-PantryBridge-Signature": _sign(ok_raw)},
    )
    assert ok_resp.status == 200
    assert ok_resp.json()["processed_status"] == "paid"
    assert rest.get(f"/api/invoices/{inv_id}").json()["status"] == "paid"

