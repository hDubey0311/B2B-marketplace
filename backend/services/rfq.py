"""RFQ creation, supplier quote submission, and atomic quote-to-PO acceptance."""

from __future__ import annotations

import sqlite3
from datetime import UTC, datetime, timedelta
from typing import Any

from backend.db import require_lastrowid, utc_now_iso
from backend.errors import AppError
from backend.security import AuthUser
from backend.services.notifications import create_notification, safe_send_email
from backend.services.orders import fetch_order_detail, generate_doc_number
from backend.services.pricing import compute_line_totals


def fetch_rfq_detail(
    conn: sqlite3.Connection,
    rfq_id: int,
    user: AuthUser,
) -> dict[str, Any]:
    row = conn.execute(
        """
        SELECT
            q.*,
            r.business_name AS restaurant_name,
            r.city AS restaurant_city,
            r.state AS restaurant_state,
            ts.business_name AS target_supplier_name
        FROM rfqs q
        JOIN restaurants r ON r.id = q.restaurant_id
        LEFT JOIN suppliers ts ON ts.id = q.target_supplier_id
        WHERE q.id = ?;
        """,
        (rfq_id,),
    ).fetchone()
    if not row:
        raise AppError(404, "RFQ_NOT_FOUND", "RFQ not found.")

    if user.role == "restaurant" and int(row["restaurant_id"]) != user.restaurant_id:
        raise AppError(403, "FORBIDDEN", "You can only view your own RFQs.")
    if user.role == "supplier":
        if row["target_supplier_id"] is not None and int(row["target_supplier_id"]) != user.supplier_id:
            raise AppError(403, "FORBIDDEN", "This RFQ is targeted to another supplier.")

    items = [
        dict(r)
        for r in conn.execute(
            """
            SELECT ri.*, c.name AS category_name
            FROM rfq_items ri
            LEFT JOIN categories c ON c.id = ri.category_id
            WHERE ri.rfq_id = ?
            ORDER BY ri.id ASC;
            """,
            (rfq_id,),
        ).fetchall()
    ]

    if user.role == "supplier":
        quote_rows = conn.execute(
            """
            SELECT rq.*, s.business_name AS supplier_name, s.avg_rating AS supplier_rating,
                   s.city AS supplier_city, s.state AS supplier_state
            FROM rfq_quotes rq
            JOIN suppliers s ON s.id = rq.supplier_id
            WHERE rq.rfq_id = ? AND rq.supplier_id = ?
            ORDER BY rq.total_cents ASC;
            """,
            (rfq_id, user.supplier_id),
        ).fetchall()
    else:
        quote_rows = conn.execute(
            """
            SELECT rq.*, s.business_name AS supplier_name, s.avg_rating AS supplier_rating,
                   s.city AS supplier_city, s.state AS supplier_state
            FROM rfq_quotes rq
            JOIN suppliers s ON s.id = rq.supplier_id
            WHERE rq.rfq_id = ?
            ORDER BY rq.total_cents ASC;
            """,
            (rfq_id,),
        ).fetchall()

    quotes: list[dict[str, Any]] = []
    for qr in quote_rows:
        q_items = [
            dict(qi)
            for qi in conn.execute(
                """
                SELECT rqi.*, ri.product_name, ri.unit
                FROM rfq_quote_items rqi
                JOIN rfq_items ri ON ri.id = rqi.rfq_item_id
                WHERE rqi.quote_id = ?
                ORDER BY rqi.id ASC;
                """,
                (int(qr["id"]),),
            ).fetchall()
        ]
        q_dict = dict(qr)
        q_dict["items"] = q_items
        quotes.append(q_dict)

    result = dict(row)
    result["items"] = items
    result["quotes"] = quotes
    return result


