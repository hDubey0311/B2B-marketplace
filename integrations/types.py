"""Shared typed contracts for PantryBridge external integration adapters."""

from __future__ import annotations

from dataclasses import dataclass


class IntegrationError(RuntimeError):
    """Structured error raised by live or misconfigured integration adapters."""

    def __init__(
        self,
        code: str,
        message: str,
        *,
        retryable: bool = False,
        status_code: int | None = None,
    ) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.retryable = retryable
        self.status_code = status_code

    def __str__(self) -> str:
        return f"[{self.code}] {self.message}"


@dataclass(frozen=True)
class PaymentIntentResult:
    """Result of creating a payment intent for an invoice."""

    payment_intent_id: str
    invoice_id: str
    amount_cents: int
    currency: str
    status: str
    provider: str
    sandbox_mode: bool
    client_token: str | None = None


@dataclass(frozen=True)
class EmailResult:
    """Result of dispatching a transactional email."""

    message_id: str
    to_email: str
    subject: str
    provider: str
    sandbox_mode: bool
    status: str
    outbox_path: str | None = None


@dataclass(frozen=True)
class OutboxMessage:
    """Persisted message entry from the local sandbox email outbox."""

    message_id: str
    to_email: str
    subject: str
    category: str
    text_body: str
    html_body: str
    created_at: str
    provider: str
    status: str


@dataclass(frozen=True)
class GeoPoint:
    """Normalized geographic coordinate returned by a geocoding adapter."""

    lat: float
    lng: float
    city: str
    state: str
    postal_code: str
    source: str


@dataclass(frozen=True)
class DeliveryEstimate:
    """Estimated delivery radius eligibility and lead time."""

    distance_miles: float
    in_service_area: bool
    eta_days: int
    label: str


@dataclass(frozen=True)
class StorageObject:
    """Metadata describing a stored binary object."""

    key: str
    size_bytes: int
    content_type: str
    provider: str
    url: str | None = None


@dataclass(frozen=True)
class NavigationRoute:
    """Driving route metadata and official Google Maps deep links for an order delivery."""

    origin_label: str
    destination_label: str
    origin_lat: float | None
    origin_lng: float | None
    destination_lat: float | None
    destination_lng: float | None
    distance_miles: float
    duration_minutes: int
    eta_label: str
    provider: str
    live_traffic_enabled: bool
    google_maps_directions_url: str
    google_maps_search_url: str

