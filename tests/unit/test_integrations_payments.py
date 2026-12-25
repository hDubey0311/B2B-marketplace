"""Exhaustive unit tests for integrations/payments.py."""

from __future__ import annotations

import hashlib
import hmac
import io
import json
import time
import urllib.error
from unittest.mock import MagicMock, patch

import pytest

from integrations.payments import (
    MockPaymentAdapter,
    StripePaymentAdapter,
    sign_webhook,
    verify_webhook,
)
from integrations.types import IntegrationError


class TestWebhookSigningAndVerification:
    SECRET = "whsec_test_secret_alpha"
    BODY = b'{"id":"evt_1","type":"payment_intent.succeeded"}'

    def test_sign_webhook_matches_documented_hmac_sha256_contract(self) -> None:
        ts = 1_700_000_000
        header = sign_webhook(self.BODY, self.SECRET, timestamp=ts)
        expected_sig = hmac.new(
            self.SECRET.encode("utf-8"),
            f"{ts}.".encode("utf-8") + self.BODY,
            hashlib.sha256,
        ).hexdigest()
        assert header == f"t={ts},v1={expected_sig}"

    def test_sign_webhook_accepts_bytearray_and_rejects_bad_inputs(self) -> None:
        ts = 1_700_000_000
        assert sign_webhook(bytearray(self.BODY), self.SECRET, timestamp=ts) == sign_webhook(
            self.BODY, self.SECRET, timestamp=ts
        )
        with pytest.raises(TypeError):
            sign_webhook("not-bytes", self.SECRET)  # type: ignore[arg-type]
        for bad_secret in ("", "   ", None):
            with pytest.raises(ValueError):
                sign_webhook(self.BODY, bad_secret)  # type: ignore[arg-type]

    def test_verify_valid_signature_and_uppercase_hex(self) -> None:
        now = int(time.time())
        header = sign_webhook(self.BODY, self.SECRET, timestamp=now)
        assert verify_webhook(self.BODY, header, self.SECRET) is True
        ts_part, sig_part = header.split(",", 1)
        upper_header = f"{ts_part},v1={sig_part.split('=', 1)[1].upper()}"
        assert verify_webhook(self.BODY, upper_header, self.SECRET) is True
        assert verify_webhook(bytearray(self.BODY), header, self.SECRET) is True

    def test_verify_rejects_tampered_body_and_wrong_secret(self) -> None:
        header = sign_webhook(self.BODY, self.SECRET)
        assert verify_webhook(self.BODY + b" ", header, self.SECRET) is False
        tampered = self.BODY.replace(b"evt_1", b"evt_2")
        assert verify_webhook(tampered, header, self.SECRET) is False
        assert verify_webhook(self.BODY, header, "whsec_wrong") is False

    def test_replay_tolerance_exact_boundaries_stale_and_future(self) -> None:
        fixed_now = 1_700_000_000
        with patch("integrations.payments.time.time", return_value=fixed_now):
            # Exact boundaries (±300s) MUST pass
            assert verify_webhook(
                self.BODY, sign_webhook(self.BODY, self.SECRET, timestamp=fixed_now - 300), self.SECRET
            ) is True
            assert verify_webhook(
                self.BODY, sign_webhook(self.BODY, self.SECRET, timestamp=fixed_now + 300), self.SECRET
            ) is True
            # 1 second outside tolerance MUST fail
            assert verify_webhook(
                self.BODY, sign_webhook(self.BODY, self.SECRET, timestamp=fixed_now - 301), self.SECRET
            ) is False
            assert verify_webhook(
                self.BODY, sign_webhook(self.BODY, self.SECRET, timestamp=fixed_now + 301), self.SECRET
            ) is False
            # Custom tolerance_seconds=0
            assert verify_webhook(
                self.BODY, sign_webhook(self.BODY, self.SECRET, timestamp=fixed_now), self.SECRET, tolerance_seconds=0
            ) is True
            assert verify_webhook(
                self.BODY, sign_webhook(self.BODY, self.SECRET, timestamp=fixed_now - 1), self.SECRET, tolerance_seconds=0
            ) is False

    def test_multi_v1_secret_rotation(self) -> None:
        now = int(time.time())
        old_sig = sign_webhook(self.BODY, "whsec_old", timestamp=now).split("v1=")[1]
        new_sig = sign_webhook(self.BODY, "whsec_new", timestamp=now).split("v1=")[1]
        header = f"t={now},v1=not_hex_skip_me,v1={old_sig},v1={new_sig}"
        assert verify_webhook(self.BODY, header, "whsec_new") is True
        assert verify_webhook(self.BODY, header, "whsec_old") is True
        assert verify_webhook(self.BODY, header, "whsec_unrelated") is False

    @pytest.mark.parametrize(
        "bad_header",
        [
            "",
            "   ",
            "garbage",
            "t=1700000000",  # missing v1
            f"v1={'a' * 64}",  # missing t
            f"t=abc,v1={'a' * 64}",  # non-integer t
            f"t=1700000000.5,v1={'a' * 64}",  # float t
            f"t=-100,v1={'a' * 64}",  # negative t
            f"t=1700000000,t=1700000000,v1={'a' * 64}",  # duplicate t
            f"t=1700000000,v1={'a' * 64},",  # trailing comma / empty part
            f"t=1700000000,=value,v1={'a' * 64}",  # empty key
            "t=1700000000,v1=short",  # wrong digest length
            None,
        ],
    )
    def test_verify_rejects_malformed_headers(self, bad_header: object) -> None:
        assert verify_webhook(self.BODY, bad_header, self.SECRET) is False  # type: ignore[arg-type]

    def test_verify_rejects_empty_secret_bad_body_and_bad_tolerance(self) -> None:
        header = sign_webhook(self.BODY, self.SECRET)
        assert verify_webhook(self.BODY, header, "") is False
        assert verify_webhook(self.BODY, header, "   ") is False
        assert verify_webhook("not-bytes", header, self.SECRET) is False  # type: ignore[arg-type]
        assert verify_webhook(self.BODY, header, self.SECRET, tolerance_seconds=-1) is False
        assert verify_webhook(self.BODY, header, self.SECRET, tolerance_seconds=True) is False  # type: ignore[arg-type]


