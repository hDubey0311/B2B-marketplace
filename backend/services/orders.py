"""Purchase order creation, atomic multi-supplier checkout, lifecycle state machine, and reorder."""

from __future__ import annotations

import hashlib
import json
import secrets
import sqlite3
from datetime import UTC, datetime, timedelta
from typing import Any

from backend.db import require_lastrowid, utc_now_iso
from backend.errors import AppError
from backend.security import AuthUser
from backend.services.notifications import create_notification, safe_send_email
from backend.services.pricing import (
    compute_delivery_fee,
    compute_line_totals,
    resolve_unit_price,
)

# Strict allowlist: current_status -> {next_status: allowed_roles}
PO_TRANSITIONS: dict[str, dict[str, frozenset[str]]] = {
    "pending": {
        "confirmed": frozenset({"supplier", "admin"}),
        "cancelled": frozenset({"restaurant", "supplier", "admin"}),
    },
    "confirmed": {
        "preparing": frozenset({"supplier", "admin"}),
        "cancelled": frozenset({"supplier", "admin"}),
    },
    "preparing": {
        "shipped": frozenset({"supplier", "admin"}),
    },
    "shipped": {
        "delivered": frozenset({"supplier", "restaurant", "admin"}),
    },
    "delivered": {},
    "cancelled": {},
}


def generate_doc_number(prefix: str) -> str:
    stamp = datetime.now(UTC).strftime("%Y%m%d")
    token = secrets.token_hex(3).upper()
    return f"{prefix}-{stamp}-{token}"


