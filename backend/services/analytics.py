"""Supplier and Admin dashboard KPIs and time-series analytics."""

from __future__ import annotations

import sqlite3
from datetime import UTC, datetime, timedelta
from typing import Any


def _date_buckets(days: int) -> list[str]:
    today = datetime.now(UTC).date()
    return [(today - timedelta(days=offset)).isoformat() for offset in range(days - 1, -1, -1)]


def get_supplier_dashboard(conn: sqlite3.Connection, supplier_id: int) -> dict[str, Any]:
    supplier = conn.execute(
        "SELECT id, business_name, verification_status, avg_rating, review_count FROM suppliers WHERE id = ?;",
        (supplier_id,),
    ).fetchone()

    stats = conn.execute(
        """
        SELECT
            COUNT(*) AS total_orders,
            SUM(CASE WHEN status = 'pending' THEN 1 ELSE 0 END) AS pending_orders,
            SUM(CASE WHEN status IN ('pending', 'confirmed', 'preparing', 'shipped') THEN 1 ELSE 0 END) AS active_orders,
            SUM(CASE WHEN status = 'delivered' THEN 1 ELSE 0 END) AS delivered_orders,
            COALESCE(SUM(CASE WHEN status != 'cancelled' THEN total_cents ELSE 0 END), 0) AS revenue_cents,
            COALESCE(SUM(CASE WHEN status = 'delivered' THEN total_cents ELSE 0 END), 0) AS delivered_revenue_cents
        FROM purchase_orders
        WHERE supplier_id = ?;
        """,
        (supplier_id,),
    ).fetchone()

    prod_stats = conn.execute(
        """
        SELECT
            COUNT(*) AS total_products,
            SUM(CASE WHEN is_active = 1 THEN 1 ELSE 0 END) AS active_products,
            SUM(CASE WHEN is_active = 1 AND stock_qty <= 10 THEN 1 ELSE 0 END) AS low_stock_count
        FROM products
        WHERE supplier_id = ?;
        """,
        (supplier_id,),
    ).fetchone()

    open_rfqs = conn.execute(
        """
        SELECT COUNT(*) AS cnt
        FROM rfqs
        WHERE status IN ('open', 'quoted')
          AND (target_supplier_id IS NULL OR target_supplier_id = ?);
        """,
        (supplier_id,),
    ).fetchone()["cnt"]

    unpaid_inv = conn.execute(
        """
        SELECT COUNT(*) AS cnt, COALESCE(SUM(total_cents), 0) AS amount_cents
        FROM invoices
        WHERE supplier_id = ? AND status IN ('unpaid', 'pending', 'failed');
        """,
        (supplier_id,),
    ).fetchone()

    buckets = _date_buckets(14)
    start_date = buckets[0] + "T00:00:00Z"
    series_rows = conn.execute(
        """
        SELECT substr(created_at, 1, 10) AS day,
               COUNT(*) AS order_count,
               COALESCE(SUM(total_cents), 0) AS revenue_cents
        FROM purchase_orders
        WHERE supplier_id = ? AND status != 'cancelled' AND created_at >= ?
        GROUP BY day;
        """,
        (supplier_id, start_date),
    ).fetchall()
    series_map = {r["day"]: r for r in series_rows}
    revenue_series = [
        {
            "date": day,
            "revenue_cents": int(series_map[day]["revenue_cents"]) if day in series_map else 0,
            "order_count": int(series_map[day]["order_count"]) if day in series_map else 0,
        }
        for day in buckets
    ]

    low_stock_products = [
        dict(r)
        for r in conn.execute(
            """
            SELECT id, sku, name, stock_qty, moq, unit
            FROM products
            WHERE supplier_id = ? AND is_active = 1 AND stock_qty <= 15
            ORDER BY stock_qty ASC
            LIMIT 8;
            """,
            (supplier_id,),
        ).fetchall()
    ]

    recent_orders = [
        dict(r)
        for r in conn.execute(
            """
            SELECT id, po_number, restaurant_snapshot_name AS restaurant_name, status, total_cents, created_at
            FROM purchase_orders
            WHERE supplier_id = ?
            ORDER BY created_at DESC
            LIMIT 6;
            """,
            (supplier_id,),
        ).fetchall()
    ]

    return {
        "supplier": dict(supplier) if supplier else None,
        "kpis": {
            "revenue_cents": int(stats["revenue_cents"] or 0),
            "delivered_revenue_cents": int(stats["delivered_revenue_cents"] or 0),
            "total_orders": int(stats["total_orders"] or 0),
            "pending_orders": int(stats["pending_orders"] or 0),
            "active_orders": int(stats["active_orders"] or 0),
            "delivered_orders": int(stats["delivered_orders"] or 0),
            "total_products": int(prod_stats["total_products"] or 0),
            "active_products": int(prod_stats["active_products"] or 0),
            "low_stock_count": int(prod_stats["low_stock_count"] or 0),
            "open_rfqs": int(open_rfqs or 0),
            "unpaid_invoices_count": int(unpaid_inv["cnt"] or 0),
            "unpaid_invoices_cents": int(unpaid_inv["amount_cents"] or 0),
        },
        "revenue_series": revenue_series,
        "low_stock_products": low_stock_products,
        "recent_orders": recent_orders,
    }