class TestMockPaymentAdapter:
    def test_init_rejects_blank_secret(self) -> None:
        for bad in ("", "   "):
            with pytest.raises(ValueError):
                MockPaymentAdapter(webhook_secret=bad)

    def test_create_payment_intent_uniqueness_and_schema(self) -> None:
        adapter = MockPaymentAdapter(webhook_secret="whsec_mock_123")
        meta = {"order_id": "42", "note": "fragile"}
        meta_copy = dict(meta)

        r1 = adapter.create_payment_intent("INV-100", 25000, "USD", metadata=meta)
        r2 = adapter.create_payment_intent("INV-100", 25000, "USD", metadata=meta)

        assert r1.payment_intent_id != r2.payment_intent_id
        assert r1.client_token != r2.client_token
        assert r1.payment_intent_id.startswith("pi_mock_")
        assert r1.client_token is not None and r1.client_token.startswith("cs_mock_")
        assert r1.invoice_id == "INV-100"
        assert r1.amount_cents == 25000
        assert r1.currency == "usd"
        assert r1.status == "requires_confirmation"
        assert r1.provider == "mock"
        assert r1.sandbox_mode is True
        assert meta == meta_copy

    @pytest.mark.parametrize(
        ("invoice_id", "amount", "currency"),
        [
            ("", 100, "usd"),
            ("   ", 100, "usd"),
            ("INV-1", 0, "usd"),
            ("INV-1", -50, "usd"),
            ("INV-1", True, "usd"),
            ("INV-1", 100, "us"),
            ("INV-1", 100, "usdd"),
            ("INV-1", 100, "123"),
        ],
    )
    def test_create_payment_intent_validates_inputs(
        self, invoice_id: str, amount: int, currency: str
    ) -> None:
        adapter = MockPaymentAdapter(webhook_secret="whsec_mock_123")
        with pytest.raises(ValueError):
            adapter.create_payment_intent(invoice_id, amount, currency)

    def test_build_signed_event_schema_uniqueness_and_verifiability(self) -> None:
        adapter = MockPaymentAdapter(webhook_secret="whsec_mock_evt")
        raw1, sig1 = adapter.build_signed_event("payment_intent.succeeded", "pi_mock_a", "INV-1", 4999)
        raw2, sig2 = adapter.build_signed_event("payment_intent.succeeded", "pi_mock_a", "INV-1", 4999)

        p1 = json.loads(raw1.decode("utf-8"))
        p2 = json.loads(raw2.decode("utf-8"))
        assert p1["id"] != p2["id"]
        assert p1["id"].startswith("evt_mock_")
        assert p1["type"] == "payment_intent.succeeded"
        assert isinstance(p1["created"], int)
        assert p1["data"] == {
            "invoice_id": "INV-1",
            "payment_intent_id": "pi_mock_a",
            "amount_cents": 4999,
            "currency": "usd",
        }
        assert adapter.verify_webhook(raw1, sig1) is True
        assert adapter.verify_webhook(raw2, sig2) is True
        assert adapter.verify_webhook(raw1, sig1, secret="whsec_other") is False

    def test_build_signed_event_custom_id_and_validation(self) -> None:
        adapter = MockPaymentAdapter(webhook_secret="whsec_mock_evt")
        raw, sig = adapter.build_signed_event(
            "payment_intent.payment_failed", "pi_1", "INV-9", 100, event_id="evt_custom_1"
        )
        assert json.loads(raw)["id"] == "evt_custom_1"
        assert adapter.verify_webhook(raw, sig) is True

        with pytest.raises(ValueError):
            adapter.build_signed_event("", "pi_1", "INV-9", 100)
        with pytest.raises(ValueError):
            adapter.build_signed_event("evt.ok", "  ", "INV-9", 100)
        with pytest.raises(ValueError):
            adapter.build_signed_event("evt.ok", "pi_1", "INV-9", 100, event_id="   ")


