"""Layer 3: Cross-tenant IDOR isolation across orders, invoices, RFQs, par lists, products, reviews, messages, notifications."""

from __future__ import annotations

import time

from tests.backend.conftest import ApiClient, LiveServer


def test_restaurant_cross_tenant_isolation(server: LiveServer, logged_in_clients: dict[str, ApiClient]) -> None:
    rest_a = logged_in_clients["rest_solstice"]
    rest_b = logged_in_clients["rest_olive"]
    admin = logged_in_clients["admin"]

    # Find an order belonging to rest_a and ensure rest_b cannot read/status/reorder/review it
    a_orders = rest_a.get("/api/orders").json()["items"]
    assert a_orders, "Expected seeded orders for Solstice Kitchen"
    a_order_id = a_orders[0]["id"]

    assert rest_b.get(f"/api/orders/{a_order_id}").status == 403
    assert rest_b.post(f"/api/orders/{a_order_id}/status", {"status": "cancelled"}).status == 403
    assert rest_b.post(f"/api/orders/{a_order_id}/reorder").status == 403
    assert rest_b.post(f"/api/orders/{a_order_id}/review", {"rating": 5, "comment": "spoof"}).status == 403

    # Invoice isolation
    a_invoices = rest_a.get("/api/invoices").json()["items"]
    assert a_invoices
    a_inv_id = a_invoices[0]["id"]
    assert rest_b.get(f"/api/invoices/{a_inv_id}").status == 403
    assert rest_b.post(f"/api/invoices/{a_inv_id}/pay-intent").status == 403
    assert rest_b.post(f"/api/invoices/{a_inv_id}/sandbox-confirm").status == 403
    assert rest_b.get(f"/api/invoices/{a_inv_id}/download?format=html").status == 403
    assert rest_b.get(f"/api/invoices/{a_inv_id}/download?format=csv").status == 403

    # RFQ isolation
    a_rfq = rest_a.post(
        "/api/rfqs",
        {
            "title": f"IDOR Private RFQ {time.time_ns()}",
            "items": [{"product_name": "Wild Truffles", "unit": "lb", "qty": 2}],
        },
    )
    assert a_rfq.status == 201
    rfq_id = a_rfq.json()["id"]
    assert rest_b.get(f"/api/rfqs/{rfq_id}").status == 403
    assert rest_b.post(f"/api/rfqs/{rfq_id}/cancel").status == 403

    # Par list isolation
    a_par = rest_a.post(
        "/api/par-lists",
        {"name": f"IDOR Par {time.time_ns()}", "frequency": "weekly", "items": []},
    )
    assert a_par.status == 201
    par_id = a_par.json()["id"]
    assert rest_b.patch(f"/api/par-lists/{par_id}", {"name": "Hacked"}).status == 403
    assert rest_b.delete(f"/api/par-lists/{par_id}").status == 403
    assert rest_b.post(f"/api/par-lists/{par_id}/load-to-cart", {}).status == 403

    # Message thread isolation (rest_a + sup_valley)
    sup_valley_id = logged_in_clients["sup_valley"].get("/api/auth/me").json()["user"]["profile"]["id"]
    t_resp = rest_a.post(
        "/api/messages/threads",
        {"subject": "Private pricing check", "supplier_id": sup_valley_id, "body": "Keep confidential."},
    )
    assert t_resp.status == 201
    tid = t_resp.json()["id"]
    assert rest_b.get(f"/api/messages/threads/{tid}").status == 403
    assert rest_b.post(f"/api/messages/threads/{tid}/messages", {"body": "Intruder"}).status == 403

    # Notification isolation
    a_notifs = rest_a.get("/api/notifications").json()["items"]
    assert a_notifs
    assert rest_b.post(f"/api/notifications/{a_notifs[0]['id']}/read").status == 403

    # Admin can inspect across tenants
    assert admin.get(f"/api/orders/{a_order_id}").status == 200
    assert admin.get(f"/api/invoices/{a_inv_id}").status == 200
    assert admin.get(f"/api/messages/threads/{tid}").status == 200


def test_supplier_cross_tenant_isolation(logged_in_clients: dict[str, ApiClient]) -> None:
    sup_a = logged_in_clients["sup_valley"]
    sup_b = logged_in_clients["sup_harbor"]

    # Product isolation
    a_products = sup_a.get("/api/suppliers/me/products").json()["items"]
    assert a_products
    a_prod_id = a_products[0]["id"]
    assert sup_b.patch(f"/api/suppliers/me/products/{a_prod_id}", {"base_price_cents": 100}).status == 403
    assert sup_b.delete(f"/api/suppliers/me/products/{a_prod_id}").status == 403

    # Order isolation
    a_orders = sup_a.get("/api/orders").json()["items"]
    assert a_orders
    a_order_id = a_orders[0]["id"]
    assert sup_b.get(f"/api/orders/{a_order_id}").status == 403
    assert sup_b.post(f"/api/orders/{a_order_id}/status", {"status": "confirmed"}).status == 403

    # Invoice isolation
    a_invoices = sup_a.get("/api/invoices").json()["items"]
    assert a_invoices
    assert sup_b.get(f"/api/invoices/{a_invoices[0]['id']}").status == 403

    # Message thread isolation
    rest_solstice = logged_in_clients["rest_solstice"]
    sup_a_id = sup_a.get("/api/auth/me").json()["user"]["profile"]["id"]
    t_resp = rest_solstice.post(
        "/api/messages/threads",
        {"subject": "Supplier A private thread", "supplier_id": sup_a_id, "body": "Only A and Solstice."},
    )
    assert t_resp.status == 201
    tid = t_resp.json()["id"]
    assert sup_b.get(f"/api/messages/threads/{tid}").status == 403
    assert sup_b.post(f"/api/messages/threads/{tid}/messages", {"body": "Snooping"}).status == 403

    # Review reply isolation
    all_reviews = logged_in_clients["admin"].get("/api/admin/reviews").json()["items"]
    a_review = next((r for r in all_reviews if r["supplier_id"] == sup_a_id), None)
    assert a_review is not None, "Expected seeded review for Valley Crest Farms"
    assert sup_b.post(f"/api/reviews/{a_review['id']}/reply", {"reply": "Wrong supplier"}).status == 403
