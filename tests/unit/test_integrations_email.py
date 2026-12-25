"""Exhaustive unit tests for integrations/email.py."""

from __future__ import annotations

import json
import re
import threading
from pathlib import Path

import pytest

from integrations.email import (
    ResendEmailAdapter,
    SandboxOutboxEmailAdapter,
    sanitize_email_html,
)

_SAFE_ID_RE = re.compile(r"^[A-Za-z0-9_-]+$")


class TestSanitizeEmailHtml:
    @pytest.mark.parametrize(
        "dirty",
        [
            "<script>alert(1)</script><p>Hello</p>",
            "<SCRIPT SRC='evil.js'>steal()</SCRIPT><p>Hello</p>",
            "<script>alert(1)",  # unclosed script tag
            "<style>body{background:url(evil)}</style><p>Hello</p>",
            "<iframe src='https://evil.test'>fallback</iframe><p>Hello</p>",
            "<object data='evil.swf'>obj</object><p>Hello</p>",
            "<embed src='evil.swf'><p>Hello</p>",
            "<noscript><img src=x onerror=alert(1)></noscript><p>Hello</p>",
            "<svg onload='alert(1)'><script>alert(2)</script></svg><p>Hello</p>",
        ],
    )
    def test_strips_dangerous_tags_and_their_contents(self, dirty: str) -> None:
        cleaned = sanitize_email_html(dirty)
        lower = cleaned.lower()
        for banned in ("<script", "<style", "<iframe", "<object", "<embed", "<noscript", "<svg", "alert(", "steal(", "onerror", "onload"):
            assert banned not in lower
        if "<p>Hello</p>" in dirty:
            assert "<p>Hello</p>" in cleaned

    def test_strips_event_handlers_and_disallowed_tags(self) -> None:
        raw = '<p onclick="evil()" onmouseover="x">Safe</p><img src=x onerror=alert(1)><div id="x" class="y">Box</div>'
        cleaned = sanitize_email_html(raw)
        assert cleaned == "<p>Safe</p><div>Box</div>"

    @pytest.mark.parametrize(
        "bad_href",
        [
            "javascript:alert(1)",
            "  JaVaScRiPt:alert(1)",
            "vbscript:msgbox(1)",
            "data:text/html,<script>alert(1)</script>",
            "relative/path.html",
        ],
    )
    def test_strips_dangerous_or_disallowed_href_schemes(self, bad_href: str) -> None:
        cleaned = sanitize_email_html(f'<a href="{bad_href}">Click</a>')
        assert "href=" not in cleaned.lower()
        assert "<a>Click</a>" == cleaned

    @pytest.mark.parametrize(
        "safe_href",
        [
            "https://pantrybridge.example/orders/1",
            "http://example.com",
            "mailto:orders@pantrybridge.local",
            "/orders/42",
            "#details",
        ],
    )
    def test_preserves_safe_href_and_adds_noopener_noreferrer(self, safe_href: str) -> None:
        cleaned = sanitize_email_html(f'<a href="{safe_href}" title="View">Order</a>')
        assert f'href="{safe_href}"' in cleaned
        assert 'title="View"' in cleaned
        assert 'rel="noopener noreferrer"' in cleaned

    def test_sanitizes_dangerous_css_styles_and_keeps_safe_inline_styles(self) -> None:
        dirty = (
            '<p style="background:url(http://evil)">A</p>'
            '<p style="width:expression(alert(1))">B</p>'
            '<p style="@import \'evil.css\'">C</p>'
            '<p style="behavior:url(x.htc)">D</p>'
            '<p style="color:#1F5C42">E</p>'
        )
        cleaned = sanitize_email_html(dirty)
        assert "url(" not in cleaned.lower()
        assert "expression(" not in cleaned.lower()
        assert "@import" not in cleaned.lower()
        assert "behavior:" not in cleaned.lower()
        assert '<p style="color:#1F5C42">E</p>' in cleaned

    def test_preserves_safe_markup_escapes_text_and_handles_empty(self) -> None:
        raw = "<h2>Order &amp; Invoice</h2><ul><li><strong>Milk</strong><br /><em>2 cases</em></li></ul>"
        cleaned = sanitize_email_html(raw)
        assert "<h2>Order &amp; Invoice</h2>" in cleaned
        assert "<strong>Milk</strong><br /><em>2 cases</em>" in cleaned
        assert sanitize_email_html("") == ""
        assert sanitize_email_html(None) == ""  # type: ignore[arg-type]
        assert "🥐" in sanitize_email_html("<p>Fresh croissants 🥐</p>")