def submit_quote(
    conn: sqlite3.Connection,
    integrations: Any,
    rfq_id: int,
    user: AuthUser,
    payload: dict[str, Any],
    tax_rate_bps: int = 825,
) -> dict[str, Any]:
    if user.supplier_id is None:
        raise AppError(403, "FORBIDDEN", "Supplier profile required to submit quotes.")

    supplier = conn.execute(
        "SELECT verification_status FROM suppliers WHERE id = ?;",
        (user.supplier_id,),
    ).fetchone()
    if not supplier:
        raise AppError(403, "FORBIDDEN", "Supplier profile not found.")
    if supplier["verification_status"] == "suspended":
        raise AppError(403, "ACCOUNT_SUSPENDED", "Your supplier account is currently suspended.")
    if supplier["verification_status"] != "verified":
        raise AppError(403, "SUPPLIER_UNVERIFIED", "Only verified suppliers can submit quotes.")

    rfq = conn.execute(
        """
        SELECT q.*, r.user_id AS restaurant_user_id, ru.email AS restaurant_email,
               r.business_name AS restaurant_name
        FROM rfqs q
        JOIN restaurants r ON r.id = q.restaurant_id
        JOIN users ru ON ru.id = r.user_id
        WHERE q.id = ?;
        """,
        (rfq_id,),
    ).fetchone()
    if not rfq:
        raise AppError(404, "RFQ_NOT_FOUND", "RFQ not found.")
    if rfq["status"] not in ("open", "quoted"):
        raise AppError(409, "RFQ_NOT_OPEN", f"Cannot submit quote for RFQ in status '{rfq['status']}'.")
    if rfq["target_supplier_id"] is not None and int(rfq["target_supplier_id"]) != user.supplier_id:
        raise AppError(403, "FORBIDDEN", "This RFQ is targeted to a different supplier.")

    rfq_items_map = {
        int(r["id"]): r
        for r in conn.execute("SELECT * FROM rfq_items WHERE rfq_id = ?;", (rfq_id,)).fetchall()
    }
    if not rfq_items_map:
        raise AppError(400, "RFQ_NO_ITEMS", "RFQ has no items to quote.")

    subtotal_cents = 0
    tax_cents = 0
    normalized_items: list[dict[str, Any]] = []
    seen_item_ids: set[int] = set()

    for item in payload["items"]:
        rfq_item_id = int(item["rfq_item_id"])
        if rfq_item_id not in rfq_items_map:
            raise AppError(400, "INVALID_RFQ_ITEM", f"RFQ item {rfq_item_id} does not belong to this RFQ.")
        if rfq_item_id in seen_item_ids:
            raise AppError(400, "DUPLICATE_RFQ_ITEM", f"Duplicate quote line for RFQ item {rfq_item_id}.")
        seen_item_ids.add(rfq_item_id)

        product_id = item.get("product_id")
        if product_id is not None:
            prod = conn.execute(
                "SELECT id FROM products WHERE id = ? AND supplier_id = ?;",
                (int(product_id), user.supplier_id),
            ).fetchone()
            if not prod:
                raise AppError(400, "INVALID_PRODUCT", "Referenced product must belong to your catalog.")

        qty = int(item.get("qty") or rfq_items_map[rfq_item_id]["qty"])
        unit_price = int(item["unit_price_cents"])
        line = compute_line_totals(unit_price, qty, tax_rate_bps)
        subtotal_cents += line["line_subtotal_cents"]
        tax_cents += line["tax_cents"]
        normalized_items.append(
            {
                "rfq_item_id": rfq_item_id,
                "product_id": int(product_id) if product_id is not None else None,
                "unit_price_cents": unit_price,
                "qty": qty,
                "line_subtotal_cents": line["line_subtotal_cents"],
                "notes": (item.get("notes") or "")[:500],
            }
        )

    delivery_fee_cents = int(payload.get("delivery_fee_cents", 0))
    total_cents = subtotal_cents + tax_cents + delivery_fee_cents
    now = utc_now_iso()

    existing_quote = conn.execute(
        "SELECT id, status FROM rfq_quotes WHERE rfq_id = ? AND supplier_id = ?;",
        (rfq_id, user.supplier_id),
    ).fetchone()
    if existing_quote:
        if existing_quote["status"] == "accepted":
            raise AppError(409, "QUOTE_LOCKED", "Cannot modify an accepted quote.")
        quote_id = int(existing_quote["id"])
        conn.execute(
            """
            UPDATE rfq_quotes
            SET status = 'submitted',
                subtotal_cents = ?,
                tax_cents = ?,
                delivery_fee_cents = ?,
                total_cents = ?,
                lead_time_days = ?,
                valid_until = ?,
                message = ?,
                updated_at = ?
            WHERE id = ?;
            """,
            (
                subtotal_cents,
                tax_cents,
                delivery_fee_cents,
                total_cents,
                int(payload.get("lead_time_days", 2)),
                payload.get("valid_until"),
                (payload.get("message") or "")[:1500],
                now,
                quote_id,
            ),
        )
        conn.execute("DELETE FROM rfq_quote_items WHERE quote_id = ?;", (quote_id,))
    else:
        cur = conn.execute(
            """
            INSERT INTO rfq_quotes (
                rfq_id, supplier_id, status, currency,
                subtotal_cents, tax_cents, delivery_fee_cents, total_cents,
                lead_time_days, valid_until, message, created_at, updated_at
            ) VALUES (?, ?, 'submitted', 'USD', ?, ?, ?, ?, ?, ?, ?, ?, ?);
            """,
            (
                rfq_id,
                user.supplier_id,
                subtotal_cents,
                tax_cents,
                delivery_fee_cents,
                total_cents,
                int(payload.get("lead_time_days", 2)),
                payload.get("valid_until"),
                (payload.get("message") or "")[:1500],
                now,
                now,
            ),
        )
        quote_id = require_lastrowid(cur.lastrowid)

    for ni in normalized_items:
        conn.execute(
            """
            INSERT INTO rfq_quote_items (
                quote_id, rfq_item_id, product_id, unit_price_cents, qty, line_subtotal_cents, notes
            ) VALUES (?, ?, ?, ?, ?, ?, ?);
            """,
            (
                quote_id,
                ni["rfq_item_id"],
                ni["product_id"],
                ni["unit_price_cents"],
                ni["qty"],
                ni["line_subtotal_cents"],
                ni["notes"],
            ),
        )

    if rfq["status"] == "open":
        conn.execute(
            "UPDATE rfqs SET status = 'quoted', updated_at = ? WHERE id = ?;",
            (now, rfq_id),
        )

    create_notification(
        conn,
        int(rfq["restaurant_user_id"]),
        "rfq",
        f"New quote on {rfq['rfq_number']}",
        f"{user.business_name or 'A supplier'} quoted ${total_cents / 100:.2f}.",
        f"/rfqs/{rfq_id}",
    )
    safe_send_email(
        integrations,
        rfq["restaurant_email"],
        f"Quote received for {rfq['rfq_number']}",
        f"{user.business_name or 'A supplier'} submitted a quote totaling ${total_cents / 100:.2f} for '{rfq['title']}'.",
        category="rfq_quote",
    )

    return fetch_rfq_detail(conn, rfq_id, user)