def get_admin_analytics(conn: sqlite3.Connection) -> dict[str, Any]:
    order_stats = conn.execute(
        """
        SELECT
            COUNT(*) AS total_orders,
            SUM(CASE WHEN status != 'cancelled' THEN 1 ELSE 0 END) AS non_cancelled_orders,
            SUM(CASE WHEN status IN ('pending', 'confirmed', 'preparing', 'shipped') THEN 1 ELSE 0 END) AS active_orders,
            SUM(CASE WHEN status = 'delivered' THEN 1 ELSE 0 END) AS delivered_orders,
            SUM(CASE WHEN status = 'cancelled' THEN 1 ELSE 0 END) AS cancelled_orders,
            COALESCE(SUM(CASE WHEN status != 'cancelled' THEN total_cents ELSE 0 END), 0) AS gmv_cents
        FROM purchase_orders;
        """
    ).fetchone()

    non_cancelled = int(order_stats["non_cancelled_orders"] or 0)
    delivered = int(order_stats["delivered_orders"] or 0)
    gmv_cents = int(order_stats["gmv_cents"] or 0)
    aov_cents = (gmv_cents // non_cancelled) if non_cancelled > 0 else 0
    fulfillment_rate = round((delivered / non_cancelled) * 100, 1) if non_cancelled > 0 else 0.0

    inv_stats = conn.execute(
        """
        SELECT
            SUM(CASE WHEN status = 'paid' THEN 1 ELSE 0 END) AS paid_invoices,
            COALESCE(SUM(CASE WHEN status = 'paid' THEN total_cents ELSE 0 END), 0) AS paid_volume_cents,
            SUM(CASE WHEN status IN ('unpaid', 'pending', 'failed') THEN 1 ELSE 0 END) AS open_invoices,
            COALESCE(SUM(CASE WHEN status IN ('unpaid', 'pending', 'failed') THEN total_cents ELSE 0 END), 0) AS open_volume_cents
        FROM invoices;
        """
    ).fetchone()

    org_counts = conn.execute(
        """
        SELECT
            (SELECT COUNT(*) FROM restaurants) AS total_restaurants,
            (SELECT COUNT(*) FROM suppliers) AS total_suppliers,
            (SELECT COUNT(*) FROM suppliers WHERE verification_status = 'pending') AS pending_suppliers,
            (SELECT COUNT(*) FROM products WHERE is_active = 1) AS active_products,
            (SELECT COUNT(*) FROM rfqs WHERE status IN ('open', 'quoted')) AS open_rfqs;
        """
    ).fetchone()

    buckets = _date_buckets(30)
    start_date = buckets[0] + "T00:00:00Z"
    gmv_rows = conn.execute(
        """
        SELECT substr(created_at, 1, 10) AS day,
               COUNT(*) AS order_count,
               COALESCE(SUM(total_cents), 0) AS gmv_cents
        FROM purchase_orders
        WHERE status != 'cancelled' AND created_at >= ?
        GROUP BY day;
        """,
        (start_date,),
    ).fetchall()
    gmv_map = {r["day"]: r for r in gmv_rows}
    gmv_series = [
        {
            "date": day,
            "gmv_cents": int(gmv_map[day]["gmv_cents"]) if day in gmv_map else 0,
            "order_count": int(gmv_map[day]["order_count"]) if day in gmv_map else 0,
        }
        for day in buckets
    ]

    category_mix = [
        dict(r)
        for r in conn.execute(
            """
            SELECT c.name AS category_name,
                   c.slug AS category_slug,
                   COALESCE(SUM(CASE WHEN po.id IS NOT NULL THEN oi.line_subtotal_cents ELSE 0 END), 0) AS volume_cents,
                   COALESCE(SUM(CASE WHEN po.id IS NOT NULL THEN oi.qty ELSE 0 END), 0) AS units_sold
            FROM categories c
            LEFT JOIN products p ON p.category_id = c.id
            LEFT JOIN order_items oi ON oi.product_id = p.id
            LEFT JOIN purchase_orders po ON po.id = oi.order_id AND po.status != 'cancelled'
            GROUP BY c.id
            ORDER BY volume_cents DESC, c.sort_order ASC;
            """
        ).fetchall()
    ]

    top_suppliers = [
        dict(r)
        for r in conn.execute(
            """
            SELECT s.id,
                   s.business_name,
                   s.verification_status,
                   s.avg_rating,
                   s.review_count,
                   COUNT(DISTINCT CASE WHEN po.status != 'cancelled' THEN po.id END) AS order_count,
                   COALESCE(SUM(CASE WHEN po.status != 'cancelled' THEN po.total_cents ELSE 0 END), 0) AS gmv_cents
            FROM suppliers s
            LEFT JOIN purchase_orders po ON po.supplier_id = s.id
            GROUP BY s.id
            ORDER BY gmv_cents DESC, s.avg_rating DESC
            LIMIT 8;
            """
        ).fetchall()
    ]

    return {
        "kpis": {
            "gmv_cents": gmv_cents,
            "aov_cents": aov_cents,
            "total_orders": int(order_stats["total_orders"] or 0),
            "active_orders": int(order_stats["active_orders"] or 0),
            "delivered_orders": delivered,
            "cancelled_orders": int(order_stats["cancelled_orders"] or 0),
            "fulfillment_rate_pct": fulfillment_rate,
            "paid_invoices": int(inv_stats["paid_invoices"] or 0),
            "paid_volume_cents": int(inv_stats["paid_volume_cents"] or 0),
            "open_invoices": int(inv_stats["open_invoices"] or 0),
            "open_volume_cents": int(inv_stats["open_volume_cents"] or 0),
            "total_restaurants": int(org_counts["total_restaurants"] or 0),
            "total_suppliers": int(org_counts["total_suppliers"] or 0),
            "pending_suppliers": int(org_counts["pending_suppliers"] or 0),
            "active_products": int(org_counts["active_products"] or 0),
            "open_rfqs": int(org_counts["open_rfqs"] or 0),
        },
        "gmv_series": gmv_series,
        "category_mix": category_mix,
        "top_suppliers": top_suppliers,
    }
