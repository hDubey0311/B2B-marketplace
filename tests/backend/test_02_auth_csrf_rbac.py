"""Layer 2: Auth, HttpOnly cookies, SHA-256 session hashing, CSRF, rate limit, RBAC, sandbox flag."""

from __future__ import annotations

import hashlib
import time

from tests.backend.conftest import (
    ADMIN_CREDS,
    REST_SOLSTICE,
    SUP_VALLEY,
    ApiClient,
    LiveServer,
)


def test_register_restaurant_and_supplier_pending_and_block_admin_role(server: LiveServer) -> None:
    suffix = time.time_ns()
    # Cannot self-register as admin
    c_admin_try = server.new_client()
    resp_admin = c_admin_try.post(
        "/api/auth/register",
        {
            "email": f"evil-admin-{suffix}@example.com",
            "password": "StrongPassword!1",
            "full_name": "Evil Admin",
            "role": "admin",
            "business_name": "Fake Ops",
        },
    )
    assert resp_admin.status == 422
    assert resp_admin.json()["error"]["code"] == "VALIDATION_ERROR"

    # Register new restaurant
    c_rest = server.new_client()
    r_email = f"newrest-{suffix}@example.com"
    resp_r = c_rest.post(
        "/api/auth/register",
        {
            "email": r_email,
            "password": "StrongPassword!1",
            "full_name": "Test Chef",
            "role": "restaurant",
            "business_name": f"Test Bistro {suffix}",
            "city": "San Francisco",
            "state": "CA",
            "postal_code": "94110",
        },
    )
    assert resp_r.status == 201
    r_data = resp_r.json()
    assert r_data["user"]["role"] == "restaurant"
    assert r_data["user"]["profile"]["verification_status"] == "verified"
    assert "token" not in r_data and "session_token" not in r_data
    assert "password_hash" not in str(r_data)

    # Duplicate email rejected with 409
    dup_resp = server.new_client().post(
        "/api/auth/register",
        {
            "email": r_email.upper(),
            "password": "StrongPassword!1",
            "full_name": "Dup Chef",
            "role": "restaurant",
            "business_name": "Dup Bistro",
        },
    )
    assert dup_resp.status == 409
    assert dup_resp.json()["error"]["code"] == "EMAIL_EXISTS"

    # Register new supplier — must start 'pending'
    c_sup = server.new_client()
    s_email = f"newsup-{suffix}@example.com"
    resp_s = c_sup.post(
        "/api/auth/register",
        {
            "email": s_email,
            "password": "StrongPassword!1",
            "full_name": "Test Grower",
            "role": "supplier",
            "business_name": f"Test Farm {suffix}",
            "specialty": "Organic Berries",
            "city": "Petaluma",
            "state": "CA",
            "postal_code": "94952",
        },
    )
    assert resp_s.status == 201
    s_data = resp_s.json()
    assert s_data["user"]["role"] == "supplier"
    assert s_data["user"]["profile"]["verification_status"] == "pending"


def test_login_cookie_flags_hashed_session_me_and_logout(server: LiveServer) -> None:
    c = server.new_client()
    bad_pw = c.login(REST_SOLSTICE[0], "WrongPassword!")
    assert bad_pw.status == 401
    assert bad_pw.json()["error"]["code"] == "INVALID_CREDENTIALS"

    resp = c.login(*REST_SOLSTICE)
    assert resp.status == 200
    body = resp.json()
    assert body["user"]["email"] == REST_SOLSTICE[0]
    assert "password_hash" not in str(body)
    assert "token" not in body

    raw_cookie = c.cookie_value("pb_session")
    assert raw_cookie and len(raw_cookie) >= 20
    assert raw_cookie not in resp.text

    set_cookies = resp.set_cookie_headers()
    assert any("pb_session=" in sc for sc in set_cookies)
    pb_sc = next(sc for sc in set_cookies if "pb_session=" in sc).lower()
    assert "httponly" in pb_sc
    assert "samesite=lax" in pb_sc
    assert "path=/" in pb_sc

    # Verify DB stores SHA-256 hash, NOT raw token
    expected_hash = hashlib.sha256(raw_cookie.encode("utf-8")).hexdigest()
    conn = server.connect_db()
    try:
        raw_row = conn.execute("SELECT id FROM sessions WHERE token_hash = ?;", (raw_cookie,)).fetchone()
        assert raw_row is None
        hash_row = conn.execute("SELECT id FROM sessions WHERE token_hash = ?;", (expected_hash,)).fetchone()
        assert hash_row is not None
    finally:
        conn.close()

    me = c.get("/api/auth/me")
    assert me.status == 200
    assert me.json()["user"]["email"] == REST_SOLSTICE[0]

    # Logout deletes session row & invalidates cookie even if manually replayed
    logout = c.post("/api/auth/logout")
    assert logout.status == 200
    assert logout.json()["logged_out"] is True

    conn = server.connect_db()
    try:
        after_row = conn.execute("SELECT id FROM sessions WHERE token_hash = ?;", (expected_hash,)).fetchone()
        assert after_row is None
    finally:
        conn.close()

    replay = server.new_client().get("/api/auth/me", headers={"Cookie": f"pb_session={raw_cookie}"})
    assert replay.status == 401


