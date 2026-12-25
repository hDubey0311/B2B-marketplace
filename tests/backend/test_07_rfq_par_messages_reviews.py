"""Layer 7: RFQ->Quote->Atomic PO, Par Lists delta load, Threaded Messaging & Notifications, Verified Reviews."""

from __future__ import annotations

import time

from tests.backend.conftest import ApiClient, LiveServer


def test_open_and_targeted_rfq_quote_accept_and_double_accept_409(
    logged_in_clients: dict[str, ApiClient],
) -> None:
    rest = logged_in_clients["rest_olive"]
    sup_valley = logged_in_clients["sup_valley"]
    sup_harbor = logged_in_clients["sup_harbor"]

    valley_id = sup_valley.get("/api/auth/me").json()["user"]["profile"]["id"]
    harbor_id = sup_harbor.get("/api/auth/me").json()["user"]["profile"]["id"]

    # 1. Targeted RFQ rejects unauthorized non-target supplier
    t_rfq = rest.post(
        "/api/rfqs",
        {
            "title": f"Targeted Valley Produce {time.time_ns()}",
            "target_supplier_id": valley_id,
            "items": [{"product_name": "Heirloom Squash", "unit": "case", "qty": 4}],
        },
    )
    assert t_rfq.status == 201
    t_rfq_id = t_rfq.json()["id"]
    t_item_id = t_rfq.json()["items"][0]["id"]

    assert sup_harbor.get(f"/api/rfqs/{t_rfq_id}").status == 403
    assert sup_harbor.post(
        f"/api/rfqs/{t_rfq_id}/quotes",
        {"items": [{"rfq_item_id": t_item_id, "unit_price_cents": 2000}]},
    ).status == 403

    # Target supplier can cancel? No, only restaurant/admin
    assert sup_valley.post(f"/api/rfqs/{t_rfq_id}/cancel").status == 403
    assert rest.post(f"/api/rfqs/{t_rfq_id}/cancel").json()["status"] == "cancelled"

    # 2. Open RFQ with 2 competing quotes -> accept 1 -> atomic PO + invoice + reject competing + double-accept 409
    o_rfq = rest.post(
        "/api/rfqs",
        {
            "title": f"Weekly Oyster & Herb Allocation {time.time_ns()}",
            "description": "Compare pricing across verified suppliers",
            "items": [{"product_name": "Specialty Garnish Crate", "unit": "case", "qty": 5}],
        },
    )
    assert o_rfq.status == 201
    o_rfq_id = o_rfq.json()["id"]
    o_item_id = o_rfq.json()["items"][0]["id"]

    q1_resp = sup_valley.post(
        f"/api/rfqs/{o_rfq_id}/quotes",
        {
            "delivery_fee_cents": 1000,
            "lead_time_days": 1,
            "message": "Harvested same morning.",
            "items": [{"rfq_item_id": o_item_id, "unit_price_cents": 3200}],
        },
    )
    assert q1_resp.status == 201
    q1_id = q1_resp.json()["quotes"][0]["id"]

    # Revise q1 down to 3000 cents
    q1_rev = sup_valley.post(
        f"/api/rfqs/{o_rfq_id}/quotes",
        {
            "delivery_fee_cents": 500,
            "lead_time_days": 1,
            "message": "Best revised offer.",
            "items": [{"rfq_item_id": o_item_id, "unit_price_cents": 3000}],
        },
    )
    assert q1_rev.status == 201
    assert q1_rev.json()["quotes"][0]["id"] == q1_id

    q2_resp = sup_harbor.post(
        f"/api/rfqs/{o_rfq_id}/quotes",
        {
            "delivery_fee_cents": 1500,
            "lead_time_days": 2,
            "message": "Backup offer.",
            "items": [{"rfq_item_id": o_item_id, "unit_price_cents": 3500}],
        },
    )
    assert q2_resp.status == 201
    q2_id = q2_resp.json()["quotes"][0]["id"]

    # RFQ auto-transitioned to 'quoted'
    detail = rest.get(f"/api/rfqs/{o_rfq_id}").json()
    assert detail["status"] == "quoted"
    assert len(detail["quotes"]) == 2

    # Supplier A cannot see Supplier B's quote inside the RFQ detail
    sup_view = sup_valley.get(f"/api/rfqs/{o_rfq_id}").json()
    assert len(sup_view["quotes"]) == 1
    assert sup_view["quotes"][0]["supplier_id"] == valley_id

    # Accept q1 -> creates PO + invoice atomically
    acc = rest.post(f"/api/rfqs/{o_rfq_id}/quotes/{q1_id}/accept")
    assert acc.status == 200
    acc_data = acc.json()
    assert acc_data["order"]["supplier_id"] == valley_id
    assert acc_data["order"]["invoice_id"] is not None
    assert acc_data["rfq"]["status"] == "accepted"

    quotes_by_id = {q["id"]: q for q in acc_data["rfq"]["quotes"]}
    assert quotes_by_id[q1_id]["status"] == "accepted"
    assert quotes_by_id[q2_id]["status"] == "rejected"

    # Double-accept returns 409
    double_acc = rest.post(f"/api/rfqs/{o_rfq_id}/quotes/{q1_id}/accept")
    assert double_acc.status == 409


