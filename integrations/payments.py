"""Swappable payment adapters and HMAC-SHA256 webhook signing/verification."""

from __future__ import annotations

import hashlib
import hmac
import itertools
import json
import logging
import random
import re
import secrets
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from typing import Any, Protocol, runtime_checkable

from .types import IntegrationError, PaymentIntentResult

logger = logging.getLogger(__name__)

_HEX_64_RE = re.compile(r"^[0-9a-fA-F]{64}$")
_STRICT_INT_RE = re.compile(r"^[0-9]+$")
_CURRENCY_RE = re.compile(r"^[a-z]{3}$")


def sign_webhook(raw_body: bytes, secret: str, timestamp: int | None = None) -> str:
    """Sign raw webhook bytes using ``t=<unix_ts>,v1=<hmac_sha256_hex>``.

    The HMAC is computed over ``f"{ts}.".encode("utf-8") + raw_body``.
    """
    if not isinstance(raw_body, (bytes, bytearray)):
        raise TypeError("raw_body must be bytes or bytearray.")
    if not isinstance(secret, str) or not secret.strip():
        raise ValueError("Webhook signing secret must be a non-empty string.")

    ts = int(time.time()) if timestamp is None else int(timestamp)
    payload = f"{ts}.".encode() + bytes(raw_body)
    digest = hmac.new(secret.encode("utf-8"), payload, hashlib.sha256).hexdigest()
    return f"t={ts},v1={digest}"


def verify_webhook(
    raw_body: bytes,
    signature_header: str,
    secret: str,
    tolerance_seconds: int = 300,
) -> bool:
    """Verify an HMAC-SHA256 webhook signature header with replay protection.

    Rejects empty secrets, missing/malformed headers, non-integer timestamps,
    and timestamps outside ``tolerance_seconds`` (both stale and future).
    Uses ``hmac.compare_digest`` for constant-time digest comparison.
    """
    if not isinstance(raw_body, (bytes, bytearray)):
        return False
    if not isinstance(signature_header, str) or not signature_header.strip():
        return False
    if not isinstance(secret, str) or not secret.strip():
        return False
    if isinstance(tolerance_seconds, bool) or tolerance_seconds < 0:
        return False

    timestamps: list[str] = []
    signatures: list[str] = []
    for raw_part in signature_header.split(","):
        part = raw_part.strip()
        if not part:
            return False
        if "=" not in part:
            return False
        key, value = part.split("=", 1)
        key = key.strip()
        value = value.strip()
        if key == "t":
            timestamps.append(value)
        elif key == "v1":
            signatures.append(value)
        elif not key:
            return False

    if len(timestamps) != 1 or not signatures:
        return False

    ts_str = timestamps[0]
    if not _STRICT_INT_RE.match(ts_str):
        return False
    ts = int(ts_str)

    now = int(time.time())
    if abs(now - ts) > tolerance_seconds:
        return False

    payload = f"{ts}.".encode() + bytes(raw_body)
    expected = hmac.new(secret.encode("utf-8"), payload, hashlib.sha256).hexdigest()

    matched = False
    for candidate in signatures:
        if not _HEX_64_RE.match(candidate):
            continue
        if hmac.compare_digest(expected, candidate.lower()):
            matched = True
    return matched


@runtime_checkable
class PaymentAdapter(Protocol):
    """Internal contract implemented by all payment provider adapters."""

    webhook_secret: str

    def create_payment_intent(
        self,
        invoice_id: str,
        amount_cents: int,
        currency: str = "usd",
        metadata: dict[str, Any] | None = None,
    ) -> PaymentIntentResult: ...

    def sign_webhook(
        self,
        raw_body: bytes,
        secret: str | None = None,
        timestamp: int | None = None,
    ) -> str: ...

    def verify_webhook(
        self,
        raw_body: bytes,
        signature_header: str,
        secret: str | None = None,
        tolerance_seconds: int = 300,
    ) -> bool: ...

    def build_signed_event(
        self,
        event_type: str,
        payment_intent_id: str,
        invoice_id: str,
        amount_cents: int,
        event_id: str | None = None,
    ) -> tuple[bytes, str]: ...


def _validate_intent_inputs(
    invoice_id: str, amount_cents: int, currency: str
) -> tuple[str, int, str]:
    clean_invoice = str(invoice_id).strip() if invoice_id is not None else ""
    if not clean_invoice:
        raise ValueError("invoice_id must be a non-empty string.")
    if isinstance(amount_cents, bool) or not isinstance(amount_cents, int) or amount_cents <= 0:
        raise ValueError("amount_cents must be a positive integer.")
    clean_currency = str(currency).strip().lower()
    if not _CURRENCY_RE.match(clean_currency):
        raise ValueError("currency must be a 3-letter ISO currency code.")
    return clean_invoice, amount_cents, clean_currency


