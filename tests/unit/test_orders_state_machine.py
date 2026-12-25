"""Exhaustive unit tests for backend/services/orders.py state machine & validation helpers."""

from __future__ import annotations

import re
import sqlite3
from dataclasses import dataclass
from typing import Any

import pytest

from backend.errors import AppError
from backend.schema import init_schema
from backend.security import AuthUser
from backend.services.orders import (
    PO_TRANSITIONS,
    generate_doc_number,
    transition_order_status,
)

ALL_STATUSES = ("pending", "confirmed", "preparing", "shipped", "delivered", "cancelled")
ALL_ROLES = ("restaurant", "supplier", "admin")


@dataclass
class _StubEmail:
    sent: list[dict[str, Any]]

    def send_email(
        self,
        to_email: str,
        subject: str,
        html_body: str,
        text_body: str,
        category: str = "general",
    ) -> None:
        self.sent.append(
            {
                "to_email": to_email,
                "subject": subject,
                "html_body": html_body,
                "text_body": text_body,
                "category": category,
            }
        )


@dataclass
class _StubIntegrations:
    email: _StubEmail


def _make_db_with_order(
    *,
    status: str = "pending",
    invoice_status: str = "unpaid",
    rfq_quote_id: int | None = None,
    initial_stock: int = 50,
    order_qty: int = 5,
) -> tuple[sqlite3.Connection, int, int, int, dict[str, AuthUser]]:
    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    init_schema(conn)

    now = "2026-12-24T12:00:00Z"
    conn.execute(
        "INSERT INTO users (email, password_hash, full_name, role, created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?);",
        ("rest@example.com", "hash", "Chef Owner", "restaurant", now, now),
    )
    rest_user_id = conn.execute("SELECT last_insert_rowid();").fetchone()[0]
    conn.execute(
        "INSERT INTO users (email, password_hash, full_name, role, created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?);",
        ("sup@example.com", "hash", "Farm Rep", "supplier", now, now),
    )
    sup_user_id = conn.execute("SELECT last_insert_rowid();").fetchone()[0]
    conn.execute(
        "INSERT INTO users (email, password_hash, full_name, role, created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?);",
        ("admin@example.com", "hash", "Admin User", "admin", now, now),
    )
    admin_user_id = conn.execute("SELECT last_insert_rowid();").fetchone()[0]

    conn.execute(
        "INSERT INTO restaurants (user_id, business_name, created_at, updated_at) VALUES (?, ?, ?, ?);",
        (rest_user_id, "Bistro One", now, now),
    )
    rest_id = conn.execute("SELECT last_insert_rowid();").fetchone()[0]

    conn.execute(
        "INSERT INTO suppliers (user_id, business_name, slug, verification_status, created_at, updated_at) VALUES (?, ?, ?, 'verified', ?, ?);",
        (sup_user_id, "Valley Greens", "valley-greens", now, now),
    )
    sup_id = conn.execute("SELECT last_insert_rowid();").fetchone()[0]

    conn.execute(
        "INSERT INTO categories (slug, name, sort_order) VALUES ('produce', 'Produce', 1);"
    )
    cat_id = conn.execute("SELECT last_insert_rowid();").fetchone()[0]

    conn.execute(
        """
        INSERT INTO products (supplier_id, category_id, sku, name, unit, base_price_cents, stock_qty, created_at, updated_at)
        VALUES (?, ?, 'TOM-1', 'Heirloom Tomatoes', 'case', 4000, ?, ?, ?);
        """,
        (sup_id, cat_id, initial_stock, now, now),
    )
    product_id = conn.execute("SELECT last_insert_rowid();").fetchone()[0]

    conn.execute(
        """
        INSERT INTO purchase_orders (
            po_number, restaurant_id, supplier_id, rfq_quote_id, status,
            subtotal_cents, tax_cents, delivery_fee_cents, total_cents,
            supplier_snapshot_name, restaurant_snapshot_name, created_at, updated_at
        ) VALUES ('PO-TEST-0001', ?, ?, ?, ?, 20000, 1600, 0, 21600, 'Valley Greens', 'Bistro One', ?, ?);
        """,
        (rest_id, sup_id, rfq_quote_id, status, now, now),
    )
    order_id = conn.execute("SELECT last_insert_rowid();").fetchone()[0]

    conn.execute(
        """
        INSERT INTO order_items (
            order_id, product_id, sku_snapshot, name_snapshot, unit_snapshot,
            qty, unit_price_cents, tax_rate_bps, tax_cents, line_subtotal_cents, line_total_cents
        ) VALUES (?, ?, 'TOM-1', 'Heirloom Tomatoes', 'case', ?, 4000, 800, 1600, 20000, 21600);
        """,
        (order_id, product_id, order_qty),
    )

    conn.execute(
        """
        INSERT INTO invoices (
            invoice_number, order_id, restaurant_id, supplier_id, status,
            subtotal_cents, tax_cents, delivery_fee_cents, total_cents, created_at, updated_at
        ) VALUES ('INV-TEST-0001', ?, ?, ?, ?, 20000, 1600, 0, 21600, ?, ?);
        """,
        (order_id, rest_id, sup_id, invoice_status, now, now),
    )
    invoice_id = conn.execute("SELECT last_insert_rowid();").fetchone()[0]

    users = {
        "restaurant": AuthUser(
            id=rest_user_id, email="rest@example.com", full_name="Chef Owner",
            role="restaurant", is_active=True, restaurant_id=rest_id,
        ),
        "supplier": AuthUser(
            id=sup_user_id, email="sup@example.com", full_name="Farm Rep",
            role="supplier", is_active=True, supplier_id=sup_id,
        ),
        "admin": AuthUser(
            id=admin_user_id, email="admin@example.com", full_name="Admin User",
            role="admin", is_active=True,
        ),
    }
    return conn, order_id, product_id, invoice_id, users


