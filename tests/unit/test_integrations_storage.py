"""Exhaustive unit tests for integrations/storage.py."""

from __future__ import annotations

from pathlib import Path

import pytest

from integrations.storage import (
    LocalStorageAdapter,
    S3StorageAdapter,
    render_invoice_html,
)
from integrations.types import IntegrationError


class TestLocalStorageAdapter:
    def test_init_rejects_empty_storage_dir(self) -> None:
        with pytest.raises(ValueError, match="storage_dir"):
            LocalStorageAdapter("   ")

    def test_save_and_read_round_trip_nested_binary_empty_and_overwrite(
        self, unit_tmp_dir: Path
    ) -> None:
        store_dir = unit_tmp_dir / "storage"
        adapter = LocalStorageAdapter(str(store_dir))

        obj = adapter.save_bytes("invoices/2026/inv_1.bin", b"\x00\x01\xffhello", "application/octet-stream")
        assert obj.key == "invoices/2026/inv_1.bin"
        assert obj.size_bytes == 8
        assert obj.content_type == "application/octet-stream"
        assert obj.provider == "local"
        assert adapter.read_bytes("invoices/2026/inv_1.bin") == b"\x00\x01\xffhello"

        # Overwrite with bytearray and verify no temp files remain.
        adapter.save_bytes("invoices/2026/inv_1.bin", bytearray(b"updated"), "text/plain")
        assert adapter.read_bytes("invoices/2026/inv_1.bin") == b"updated"
        assert list(store_dir.rglob("*.tmp")) == []

        # Empty bytes round-trip.
        adapter.save_bytes("empty.txt", b"")
        assert adapter.read_bytes("empty.txt") == b""

    def test_read_missing_key_raises_file_not_found(self, unit_tmp_dir: Path) -> None:
        adapter = LocalStorageAdapter(str(unit_tmp_dir / "storage"))
        with pytest.raises(FileNotFoundError):
            adapter.read_bytes("does/not/exist.pdf")

    def test_save_rejects_non_bytes_data(self, unit_tmp_dir: Path) -> None:
        adapter = LocalStorageAdapter(str(unit_tmp_dir / "storage"))
        with pytest.raises(TypeError):
            adapter.save_bytes("a.txt", "string-not-bytes")  # type: ignore[arg-type]

    @pytest.mark.parametrize(
        "bad_key",
        [
            "",
            "   ",
            "../escape.txt",
            "a/../../escape.txt",
            "a/../b.txt",
            "./relative.txt",
            "a//double.txt",
            "trailing/",
            "/etc/passwd",
            "\\windows\\path",
            "a\\b.txt",
            "bad\x00key.txt",
            "C:/windows/system32/cmd.exe",
            "D:secret.txt",
            None,
            123,
        ],
    )
    def test_rejects_path_traversal_and_invalid_keys(
        self, unit_tmp_dir: Path, bad_key: object
    ) -> None:
        adapter = LocalStorageAdapter(str(unit_tmp_dir / "storage"))
        with pytest.raises(ValueError):
            adapter.save_bytes(bad_key, b"payload")  # type: ignore[arg-type]
        with pytest.raises(ValueError):
            adapter.read_bytes(bad_key)  # type: ignore[arg-type]

    def test_rejects_leaf_and_intermediate_symlink_escapes(self, unit_tmp_dir: Path) -> None:
        base = unit_tmp_dir / "storage"
        base.mkdir(parents=True)
        outside_dir = unit_tmp_dir / "outside"
        outside_dir.mkdir(parents=True)
        outside_file = outside_dir / "secret.txt"
        outside_file.write_bytes(b"SECRET")

        (base / "leaf_link.txt").symlink_to(outside_file)
        (base / "dir_link").symlink_to(outside_dir)

        adapter = LocalStorageAdapter(str(base))
        with pytest.raises(ValueError, match="symlink"):
            adapter.read_bytes("leaf_link.txt")
        with pytest.raises(ValueError, match="symlink"):
            adapter.save_bytes("leaf_link.txt", b"overwrite")
        with pytest.raises(ValueError, match="symlink"):
            adapter.read_bytes("dir_link/secret.txt")
        with pytest.raises(ValueError, match="symlink"):
            adapter.save_bytes("dir_link/new.txt", b"escape")


