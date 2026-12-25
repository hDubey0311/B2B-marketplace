"""Idempotent SQLite DDL for all 25 PantryBridge tables."""

from __future__ import annotations

import sqlite3

from backend.db import utc_now_iso

SCHEMA_VERSION = 1

SCHEMA_STATEMENTS: tuple[str, ...] = (
    # 1. schema_version
    """
    CREATE TABLE IF NOT EXISTS schema_version (
        version INTEGER PRIMARY KEY,
        applied_at TEXT NOT NULL
    );
    """,
    # 2. users
    """
    CREATE TABLE IF NOT EXISTS users (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        email TEXT NOT NULL UNIQUE COLLATE NOCASE,
        password_hash TEXT NOT NULL,
        full_name TEXT NOT NULL,
        role TEXT NOT NULL CHECK (role IN ('restaurant', 'supplier', 'admin')),
        is_active INTEGER NOT NULL DEFAULT 1 CHECK (is_active IN (0, 1)),
        created_at TEXT NOT NULL,
        updated_at TEXT NOT NULL
    );
    """,
    # 3. sessions
    """
    CREATE TABLE IF NOT EXISTS sessions (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
        token_hash TEXT NOT NULL UNIQUE,
        expires_at TEXT NOT NULL,
        created_at TEXT NOT NULL,
        last_seen_at TEXT NOT NULL,
        user_agent TEXT NOT NULL DEFAULT ''
    );
    """,
    # 4. restaurants
    """
    CREATE TABLE IF NOT EXISTS restaurants (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER NOT NULL UNIQUE REFERENCES users(id) ON DELETE CASCADE,
        business_name TEXT NOT NULL,
        cuisine_type TEXT NOT NULL DEFAULT 'Contemporary',
        phone TEXT NOT NULL DEFAULT '',
        address_line TEXT NOT NULL DEFAULT '',
        city TEXT NOT NULL DEFAULT 'San Francisco',
        state TEXT NOT NULL DEFAULT 'CA',
        postal_code TEXT NOT NULL DEFAULT '94107',
        latitude REAL,
        longitude REAL,
        delivery_instructions TEXT NOT NULL DEFAULT '',
        verification_status TEXT NOT NULL DEFAULT 'verified'
            CHECK (verification_status IN ('pending', 'verified', 'suspended')),
        created_at TEXT NOT NULL,
        updated_at TEXT NOT NULL
    );
    """,
    # 5. suppliers
    """
    CREATE TABLE IF NOT EXISTS suppliers (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER NOT NULL UNIQUE REFERENCES users(id) ON DELETE CASCADE,
        business_name TEXT NOT NULL,
        slug TEXT NOT NULL UNIQUE,
        tagline TEXT NOT NULL DEFAULT '',
        description TEXT NOT NULL DEFAULT '',
        specialty TEXT NOT NULL DEFAULT 'Specialty Wholesale',
        phone TEXT NOT NULL DEFAULT '',
        address_line TEXT NOT NULL DEFAULT '',
        city TEXT NOT NULL DEFAULT 'San Francisco',
        state TEXT NOT NULL DEFAULT 'CA',
        postal_code TEXT NOT NULL DEFAULT '94107',
        latitude REAL,
        longitude REAL,
        service_radius_miles REAL NOT NULL DEFAULT 75.0 CHECK (service_radius_miles >= 0),
        base_lead_days INTEGER NOT NULL DEFAULT 1 CHECK (base_lead_days >= 0 AND base_lead_days <= 30),
        min_order_cents INTEGER NOT NULL DEFAULT 0 CHECK (min_order_cents >= 0),
        delivery_fee_cents INTEGER NOT NULL DEFAULT 0 CHECK (delivery_fee_cents >= 0),
        free_delivery_threshold_cents INTEGER CHECK (free_delivery_threshold_cents IS NULL OR free_delivery_threshold_cents >= 0),
        verification_status TEXT NOT NULL DEFAULT 'pending'
            CHECK (verification_status IN ('pending', 'verified', 'suspended')),
        avg_rating REAL NOT NULL DEFAULT 0.0 CHECK (avg_rating >= 0 AND avg_rating <= 5),
        review_count INTEGER NOT NULL DEFAULT 0 CHECK (review_count >= 0),
        created_at TEXT NOT NULL,
        updated_at TEXT NOT NULL
    );
    """,
    # 6. categories
    """
    CREATE TABLE IF NOT EXISTS categories (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        slug TEXT NOT NULL UNIQUE,
        name TEXT NOT NULL UNIQUE,
        description TEXT NOT NULL DEFAULT '',
        illustration_file TEXT NOT NULL DEFAULT '',
        sort_order INTEGER NOT NULL DEFAULT 0
    );
    """,
    # 7. products
    """
    CREATE TABLE IF NOT EXISTS products (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        supplier_id INTEGER NOT NULL REFERENCES suppliers(id) ON DELETE CASCADE,
        category_id INTEGER NOT NULL REFERENCES categories(id) ON DELETE RESTRICT,
        sku TEXT NOT NULL,
        name TEXT NOT NULL,
        description TEXT NOT NULL DEFAULT '',
        unit TEXT NOT NULL,
        pack_size TEXT NOT NULL DEFAULT '',
        base_price_cents INTEGER NOT NULL CHECK (base_price_cents > 0),
        tax_rate_bps INTEGER NOT NULL DEFAULT 825 CHECK (tax_rate_bps >= 0 AND tax_rate_bps <= 3000),
        moq INTEGER NOT NULL DEFAULT 1 CHECK (moq >= 1),
        stock_qty INTEGER NOT NULL DEFAULT 0 CHECK (stock_qty >= 0),
        lead_time_days INTEGER NOT NULL DEFAULT 1 CHECK (lead_time_days >= 0 AND lead_time_days <= 30),
        origin_region TEXT NOT NULL DEFAULT '',
        tags TEXT NOT NULL DEFAULT '',
        is_organic INTEGER NOT NULL DEFAULT 0 CHECK (is_organic IN (0, 1)),
        is_local INTEGER NOT NULL DEFAULT 0 CHECK (is_local IN (0, 1)),
        is_active INTEGER NOT NULL DEFAULT 1 CHECK (is_active IN (0, 1)),
        image_url TEXT NOT NULL DEFAULT '',
        created_at TEXT NOT NULL,
        updated_at TEXT NOT NULL,
        UNIQUE (supplier_id, sku)
    );
    """,
    # 8. price_tiers
    """
    CREATE TABLE IF NOT EXISTS price_tiers (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        product_id INTEGER NOT NULL REFERENCES products(id) ON DELETE CASCADE,
        min_qty INTEGER NOT NULL CHECK (min_qty >= 2),
        unit_price_cents INTEGER NOT NULL CHECK (unit_price_cents > 0),
        UNIQUE (product_id, min_qty)
    );
    """,
    # 9. cart_items
    """
    CREATE TABLE IF NOT EXISTS cart_items (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        restaurant_id INTEGER NOT NULL REFERENCES restaurants(id) ON DELETE CASCADE,
        product_id INTEGER NOT NULL REFERENCES products(id) ON DELETE CASCADE,
        qty INTEGER NOT NULL CHECK (qty >= 1),
        note TEXT NOT NULL DEFAULT '',
        updated_at TEXT NOT NULL,
        UNIQUE (restaurant_id, product_id)
    );
    """,
    # 10. purchase_orders
    """
    CREATE TABLE IF NOT EXISTS purchase_orders (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        po_number TEXT NOT NULL UNIQUE,
        restaurant_id INTEGER NOT NULL REFERENCES restaurants(id) ON DELETE RESTRICT,
        supplier_id INTEGER NOT NULL REFERENCES suppliers(id) ON DELETE RESTRICT,
        rfq_quote_id INTEGER,
        status TEXT NOT NULL DEFAULT 'pending'
            CHECK (status IN ('pending', 'confirmed', 'preparing', 'shipped', 'delivered', 'cancelled')),
        currency TEXT NOT NULL DEFAULT 'USD',
        subtotal_cents INTEGER NOT NULL CHECK (subtotal_cents >= 0),
        tax_cents INTEGER NOT NULL CHECK (tax_cents >= 0),
        delivery_fee_cents INTEGER NOT NULL CHECK (delivery_fee_cents >= 0),
        total_cents INTEGER NOT NULL CHECK (total_cents >= 0),
        requested_delivery_date TEXT,
        delivery_address TEXT NOT NULL DEFAULT '',
        notes TEXT NOT NULL DEFAULT '',
        tracking_note TEXT NOT NULL DEFAULT '',
        cancel_reason TEXT NOT NULL DEFAULT '',
        supplier_snapshot_name TEXT NOT NULL,
        restaurant_snapshot_name TEXT NOT NULL,
        delivered_at TEXT,
        cancelled_at TEXT,
        created_at TEXT NOT NULL,
        updated_at TEXT NOT NULL
    );
    """,
    # 11. order_items
    """
    CREATE TABLE IF NOT EXISTS order_items (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        order_id INTEGER NOT NULL REFERENCES purchase_orders(id) ON DELETE CASCADE,
        product_id INTEGER REFERENCES products(id) ON DELETE SET NULL,
        sku_snapshot TEXT NOT NULL,
        name_snapshot TEXT NOT NULL,
        unit_snapshot TEXT NOT NULL,
        qty INTEGER NOT NULL CHECK (qty >= 1),
        unit_price_cents INTEGER NOT NULL CHECK (unit_price_cents > 0),
        tier_min_qty_applied INTEGER,
        tax_rate_bps INTEGER NOT NULL DEFAULT 0 CHECK (tax_rate_bps >= 0 AND tax_rate_bps <= 3000),
        tax_cents INTEGER NOT NULL CHECK (tax_cents >= 0),
        line_subtotal_cents INTEGER NOT NULL CHECK (line_subtotal_cents >= 0),
        line_total_cents INTEGER NOT NULL CHECK (line_total_cents >= 0)
    );
    """,
    # 12. order_events
    """
    CREATE TABLE IF NOT EXISTS order_events (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        order_id INTEGER NOT NULL REFERENCES purchase_orders(id) ON DELETE CASCADE,
        actor_user_id INTEGER REFERENCES users(id) ON DELETE SET NULL,
        actor_role TEXT NOT NULL,
        from_status TEXT,
        to_status TEXT NOT NULL,
        note TEXT NOT NULL DEFAULT '',
        created_at TEXT NOT NULL
    );
    """,
    # 13. invoices
    """
    CREATE TABLE IF NOT EXISTS invoices (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        invoice_number TEXT NOT NULL UNIQUE,
        order_id INTEGER NOT NULL UNIQUE REFERENCES purchase_orders(id) ON DELETE CASCADE,
        restaurant_id INTEGER NOT NULL REFERENCES restaurants(id) ON DELETE RESTRICT,
        supplier_id INTEGER NOT NULL REFERENCES suppliers(id) ON DELETE RESTRICT,
        status TEXT NOT NULL DEFAULT 'unpaid'
            CHECK (status IN ('unpaid', 'pending', 'paid', 'failed', 'void')),
        currency TEXT NOT NULL DEFAULT 'USD',
        subtotal_cents INTEGER NOT NULL CHECK (subtotal_cents >= 0),
        tax_cents INTEGER NOT NULL CHECK (tax_cents >= 0),
        delivery_fee_cents INTEGER NOT NULL CHECK (delivery_fee_cents >= 0),
        total_cents INTEGER NOT NULL CHECK (total_cents >= 0),
        payment_intent_id TEXT,
        payment_provider TEXT NOT NULL DEFAULT 'sandbox',
        due_date TEXT,
        paid_at TEXT,
        voided_at TEXT,
        created_at TEXT NOT NULL,
        updated_at TEXT NOT NULL
    );
    """,
    # 14. webhook_events
    """
    CREATE TABLE IF NOT EXISTS webhook_events (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        event_id TEXT NOT NULL UNIQUE,
        provider TEXT NOT NULL DEFAULT 'sandbox',
        event_type TEXT NOT NULL,
        signature_valid INTEGER NOT NULL CHECK (signature_valid IN (0, 1)),
        payload_json TEXT NOT NULL,
        invoice_id INTEGER REFERENCES invoices(id) ON DELETE SET NULL,
        processed_status TEXT NOT NULL DEFAULT 'processed',
        received_at TEXT NOT NULL
    );
    """,
    # 15. idempotency_keys
    """
    CREATE TABLE IF NOT EXISTS idempotency_keys (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
        endpoint TEXT NOT NULL,
        idempotency_key TEXT NOT NULL,
        request_hash TEXT NOT NULL,
        response_status INTEGER NOT NULL,
        response_json TEXT NOT NULL,
        created_at TEXT NOT NULL,
        UNIQUE (user_id, endpoint, idempotency_key)
    );
    """,
    # 16. rfqs
    """
    CREATE TABLE IF NOT EXISTS rfqs (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        rfq_number TEXT NOT NULL UNIQUE,
        restaurant_id INTEGER NOT NULL REFERENCES restaurants(id) ON DELETE CASCADE,
        target_supplier_id INTEGER REFERENCES suppliers(id) ON DELETE SET NULL,
        title TEXT NOT NULL,
        description TEXT NOT NULL DEFAULT '',
        needed_by_date TEXT,
        status TEXT NOT NULL DEFAULT 'open'
            CHECK (status IN ('open', 'quoted', 'accepted', 'closed', 'cancelled')),
        accepted_quote_id INTEGER,
        created_order_id INTEGER REFERENCES purchase_orders(id) ON DELETE SET NULL,
        created_at TEXT NOT NULL,
        updated_at TEXT NOT NULL
    );
    """,
    # 17. rfq_items
    """
    CREATE TABLE IF NOT EXISTS rfq_items (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        rfq_id INTEGER NOT NULL REFERENCES rfqs(id) ON DELETE CASCADE,
        product_name TEXT NOT NULL,
        category_id INTEGER REFERENCES categories(id) ON DELETE SET NULL,
        unit TEXT NOT NULL,
        qty INTEGER NOT NULL CHECK (qty >= 1),
        target_unit_price_cents INTEGER CHECK (target_unit_price_cents IS NULL OR target_unit_price_cents > 0),
        notes TEXT NOT NULL DEFAULT ''
    );
    """,
    # 18. rfq_quotes
    """
    CREATE TABLE IF NOT EXISTS rfq_quotes (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        rfq_id INTEGER NOT NULL REFERENCES rfqs(id) ON DELETE CASCADE,
        supplier_id INTEGER NOT NULL REFERENCES suppliers(id) ON DELETE CASCADE,
        status TEXT NOT NULL DEFAULT 'submitted'
            CHECK (status IN ('submitted', 'accepted', 'rejected', 'withdrawn')),
        currency TEXT NOT NULL DEFAULT 'USD',
        subtotal_cents INTEGER NOT NULL CHECK (subtotal_cents >= 0),
        tax_cents INTEGER NOT NULL CHECK (tax_cents >= 0),
        delivery_fee_cents INTEGER NOT NULL DEFAULT 0 CHECK (delivery_fee_cents >= 0),
        total_cents INTEGER NOT NULL CHECK (total_cents >= 0),
        lead_time_days INTEGER NOT NULL DEFAULT 2 CHECK (lead_time_days >= 0 AND lead_time_days <= 60),
        valid_until TEXT,
        message TEXT NOT NULL DEFAULT '',
        created_at TEXT NOT NULL,
        updated_at TEXT NOT NULL,
        UNIQUE (rfq_id, supplier_id)
    );
    """,
    # 19. rfq_quote_items
    """
    CREATE TABLE IF NOT EXISTS rfq_quote_items (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        quote_id INTEGER NOT NULL REFERENCES rfq_quotes(id) ON DELETE CASCADE,
        rfq_item_id INTEGER NOT NULL REFERENCES rfq_items(id) ON DELETE CASCADE,
        product_id INTEGER REFERENCES products(id) ON DELETE SET NULL,
        unit_price_cents INTEGER NOT NULL CHECK (unit_price_cents > 0),
        qty INTEGER NOT NULL CHECK (qty >= 1),
        line_subtotal_cents INTEGER NOT NULL CHECK (line_subtotal_cents >= 0),
        notes TEXT NOT NULL DEFAULT '',
        UNIQUE (quote_id, rfq_item_id)
    );
    """,
    # 20. par_lists
    """
    CREATE TABLE IF NOT EXISTS par_lists (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        restaurant_id INTEGER NOT NULL REFERENCES restaurants(id) ON DELETE CASCADE,
        name TEXT NOT NULL,
        description TEXT NOT NULL DEFAULT '',
        frequency TEXT NOT NULL DEFAULT 'weekly'
            CHECK (frequency IN ('daily', 'twice_weekly', 'weekly', 'biweekly', 'monthly', 'custom')),
        created_at TEXT NOT NULL,
        updated_at TEXT NOT NULL
    );
    """,
    # 21. par_list_items
    """
    CREATE TABLE IF NOT EXISTS par_list_items (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        par_list_id INTEGER NOT NULL REFERENCES par_lists(id) ON DELETE CASCADE,
        product_id INTEGER NOT NULL REFERENCES products(id) ON DELETE CASCADE,
        par_qty INTEGER NOT NULL CHECK (par_qty >= 1),
        on_hand_qty INTEGER NOT NULL DEFAULT 0 CHECK (on_hand_qty >= 0),
        notes TEXT NOT NULL DEFAULT '',
        UNIQUE (par_list_id, product_id)
    );
    """,
    # 22. message_threads
    """
    CREATE TABLE IF NOT EXISTS message_threads (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        subject TEXT NOT NULL,
        restaurant_id INTEGER NOT NULL REFERENCES restaurants(id) ON DELETE CASCADE,
        supplier_id INTEGER NOT NULL REFERENCES suppliers(id) ON DELETE CASCADE,
        order_id INTEGER REFERENCES purchase_orders(id) ON DELETE SET NULL,
        rfq_id INTEGER REFERENCES rfqs(id) ON DELETE SET NULL,
        last_message_at TEXT NOT NULL,
        created_at TEXT NOT NULL
    );
    """,
    # 23. messages
    """
    CREATE TABLE IF NOT EXISTS messages (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        thread_id INTEGER NOT NULL REFERENCES message_threads(id) ON DELETE CASCADE,
        sender_user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
        sender_role TEXT NOT NULL,
        body TEXT NOT NULL,
        read_by_restaurant INTEGER NOT NULL DEFAULT 0 CHECK (read_by_restaurant IN (0, 1)),
        read_by_supplier INTEGER NOT NULL DEFAULT 0 CHECK (read_by_supplier IN (0, 1)),
        created_at TEXT NOT NULL
    );
    """,
    # 24. notifications
    """
    CREATE TABLE IF NOT EXISTS notifications (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
        category TEXT NOT NULL DEFAULT 'general',
        title TEXT NOT NULL,
        body TEXT NOT NULL,
        link_url TEXT NOT NULL DEFAULT '',
        is_read INTEGER NOT NULL DEFAULT 0 CHECK (is_read IN (0, 1)),
        created_at TEXT NOT NULL
    );
    """,
    # 25. reviews
    """
    CREATE TABLE IF NOT EXISTS reviews (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        order_id INTEGER NOT NULL UNIQUE REFERENCES purchase_orders(id) ON DELETE CASCADE,
        restaurant_id INTEGER NOT NULL REFERENCES restaurants(id) ON DELETE CASCADE,
        supplier_id INTEGER NOT NULL REFERENCES suppliers(id) ON DELETE CASCADE,
        rating INTEGER NOT NULL CHECK (rating >= 1 AND rating <= 5),
        quality_rating INTEGER CHECK (quality_rating IS NULL OR (quality_rating >= 1 AND quality_rating <= 5)),
        delivery_rating INTEGER CHECK (delivery_rating IS NULL OR (delivery_rating >= 1 AND delivery_rating <= 5)),
        value_rating INTEGER CHECK (value_rating IS NULL OR (value_rating >= 1 AND value_rating <= 5)),
        comment TEXT NOT NULL DEFAULT '',
        supplier_reply TEXT NOT NULL DEFAULT '',
        supplier_replied_at TEXT,
        is_hidden INTEGER NOT NULL DEFAULT 0 CHECK (is_hidden IN (0, 1)),
        moderation_note TEXT NOT NULL DEFAULT '',
        created_at TEXT NOT NULL,
        updated_at TEXT NOT NULL
    );
    """,
    # Indexes
    "CREATE INDEX IF NOT EXISTS idx_sessions_user_id ON sessions(user_id);",
    "CREATE INDEX IF NOT EXISTS idx_sessions_expires_at ON sessions(expires_at);",
    "CREATE INDEX IF NOT EXISTS idx_products_supplier ON products(supplier_id);",
    "CREATE INDEX IF NOT EXISTS idx_products_category ON products(category_id);",
    "CREATE INDEX IF NOT EXISTS idx_products_active ON products(is_active);",
    "CREATE INDEX IF NOT EXISTS idx_price_tiers_product ON price_tiers(product_id);",
    "CREATE INDEX IF NOT EXISTS idx_cart_items_restaurant ON cart_items(restaurant_id);",
    "CREATE INDEX IF NOT EXISTS idx_orders_restaurant ON purchase_orders(restaurant_id);",
    "CREATE INDEX IF NOT EXISTS idx_orders_supplier ON purchase_orders(supplier_id);",
    "CREATE INDEX IF NOT EXISTS idx_orders_status ON purchase_orders(status);",
    "CREATE INDEX IF NOT EXISTS idx_orders_created ON purchase_orders(created_at);",
    "CREATE INDEX IF NOT EXISTS idx_order_items_order ON order_items(order_id);",
    "CREATE INDEX IF NOT EXISTS idx_order_events_order ON order_events(order_id);",
    "CREATE INDEX IF NOT EXISTS idx_invoices_order ON invoices(order_id);",
    "CREATE INDEX IF NOT EXISTS idx_invoices_restaurant ON invoices(restaurant_id);",
    "CREATE INDEX IF NOT EXISTS idx_invoices_supplier ON invoices(supplier_id);",
    "CREATE INDEX IF NOT EXISTS idx_invoices_payment_intent ON invoices(payment_intent_id);",
    "CREATE INDEX IF NOT EXISTS idx_rfqs_restaurant ON rfqs(restaurant_id);",
    "CREATE INDEX IF NOT EXISTS idx_rfqs_status ON rfqs(status);",
    "CREATE INDEX IF NOT EXISTS idx_rfq_quotes_rfq ON rfq_quotes(rfq_id);",
    "CREATE INDEX IF NOT EXISTS idx_rfq_quotes_supplier ON rfq_quotes(supplier_id);",
    "CREATE INDEX IF NOT EXISTS idx_threads_restaurant ON message_threads(restaurant_id);",
    "CREATE INDEX IF NOT EXISTS idx_threads_supplier ON message_threads(supplier_id);",
    "CREATE INDEX IF NOT EXISTS idx_messages_thread ON messages(thread_id);",
    "CREATE INDEX IF NOT EXISTS idx_notifications_user_read ON notifications(user_id, is_read);",
    "CREATE INDEX IF NOT EXISTS idx_reviews_supplier ON reviews(supplier_id, is_hidden);",
)


def init_schema(conn: sqlite3.Connection) -> None:
    """Apply idempotent DDL and record schema version."""
    for statement in SCHEMA_STATEMENTS:
        conn.execute(statement)
    conn.execute(
        "INSERT OR IGNORE INTO schema_version (version, applied_at) VALUES (?, ?);",
        (SCHEMA_VERSION, utc_now_iso()),
    )