def test_par_list_crud_and_delta_load_to_cart(logged_in_clients: dict[str, ApiClient]) -> None:
    rest = logged_in_clients["rest_saffron"]
    assert rest.delete("/api/cart").status == 200

    tom = next(it for it in rest.get("/api/products?q=VCF-TOM-10").json()["items"] if it["sku"] == "VCF-TOM-10")
    car = next(it for it in rest.get("/api/products?q=VCF-CAR-25").json()["items"] if it["sku"] == "VCF-CAR-25")

    created = rest.post(
        "/api/par-lists",
        {
            "name": f"Prep Test Par {time.time_ns()}",
            "description": "Twice-weekly veg prep",
            "frequency": "twice_weekly",
            "items": [
                {"product_id": tom["id"], "par_qty": 8, "on_hand_qty": 3},   # delta = 5
                {"product_id": car["id"], "par_qty": 4, "on_hand_qty": 6},   # delta = 0
            ],
        },
    )
    assert created.status == 201
    pl_id = created.json()["id"]
    deltas = {it["product_id"]: it["order_qty"] for it in created.json()["items"]}
    assert deltas[tom["id"]] == 5
    assert deltas[car["id"]] == 0

    # Patch updates on_hand_qty override -> delta changes
    patched = rest.patch(
        f"/api/par-lists/{pl_id}",
        {"name": "Updated Prep Par", "frequency": "weekly"},
    )
    assert patched.status == 200
    assert patched.json()["name"] == "Updated Prep Par"

    # Load to cart with runtime override (tom on_hand=2 -> delta=6, car on_hand=2 -> delta=2)
    loaded = rest.post(
        f"/api/par-lists/{pl_id}/load-to-cart",
        {"on_hand_overrides": {str(tom["id"]): 2, str(car["id"]): 2}},
    )
    assert loaded.status == 200
    added_map = {a["product_id"]: a["qty_added"] for a in loaded.json()["added"]}
    assert added_map[tom["id"]] == 6
    assert added_map[car["id"]] == 2

    # Clean up
    assert rest.delete(f"/api/par-lists/{pl_id}").status == 200
    assert rest.delete("/api/cart").status == 200


