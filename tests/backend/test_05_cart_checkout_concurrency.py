"""Layer 5: Smart cart, tiered bulk pricing, MOQ blocking, multi-supplier split checkout, idempotency, race condition."""

from __future__ import annotations

import concurrent.futures
import time

from tests.backend.conftest import ApiClient, LiveServer


def _get_product_by_sku(client: ApiClient, sku: str) -> dict:
    resp = client.get(f"/api/products?q={sku}&page_size=50")
    assert resp.status == 200
    for item in resp.json()["items"]:
        if item["sku"] == sku:
            return item
    raise AssertionError(f"Product with SKU {sku} not found")


def test_tiered_pricing_and_server_ignores_client_price_fields(logged_in_clients: dict[str, ApiClient]) -> None:
    rest = logged_in_clients["rest_mariposa"]
    assert rest.delete("/api/cart").status == 200

    # VCF-TOM-10: base 3800, tier 5 -> 3450, tier 10 -> 3150, tax_rate_bps 0
    tom = _get_product_by_sku(rest, "VCF-TOM-10")
    # Client attempts to spoof unit_price_cents=1 and total_cents=1
    add1 = rest.post(
        "/api/cart/items",
        {"product_id": tom["id"], "qty": 2, "unit_price_cents": 1, "total_cents": 1},
    )
    assert add1.status == 200
    item1 = add1.json()["supplier_groups"][0]["items"][0]
    assert item1["unit_price_cents"] == 3800
    assert item1["tier_min_qty_applied"] is None

    # Bump to qty=5 -> bulk tier 3450 applies
    upd5 = rest.patch(f"/api/cart/items/{tom['id']}", {"qty": 5, "unit_price_cents": 1})
    assert upd5.status == 200
    item5 = upd5.json()["supplier_groups"][0]["items"][0]
    assert item5["unit_price_cents"] == 3450
    assert item5["tier_min_qty_applied"] == 5
    assert item5["line_subtotal_cents"] == 5 * 3450

    # Bump to qty=10 -> bulk tier 3150 applies
    upd10 = rest.patch(f"/api/cart/items/{tom['id']}", {"qty": 10})
    assert upd10.status == 200
    item10 = upd10.json()["supplier_groups"][0]["items"][0]
    assert item10["unit_price_cents"] == 3150
    assert item10["tier_min_qty_applied"] == 10
    assert item10["line_subtotal_cents"] == 10 * 3150

    # Taxed product: AKS-CLM-250 (base 5400, tax_rate_bps 825)
    clam = _get_product_by_sku(rest, "AKS-CLM-250")
    add_clam = rest.post("/api/cart/items", {"product_id": clam["id"], "qty": 2})
    assert add_clam.status == 200
    apex_grp = next(g for g in add_clam.json()["supplier_groups"] if g["supplier_id"] == clam["supplier_id"])
    clam_line = apex_grp["items"][0]
    expected_sub = 2 * 5400
    expected_tax = (expected_sub * 825 + 5000) // 10000
    assert clam_line["line_subtotal_cents"] == expected_sub
    assert clam_line["tax_cents"] == expected_tax
    assert clam_line["line_total_cents"] == expected_sub + expected_tax

    assert rest.delete("/api/cart").status == 200


def test_moq_blocking_and_recovery(logged_in_clients: dict[str, ApiClient]) -> None:
    rest = logged_in_clients["rest_mariposa"]
    assert rest.delete("/api/cart").status == 200

    # VCF-ARU-03 has moq=2
    aru = _get_product_by_sku(rest, "VCF-ARU-03")
    assert aru["moq"] == 2
    add = rest.post("/api/cart/items", {"product_id": aru["id"], "qty": 1})
    assert add.status == 200
    assert add.json()["can_checkout"] is False
    assert any("minimum order qty" in msg.lower() for msg in add.json()["blocking_issues"])

    blocked = rest.post("/api/orders/checkout", {})
    assert blocked.status == 409
    assert blocked.json()["error"]["code"] == "CART_VALIDATION_FAILED"

    # Also test supplier min_order_cents (Valley Crest min_order_cents = 8500)
    # Setting qty=2 gives 2*2400 = 4800 < 8500 -> still blocked by min_order
    fix_moq = rest.patch(f"/api/cart/items/{aru['id']}", {"qty": 2})
    assert fix_moq.status == 200
    assert fix_moq.json()["can_checkout"] is False
    assert any("minimum order not met" in msg.lower() for msg in fix_moq.json()["blocking_issues"])

    # Setting qty=4 gives 4*2400 = 9600 >= 8500 -> can checkout!
    fix_min = rest.patch(f"/api/cart/items/{aru['id']}", {"qty": 4})
    assert fix_min.status == 200
    assert fix_min.json()["can_checkout"] is True

    assert rest.delete("/api/cart").status == 200


