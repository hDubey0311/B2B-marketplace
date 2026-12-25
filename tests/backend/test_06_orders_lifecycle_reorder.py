"""Layer 6: Order lifecycle state machine, invalid transitions, cancel stock restore + invoice void, reorder."""

from __future__ import annotations

import time

from tests.backend.conftest import ApiClient, LiveServer


def _place_single_valley_order(rest: ApiClient, sku: str = "VCF-LEM-20", qty: int = 2) -> tuple[dict, int]:
    assert rest.delete("/api/cart").status == 200
    prod = next(
        it for it in rest.get(f"/api/products?q={sku}&page_size=20").json()["items"] if it["sku"] == sku
    )
    stock_before = prod["stock_qty"]
    assert rest.post("/api/cart/items", {"product_id": prod["id"], "qty": qty}).status == 200
    co = rest.post(
        "/api/orders/checkout",
        {"notes": "lifecycle test"},
        headers={"Idempotency-Key": f"lc-{time.time_ns()}"},
    )
    assert co.status == 201
    return co.json()["orders"][0], stock_before


def test_full_order_lifecycle_and_invalid_transitions(
    logged_in_clients: dict[str, ApiClient],
) -> None:
    rest = logged_in_clients["rest_mariposa"]
    sup = logged_in_clients["sup_valley"]

    order_info, _ = _place_single_valley_order(rest, "VCF-LEM-20", qty=2)
    oid = order_info["id"]

    # Restaurant cannot confirm a pending PO -> 403
    bad_role = rest.post(f"/api/orders/{oid}/status", {"status": "confirmed"})
    assert bad_role.status == 403

    # Supplier cannot skip pending -> delivered -> 409
    skip = sup.post(f"/api/orders/{oid}/status", {"status": "delivered"})
    assert skip.status == 409
    assert skip.json()["error"]["code"] == "INVALID_STATUS_TRANSITION"

    # Valid progression: pending -> confirmed -> preparing -> shipped -> delivered
    assert sup.post(f"/api/orders/{oid}/status", {"status": "confirmed", "note": "Accepted"}).json()["status"] == "confirmed"
    assert sup.post(f"/api/orders/{oid}/status", {"status": "preparing", "note": "Packing"}).json()["status"] == "preparing"
    shipped = sup.post(
        f"/api/orders/{oid}/status",
        {"status": "shipped", "tracking_note": "Van #4 ETA 7am"},
    )
    assert shipped.status == 200
    assert shipped.json()["status"] == "shipped"
    assert shipped.json()["tracking_note"] == "Van #4 ETA 7am"

    # Restaurant may mark shipped -> delivered
    delivered = rest.post(f"/api/orders/{oid}/status", {"status": "delivered", "note": "Received fresh"})
    assert delivered.status == 200
    assert delivered.json()["status"] == "delivered"
    assert delivered.json()["delivered_at"] is not None

    # Terminal state: delivered -> pending rejected with 409
    rev = sup.post(f"/api/orders/{oid}/status", {"status": "pending"})
    assert rev.status == 409
    assert rev.json()["error"]["code"] == "INVALID_STATUS_TRANSITION"

    # Verify full order_events audit timeline
    events = delivered.json()["events"]
    transitions = [(e["from_status"], e["to_status"]) for e in events]
    assert transitions == [
        (None, "pending"),
        ("pending", "confirmed"),
        ("confirmed", "preparing"),
        ("preparing", "shipped"),
        ("shipped", "delivered"),
    ]

    # Verify notifications generated
    sup_notifs = sup.get("/api/notifications").json()["items"]
    assert any(order_info["po_number"] in n["title"] or order_info["po_number"] in n["body"] for n in sup_notifs)


def test_cancel_pending_order_restores_stock_and_voids_invoice(
    logged_in_clients: dict[str, ApiClient],
) -> None:
    rest = logged_in_clients["rest_mariposa"]
    order_info, stock_before = _place_single_valley_order(rest, "VCF-HRB-01", qty=3)
    oid = order_info["id"]
    inv_id = order_info["invoice_id"]

    mid_stock = next(
        it for it in rest.get("/api/products?q=VCF-HRB-01").json()["items"] if it["sku"] == "VCF-HRB-01"
    )["stock_qty"]
    assert mid_stock == stock_before - 3

    cancelled = rest.post(
        f"/api/orders/{oid}/status",
        {"status": "cancelled", "cancel_reason": "Menu changed"},
    )
    assert cancelled.status == 200
    assert cancelled.json()["status"] == "cancelled"
    assert cancelled.json()["invoice_status"] == "void"

    restored_stock = next(
        it for it in rest.get("/api/products?q=VCF-HRB-01").json()["items"] if it["sku"] == "VCF-HRB-01"
    )["stock_qty"]
    assert restored_stock == stock_before

    inv = rest.get(f"/api/invoices/{inv_id}").json()
    assert inv["status"] == "void"

    # Cannot pay a voided invoice
    assert rest.post(f"/api/invoices/{inv_id}/pay-intent").status == 409
    assert rest.post(f"/api/invoices/{inv_id}/sandbox-confirm").status == 409