def test_csrf_header_and_origin_enforcement(server: LiveServer) -> None:
    c = server.new_client()
    assert c.login(*REST_SOLSTICE).status == 200

    # Missing X-Requested-With on mutation -> 403
    no_csrf = c.post("/api/cart/items", {"product_id": 1, "qty": 1}, include_csrf=False)
    assert no_csrf.status == 403
    assert no_csrf.json()["error"]["code"] == "CSRF_FAILED"

    # Wrong X-Requested-With value -> 403
    bad_csrf = c.post(
        "/api/cart/items",
        {"product_id": 1, "qty": 1},
        include_csrf=False,
        headers={"X-Requested-With": "EvilApp"},
    )
    assert bad_csrf.status == 403
    assert bad_csrf.json()["error"]["code"] == "CSRF_FAILED"

    # Cross-origin Origin header -> 403
    bad_origin = c.post(
        "/api/cart/items",
        {"product_id": 1, "qty": 1},
        headers={"Origin": "https://evil.example.com"},
    )
    assert bad_origin.status == 403
    assert bad_origin.json()["error"]["code"] == "CSRF_ORIGIN_MISMATCH"

    # Cross-origin Referer header -> 403
    bad_ref = c.post(
        "/api/cart/items",
        {"product_id": 1, "qty": 1},
        headers={"Referer": "https://evil.example.com/attack"},
    )
    assert bad_ref.status == 403
    assert bad_ref.json()["error"]["code"] == "CSRF_ORIGIN_MISMATCH"

    # Logout without CSRF header when cookie present -> 403
    bad_logout = c.post("/api/auth/logout", include_csrf=False)
    assert bad_logout.status == 403


def test_unauthenticated_and_rbac_matrix(server: LiveServer, logged_in_clients: dict[str, ApiClient]) -> None:
    anon = server.new_client()
    protected_gets = [
        "/api/auth/me",
        "/api/cart",
        "/api/orders",
        "/api/rfqs",
        "/api/par-lists",
        "/api/messages/threads",
        "/api/notifications",
        "/api/invoices",
        "/api/suppliers/me/dashboard",
        "/api/suppliers/me/products",
        "/api/admin/analytics",
        "/api/admin/organizations",
        "/api/admin/reviews",
        "/api/admin/sandbox/outbox",
        "/api/admin/sandbox/webhooks",
    ]
    for path in protected_gets:
        resp = anon.get(path)
        assert resp.status == 401, f"Expected 401 for anon GET {path}, got {resp.status}"

    # Invalid cookie token -> 401
    bad_tok = anon.get("/api/auth/me", headers={"Cookie": "pb_session=not-a-valid-token"})
    assert bad_tok.status == 401

    rest = logged_in_clients["rest_solstice"]
    sup = logged_in_clients["sup_valley"]
    admin = logged_in_clients["admin"]

    # Restaurant blocked from admin & supplier endpoints
    for path in (
        "/api/admin/analytics",
        "/api/admin/organizations",
        "/api/suppliers/me/dashboard",
        "/api/suppliers/me/products",
    ):
        assert rest.get(path).status == 403, f"Restaurant should get 403 on {path}"
    assert rest.post("/api/suppliers/me/products", {"category_id": 1, "sku": "X", "name": "X", "unit": "case", "base_price_cents": 100}).status == 403

    # Supplier blocked from cart, par-lists, checkout, admin
    for path in ("/api/cart", "/api/par-lists", "/api/admin/analytics", "/api/admin/export/orders.csv"):
        assert sup.get(path).status == 403, f"Supplier should get 403 on {path}"
    assert sup.post("/api/orders/checkout", {}).status == 403

    # Admin can access admin endpoints
    assert admin.get("/api/admin/analytics").status == 200
    assert admin.get("/api/admin/organizations").status == 200