def build_cart_summary(conn: sqlite3.Connection, restaurant_id: int) -> dict[str, Any]:
    """Load restaurant cart grouped by supplier with live server-computed tiered pricing."""
    rows = conn.execute(
        """
        SELECT
            ci.id AS cart_item_id,
            ci.product_id,
            ci.qty,
            ci.note,
            ci.updated_at,
            p.supplier_id,
            p.sku,
            p.name AS product_name,
            p.unit,
            p.pack_size,
            p.base_price_cents,
            p.tax_rate_bps,
            p.moq,
            p.stock_qty,
            p.is_active,
            p.lead_time_days,
            p.image_url,
            s.business_name AS supplier_name,
            s.slug AS supplier_slug,
            s.min_order_cents,
            s.delivery_fee_cents,
            s.free_delivery_threshold_cents,
            s.verification_status AS supplier_verification_status
        FROM cart_items ci
        JOIN products p ON p.id = ci.product_id
        JOIN suppliers s ON s.id = p.supplier_id
        WHERE ci.restaurant_id = ?
        ORDER BY s.business_name ASC, p.name ASC;
        """,
        (restaurant_id,),
    ).fetchall()

    product_ids = [int(r["product_id"]) for r in rows]
    tiers_by_product: dict[int, list[dict[str, int]]] = {}
    if product_ids:
        placeholders = ",".join("?" for _ in product_ids)
        tier_rows = conn.execute(
            f"""
            SELECT product_id, min_qty, unit_price_cents
            FROM price_tiers
            WHERE product_id IN ({placeholders})
            ORDER BY min_qty ASC;
            """,
            product_ids,
        ).fetchall()
        for tr in tier_rows:
            tiers_by_product.setdefault(int(tr["product_id"]), []).append(
                {
                    "min_qty": int(tr["min_qty"]),
                    "unit_price_cents": int(tr["unit_price_cents"]),
                }
            )

    groups_map: dict[int, dict[str, Any]] = {}
    total_items = 0
    grand_subtotal = 0
    grand_tax = 0
    grand_delivery = 0
    blocking_issues: list[str] = []

    for r in rows:
        pid = int(r["product_id"])
        sid = int(r["supplier_id"])
        qty = int(r["qty"])
        tiers = tiers_by_product.get(pid, [])
        unit_price_cents, tier_applied = resolve_unit_price(int(r["base_price_cents"]), tiers, qty)
        line = compute_line_totals(unit_price_cents, qty, int(r["tax_rate_bps"]))

        item_issues: list[str] = []
        if not r["is_active"]:
            item_issues.append(f"{r['product_name']} is no longer active.")
        if r["supplier_verification_status"] != "verified":
            item_issues.append(f"{r['supplier_name']} is not currently verified for ordering.")
        if qty < int(r["moq"]):
            item_issues.append(f"{r['product_name']} requires minimum order qty of {r['moq']}.")
        if qty > int(r["stock_qty"]):
            item_issues.append(
                f"{r['product_name']} only has {r['stock_qty']} {r['unit']} in stock."
            )

        next_tier = None
        for t in tiers:
            if t["min_qty"] > qty:
                next_tier = t
                break

        if sid not in groups_map:
            groups_map[sid] = {
                "supplier_id": sid,
                "supplier_name": r["supplier_name"],
                "supplier_slug": r["supplier_slug"],
                "min_order_cents": int(r["min_order_cents"]),
                "delivery_fee_cents": int(r["delivery_fee_cents"]),
                "free_delivery_threshold_cents": (
                    int(r["free_delivery_threshold_cents"])
                    if r["free_delivery_threshold_cents"] is not None
                    else None
                ),
                "subtotal_cents": 0,
                "tax_cents": 0,
                "applied_delivery_fee_cents": 0,
                "total_cents": 0,
                "meets_min_order": True,
                "amount_to_min_order_cents": 0,
                "amount_to_free_delivery_cents": None,
                "items": [],
            }

        grp = groups_map[sid]
        grp["subtotal_cents"] += line["line_subtotal_cents"]
        grp["tax_cents"] += line["tax_cents"]
        grp["items"].append(
            {
                "cart_item_id": int(r["cart_item_id"]),
                "product_id": pid,
                "sku": r["sku"],
                "product_name": r["product_name"],
                "unit": r["unit"],
                "pack_size": r["pack_size"],
                "qty": qty,
                "moq": int(r["moq"]),
                "stock_qty": int(r["stock_qty"]),
                "is_active": bool(r["is_active"]),
                "lead_time_days": int(r["lead_time_days"]),
                "image_url": r["image_url"],
                "base_price_cents": int(r["base_price_cents"]),
                "unit_price_cents": unit_price_cents,
                "tier_min_qty_applied": tier_applied,
                "next_tier": next_tier,
                "price_tiers": tiers,
                "tax_rate_bps": int(r["tax_rate_bps"]),
                "line_subtotal_cents": line["line_subtotal_cents"],
                "tax_cents": line["tax_cents"],
                "line_total_cents": line["line_total_cents"],
                "note": r["note"],
                "issues": item_issues,
            }
        )
        blocking_issues.extend(item_issues)
        total_items += qty

    groups: list[dict[str, Any]] = []
    for grp in groups_map.values():
        subtotal = grp["subtotal_cents"]
        min_order = grp["min_order_cents"]
        grp["meets_min_order"] = subtotal >= min_order
        grp["amount_to_min_order_cents"] = max(0, min_order - subtotal)
        if not grp["meets_min_order"]:
            blocking_issues.append(
                f"{grp['supplier_name']} minimum order not met."
            )
        fee = compute_delivery_fee(
            subtotal,
            grp["delivery_fee_cents"],
            grp["free_delivery_threshold_cents"],
        )
        grp["applied_delivery_fee_cents"] = fee
        threshold = grp["free_delivery_threshold_cents"]
        grp["amount_to_free_delivery_cents"] = (
            max(0, threshold - subtotal) if threshold is not None else None
        )
        grp["total_cents"] = subtotal + grp["tax_cents"] + fee
        grand_subtotal += subtotal
        grand_tax += grp["tax_cents"]
        grand_delivery += fee
        groups.append(grp)

    return {
        "supplier_groups": groups,
        "item_count": total_items,
        "line_count": len(rows),
        "subtotal_cents": grand_subtotal,
        "tax_cents": grand_tax,
        "delivery_fee_cents": grand_delivery,
        "total_cents": grand_subtotal + grand_tax + grand_delivery,
        "can_checkout": len(rows) > 0 and len(blocking_issues) == 0,
        "blocking_issues": blocking_issues,
    }


