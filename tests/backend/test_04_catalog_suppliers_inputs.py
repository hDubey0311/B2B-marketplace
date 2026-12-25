"""Layer 4: Catalog search/filter/sort/pagination, negative & boundary inputs, SQLi safety, product delete."""

from __future__ import annotations

import time
import urllib.parse

from tests.backend.conftest import ApiClient, LiveServer


def test_categories_and_product_filters_sorting_pagination(logged_in_clients: dict[str, ApiClient]) -> None:
    rest = logged_in_clients["rest_solstice"]

    cats = rest.get("/api/categories")
    assert cats.status == 200
    cat_items = cats.json()["items"]
    assert len(cat_items) == 8
    assert all("slug" in c and "product_count" in c for c in cat_items)

    # Default list pagination envelope
    p1 = rest.get("/api/products?page=1&page_size=10")
    assert p1.status == 200
    d1 = p1.json()
    assert d1["total"] == 32
    assert d1["page"] == 1
    assert d1["page_size"] == 10
    assert d1["total_pages"] == 4
    assert len(d1["items"]) == 10
    # Distance populated for logged-in restaurant
    assert d1["items"][0]["distance_miles"] is not None

    # Search, category slug, organic, local, in_stock, max_moq, price range
    search = rest.get("/api/products?q=Salmon")
    assert search.status == 200
    assert any("Salmon" in it["name"] for it in search.json()["items"])

    by_cat = rest.get("/api/products?category=produce")
    assert by_cat.status == 200
    assert len(by_cat.json()["items"]) > 0
    assert all(it["category_slug"] == "produce" for it in by_cat.json()["items"])

    by_tag = rest.get("/api/products?tag=organic")
    assert by_tag.status == 200
    assert all("organic" in [t.lower() for t in it["tags"]] for it in by_tag.json()["items"])

    org_local = rest.get("/api/products?organic=true&local=true&in_stock=true&max_moq=1")
    assert org_local.status == 200
    for it in org_local.json()["items"]:
        assert it["is_organic"] is True
        assert it["is_local"] is True
        assert it["moq"] <= 1
        assert it["stock_qty"] >= it["moq"]

    price_bounded = rest.get("/api/products?min_price_cents=4000&max_price_cents=10000")
    assert price_bounded.status == 200
    for it in price_bounded.json()["items"]:
        assert 4000 <= it["base_price_cents"] <= 10000

    # Sort allowlist
    for sort_key in ("featured", "price_asc", "price_desc", "rating", "distance", "newest"):
        sr = rest.get(f"/api/products?sort={sort_key}&page_size=50")
        assert sr.status == 200, f"Sort {sort_key} failed"
        items = sr.json()["items"]
        if sort_key == "price_asc":
            prices = [it["base_price_cents"] for it in items]
            assert prices == sorted(prices)
        elif sort_key == "price_desc":
            prices = [it["base_price_cents"] for it in items]
            assert prices == sorted(prices, reverse=True)
        elif sort_key == "distance":
            dists = [it["distance_miles"] for it in items]
            assert dists == sorted(dists)
        elif sort_key == "rating":
            ratings = [it["supplier_rating"] for it in items]
            assert ratings == sorted(ratings, reverse=True)

    # SQLi-like search string safely parameterized
    sqli = urllib.parse.quote("' OR 1=1; DROP TABLE products; --")
    sqli_resp = rest.get(f"/api/products?q={sqli}")
    assert sqli_resp.status == 200
    assert sqli_resp.json()["total"] == 0
    assert rest.get("/api/products").json()["total"] == 32


def test_negative_and_boundary_inputs(client: ApiClient, logged_in_clients: dict[str, ApiClient]) -> None:
    sup = logged_in_clients["sup_valley"]

    # Invalid sort, pagination bounds
    assert client.get("/api/products?sort=DROP_TABLE").status == 422
    assert client.get("/api/products?page=0").status == 422
    assert client.get("/api/products?page_size=1000").status == 422

    # Invalid product IDs
    assert client.get("/api/products/999999").status == 404
    assert client.get("/api/products/abc").status == 422

    # Malformed JSON
    bad_json = sup.post(
        "/api/suppliers/me/products",
        raw_body=b"{not valid json",
        content_type="application/json",
    )
    assert bad_json.status == 422

    # Negative price / zero price / negative stock
    assert sup.post(
        "/api/suppliers/me/products",
        {
            "category_id": 1,
            "sku": f"NEG-{time.time_ns()}",
            "name": "Negative Price",
            "unit": "case",
            "base_price_cents": -500,
            "stock_qty": 10,
        },
    ).status == 422
    assert sup.post(
        "/api/suppliers/me/products",
        {
            "category_id": 1,
            "sku": f"NSTK-{time.time_ns()}",
            "name": "Negative Stock",
            "unit": "case",
            "base_price_cents": 500,
            "stock_qty": -1,
        },
    ).status == 422

    # Duplicate SKU -> 409
    sku = f"DUP-SKU-{time.time_ns()}"
    cat_id = client.get("/api/categories").json()["items"][0]["id"]
    first = sup.post(
        "/api/suppliers/me/products",
        {
            "category_id": cat_id,
            "sku": sku,
            "name": "Original Item",
            "unit": "case",
            "base_price_cents": 2500,
            "stock_qty": 15,
            "price_tiers": [{"min_qty": 5, "unit_price_cents": 2200}],
        },
    )
    assert first.status == 201
    second = sup.post(
        "/api/suppliers/me/products",
        {
            "category_id": cat_id,
            "sku": sku,
            "name": "Duplicate SKU Item",
            "unit": "case",
            "base_price_cents": 2600,
            "stock_qty": 5,
        },
    )
    assert second.status == 409
    assert second.json()["error"]["code"] == "SKU_EXISTS"

    # Negative cart qty
    rest = logged_in_clients["rest_solstice"]
    assert rest.post("/api/cart/items", {"product_id": first.json()["id"], "qty": -3}).status == 422
    assert rest.post("/api/cart/items", {"product_id": first.json()["id"], "qty": 0}).status == 422

    # Oversized product name
    assert sup.post(
        "/api/suppliers/me/products",
        {
            "category_id": cat_id,
            "sku": f"HUGE-{time.time_ns()}",
            "name": "X" * 5000,
            "unit": "case",
            "base_price_cents": 1000,
        },
    ).status == 422