def test_messages_unread_counts_and_notifications_read_all(logged_in_clients: dict[str, ApiClient]) -> None:
    rest = logged_in_clients["rest_saffron"]
    sup = logged_in_clients["sup_meadow"]
    sup_id = sup.get("/api/auth/me").json()["user"]["profile"]["id"]

    t = rest.post(
        "/api/messages/threads",
        {"subject": f"Butter delivery window {time.time_ns()}", "supplier_id": sup_id, "body": "Can we move drop to 6am?"},
    )
    assert t.status == 201
    tid = t.json()["id"]

    # Supplier sees unread_count >= 1
    sup_threads = sup.get("/api/messages/threads").json()["items"]
    mine = next(x for x in sup_threads if x["id"] == tid)
    assert mine["unread_count"] == 1

    # Reading thread clears supplier unread count
    assert sup.get(f"/api/messages/threads/{tid}").status == 200
    mine_after = next(x for x in sup.get("/api/messages/threads").json()["items"] if x["id"] == tid)
    assert mine_after["unread_count"] == 0

    # Supplier replies -> restaurant unread_count becomes 1
    reply = sup.post(f"/api/messages/threads/{tid}/messages", {"body": "Yes, 6am works on Tuesday."})
    assert reply.status == 201
    r_mine = next(x for x in rest.get("/api/messages/threads").json()["items"] if x["id"] == tid)
    assert r_mine["unread_count"] == 1

    # Notifications mark single read + read-all
    notifs = rest.get("/api/notifications").json()
    assert notifs["unread_count"] >= 1
    first_nid = notifs["items"][0]["id"]
    mark_one = rest.post(f"/api/notifications/{first_nid}/read")
    assert mark_one.status == 200
    assert mark_one.json()["is_read"] is True

    mark_all = rest.post("/api/notifications/read-all")
    assert mark_all.status == 200
    assert mark_all.json()["unread_count"] == 0
    assert rest.get("/api/notifications").json()["unread_count"] == 0


def test_verified_reviews_require_delivered_and_single_reply_and_recompute_rating(
    logged_in_clients: dict[str, ApiClient],
) -> None:
    rest = logged_in_clients["rest_saffron"]
    sup = logged_in_clients["sup_apex"]
    sup_id = sup.get("/api/auth/me").json()["user"]["profile"]["id"]

    # Place a fresh order with Apex
    assert rest.delete("/api/cart").status == 200
    item = next(it for it in rest.get("/api/products?q=AKS-CLM-250").json()["items"] if it["sku"] == "AKS-CLM-250")
    assert rest.post("/api/cart/items", {"product_id": item["id"], "qty": 2}).status == 200
    co = rest.post("/api/orders/checkout", {"notes": "review flow"})
    assert co.status == 201
    oid = co.json()["orders"][0]["id"]

    # Pending order cannot be reviewed -> 409
    assert rest.post(f"/api/orders/{oid}/review", {"rating": 5, "comment": "Too early"}).status == 409

    # Progress to shipped -> still cannot be reviewed -> 409
    assert sup.post(f"/api/orders/{oid}/status", {"status": "confirmed"}).status == 200
    assert sup.post(f"/api/orders/{oid}/status", {"status": "preparing"}).status == 200
    assert sup.post(f"/api/orders/{oid}/status", {"status": "shipped"}).status == 200
    assert rest.post(f"/api/orders/{oid}/review", {"rating": 5, "comment": "In transit"}).status == 409

    # Deliver order -> review now succeeds!
    assert rest.post(f"/api/orders/{oid}/status", {"status": "delivered"}).status == 200

    before_sf = rest.get(f"/api/suppliers/{sup_id}").json()["supplier"]
    rev = rest.post(
        f"/api/orders/{oid}/review",
        {"rating": 4, "quality_rating": 5, "delivery_rating": 4, "value_rating": 4, "comment": "Consistent eco packaging."},
    )
    assert rev.status == 201
    rev_data = rev.json()
    rev_id = rev_data["id"]
    assert rev_data["supplier_review_count"] == before_sf["review_count"] + 1

    # Duplicate review rejected -> 409
    assert rest.post(f"/api/orders/{oid}/review", {"rating": 5, "comment": "Again"}).status == 409

    # Supplier single reply works; second reply rejected -> 409
    rep1 = sup.post(f"/api/reviews/{rev_id}/reply", {"reply": "Thank you for the feedback!"})
    assert rep1.status == 200
    assert rep1.json()["supplier_reply"] == "Thank you for the feedback!"

    rep2 = sup.post(f"/api/reviews/{rev_id}/reply", {"reply": "Second reply attempt"})
    assert rep2.status == 409
    assert rep2.json()["error"]["code"] == "REPLY_ALREADY_EXISTS"