def _hash_payload(payload: dict[str, Any]) -> str:
    canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def checkout_cart(
    conn: sqlite3.Connection,
    integrations: Any,
    user: AuthUser,
    restaurant: sqlite3.Row,
    payload: dict[str, Any],
    idempotency_key: str | None = None,
) -> tuple[int, dict[str, Any], bool]:
    """Atomically split restaurant cart into per-supplier POs + invoices inside caller's write tx.

    Returns (http_status, response_body, was_replayed).
    """
    restaurant_id = int(restaurant["id"])
    endpoint = "POST:/api/orders/checkout"
    req_hash = _hash_payload(payload)

    if idempotency_key:
        idem_key = idempotency_key.strip()[:128]
        existing = conn.execute(
            """
            SELECT request_hash, response_status, response_json
            FROM idempotency_keys
            WHERE user_id = ? AND endpoint = ? AND idempotency_key = ?;
            """,
            (user.id, endpoint, idem_key),
        ).fetchone()
        if existing:
            if existing["request_hash"] != req_hash:
                raise AppError(
                    409,
                    "IDEMPOTENCY_KEY_CONFLICT",
                    "Idempotency-Key was already used with a different checkout payload.",
                )
            return int(existing["response_status"]), json.loads(existing["response_json"]), True
    else:
        idem_key = None

    cart = build_cart_summary(conn, restaurant_id)
    if cart["line_count"] == 0:
        raise AppError(400, "CART_EMPTY", "Your cart is empty.")
    if not cart["can_checkout"]:
        raise AppError(
            409,
            "CART_VALIDATION_FAILED",
            "Resolve cart issues before checking out.",
            {"issues": cart["blocking_issues"]},
        )

    now = utc_now_iso()
    due_date = (datetime.now(UTC) + timedelta(days=14)).strftime("%Y-%m-%d")
    delivery_address = (
        payload.get("delivery_address")
        or ", ".join(
            part
            for part in (
                restaurant["address_line"],
                restaurant["city"],
                restaurant["state"],
                restaurant["postal_code"],
            )
            if part
        )
    )
    supplier_notes = payload.get("supplier_notes") or {}
    created_orders: list[dict[str, Any]] = []
    email_jobs: list[tuple[str, str, str, str]] = []

    for grp in cart["supplier_groups"]:
        supplier_id = int(grp["supplier_id"])
        supplier_row = conn.execute(
            """
            SELECT s.id, s.user_id, s.business_name, u.email
            FROM suppliers s
            JOIN users u ON u.id = s.user_id
            WHERE s.id = ?;
            """,
            (supplier_id,),
        ).fetchone()
        if not supplier_row:
            raise AppError(404, "SUPPLIER_NOT_FOUND", f"Supplier {supplier_id} not found.")

        # Atomic conditional stock decrement for every item in this supplier's PO
        for item in grp["items"]:
            cur = conn.execute(
                """
                UPDATE products
                SET stock_qty = stock_qty - ?, updated_at = ?
                WHERE id = ? AND stock_qty >= ? AND is_active = 1;
                """,
                (int(item["qty"]), now, int(item["product_id"]), int(item["qty"])),
            )
            if cur.rowcount != 1:
                raise AppError(
                    409,
                    "INSUFFICIENT_STOCK",
                    f"Insufficient stock for {item['product_name']}.",
                    {"product_id": item["product_id"], "requested_qty": item["qty"]},
                )

        po_number = generate_doc_number("PO")
        po_notes = supplier_notes.get(str(supplier_id)) or payload.get("notes") or ""
        cur_po = conn.execute(
            """
            INSERT INTO purchase_orders (
                po_number, restaurant_id, supplier_id, status, currency,
                subtotal_cents, tax_cents, delivery_fee_cents, total_cents,
                requested_delivery_date, delivery_address, notes,
                supplier_snapshot_name, restaurant_snapshot_name,
                created_at, updated_at
            ) VALUES (?, ?, ?, 'pending', 'USD', ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?);
            """,
            (
                po_number,
                restaurant_id,
                supplier_id,
                int(grp["subtotal_cents"]),
                int(grp["tax_cents"]),
                int(grp["applied_delivery_fee_cents"]),
                int(grp["total_cents"]),
                payload.get("requested_delivery_date"),
                delivery_address[:300],
                po_notes[:1000],
                supplier_row["business_name"],
                restaurant["business_name"],
                now,
                now,
            ),
        )
        order_id = require_lastrowid(cur_po.lastrowid)

        for item in grp["items"]:
            conn.execute(
                """
                INSERT INTO order_items (
                    order_id, product_id, sku_snapshot, name_snapshot, unit_snapshot,
                    qty, unit_price_cents, tier_min_qty_applied,
                    tax_rate_bps, tax_cents, line_subtotal_cents, line_total_cents
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?);
                """,
                (
                    order_id,
                    int(item["product_id"]),
                    item["sku"],
                    item["product_name"],
                    item["unit"],
                    int(item["qty"]),
                    int(item["unit_price_cents"]),
                    item["tier_min_qty_applied"],
                    int(item["tax_rate_bps"]),
                    int(item["tax_cents"]),
                    int(item["line_subtotal_cents"]),
                    int(item["line_total_cents"]),
                ),
            )

        conn.execute(
            """
            INSERT INTO order_events (
                order_id, actor_user_id, actor_role, from_status, to_status, note, created_at
            ) VALUES (?, ?, ?, NULL, 'pending', ?, ?);
            """,
            (order_id, user.id, user.role, "Purchase order submitted via multi-supplier checkout.", now),
        )

        inv_number = generate_doc_number("INV")
        cur_inv = conn.execute(
            """
            INSERT INTO invoices (
                invoice_number, order_id, restaurant_id, supplier_id,
                status, currency, subtotal_cents, tax_cents, delivery_fee_cents, total_cents,
                payment_provider, due_date, created_at, updated_at
            ) VALUES (?, ?, ?, ?, 'unpaid', 'USD', ?, ?, ?, ?, 'sandbox', ?, ?, ?);
            """,
            (
                inv_number,
                order_id,
                restaurant_id,
                supplier_id,
                int(grp["subtotal_cents"]),
                int(grp["tax_cents"]),
                int(grp["applied_delivery_fee_cents"]),
                int(grp["total_cents"]),
                due_date,
                now,
                now,
            ),
        )
        invoice_id = require_lastrowid(cur_inv.lastrowid)

        create_notification(
            conn,
            int(supplier_row["user_id"]),
            "order",
            f"New PO {po_number}",
            f"{restaurant['business_name']} placed an order totaling ${grp['total_cents'] / 100:.2f}.",
            f"/orders/{order_id}",
        )
        create_notification(
            conn,
            user.id,
            "order",
            f"Order {po_number} submitted",
            f"Sent to {supplier_row['business_name']} (Invoice {inv_number}).",
            f"/orders/{order_id}",
        )

        email_jobs.append(
            (
                supplier_row["email"],
                f"New Purchase Order {po_number} from {restaurant['business_name']}",
                f"Purchase order {po_number} ({inv_number}) totaling ${grp['total_cents'] / 100:.2f} awaits confirmation.",
                "order_created",
            )
        )

        created_orders.append(
            {
                "id": order_id,
                "po_number": po_number,
                "supplier_id": supplier_id,
                "supplier_name": supplier_row["business_name"],
                "status": "pending",
                "subtotal_cents": int(grp["subtotal_cents"]),
                "tax_cents": int(grp["tax_cents"]),
                "delivery_fee_cents": int(grp["applied_delivery_fee_cents"]),
                "total_cents": int(grp["total_cents"]),
                "invoice_id": invoice_id,
                "invoice_number": inv_number,
            }
        )

    # Clear cart after all POs succeed
    conn.execute("DELETE FROM cart_items WHERE restaurant_id = ?;", (restaurant_id,))

    response_body = {
        "orders": created_orders,
        "order_count": len(created_orders),
        "grand_total_cents": sum(o["total_cents"] for o in created_orders),
        "replayed": False,
    }

    if idem_key:
        conn.execute(
            """
            INSERT INTO idempotency_keys (
                user_id, endpoint, idempotency_key, request_hash, response_status, response_json, created_at
            ) VALUES (?, ?, ?, ?, 201, ?, ?);
            """,
            (user.id, endpoint, idem_key, req_hash, json.dumps(response_body), now),
        )

    # Dispatch sandbox emails (fault-tolerant)
    for to_email, subj, body_txt, cat in email_jobs:
        safe_send_email(integrations, to_email, subj, body_txt, category=cat)

    return 201, response_body, False