class TestSandboxOutboxEmailAdapter:
    def test_send_email_round_trip_csp_and_path_safe_id(self, unit_tmp_dir: Path) -> None:
        adapter = SandboxOutboxEmailAdapter(str(unit_tmp_dir / "outbox"))
        res = adapter.send_email(
            to_email="chef@bistro.test",
            subject="PO-101 Confirmed",
            html_body='<p>Ready</p><script>alert("xss")</script>',
            text_body="Ready for pickup",
            category="Order Status!",
        )
        assert _SAFE_ID_RE.match(res.message_id)
        assert res.provider == "sandbox_outbox"
        assert res.sandbox_mode is True
        assert res.status == "stored_in_outbox"
        assert res.outbox_path is not None

        json_path = Path(res.outbox_path)
        html_path = json_path.with_suffix(".html")
        assert json_path.exists()
        assert html_path.exists()

        record = json.loads(json_path.read_text(encoding="utf-8"))
        assert record["message_id"] == res.message_id
        assert record["category"] == "order_status"
        assert "<script" not in record["html_body"].lower()
        assert "<p>Ready</p>" in record["html_body"]

        html_doc = html_path.read_text(encoding="utf-8")
        assert 'http-equiv="Content-Security-Policy"' in html_doc
        assert "default-src 'none'" in html_doc
        assert "<script" not in html_doc.lower()

    def test_crlf_header_injection_stripped_or_rejected(self, unit_tmp_dir: Path) -> None:
        adapter = SandboxOutboxEmailAdapter(str(unit_tmp_dir / "outbox"))
        res = adapter.send_email(
            to_email="chef@bistro.test\r\n",
            subject="Hello\r\nBcc: attacker@evil.test\nX-Evil: 1",
            html_body="<p>Body</p>",
            text_body="Body",
        )
        assert "\r" not in res.subject
        assert "\n" not in res.subject
        assert "\r" not in res.to_email
        assert "\n" not in res.to_email

        with pytest.raises(ValueError, match="to_email"):
            adapter.send_email(
                to_email="chef@bistro.test\r\nBcc: evil@test.com",
                subject="Hi",
                html_body="<p>x</p>",
                text_body="x",
            )
        with pytest.raises(ValueError, match="subject"):
            adapter.send_email(
                to_email="chef@bistro.test",
                subject="\r\n   ",
                html_body="<p>x</p>",
                text_body="x",
            )

    def test_contained_path_blocks_traversal_and_null_bytes(self, unit_tmp_dir: Path) -> None:
        adapter = SandboxOutboxEmailAdapter(str(unit_tmp_dir / "outbox"))
        for bad_name in ("", "../evil.json", "sub/file.json", "a\\b.json", "bad\x00.json"):
            with pytest.raises(ValueError):
                adapter._contained_path(bad_name)

    def test_list_outbox_newest_first_and_limit_enforcement(self, unit_tmp_dir: Path) -> None:
        adapter = SandboxOutboxEmailAdapter(str(unit_tmp_dir / "outbox"))
        assert adapter.list_outbox() == []  # Non-existent dir

        ids = [
            adapter.send_email(
                to_email="chef@bistro.test",
                subject=f"Email {i}",
                html_body=f"<p>{i}</p>",
                text_body=str(i),
            ).message_id
            for i in range(5)
        ]
        all_msgs = adapter.list_outbox(limit=50)
        assert [m.message_id for m in all_msgs] == list(reversed(ids))

        limited = adapter.list_outbox(limit=2)
        assert [m.message_id for m in limited] == list(reversed(ids))[:2]
        assert adapter.list_outbox(limit=0) == []
        assert adapter.list_outbox(limit=-5) == []

    def test_list_outbox_skips_corrupt_non_dict_and_symlink_escape(self, unit_tmp_dir: Path) -> None:
        outbox_dir = unit_tmp_dir / "outbox"
        adapter = SandboxOutboxEmailAdapter(str(outbox_dir))
        good = adapter.send_email("a@b.test", "Good", "<p>ok</p>", "ok")

        (outbox_dir / "corrupt.json").write_text("{not valid json", encoding="utf-8")
        (outbox_dir / "list.json").write_text('["not", "a", "dict"]', encoding="utf-8")
        outside = unit_tmp_dir / "secret.json"
        outside.write_text('{"message_id": "leaked", "subject": "SECRET"}', encoding="utf-8")
        (outbox_dir / "escape.json").symlink_to(outside)

        msgs = adapter.list_outbox()
        assert [m.message_id for m in msgs] == [good.message_id]

    def test_concurrent_sends_produce_unique_ids_and_no_tmp_files(self, unit_tmp_dir: Path) -> None:
        outbox_dir = unit_tmp_dir / "outbox"
        adapter = SandboxOutboxEmailAdapter(str(outbox_dir))
        results: list[str] = []
        lock = threading.Lock()

        def send_one(idx: int) -> None:
            res = adapter.send_email("c@d.test", f"Msg {idx}", "<p>hi</p>", "hi")
            with lock:
                results.append(res.message_id)

        threads = [threading.Thread(target=send_one, args=(i,)) for i in range(12)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()

        assert len(set(results)) == 12
        assert list(outbox_dir.glob("*.tmp")) == []


class TestResendEmailAdapter:
    def test_init_validation_repr_and_empty_outbox(self) -> None:
        with pytest.raises(ValueError, match="api_key"):
            ResendEmailAdapter("")
        with pytest.raises(ValueError, match="timeout_seconds"):
            ResendEmailAdapter("re_test", timeout_seconds=0)
        with pytest.raises(ValueError, match="max_retries"):
            ResendEmailAdapter("re_test", max_retries=-1)
        with pytest.raises(ValueError, match="from_email"):
            ResendEmailAdapter("re_test", from_email="not-an-email")

        adapter = ResendEmailAdapter("re_live_TOP_SECRET")
        assert "re_live_TOP_SECRET" not in repr(adapter)
        assert adapter.list_outbox() == []