def test_reorder_populates_cart_and_skips_inactive_product(
    logged_in_clients: dict[str, ApiClient],
) -> None:
    rest = logged_in_clients["rest_mariposa"]
    sup = logged_in_clients["sup_valley"]
    cat_id = sup.get("/api/categories").json()["items"][0]["id"]

    # Create temp product, order it, then deactivate it and verify reorder skips it gracefully
    sku_a = f"REORD-A-{time.time_ns()}"
    sku_b = f"REORD-B-{time.time_ns()}"
    p_a = sup.post(
        "/api/suppliers/me/products",
        {"category_id": cat_id, "sku": sku_a, "name": "Reorder Active Item", "unit": "case", "base_price_cents": 5000, "stock_qty": 10},
    ).json()
    p_b = sup.post(
        "/api/suppliers/me/products",
        {"category_id": cat_id, "sku": sku_b, "name": "Reorder Discontinued Item", "unit": "case", "base_price_cents": 5000, "stock_qty": 10},
    ).json()

    assert rest.delete("/api/cart").status == 200
    assert rest.post("/api/cart/items", {"product_id": p_a["id"], "qty": 1}).status == 200
    assert rest.post("/api/cart/items", {"product_id": p_b["id"], "qty": 1}).status == 200
    co = rest.post("/api/orders/checkout", {"notes": "reorder test"})
    assert co.status == 201
    oid = co.json()["orders"][0]["id"]

    # Deactivate p_b
    assert sup.delete(f"/api/suppliers/me/products/{p_b['id']}").status == 200

    reord = rest.post(f"/api/orders/{oid}/reorder")
    assert reord.status == 200
    data = reord.json()
    assert len(data["added"]) == 1
    assert data["added"][0]["product_id"] == p_a["id"]
    assert len(data["skipped"]) == 1
    assert "Discontinued" in data["skipped"][0]["name"]

    assert rest.delete("/api/cart").status == 200
    assert sup.delete(f"/api/suppliers/me/products/{p_a['id']}").status == 200


def test_order_navigation_google_maps_endpoint_and_rbac(
    client: ApiClient,
    logged_in_clients: dict[str, ApiClient],
) -> None:
    rest1 = logged_in_clients["rest_solstice"]
    rest2 = logged_in_clients["rest_olive"]
    sup1 = logged_in_clients["sup_valley"]
    sup2 = logged_in_clients["sup_harbor"]
    admin = logged_in_clients["admin"]

    orders = rest1.get("/api/orders?page_size=50").json()["items"]
    vc_order = next(o for o in orders if "Valley Crest" in o["supplier_snapshot_name"])
    oid = vc_order["id"]

    # Auth & IDOR guards
    assert client.get(f"/api/orders/{oid}/navigation").status == 401
    assert rest2.get(f"/api/orders/{oid}/navigation").status == 403
    assert sup2.get(f"/api/orders/{oid}/navigation").status == 403

    # Partial origin coordinate rejected
    partial = sup1.get(f"/api/orders/{oid}/navigation?origin_lat=37.78")
    assert partial.status == 422

    # Owning restaurant, supplier, and admin succeed
    for authed in (rest1, sup1, admin):
        res = authed.get(f"/api/orders/{oid}/navigation")
        assert res.status == 200
        body = res.json()
        assert body["order_id"] == oid
        assert body["google_maps_directions_url"].startswith("https://www.google.com/maps/dir/?api=1")
        assert body["google_maps_search_url"].startswith("https://www.google.com/maps/search/?api=1")
        assert body["distance_miles"] > 0
        assert body["duration_minutes"] > 0
        assert body["origin"]["using_live_origin"] is False

    # Live GPS origin override
    live = sup1.get(f"/api/orders/{oid}/navigation?origin_lat=37.78&origin_lng=-122.41")
    assert live.status == 200
    live_body = live.json()
    assert live_body["origin"]["using_live_origin"] is True
    assert "37.780000,-122.410000" in live_body["origin"]["label"]