def transition_order_status(
    conn: sqlite3.Connection,
    integrations: Any,
    order_id: int,
    user: AuthUser,
    next_status: str,
    note: str = "",
    tracking_note: str = "",
    cancel_reason: str = "",
) -> dict[str, Any]:
    """Enforce PO state machine, RBAC ownership, stock restoration on cancel, and audit events."""
    order = conn.execute(
        """
        SELECT po.*,
               r.user_id AS restaurant_user_id, ru.email AS restaurant_email,
               s.user_id AS supplier_user_id, su.email AS supplier_email
        FROM purchase_orders po
        JOIN restaurants r ON r.id = po.restaurant_id
        JOIN users ru ON ru.id = r.user_id
        JOIN suppliers s ON s.id = po.supplier_id
        JOIN users su ON su.id = s.user_id
        WHERE po.id = ?;
        """,
        (order_id,),
    ).fetchone()
    if not order:
        raise AppError(404, "ORDER_NOT_FOUND", "Purchase order not found.")

    # Verify participant ownership
    if user.role == "restaurant" and int(order["restaurant_id"]) != user.restaurant_id:
        raise AppError(403, "FORBIDDEN", "You cannot modify another restaurant's order.")
    if user.role == "supplier" and int(order["supplier_id"]) != user.supplier_id:
        raise AppError(403, "FORBIDDEN", "You cannot modify another supplier's order.")

    current_status = str(order["status"])
    allowed_next = PO_TRANSITIONS.get(current_status, {})
    if next_status not in allowed_next:
        raise AppError(
            409,
            "INVALID_STATUS_TRANSITION",
            f"Cannot transition order from '{current_status}' to '{next_status}'.",
            {"from_status": current_status, "to_status": next_status},
        )
    if user.role not in allowed_next[next_status]:
        raise AppError(
            403,
            "FORBIDDEN",
            f"Role '{user.role}' cannot transition order from '{current_status}' to '{next_status}'.",
        )

    now = utc_now_iso()
    delivered_at = now if next_status == "delivered" else order["delivered_at"]
    cancelled_at = now if next_status == "cancelled" else order["cancelled_at"]
    new_tracking = tracking_note.strip() or order["tracking_note"]
    new_cancel_reason = cancel_reason.strip() if next_status == "cancelled" else order["cancel_reason"]

    conn.execute(
        """
        UPDATE purchase_orders
        SET status = ?,
            tracking_note = ?,
            cancel_reason = ?,
            delivered_at = ?,
            cancelled_at = ?,
            updated_at = ?
        WHERE id = ?;
        """,
        (next_status, new_tracking, new_cancel_reason, delivered_at, cancelled_at, now, order_id),
    )

    if next_status == "cancelled":
        # Restore stock only for products that originated from catalog stock (non-RFQ or linked product)
        if order["rfq_quote_id"] is None:
            items = conn.execute(
                "SELECT product_id, qty FROM order_items WHERE order_id = ? AND product_id IS NOT NULL;",
                (order_id,),
            ).fetchall()
            for it in items:
                conn.execute(
                    "UPDATE products SET stock_qty = stock_qty + ?, updated_at = ? WHERE id = ?;",
                    (int(it["qty"]), now, int(it["product_id"])),
                )
        # Void any unpaid/pending/failed invoice
        conn.execute(
            """
            UPDATE invoices
            SET status = 'void', voided_at = ?, updated_at = ?
            WHERE order_id = ? AND status IN ('unpaid', 'pending', 'failed');
            """,
            (now, now, order_id),
        )

    event_note = note.strip() or new_cancel_reason or new_tracking or f"Order moved to {next_status}."
    conn.execute(
        """
        INSERT INTO order_events (
            order_id, actor_user_id, actor_role, from_status, to_status, note, created_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?);
        """,
        (order_id, user.id, user.role, current_status, next_status, event_note[:500], now),
    )

    # Notify counterparty
    notify_user_id = (
        int(order["restaurant_user_id"])
        if user.role == "supplier"
        else int(order["supplier_user_id"])
    )
    notify_email = (
        order["restaurant_email"] if user.role == "supplier" else order["supplier_email"]
    )
    create_notification(
        conn,
        notify_user_id,
        "order",
        f"PO {order['po_number']} is now {next_status}",
        event_note,
        f"/orders/{order_id}",
    )
    if user.role == "admin":
        create_notification(
            conn,
            int(order["restaurant_user_id"]),
            "order",
            f"PO {order['po_number']} updated to {next_status}",
            event_note,
            f"/orders/{order_id}",
        )
    safe_send_email(
        integrations,
        notify_email,
        f"Order {order['po_number']} status: {next_status.title()}",
        f"Purchase order {order['po_number']} transitioned from {current_status} to {next_status}. {event_note}",
        category="order_status",
    )

    return fetch_order_detail(conn, order_id)