def test_demo_accounts_hides_passwords_and_sandbox_false_disables_it(
    client: ApiClient,
    non_sandbox_server: LiveServer,
) -> None:
    resp = client.get("/api/auth/demo-accounts")
    assert resp.status == 200
    data = resp.json()
    assert data["sandbox_mode"] is True
    assert len(data["accounts"]) >= 10
    serialized = str(data).lower()
    for secret_fragment in ("password", "pantryadmin!2026", "solsticechef!2026", "valleycrest!2026"):
        assert secret_fragment not in serialized

    ns_client = non_sandbox_server.new_client()
    assert ns_client.get("/api/auth/demo-accounts").status == 404
    assert ns_client.get("/api/docs").status == 404

    ns_admin = non_sandbox_server.new_client()
    assert ns_admin.login(*ADMIN_CREDS).status == 200
    assert ns_admin.get("/api/admin/sandbox/outbox").status == 403
    assert ns_admin.get("/api/admin/sandbox/webhooks").status == 403

    invs = ns_admin.get("/api/invoices").json()["items"]
    unpaid = next((i for i in invs if i["status"] != "paid" and i["status"] != "void"), None)
    if unpaid:
        assert ns_admin.post(f"/api/invoices/{unpaid['id']}/sandbox-confirm").status == 403


def test_auth_rate_limit_triggers_429(rate_limit_server: LiveServer) -> None:
    c = rate_limit_server.new_client()
    statuses = [
        c.login("nobody@example.com", "wrong-password-123").status
        for _ in range(6)
    ]
    assert 429 in statuses, f"Expected 429 in auth rate limit test, got {statuses}"


def test_suspended_supplier_cannot_login_while_pending_supplier_can(
    server: LiveServer,
    logged_in_clients: dict[str, ApiClient],
) -> None:
    admin = logged_in_clients["admin"]
    suffix = time.time_ns()
    email = f"susp-sup-{suffix}@example.com"
    password = "StrongPassword!1"

    reg = server.new_client().post(
        "/api/auth/register",
        {
            "email": email,
            "password": password,
            "full_name": "Temp Grower",
            "role": "supplier",
            "business_name": f"Temp Farm {suffix}",
            "specialty": "Herbs",
            "city": "Petaluma",
            "state": "CA",
            "postal_code": "94952",
        },
    )
    assert reg.status == 201
    sup_id = reg.json()["user"]["profile"]["id"]
    assert reg.json()["user"]["profile"]["verification_status"] == "pending"

    # Pending supplier can still log in
    pending_client = server.new_client()
    pending_login = pending_client.login(email, password)
    assert pending_login.status == 200
    assert pending_login.json()["user"]["profile"]["verification_status"] == "pending"

    # Suspend supplier -> existing session revoked and re-login blocked with 403 ACCOUNT_SUSPENDED
    susp = admin.patch(
        f"/api/admin/suppliers/{sup_id}/verification",
        {"verification_status": "suspended"},
    )
    assert susp.status == 200
    assert susp.json()["verification_status"] == "suspended"

    assert pending_client.get("/api/auth/me").status == 401

    # Wrong password still returns 401 INVALID_CREDENTIALS (no suspension status oracle)
    bad_pw = server.new_client().login(email, "WrongPassword!9")
    assert bad_pw.status == 401
    assert bad_pw.json()["error"]["code"] == "INVALID_CREDENTIALS"

    # Correct password while suspended returns 403 ACCOUNT_SUSPENDED
    blocked = server.new_client().login(email, password)
    assert blocked.status == 403
    assert blocked.json()["error"]["code"] == "ACCOUNT_SUSPENDED"

    # Restoring supplier re-enables login
    restored = admin.patch(
        f"/api/admin/suppliers/{sup_id}/verification",
        {"verification_status": "verified"},
    )
    assert restored.status == 200
    ok_login = server.new_client().login(email, password)
    assert ok_login.status == 200
    assert ok_login.json()["user"]["profile"]["verification_status"] == "verified"