class MockPaymentAdapter:
    """Deterministic local sandbox payment adapter for offline dev & testing."""

    def __init__(self, webhook_secret: str) -> None:
        if not isinstance(webhook_secret, str) or not webhook_secret.strip():
            raise ValueError("webhook_secret must be a non-empty string.")
        self.webhook_secret = webhook_secret
        self._counter = itertools.count(1)
        self._lock = threading.Lock()

    def _next_seq(self) -> int:
        with self._lock:
            return next(self._counter)

    def create_payment_intent(
        self,
        invoice_id: str,
        amount_cents: int,
        currency: str = "usd",
        metadata: dict[str, Any] | None = None,
    ) -> PaymentIntentResult:
        clean_invoice, valid_amount, clean_currency = _validate_intent_inputs(
            invoice_id, amount_cents, currency
        )
        seq = self._next_seq()
        meta_json = json.dumps(metadata or {}, sort_keys=True, separators=(",", ":"), default=str)
        digest = hashlib.sha256(
            f"pi|{clean_invoice}|{valid_amount}|{clean_currency}|{seq}|{meta_json}".encode()
        ).hexdigest()
        payment_intent_id = f"pi_mock_{digest[:16]}"
        client_token = f"cs_mock_{secrets.token_urlsafe(16)}"
        return PaymentIntentResult(
            payment_intent_id=payment_intent_id,
            invoice_id=clean_invoice,
            amount_cents=valid_amount,
            currency=clean_currency,
            status="requires_confirmation",
            provider="mock",
            sandbox_mode=True,
            client_token=client_token,
        )

    def sign_webhook(
        self,
        raw_body: bytes,
        secret: str | None = None,
        timestamp: int | None = None,
    ) -> str:
        effective_secret = self.webhook_secret if secret is None else secret
        return sign_webhook(raw_body, effective_secret, timestamp=timestamp)

    def verify_webhook(
        self,
        raw_body: bytes,
        signature_header: str,
        secret: str | None = None,
        tolerance_seconds: int = 300,
    ) -> bool:
        effective_secret = self.webhook_secret if secret is None else secret
        return verify_webhook(
            raw_body,
            signature_header,
            effective_secret,
            tolerance_seconds=tolerance_seconds,
        )

    def build_signed_event(
        self,
        event_type: str,
        payment_intent_id: str,
        invoice_id: str,
        amount_cents: int,
        event_id: str | None = None,
    ) -> tuple[bytes, str]:
        if not event_type or not str(event_type).strip():
            raise ValueError("event_type must be a non-empty string.")
        if not payment_intent_id or not str(payment_intent_id).strip():
            raise ValueError("payment_intent_id must be a non-empty string.")
        clean_invoice, valid_amount, _ = _validate_intent_inputs(
            invoice_id, amount_cents, "usd"
        )
        ts = int(time.time())
        seq = self._next_seq()
        if event_id is None:
            evt_digest = hashlib.sha256(
                f"evt|{event_type}|{payment_intent_id}|{clean_invoice}|{valid_amount}|{ts}|{seq}".encode()
            ).hexdigest()
            resolved_event_id = f"evt_mock_{evt_digest[:16]}"
        else:
            resolved_event_id = str(event_id).strip()
            if not resolved_event_id:
                raise ValueError("event_id cannot be blank when provided.")

        payload = {
            "id": resolved_event_id,
            "type": str(event_type).strip(),
            "created": ts,
            "data": {
                "invoice_id": clean_invoice,
                "payment_intent_id": str(payment_intent_id).strip(),
                "amount_cents": valid_amount,
                "currency": "usd",
            },
        }
        raw_body = json.dumps(payload, separators=(",", ":"), sort_keys=True).encode("utf-8")
        signature = sign_webhook(raw_body, self.webhook_secret, timestamp=ts)
        return raw_body, signature