def reorder_into_cart(
    conn: sqlite3.Connection,
    order_id: int,
    restaurant_id: int,
) -> dict[str, Any]:
    order = conn.execute(
        "SELECT id, restaurant_id FROM purchase_orders WHERE id = ?;",
        (order_id,),
    ).fetchone()
    if not order:
        raise AppError(404, "ORDER_NOT_FOUND", "Purchase order not found.")
    if int(order["restaurant_id"]) != restaurant_id:
        raise AppError(403, "FORBIDDEN", "You can only reorder your own purchase orders.")

    items = conn.execute(
        """
        SELECT oi.product_id, oi.qty, oi.name_snapshot, p.is_active, p.stock_qty, p.moq
        FROM order_items oi
        LEFT JOIN products p ON p.id = oi.product_id
        WHERE oi.order_id = ?;
        """,
        (order_id,),
    ).fetchall()

    now = utc_now_iso()
    added: list[dict[str, Any]] = []
    skipped: list[dict[str, Any]] = []

    for it in items:
        pid = it["product_id"]
        if pid is None or it["is_active"] is None or not it["is_active"]:
            skipped.append({"name": it["name_snapshot"], "reason": "Product unavailable."})
            continue
        stock = int(it["stock_qty"])
        moq = int(it["moq"])
        target_qty = max(int(it["qty"]), moq)
        if stock < moq:
            skipped.append({"name": it["name_snapshot"], "reason": "Insufficient stock for MOQ."})
            continue
        qty_to_add = min(target_qty, stock)
        existing = conn.execute(
            "SELECT qty FROM cart_items WHERE restaurant_id = ? AND product_id = ?;",
            (restaurant_id, int(pid)),
        ).fetchone()
        new_qty = min(stock, (int(existing["qty"]) if existing else 0) + qty_to_add)
        conn.execute(
            """
            INSERT INTO cart_items (restaurant_id, product_id, qty, note, updated_at)
            VALUES (?, ?, ?, '', ?)
            ON CONFLICT(restaurant_id, product_id) DO UPDATE SET qty = excluded.qty, updated_at = excluded.updated_at;
            """,
            (restaurant_id, int(pid), new_qty, now),
        )
        added.append({"product_id": int(pid), "name": it["name_snapshot"], "qty": new_qty})

    return {
        "added": added,
        "skipped": skipped,
        "cart": build_cart_summary(conn, restaurant_id),
    }