def accept_quote(
    conn: sqlite3.Connection,
    integrations: Any,
    rfq_id: int,
    quote_id: int,
    user: AuthUser,
    tax_rate_bps: int = 825,
) -> dict[str, Any]:
    """Atomically accept one RFQ quote, reject competitors, and create PO + Invoice."""
    rfq = conn.execute(
        """
        SELECT q.*, r.business_name AS restaurant_name, r.address_line, r.city, r.state, r.postal_code,
               r.verification_status AS restaurant_verification_status
        FROM rfqs q
        JOIN restaurants r ON r.id = q.restaurant_id
        WHERE q.id = ?;
        """,
        (rfq_id,),
    ).fetchone()
    if not rfq:
        raise AppError(404, "RFQ_NOT_FOUND", "RFQ not found.")
    if int(rfq["restaurant_id"]) != user.restaurant_id:
        raise AppError(403, "FORBIDDEN", "Only the owning restaurant can accept a quote.")
    if rfq["restaurant_verification_status"] == "suspended":
        raise AppError(403, "ACCOUNT_SUSPENDED", "Your restaurant account is currently suspended.")
    if rfq["status"] not in ("open", "quoted"):
        raise AppError(409, "RFQ_NOT_ACCEPTABLE", f"RFQ in status '{rfq['status']}' cannot accept quotes.")

    quote = conn.execute(
        """
        SELECT rq.*, s.business_name AS supplier_name, s.user_id AS supplier_user_id,
               s.verification_status AS supplier_verification_status, u.email AS supplier_email
        FROM rfq_quotes rq
        JOIN suppliers s ON s.id = rq.supplier_id
        JOIN users u ON u.id = s.user_id
        WHERE rq.id = ? AND rq.rfq_id = ?;
        """,
        (quote_id, rfq_id),
    ).fetchone()
    if not quote:
        raise AppError(404, "QUOTE_NOT_FOUND", "Quote not found for this RFQ.")
    if quote["status"] != "submitted":
        raise AppError(409, "QUOTE_NOT_SUBMITTED", "Only submitted quotes can be accepted.")
    if quote["supplier_verification_status"] != "verified":
        raise AppError(403, "SUPPLIER_UNVERIFIED", "This supplier is no longer verified to accept quotes.")

    quote_items = conn.execute(
        """
        SELECT rqi.*, ri.product_name, ri.unit, p.sku AS product_sku
        FROM rfq_quote_items rqi
        JOIN rfq_items ri ON ri.id = rqi.rfq_item_id
        LEFT JOIN products p ON p.id = rqi.product_id
        WHERE rqi.quote_id = ?
        ORDER BY rqi.id ASC;
        """,
        (quote_id,),
    ).fetchall()

    now = utc_now_iso()
    due_date = (datetime.now(UTC) + timedelta(days=14)).strftime("%Y-%m-%d")
    delivery_address = ", ".join(
        p for p in (rfq["address_line"], rfq["city"], rfq["state"], rfq["postal_code"]) if p
    )
    po_number = generate_doc_number("PO")

    cur_po = conn.execute(
        """
        INSERT INTO purchase_orders (
            po_number, restaurant_id, supplier_id, rfq_quote_id, status, currency,
            subtotal_cents, tax_cents, delivery_fee_cents, total_cents,
            requested_delivery_date, delivery_address, notes,
            supplier_snapshot_name, restaurant_snapshot_name, created_at, updated_at
        ) VALUES (?, ?, ?, ?, 'pending', 'USD', ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?);
        """,
        (
            po_number,
            int(rfq["restaurant_id"]),
            int(quote["supplier_id"]),
            quote_id,
            int(quote["subtotal_cents"]),
            int(quote["tax_cents"]),
            int(quote["delivery_fee_cents"]),
            int(quote["total_cents"]),
            rfq["needed_by_date"],
            delivery_address,
            f"Awarded from {rfq['rfq_number']}: {rfq['title']}",
            quote["supplier_name"],
            rfq["restaurant_name"],
            now,
            now,
        ),
    )
    order_id = require_lastrowid(cur_po.lastrowid)

    for idx, qi in enumerate(quote_items, start=1):
        line = compute_line_totals(int(qi["unit_price_cents"]), int(qi["qty"]), tax_rate_bps)
        conn.execute(
            """
            INSERT INTO order_items (
                order_id, product_id, sku_snapshot, name_snapshot, unit_snapshot,
                qty, unit_price_cents, tier_min_qty_applied,
                tax_rate_bps, tax_cents, line_subtotal_cents, line_total_cents
            ) VALUES (?, ?, ?, ?, ?, ?, ?, NULL, ?, ?, ?, ?);
            """,
            (
                order_id,
                qi["product_id"],
                qi["product_sku"] or f"RFQ-{rfq_id}-{idx}",
                qi["product_name"],
                qi["unit"],
                int(qi["qty"]),
                int(qi["unit_price_cents"]),
                tax_rate_bps,
                line["tax_cents"],
                line["line_subtotal_cents"],
                line["line_total_cents"],
            ),
        )

    conn.execute(
        """
        INSERT INTO order_events (
            order_id, actor_user_id, actor_role, from_status, to_status, note, created_at
        ) VALUES (?, ?, ?, NULL, 'pending', ?, ?);
        """,
        (order_id, user.id, user.role, f"Created by accepting quote #{quote_id} on {rfq['rfq_number']}.", now),
    )

    inv_number = generate_doc_number("INV")
    conn.execute(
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
            int(rfq["restaurant_id"]),
            int(quote["supplier_id"]),
            int(quote["subtotal_cents"]),
            int(quote["tax_cents"]),
            int(quote["delivery_fee_cents"]),
            int(quote["total_cents"]),
            due_date,
            now,
            now,
        ),
    )

    # Mark accepted quote and reject competing quotes
    conn.execute(
        "UPDATE rfq_quotes SET status = 'accepted', updated_at = ? WHERE id = ?;",
        (now, quote_id),
    )
    competing = conn.execute(
        """
        SELECT rq.id, s.user_id AS supplier_user_id
        FROM rfq_quotes rq
        JOIN suppliers s ON s.id = rq.supplier_id
        WHERE rq.rfq_id = ? AND rq.id != ? AND rq.status = 'submitted';
        """,
        (rfq_id, quote_id),
    ).fetchall()
    conn.execute(
        "UPDATE rfq_quotes SET status = 'rejected', updated_at = ? WHERE rfq_id = ? AND id != ? AND status = 'submitted';",
        (now, rfq_id, quote_id),
    )
    conn.execute(
        """
        UPDATE rfqs
        SET status = 'accepted', accepted_quote_id = ?, created_order_id = ?, updated_at = ?
        WHERE id = ?;
        """,
        (quote_id, order_id, now, rfq_id),
    )

    create_notification(
        conn,
        int(quote["supplier_user_id"]),
        "rfq",
        f"Quote accepted on {rfq['rfq_number']}",
        f"{rfq['restaurant_name']} awarded you PO {po_number}.",
        f"/orders/{order_id}",
    )
    for comp in competing:
        create_notification(
            conn,
            int(comp["supplier_user_id"]),
            "rfq",
            f"RFQ {rfq['rfq_number']} awarded",
            f"{rfq['restaurant_name']} selected another quote for '{rfq['title']}'.",
            f"/rfqs/{rfq_id}",
        )
    safe_send_email(
        integrations,
        quote["supplier_email"],
        f"Your quote for {rfq['rfq_number']} was accepted!",
        f"{rfq['restaurant_name']} accepted your quote and created PO {po_number} totaling ${quote['total_cents'] / 100:.2f}.",
        category="rfq_accepted",
    )

    return {
        "rfq": fetch_rfq_detail(conn, rfq_id, user),
        "order": fetch_order_detail(conn, order_id),
    }