class StripePaymentAdapter:
    """Optional live Stripe PaymentIntents adapter using stdlib ``urllib.request``.

    Requires ``STRIPE_SECRET_KEY`` and ``PAYMENT_WEBHOOK_SECRET`` from env.
    Includes explicit timeout, idempotency key header, and bounded retries with
    exponential backoff on transient HTTP 429/5xx responses.
    """

    API_BASE = "https://api.stripe.com/v1"

    def __init__(
        self,
        secret_key: str,
        webhook_secret: str,
        *,
        timeout_seconds: float = 10.0,
        max_retries: int = 2,
    ) -> None:
        if not isinstance(secret_key, str) or not secret_key.strip():
            raise ValueError("Stripe secret_key must be a non-empty string.")
        if not isinstance(webhook_secret, str) or not webhook_secret.strip():
            raise ValueError("Stripe webhook_secret must be a non-empty string.")
        if timeout_seconds <= 0:
            raise ValueError("timeout_seconds must be positive.")
        if max_retries < 0:
            raise ValueError("max_retries cannot be negative.")
        self._secret_key = secret_key.strip()
        self.webhook_secret = webhook_secret.strip()
        self._timeout = timeout_seconds
        self._max_retries = max_retries

    def __repr__(self) -> str:
        return "StripePaymentAdapter(provider='stripe', sandbox_mode=False)"

    def create_payment_intent(
        self,
        invoice_id: str,
        amount_cents: int,
        currency: str = "usd",
        metadata: dict[str, Any] | None = None,
    ) -> PaymentIntentResult:
        clean_invoice, valid_amount, clean_currency = _validate_intent_inputs(
            invoice_id, amount_cents, currency
        )
        form_fields: dict[str, str] = {
            "amount": str(valid_amount),
            "currency": clean_currency,
            "metadata[invoice_id]": clean_invoice,
            "automatic_payment_methods[enabled]": "true",
        }
        if metadata:
            for k, v in metadata.items():
                key_str = str(k).strip()
                if key_str and key_str != "invoice_id":
                    form_fields[f"metadata[{key_str[:40]}]"] = str(v)[:500]

        body_bytes = urllib.parse.urlencode(form_fields).encode("utf-8")
        idempotency_seed = json.dumps(form_fields, sort_keys=True, separators=(",", ":"))
        idempotency_key = f"pb_pi_{hashlib.sha256(idempotency_seed.encode('utf-8')).hexdigest()[:32]}"

        url = f"{self.API_BASE}/payment_intents"
        headers = {
            "Authorization": f"Bearer {self._secret_key}",
            "Content-Type": "application/x-www-form-urlencoded",
            "Idempotency-Key": idempotency_key,
            "User-Agent": "PantryBridge/1.0",
        }

        last_error: IntegrationError | None = None
        for attempt in range(self._max_retries + 1):
            req = urllib.request.Request(url, data=body_bytes, headers=headers, method="POST")
            try:
                with urllib.request.urlopen(req, timeout=self._timeout) as resp:
                    payload = json.loads(resp.read().decode("utf-8"))
                    pi_id = str(payload.get("id", ""))
                    if not pi_id:
                        raise IntegrationError(
                            "STRIPE_INVALID_RESPONSE",
                            "Stripe response did not include a payment intent id.",
                        )
                    return PaymentIntentResult(
                        payment_intent_id=pi_id,
                        invoice_id=clean_invoice,
                        amount_cents=int(payload.get("amount", valid_amount)),
                        currency=str(payload.get("currency", clean_currency)).lower(),
                        status=str(payload.get("status", "requires_payment_method")),
                        provider="stripe",
                        sandbox_mode=False,
                        client_token=payload.get("client_secret"),
                    )
            except urllib.error.HTTPError as exc:
                status = exc.code
                retryable = status == 429 or 500 <= status < 600
                err_msg = f"Stripe API request failed with HTTP {status}."
                try:
                    err_body = json.loads(exc.read().decode("utf-8"))
                    api_err = err_body.get("error") if isinstance(err_body, dict) else None
                    if isinstance(api_err, dict) and api_err.get("code"):
                        err_msg = f"Stripe API error ({api_err['code']}) with HTTP {status}."
                except (OSError, UnicodeDecodeError, ValueError, TypeError):
                    logger.debug("Could not parse Stripe error response body (HTTP %s).", status)
                last_error = IntegrationError(
                    "STRIPE_RATE_LIMITED" if status == 429 else "STRIPE_API_ERROR",
                    err_msg,
                    retryable=retryable,
                    status_code=status,
                )
                if not retryable or attempt >= self._max_retries:
                    logger.warning("Stripe create_payment_intent failed status=%s", status)
                    raise last_error from None
            except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as exc:
                retryable = not isinstance(exc, json.JSONDecodeError)
                last_error = IntegrationError(
                    "STRIPE_NETWORK_ERROR" if retryable else "STRIPE_INVALID_RESPONSE",
                    "Stripe payment intent request encountered a network or parsing error.",
                    retryable=retryable,
                )
                if not retryable or attempt >= self._max_retries:
                    logger.warning("Stripe create_payment_intent error=%s", type(exc).__name__)
                    raise last_error from None

            # Exponential backoff with jitter (capped to avoid stalling workers).
            backoff = min(4.0, (0.5 * (2**attempt)) + random.uniform(0.05, 0.25))
            time.sleep(backoff)

        assert last_error is not None
        raise last_error

    def sign_webhook(
        self,
        raw_body: bytes,
        secret: str | None = None,
        timestamp: int | None = None,
    ) -> str:
        effective_secret = self.webhook_secret if secret is None else secret
        return sign_webhook(raw_body, effective_secret, timestamp=timestamp)

    def verify_webhook(
        self,
        raw_body: bytes,
        signature_header: str,
        secret: str | None = None,
        tolerance_seconds: int = 300,
    ) -> bool:
        effective_secret = self.webhook_secret if secret is None else secret
        return verify_webhook(
            raw_body,
            signature_header,
            effective_secret,
            tolerance_seconds=tolerance_seconds,
        )

    def build_signed_event(
        self,
        event_type: str,
        payment_intent_id: str,
        invoice_id: str,
        amount_cents: int,
        event_id: str | None = None,
    ) -> tuple[bytes, str]:
        raise IntegrationError(
            "SYNTHETIC_EVENTS_DISABLED",
            "build_signed_event is only available on the sandbox MockPaymentAdapter.",
        )