def fetch_order_detail(conn: sqlite3.Connection, order_id: int) -> dict[str, Any]:
    row = conn.execute(
        """
        SELECT
            po.*,
            inv.id AS invoice_id,
            inv.invoice_number,
            inv.order_id AS invoice_order_id,
            inv.restaurant_id AS invoice_restaurant_id,
            inv.supplier_id AS invoice_supplier_id,
            inv.status AS invoice_status,
            inv.currency AS invoice_currency,
            inv.subtotal_cents AS invoice_subtotal_cents,
            inv.tax_cents AS invoice_tax_cents,
            inv.delivery_fee_cents AS invoice_delivery_fee_cents,
            inv.total_cents AS invoice_total_cents,
            inv.payment_provider AS invoice_payment_provider,
            inv.due_date AS invoice_due_date,
            inv.paid_at AS invoice_paid_at,
            inv.voided_at AS invoice_voided_at,
            inv.created_at AS invoice_created_at,
            inv.payment_intent_id,
            rev.id AS review_id,
            rev.rating AS review_rating,
            rev.quality_rating AS review_quality_rating,
            rev.delivery_rating AS review_delivery_rating,
            rev.value_rating AS review_value_rating,
            rev.comment AS review_comment,
            rev.supplier_reply AS review_supplier_reply,
            rev.supplier_replied_at AS review_supplier_replied_at,
            rev.is_hidden AS review_is_hidden,
            rev.created_at AS review_created_at
        FROM purchase_orders po
        LEFT JOIN invoices inv ON inv.order_id = po.id
        LEFT JOIN reviews rev ON rev.order_id = po.id
        WHERE po.id = ?;
        """,
        (order_id,),
    ).fetchone()
    if not row:
        raise AppError(404, "ORDER_NOT_FOUND", "Purchase order not found.")

    items = [
        dict(r)
        for r in conn.execute(
            "SELECT * FROM order_items WHERE order_id = ? ORDER BY id ASC;",
            (order_id,),
        ).fetchall()
    ]
    events = [
        dict(r)
        for r in conn.execute(
            """
            SELECT oe.*, u.full_name AS actor_name
            FROM order_events oe
            LEFT JOIN users u ON u.id = oe.actor_user_id
            WHERE oe.order_id = ?
            ORDER BY oe.id ASC;
            """,
            (order_id,),
        ).fetchall()
    ]

    result = dict(row)
    result["items"] = items
    result["events"] = events
    result["allowed_next_statuses"] = {
        st: sorted(roles) for st, roles in PO_TRANSITIONS.get(row["status"], {}).items()
    }
    if row["invoice_id"] is not None:
        result["invoice"] = {
            "id": int(row["invoice_id"]),
            "invoice_number": row["invoice_number"],
            "order_id": int(row["invoice_order_id"]),
            "restaurant_id": int(row["invoice_restaurant_id"]),
            "supplier_id": int(row["invoice_supplier_id"]),
            "status": row["invoice_status"],
            "currency": row["invoice_currency"],
            "subtotal_cents": int(row["invoice_subtotal_cents"]),
            "tax_cents": int(row["invoice_tax_cents"]),
            "delivery_fee_cents": int(row["invoice_delivery_fee_cents"]),
            "total_cents": int(row["invoice_total_cents"]),
            "payment_intent_id": row["payment_intent_id"],
            "payment_provider": row["invoice_payment_provider"],
            "due_date": row["invoice_due_date"],
            "paid_at": row["invoice_paid_at"],
            "voided_at": row["invoice_voided_at"],
            "created_at": row["invoice_created_at"],
        }
    else:
        result["invoice"] = None
    for k in (
        "invoice_order_id",
        "invoice_restaurant_id",
        "invoice_supplier_id",
        "invoice_currency",
        "invoice_subtotal_cents",
        "invoice_tax_cents",
        "invoice_delivery_fee_cents",
        "invoice_total_cents",
        "invoice_payment_provider",
        "invoice_voided_at",
        "invoice_created_at",
    ):
        result.pop(k, None)
    if row["review_id"] is not None:
        result["review"] = {
            "id": int(row["review_id"]),
            "rating": int(row["review_rating"]),
            "quality_rating": row["review_quality_rating"],
            "delivery_rating": row["review_delivery_rating"],
            "value_rating": row["review_value_rating"],
            "comment": row["review_comment"],
            "supplier_reply": row["review_supplier_reply"],
            "supplier_replied_at": row["review_supplier_replied_at"],
            "is_hidden": bool(row["review_is_hidden"]),
            "created_at": row["review_created_at"],
        }
    else:
        result["review"] = None
    for k in (
        "review_id",
        "review_rating",
        "review_quality_rating",
        "review_delivery_rating",
        "review_value_rating",
        "review_comment",
        "review_supplier_reply",
        "review_supplier_replied_at",
        "review_is_hidden",
        "review_created_at",
    ):
        result.pop(k, None)
    return result
