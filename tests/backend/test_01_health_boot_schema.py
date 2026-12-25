"""Layer 1: Health, cold-start boot, SQLite schema/WAL, idempotent seeding, security headers, SPA."""

from __future__ import annotations

import time
from pathlib import Path

from tests.backend.conftest import TEST_ARTIFACTS_ROOT, ApiClient, LiveServer

EXPECTED_TABLES = {
    "schema_version",
    "users",
    "sessions",
    "restaurants",
    "suppliers",
    "categories",
    "products",
    "price_tiers",
    "cart_items",
    "purchase_orders",
    "order_items",
    "order_events",
    "invoices",
    "webhook_events",
    "idempotency_keys",
    "rfqs",
    "rfq_items",
    "rfq_quotes",
    "rfq_quote_items",
    "par_lists",
    "par_list_items",
    "message_threads",
    "messages",
    "notifications",
    "reviews",
}


def test_health_endpoint_and_security_headers(client: ApiClient) -> None:
    resp = client.get("/api/health")
    assert resp.status == 200
    data = resp.json()
    assert data["status"] == "ok"
    assert data["service"] == "pantrybridge"
    assert data["sandbox_mode"] is True
    assert data["schema_version"] >= 1
    assert data["timestamp"].endswith("Z")

    assert resp.header("X-Content-Type-Options") == "nosniff"
    assert resp.header("X-Frame-Options") == "DENY"
    assert resp.header("Referrer-Policy") == "strict-origin-when-cross-origin"
    assert "no-store" in resp.header("Cache-Control")


def test_sqlite_wal_foreign_keys_and_all_25_tables(server: LiveServer) -> None:
    conn = server.connect_db()
    try:
        mode = conn.execute("PRAGMA journal_mode;").fetchone()[0]
        assert str(mode).lower() == "wal"

        fk_violations = conn.execute("PRAGMA foreign_key_check;").fetchall()
        assert fk_violations == []

        rows = conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%';"
        ).fetchall()
        tables = {r["name"] for r in rows}
        missing = EXPECTED_TABLES - tables
        assert not missing, f"Missing SQLite tables: {sorted(missing)}"
        assert len(tables) == 25
    finally:
        conn.close()


def test_idempotent_seed_on_second_restart() -> None:
    run_dir = TEST_ARTIFACTS_ROOT / f"seed_restart_{time.time_ns()}"
    srv1 = LiveServer(run_dir)
    srv1.start()
    try:
        conn = srv1.connect_db()
        try:
            counts_first = {
                tbl: conn.execute(f"SELECT COUNT(*) FROM {tbl};").fetchone()[0]
                for tbl in ("users", "restaurants", "suppliers", "categories", "products", "purchase_orders", "rfqs", "par_lists")
            }
        finally:
            conn.close()
    finally:
        srv1.stop()

    assert counts_first["users"] == 11  # 1 admin + 4 restaurants + 6 suppliers
    assert counts_first["restaurants"] == 4
    assert counts_first["suppliers"] == 6
    assert counts_first["categories"] == 8
    assert counts_first["products"] == 32

    # Second boot against the exact same SQLite DB must not duplicate seed rows
    srv2 = LiveServer(run_dir)
    srv2.start()
    try:
        conn = srv2.connect_db()
        try:
            counts_second = {
                tbl: conn.execute(f"SELECT COUNT(*) FROM {tbl};").fetchone()[0]
                for tbl in counts_first
            }
        finally:
            conn.close()
    finally:
        srv2.stop()

    assert counts_second == counts_first


def test_spa_static_serving_csp_and_unknown_api_404(server: LiveServer, client: ApiClient) -> None:
    dist_index = Path(__file__).resolve().parents[2] / "frontend" / "dist" / "index.html"
    resp = client.get("/")
    assert resp.status == 200
    assert resp.header("X-Content-Type-Options") == "nosniff"
    assert resp.header("X-Frame-Options") == "DENY"
    assert resp.header("Referrer-Policy") == "strict-origin-when-cross-origin"
    csp = resp.header("Content-Security-Policy")
    assert "default-src 'self'" in csp
    assert "frame-ancestors 'none'" in csp

    if dist_index.is_file():
        assert "html" in resp.header("Content-Type").lower()
        assert "<!doctype html>" in resp.text.lower() or "<html" in resp.text.lower()

    api_404 = client.get("/api/does-not-exist-route")
    assert api_404.status == 404
    err = api_404.json()
    assert err["error"]["code"] == "NOT_FOUND"

    # Encoded path traversal attempt must never leak backend files
    traversal = client.get("/..%2Fbackend%2Fconfig.py")
    assert traversal.status in (200, 403, 404)
    assert "load_or_create_secret" not in traversal.text