def test_supplier_product_delete_behavior(server: LiveServer, logged_in_clients: dict[str, ApiClient]) -> None:
    """Verify delete semantics for unreferenced vs order-referenced supplier products."""
    sup = logged_in_clients["sup_valley"]
    cat_id = sup.get("/api/categories").json()["items"][0]["id"]

    # 1. Create a brand new unreferenced product and delete it
    created = sup.post(
        "/api/suppliers/me/products",
        {
            "category_id": cat_id,
            "sku": f"DEL-UNREF-{time.time_ns()}",
            "name": "Unreferenced Temp Greens",
            "unit": "case",
            "base_price_cents": 1800,
            "stock_qty": 10,
        },
    )
    assert created.status == 201
    unref_id = created.json()["id"]

    del_resp = sup.delete(f"/api/suppliers/me/products/{unref_id}")
    assert del_resp.status == 200
    assert del_resp.json()["deleted"] is True

    # Confirm public cannot view deactivated/deleted product
    anon_get = server.new_client().get(f"/api/products/{unref_id}")
    assert anon_get.status == 404

    # 2. Check DB row for unreferenced product:
    # NOTE: Contract specification expects hard delete when unreferenced, soft deactivate when referenced.
    # Let's check actual behavior honestly.
    conn = server.connect_db()
    try:
        unref_row = conn.execute("SELECT id, is_active FROM products WHERE id = ?;", (unref_id,)).fetchone()
    finally:
        conn.close()

    # Check referenced product (referenced by seeded order_items)
    conn = server.connect_db()
    try:
        ref_row = conn.execute(
            """
            SELECT p.id, p.supplier_id
            FROM order_items oi
            JOIN products p ON p.id = oi.product_id
            JOIN suppliers s ON s.id = p.supplier_id
            JOIN users u ON u.id = s.user_id
            WHERE u.email = 'sales@valleycrest.local'
            LIMIT 1;
            """
        ).fetchone()
    finally:
        conn.close()
    assert ref_row is not None
    ref_id = ref_row["id"]
    # Don't permanently break seeded catalog — restore is_active after asserting soft delete
    del_ref = sup.delete(f"/api/suppliers/me/products/{ref_id}")
    assert del_ref.status == 200
    assert del_ref.json()["is_active"] is False
    assert sup.patch(f"/api/suppliers/me/products/{ref_id}", {"is_active": True}).status == 200

    # Report mismatch clearly if unreferenced product was soft-deleted instead of hard-deleted
    assert unref_row is None, (
        "Expected unreferenced product to be HARD deleted from `products` table, "
        f"but row still exists with is_active={unref_row['is_active']} (backend always soft-deactivates)."
    )


def test_supplier_storefront_and_unverified_filtering(client: ApiClient, logged_in_clients: dict[str, ApiClient]) -> None:
    sups = client.get("/api/suppliers?verified_only=true")
    assert sups.status == 200
    assert all(s["verification_status"] == "verified" for s in sups.json()["items"])
    verified_count = sups.json()["total"]

    all_sups = client.get("/api/suppliers?verified_only=false")
    assert all_sups.status == 200
    assert all_sups.json()["total"] > verified_count

    first_id = sups.json()["items"][0]["id"]
    sf = logged_in_clients["rest_solstice"].get(f"/api/suppliers/{first_id}")
    assert sf.status == 200
    sf_data = sf.json()
    assert sf_data["supplier"]["id"] == first_id
    assert sf_data["supplier"]["distance_miles"] is not None
    assert len(sf_data["products"]) > 0
    assert isinstance(sf_data["reviews"], list)

    assert client.get("/api/suppliers/999999").status == 404