class TestRenderInvoiceHtml:
    def test_escapes_xss_quotes_and_ampersands_in_all_dynamic_fields(self) -> None:
        payload = {
            "invoice_number": 'INV-<script>alert(1)</script>&"q"',
            "order_number": "PO-<img src=x onerror=alert(2)>",
            "status": "paid",
            "currency": "USD",
            "issued_at": "2026-12-24T00:00:00Z",
            "due_date": "2027-01-07",
            "paid_at": "<b>now</b>",
            "notes": "Leave at back door & call 'Chef' <script>evil()</script>",
            "supplier": {
                "business_name": "Farm & Co <script>s()</script>",
                "address": '123 "Main" St',
                "email": "a&b@farm.test",
            },
            "restaurant": {
                "business_name": "Bistro 'O' <svg onload=x>",
                "city": "SF",
                "state": "CA",
                "postal_code": "94107",
                "email": "chef<1>@bistro.test",
            },
            "items": [
                {
                    "product_name": "Tomatoes <script>item()</script>",
                    "sku": 'SKU-"1"&2',
                    "unit": "case<x>",
                    "quantity": 3,
                    "unit_price_cents": 2500,
                    "line_total_cents": 7500,
                }
            ],
            "subtotal_cents": 7500,
            "delivery_fee_cents": 500,
            "tax_cents": 600,
            "total_cents": 8600,
        }
        doc = render_invoice_html(payload)
        assert 'http-equiv="Content-Security-Policy"' in doc
        assert "default-src 'none'" in doc
        # Raw unescaped payloads must never appear.
        for raw in ("<script>", "<img src=x", "<svg onload=", "<b>now</b>"):
            assert raw not in doc
        # Escaped text must appear.
        assert "&lt;script&gt;alert(1)&lt;/script&gt;&amp;&quot;q&quot;" in doc
        assert "Farm &amp; Co &lt;script&gt;s()&lt;/script&gt;" in doc
        assert "Bistro &#x27;O&#x27; &lt;svg onload=x&gt;" in doc
        assert "$25.00" in doc
        assert "$75.00" in doc
        assert "$5.00" in doc
        assert "$6.00" in doc
        assert "$86.00" in doc
        assert "badge-paid" in doc

    def test_formats_cents_currencies_empty_items_and_computed_totals(self) -> None:
        doc = render_invoice_html(
            {
                "invoice_number": "INV-2",
                "status": "void",
                "currency": "EUR",
                "items": [],
                "subtotal_cents": 123456,
                "delivery_fee_cents": 5,
                "tax_cents": -123,
            }
        )
        assert "badge-void" in doc
        assert "No line items recorded." in doc
        assert "EUR 1,234.56" in doc
        assert "EUR 0.05" in doc
        assert "-EUR 1.23" in doc
        # Computed total: 123456 + 5 - 123 = 123338 -> EUR 1,233.38
        assert "EUR 1,233.38" in doc

    def test_non_dict_input_raises_value_error(self) -> None:
        with pytest.raises(ValueError, match="dict"):
            render_invoice_html(["not", "a", "dict"])  # type: ignore[arg-type]

    def test_adapter_delegates_render_invoice_html(self, unit_tmp_dir: Path) -> None:
        adapter = LocalStorageAdapter(str(unit_tmp_dir / "storage"))
        html_out = adapter.render_invoice_html({"invoice_number": "INV-9", "total_cents": 100})
        assert "INV-9" in html_out
        assert "$1.00" in html_out


class TestS3StorageAdapter:
    def test_missing_or_blank_bucket_fails_loudly(self) -> None:
        for bad_bucket in (None, "", "   "):
            with pytest.raises(IntegrationError) as exc_info:
                S3StorageAdapter(bucket=bad_bucket)
            assert exc_info.value.code == "S3_NOT_CONFIGURED"
            assert "S3_BUCKET" in exc_info.value.message
            assert "SANDBOX_MODE=true" in exc_info.value.message

    def test_save_and_read_fail_loudly_with_actionable_message(self) -> None:
        adapter = S3StorageAdapter(bucket="pb-prod-bucket", region="us-west-2")
        for fn in (lambda: adapter.save_bytes("k", b"v"), lambda: adapter.read_bytes("k")):
            with pytest.raises(IntegrationError) as exc_info:
                fn()
            assert exc_info.value.code == "S3_SDK_NOT_INSTALLED"
            assert "boto3" in exc_info.value.message
            assert "pb-prod-bucket" in exc_info.value.message
            assert "SANDBOX_MODE=true" in exc_info.value.message

    def test_render_invoice_html_still_works(self) -> None:
        adapter = S3StorageAdapter(bucket="pb-prod-bucket")
        doc = adapter.render_invoice_html({"invoice_number": "INV-S3", "total_cents": 500})
        assert "INV-S3" in doc
        assert "$5.00" in doc