def test_multi_supplier_atomic_split_checkout_and_idempotency(
    server: LiveServer,
    logged_in_clients: dict[str, ApiClient],
) -> None:
    rest = logged_in_clients["rest_mariposa"]
    assert rest.delete("/api/cart").status == 200

    # Supplier 1: Valley Crest (min 8500) -> 3 * 3800 = 11400
    tom = _get_product_by_sku(rest, "VCF-TOM-10")
    # Supplier 2: Apex Kitchen (min 7500) -> 2 * 5400 = 10800
    clam = _get_product_by_sku(rest, "AKS-CLM-250")

    tom_stock_before = tom["stock_qty"]
    clam_stock_before = clam["stock_qty"]

    assert rest.post("/api/cart/items", {"product_id": tom["id"], "qty": 3}).status == 200
    assert rest.post("/api/cart/items", {"product_id": clam["id"], "qty": 2}).status == 200

    idem_key = f"checkout-split-{time.time_ns()}"
    payload = {
        "delivery_address": "2190 Chestnut St, San Francisco, CA 94123",
        "notes": "Morning drop please",
        "total_cents": 1,  # Spoof attempt — must be ignored!
    }
    co1 = rest.post("/api/orders/checkout", payload, headers={"Idempotency-Key": idem_key})
    assert co1.status == 201
    d1 = co1.json()
    assert d1["order_count"] == 2
    assert len(d1["orders"]) == 2
    assert d1["grand_total_cents"] > 20000
    assert d1["replayed"] is False

    # Cart cleared after checkout
    assert rest.get("/api/cart").json()["line_count"] == 0

    # Stock decremented accurately
    tom_after = _get_product_by_sku(rest, "VCF-TOM-10")
    clam_after = _get_product_by_sku(rest, "AKS-CLM-250")
    assert tom_after["stock_qty"] == tom_stock_before - 3
    assert clam_after["stock_qty"] == clam_stock_before - 2

    # Replay with identical Idempotency-Key -> same POs/invoices, NO double deduction
    co2 = rest.post("/api/orders/checkout", payload, headers={"Idempotency-Key": idem_key})
    assert co2.status == 201
    assert co2.header("X-Idempotent-Replay") == "true"
    d2 = co2.json()
    assert [o["id"] for o in d2["orders"]] == [o["id"] for o in d1["orders"]]
    assert [o["invoice_id"] for o in d2["orders"]] == [o["invoice_id"] for o in d1["orders"]]

    assert _get_product_by_sku(rest, "VCF-TOM-10")["stock_qty"] == tom_stock_before - 3
    assert _get_product_by_sku(rest, "AKS-CLM-250")["stock_qty"] == clam_stock_before - 2

    # Different payload with same Idempotency-Key -> 409 conflict
    conflict = rest.post(
        "/api/orders/checkout",
        {"delivery_address": "Different Address 999", "notes": "conflict"},
        headers={"Idempotency-Key": idem_key},
    )
    assert conflict.status == 409
    assert conflict.json()["error"]["code"] == "IDEMPOTENCY_KEY_CONFLICT"


def test_concurrent_low_stock_checkout_race_condition(
    server: LiveServer,
    logged_in_clients: dict[str, ApiClient],
) -> None:
    """Two simultaneous restaurant checkouts compete for exact MOQ stock — only 1 must succeed."""
    sup = logged_in_clients["sup_valley"]
    rest1 = logged_in_clients["rest_olive"]
    rest2 = logged_in_clients["rest_saffron"]
    cat_id = sup.get("/api/categories").json()["items"][0]["id"]

    # Create a limited-stock product priced above Valley Crest's $85 min_order_cents
    sku = f"RACE-LOT-{time.time_ns()}"
    created = sup.post(
        "/api/suppliers/me/products",
        {
            "category_id": cat_id,
            "sku": sku,
            "name": "Single-Crate Rare Truffles",
            "unit": "case",
            "base_price_cents": 12000,
            "tax_rate_bps": 0,
            "moq": 2,
            "stock_qty": 2,  # Only enough for ONE order of qty=2
            "is_active": True,
        },
    )
    assert created.status == 201
    prod_id = created.json()["id"]

    # Both restaurants clear carts and load qty=2 while stock=2 is still available
    assert rest1.delete("/api/cart").status == 200
    assert rest2.delete("/api/cart").status == 200
    assert rest1.post("/api/cart/items", {"product_id": prod_id, "qty": 2}).status == 200
    assert rest2.post("/api/cart/items", {"product_id": prod_id, "qty": 2}).status == 200

    # Fire both checkouts simultaneously using separate cookie-isolated clients
    def _do_checkout(cli: ApiClient, label: str):
        return cli.post(
            "/api/orders/checkout",
            {"notes": f"race-{label}"},
            headers={"Idempotency-Key": f"race-{label}-{time.time_ns()}"},
        )

    with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
        f1 = pool.submit(_do_checkout, rest1, "olive")
        f2 = pool.submit(_do_checkout, rest2, "saffron")
        r1 = f1.result()
        r2 = f2.result()

    statuses = sorted([r1.status, r2.status])
    assert statuses == [201, 409], f"Expected exactly [201, 409], got {statuses}: r1={r1.text}, r2={r2.text}"

    # Verify DB stock is strictly 0 (never negative) and exactly 1 order_item exists for prod_id
    conn = server.connect_db()
    try:
        row = conn.execute("SELECT stock_qty FROM products WHERE id = ?;", (prod_id,)).fetchone()
        assert row["stock_qty"] == 0, f"Stock corruption detected! stock_qty={row['stock_qty']}"
        oi_cnt = conn.execute("SELECT COUNT(*) FROM order_items WHERE product_id = ?;", (prod_id,)).fetchone()[0]
        assert oi_cnt == 1, f"Expected exactly 1 order_item, found {oi_cnt}"
    finally:
        conn.close()

    # Clean up carts
    rest1.delete("/api/cart")
    rest2.delete("/api/cart")
