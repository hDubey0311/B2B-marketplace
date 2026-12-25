"""Layer 9: Admin moderation, analytics, CSV export neutralization, burst latency, and server log hygiene."""

from __future__ import annotations

import concurrent.futures
import csv
import io
import statistics
import time

from tests.backend.conftest import ApiClient, LiveServer


def test_admin_moderation_analytics_and_csv_export(logged_in_clients: dict[str, ApiClient]) -> None:
    admin = logged_in_clients["admin"]
    rest = logged_in_clients["rest_olive"]

    # Organizations overview
    orgs = admin.get("/api/admin/organizations")
    assert orgs.status == 200
    odata = orgs.json()
    assert len(odata["suppliers"]) >= 6
    assert len(odata["restaurants"]) >= 4

    # Supplier verification workflow: pending -> verified -> pending
    pending_sup = next(s for s in odata["suppliers"] if s["verification_status"] == "pending")
    psid = pending_sup["id"]
    assert admin.patch(f"/api/admin/suppliers/{psid}/verification", {"verification_status": "verified"}).json()["verification_status"] == "verified"
    assert admin.patch(f"/api/admin/suppliers/{psid}/verification", {"verification_status": "pending"}).json()["verification_status"] == "pending"

    # Restaurant suspend blocks checkout -> restore re-enables
    rest_profile_id = rest.get("/api/auth/me").json()["user"]["profile"]["id"]
    assert admin.patch(
        f"/api/admin/restaurants/{rest_profile_id}/verification",
        {"verification_status": "suspended"},
    ).json()["verification_status"] == "suspended"

    assert rest.delete("/api/cart").status == 200
    tom = next(it for it in rest.get("/api/products?q=VCF-TOM-10").json()["items"] if it["sku"] == "VCF-TOM-10")
    assert rest.post("/api/cart/items", {"product_id": tom["id"], "qty": 3}).status == 200
    blocked = rest.post("/api/orders/checkout", {"notes": "should fail while suspended"})
    assert blocked.status == 403
    assert blocked.json()["error"]["code"] == "ACCOUNT_SUSPENDED"

    # Restore restaurant
    assert admin.patch(
        f"/api/admin/restaurants/{rest_profile_id}/verification",
        {"verification_status": "verified"},
    ).json()["verification_status"] == "verified"
    assert rest.delete("/api/cart").status == 200

    # Review hide / restore recomputes supplier rating accurately
    reviews = admin.get("/api/admin/reviews").json()["items"]
    assert reviews, "Expected seeded reviews"
    rev = reviews[0]
    sup_id = rev["supplier_id"]
    orig_count = admin.get(f"/api/suppliers/{sup_id}").json()["supplier"]["review_count"]

    hidden = admin.patch(
        f"/api/admin/reviews/{rev['id']}/moderation",
        {"is_hidden": True, "moderation_note": "Temporary audit"},
    )
    assert hidden.status == 200
    assert hidden.json()["is_hidden"] is True
    assert hidden.json()["supplier_review_count"] == orig_count - 1

    restored = admin.patch(
        f"/api/admin/reviews/{rev['id']}/moderation",
        {"is_hidden": False, "moderation_note": "Cleared audit"},
    )
    assert restored.status == 200
    assert restored.json()["is_hidden"] is False
    assert restored.json()["supplier_review_count"] == orig_count

    # Analytics KPIs & series shape
    analytics = admin.get("/api/admin/analytics")
    assert analytics.status == 200
    ad = analytics.json()
    assert "kpis" in ad
    assert ad["kpis"]["gmv_cents"] > 0
    assert isinstance(ad.get("gmv_series") or ad.get("revenue_series") or [], list)

    # Admin orders CSV export neutralizes formula-leading notes
    for formula in ("=CMD|' /C calc'!A0", "+1+1", "-2+3", "@SUM(A1:A2)"):
        assert rest.post("/api/cart/items", {"product_id": tom["id"], "qty": 3}).status == 200
        co = rest.post("/api/orders/checkout", {"notes": formula})
        assert co.status == 201

    csv_resp = admin.get("/api/admin/export/orders.csv")
    assert csv_resp.status == 200
    assert "attachment;" in csv_resp.header("Content-Disposition").lower()
    parsed_rows = list(csv.DictReader(io.StringIO(csv_resp.text)))
    notes_col = [r["notes"] for r in parsed_rows]
    assert "'=CMD|' /C calc'!A0" in notes_col
    assert "'+1+1" in notes_col
    assert "'-2+3" in notes_col
    assert "'@SUM(A1:A2)" in notes_col


def test_burst_20_concurrent_products_latency_and_clean_logs(server: LiveServer) -> None:
    def _hit(_idx: int) -> tuple[int, float]:
        cli = server.new_client()
        t0 = time.perf_counter()
        resp = cli.get("/api/products?page=1&page_size=20")
        elapsed_ms = (time.perf_counter() - t0) * 1000.0
        return resp.status, elapsed_ms

    with concurrent.futures.ThreadPoolExecutor(max_workers=20) as pool:
        results = list(pool.map(_hit, range(20)))

    statuses = [s for s, _ in results]
    latencies = sorted(ms for _, ms in results)
    assert all(s == 200 for s in statuses), f"Non-200 in burst: {statuses}"

    p50 = statistics.median(latencies)
    p95 = latencies[min(len(latencies) - 1, int(len(latencies) * 0.95))]
    print(f"\nBURST_20_GET_PRODUCTS latency_ms: p50={p50:.1f} p95={p95:.1f} max={latencies[-1]:.1f}")
    assert p95 < 2000.0, f"Excessive p95 latency under burst: {p95:.1f}ms"

    logs = server.read_logs()
    assert "Traceback (most recent call last)" not in logs, f"Unexpected traceback in uvicorn log:\n{logs}"
    assert "PantryAdmin!2026" not in logs
    assert "SolsticeChef!2026" not in logs