class TestStripePaymentAdapter:
    def test_init_fails_loudly_when_unconfigured_or_invalid(self) -> None:
        with pytest.raises(ValueError, match="secret_key"):
            StripePaymentAdapter("", "whsec_x")
        with pytest.raises(ValueError, match="webhook_secret"):
            StripePaymentAdapter("sk_test_x", "  ")
        with pytest.raises(ValueError, match="timeout_seconds"):
            StripePaymentAdapter("sk_test_x", "whsec_x", timeout_seconds=0)
        with pytest.raises(ValueError, match="max_retries"):
            StripePaymentAdapter("sk_test_x", "whsec_x", max_retries=-1)

    def test_repr_redacts_secrets_and_refuses_synthetic_events(self) -> None:
        adapter = StripePaymentAdapter("sk_live_SUPER_SECRET", "whsec_SUPER_SECRET")
        assert "sk_live_SUPER_SECRET" not in repr(adapter)
        assert "whsec_SUPER_SECRET" not in repr(adapter)

        with pytest.raises(IntegrationError) as exc_info:
            adapter.build_signed_event("payment_intent.succeeded", "pi_1", "INV-1", 500)
        assert exc_info.value.code == "SYNTHETIC_EVENTS_DISABLED"

    def test_create_payment_intent_success_mocked(self) -> None:
        adapter = StripePaymentAdapter("sk_test_123", "whsec_123", max_retries=0)
        mock_resp = MagicMock()
        mock_resp.read.return_value = json.dumps(
            {
                "id": "pi_stripe_999",
                "amount": 12500,
                "currency": "usd",
                "status": "requires_payment_method",
                "client_secret": "pi_stripe_999_secret_abc",
            }
        ).encode("utf-8")
        mock_resp.__enter__.return_value = mock_resp

        with patch("integrations.payments.urllib.request.urlopen", return_value=mock_resp) as m_open:
            result = adapter.create_payment_intent("INV-55", 12500, "usd", metadata={"po": "PO-55"})
        assert result.payment_intent_id == "pi_stripe_999"
        assert result.provider == "stripe"
        assert result.sandbox_mode is False
        assert result.client_token == "pi_stripe_999_secret_abc"
        req = m_open.call_args.args[0]
        assert req.get_header("Idempotency-key").startswith("pb_pi_")

    def test_create_payment_intent_retries_503_then_succeeds(self) -> None:
        adapter = StripePaymentAdapter("sk_test_123", "whsec_123", max_retries=1)
        http_503 = urllib.error.HTTPError(
            "https://api.stripe.com/v1/payment_intents",
            503,
            "Service Unavailable",
            hdrs=None,  # type: ignore[arg-type]
            fp=io.BytesIO(b'{"error":{"code":"api_error"}}'),
        )
        ok_resp = MagicMock()
        ok_resp.read.return_value = json.dumps({"id": "pi_recovered", "amount": 500, "currency": "usd"}).encode("utf-8")
        ok_resp.__enter__.return_value = ok_resp

        with patch("integrations.payments.urllib.request.urlopen", side_effect=[http_503, ok_resp]), patch(
            "integrations.payments.time.sleep"
        ) as m_sleep:
            res = adapter.create_payment_intent("INV-1", 500)
        assert res.payment_intent_id == "pi_recovered"
        assert m_sleep.call_count == 1

    def test_create_payment_intent_non_retryable_400_fails_immediately(self) -> None:
        adapter = StripePaymentAdapter("sk_test_123", "whsec_123", max_retries=2)
        http_400 = urllib.error.HTTPError(
            "https://api.stripe.com/v1/payment_intents",
            400,
            "Bad Request",
            hdrs=None,  # type: ignore[arg-type]
            fp=io.BytesIO(b'{"error":{"code":"parameter_invalid"}}'),
        )
        with patch("integrations.payments.urllib.request.urlopen", side_effect=http_400) as m_open:
            with pytest.raises(IntegrationError) as exc_info:
                adapter.create_payment_intent("INV-1", 500)
        assert exc_info.value.code == "STRIPE_API_ERROR"
        assert exc_info.value.status_code == 400
        assert exc_info.value.retryable is False
        assert m_open.call_count == 1

    def test_create_payment_intent_missing_id_raises_invalid_response(self) -> None:
        adapter = StripePaymentAdapter("sk_test_123", "whsec_123", max_retries=0)
        bad_resp = MagicMock()
        bad_resp.read.return_value = b'{"status":"pending"}'
        bad_resp.__enter__.return_value = bad_resp

        with patch("integrations.payments.urllib.request.urlopen", return_value=bad_resp):
            with pytest.raises(IntegrationError) as exc_info:
                adapter.create_payment_intent("INV-1", 500)
        assert exc_info.value.code == "STRIPE_INVALID_RESPONSE"