class TestPOTransitionsContract:
    def test_exact_state_machine_keys_and_terminal_states(self) -> None:
        assert set(PO_TRANSITIONS.keys()) == set(ALL_STATUSES)
        assert PO_TRANSITIONS["delivered"] == {}
        assert PO_TRANSITIONS["cancelled"] == {}

    def test_exact_role_authorization_table(self) -> None:
        expected = {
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
        assert PO_TRANSITIONS == expected


class TestTransitionOrderStatusMatrix:
    @pytest.mark.parametrize("from_status", ALL_STATUSES)
    @pytest.mark.parametrize("to_status", ALL_STATUSES)
    @pytest.mark.parametrize("role", ALL_ROLES)
    def test_full_cartesian_matrix_108_pairs(
        self, from_status: str, to_status: str, role: str
    ) -> None:
        conn, order_id, _, _, users = _make_db_with_order(status=from_status)
        integrations = _StubIntegrations(email=_StubEmail(sent=[]))
        try:
            allowed_roles = PO_TRANSITIONS[from_status].get(to_status)
            if allowed_roles is None:
                with pytest.raises(AppError) as exc_info:
                    transition_order_status(conn, integrations, order_id, users[role], to_status)
                assert exc_info.value.status_code == 409
                assert exc_info.value.code == "INVALID_STATUS_TRANSITION"
                # DB status must remain unchanged after failed transition.
                row = conn.execute("SELECT status FROM purchase_orders WHERE id = ?;", (order_id,)).fetchone()
                assert row["status"] == from_status
                assert integrations.email.sent == []
            elif role not in allowed_roles:
                with pytest.raises(AppError) as exc_info:
                    transition_order_status(conn, integrations, order_id, users[role], to_status)
                assert exc_info.value.status_code == 403
                assert exc_info.value.code == "FORBIDDEN"
                row = conn.execute("SELECT status FROM purchase_orders WHERE id = ?;", (order_id,)).fetchone()
                assert row["status"] == from_status
                assert integrations.email.sent == []
            else:
                detail = transition_order_status(conn, integrations, order_id, users[role], to_status)
                assert detail["status"] == to_status
                assert len(detail["events"]) == 1
                evt = detail["events"][0]
                assert evt["from_status"] == from_status
                assert evt["to_status"] == to_status
                assert evt["actor_role"] == role
                if to_status == "delivered":
                    assert detail["delivered_at"] is not None
                if to_status == "cancelled":
                    assert detail["cancelled_at"] is not None
                assert len(integrations.email.sent) == 1
        finally:
            conn.close()

    def test_unknown_order_raises_404(self) -> None:
        conn, _, _, _, users = _make_db_with_order()
        integrations = _StubIntegrations(email=_StubEmail(sent=[]))
        try:
            with pytest.raises(AppError) as exc_info:
                transition_order_status(conn, integrations, 99999, users["admin"], "confirmed")
            assert exc_info.value.status_code == 404
            assert exc_info.value.code == "ORDER_NOT_FOUND"
        finally:
            conn.close()

    def test_unknown_target_status_raises_409(self) -> None:
        conn, order_id, _, _, users = _make_db_with_order(status="pending")
        integrations = _StubIntegrations(email=_StubEmail(sent=[]))
        try:
            with pytest.raises(AppError) as exc_info:
                transition_order_status(conn, integrations, order_id, users["admin"], "archived")
            assert exc_info.value.status_code == 409
            assert exc_info.value.code == "INVALID_STATUS_TRANSITION"
        finally:
            conn.close()

    def test_cross_tenant_ownership_rejected_before_status_check(self) -> None:
        conn, order_id, _, _, _ = _make_db_with_order(status="pending")
        integrations = _StubIntegrations(email=_StubEmail(sent=[]))
        other_restaurant = AuthUser(
            id=901, email="other@rest.test", full_name="Other Chef",
            role="restaurant", is_active=True, restaurant_id=999,
        )
        other_supplier = AuthUser(
            id=902, email="other@sup.test", full_name="Other Farm",
            role="supplier", is_active=True, supplier_id=888,
        )
        try:
            with pytest.raises(AppError) as exc_r:
                transition_order_status(conn, integrations, order_id, other_restaurant, "cancelled")
            assert exc_r.value.status_code == 403
            assert exc_r.value.code == "FORBIDDEN"

            with pytest.raises(AppError) as exc_s:
                transition_order_status(conn, integrations, order_id, other_supplier, "confirmed")
            assert exc_s.value.status_code == 403
            assert exc_s.value.code == "FORBIDDEN"
        finally:
            conn.close()


class TestCancellationSideEffects:
    @pytest.mark.parametrize("inv_status", ["unpaid", "pending", "failed"])
    def test_cancel_catalog_order_restores_stock_and_voids_open_invoice(
        self, inv_status: str
    ) -> None:
        conn, order_id, product_id, invoice_id, users = _make_db_with_order(
            status="pending", invoice_status=inv_status, initial_stock=10, order_qty=4
        )
        integrations = _StubIntegrations(email=_StubEmail(sent=[]))
        try:
            detail = transition_order_status(
                conn, integrations, order_id, users["restaurant"], "cancelled",
                cancel_reason="  Menu changed  ",
            )
            assert detail["status"] == "cancelled"
            assert detail["cancel_reason"] == "Menu changed"
            assert detail["invoice_status"] == "void"
            stock = conn.execute("SELECT stock_qty FROM products WHERE id = ?;", (product_id,)).fetchone()["stock_qty"]
            assert stock == 14
            inv = conn.execute("SELECT status, voided_at FROM invoices WHERE id = ?;", (invoice_id,)).fetchone()
            assert inv["status"] == "void"
            assert inv["voided_at"] is not None
        finally:
            conn.close()

    def test_cancel_preserves_paid_invoice(self) -> None:
        conn, order_id, _, invoice_id, users = _make_db_with_order(
            status="confirmed", invoice_status="paid", initial_stock=10, order_qty=3
        )
        integrations = _StubIntegrations(email=_StubEmail(sent=[]))
        try:
            transition_order_status(conn, integrations, order_id, users["supplier"], "cancelled")
            inv = conn.execute("SELECT status, voided_at FROM invoices WHERE id = ?;", (invoice_id,)).fetchone()
            assert inv["status"] == "paid"
            assert inv["voided_at"] is None
        finally:
            conn.close()

    def test_cancel_rfq_order_does_not_restore_catalog_stock(self) -> None:
        conn, order_id, product_id, _, users = _make_db_with_order(
            status="pending", rfq_quote_id=77, initial_stock=10, order_qty=4
        )
        integrations = _StubIntegrations(email=_StubEmail(sent=[]))
        try:
            transition_order_status(conn, integrations, order_id, users["supplier"], "cancelled")
            stock = conn.execute("SELECT stock_qty FROM products WHERE id = ?;", (product_id,)).fetchone()["stock_qty"]
            assert stock == 10
        finally:
            conn.close()

    def test_tracking_note_preserved_and_admin_notifies_both_parties(self) -> None:
        conn, order_id, _, _, users = _make_db_with_order(status="preparing")
        integrations = _StubIntegrations(email=_StubEmail(sent=[]))
        try:
            detail = transition_order_status(
                conn, integrations, order_id, users["admin"], "shipped",
                tracking_note="  Van #4, ETA 7am  ",
            )
            assert detail["tracking_note"] == "Van #4, ETA 7am"
            assert detail["events"][0]["note"] == "Van #4, ETA 7am"
            notifs = conn.execute("SELECT user_id FROM notifications ORDER BY id ASC;").fetchall()
            assert len(notifs) == 2
        finally:
            conn.close()


class TestGenerateDocNumber:
    def test_format_and_uniqueness(self) -> None:
        pattern = re.compile(r"^PO-\d{8}-[0-9A-F]{6}$")
        generated = {generate_doc_number("PO") for _ in range(50)}
        assert len(generated) == 50
        for doc in generated:
            assert pattern.match(doc)
        assert generate_doc_number("INV").startswith("INV-")
