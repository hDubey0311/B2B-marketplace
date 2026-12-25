"""PantryBridge swappable stdlib-only external integration adapters."""

from .config import IntegrationConfig
from .email import (
    EmailAdapter,
    ResendEmailAdapter,
    SandboxOutboxEmailAdapter,
    sanitize_email_html,
)
from .factory import IntegrationBundle, get_integrations
from .geocoding import (
    GeocodingAdapter,
    LocalGeocodingAdapter,
    NominatimGeocodingAdapter,
    estimate_delivery,
    haversine_miles,
)
from .navigation import (
    GoogleMapsNavigationAdapter,
    NavigationAdapter,
    build_google_maps_directions_url,
    build_google_maps_search_url,
)
from .payments import (
    MockPaymentAdapter,
    PaymentAdapter,
    StripePaymentAdapter,
    sign_webhook,
    verify_webhook,
)
from .storage import (
    LocalStorageAdapter,
    S3StorageAdapter,
    StorageAdapter,
    render_invoice_html,
)
from .types import (
    DeliveryEstimate,
    EmailResult,
    GeoPoint,
    IntegrationError,
    NavigationRoute,
    OutboxMessage,
    PaymentIntentResult,
    StorageObject,
)

__all__ = [
    "DeliveryEstimate",
    "EmailAdapter",
    "EmailResult",
    "GeoPoint",
    "GeocodingAdapter",
    "GoogleMapsNavigationAdapter",
    "IntegrationBundle",
    "IntegrationConfig",
    "IntegrationError",
    "LocalGeocodingAdapter",
    "LocalStorageAdapter",
    "MockPaymentAdapter",
    "NavigationAdapter",
    "NavigationRoute",
    "NominatimGeocodingAdapter",
    "OutboxMessage",
    "PaymentAdapter",
    "PaymentIntentResult",
    "ResendEmailAdapter",
    "S3StorageAdapter",
    "SandboxOutboxEmailAdapter",
    "StorageAdapter",
    "StorageObject",
    "StripePaymentAdapter",
    "build_google_maps_directions_url",
    "build_google_maps_search_url",
    "estimate_delivery",
    "get_integrations",
    "haversine_miles",
    "render_invoice_html",
    "sanitize_email_html",
    "sign_webhook",
    "verify_webhook",
]
