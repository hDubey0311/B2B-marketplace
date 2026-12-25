"""Factory wiring PantryBridge integration adapters from config or env."""

from __future__ import annotations

from dataclasses import dataclass, field

from .config import IntegrationConfig
from .email import EmailAdapter, ResendEmailAdapter, SandboxOutboxEmailAdapter
from .geocoding import (
    GeocodingAdapter,
    LocalGeocodingAdapter,
    NominatimGeocodingAdapter,
)
from .navigation import GoogleMapsNavigationAdapter, NavigationAdapter
from .payments import MockPaymentAdapter, PaymentAdapter, StripePaymentAdapter
from .storage import LocalStorageAdapter, S3StorageAdapter, StorageAdapter


@dataclass(frozen=True)
class IntegrationBundle:
    """Active bundle of external service adapters for PantryBridge."""

    config: IntegrationConfig
    payments: PaymentAdapter
    email: EmailAdapter
    geocoding: GeocodingAdapter
    storage: StorageAdapter
    navigation: NavigationAdapter = field(default_factory=GoogleMapsNavigationAdapter)


def get_integrations(config: IntegrationConfig | None = None) -> IntegrationBundle:
    """Construct the active ``IntegrationBundle``.

    Live network adapters are selected **only** when ``sandbox_mode`` is ``False``
    and explicit credentials are configured (or ``enable_live_geocoding=True``
    for OpenStreetMap Nominatim). Otherwise deterministic local sandbox adapters
    are returned so dev and test suites run safely offline.
    """
    cfg = config if config is not None else IntegrationConfig.from_env()

    if not cfg.sandbox_mode and cfg.stripe_secret_key:
        payments: PaymentAdapter = StripePaymentAdapter(
            secret_key=cfg.stripe_secret_key,
            webhook_secret=cfg.payment_webhook_secret,
        )
    else:
        payments = MockPaymentAdapter(webhook_secret=cfg.payment_webhook_secret)

    if not cfg.sandbox_mode and cfg.resend_api_key:
        email: EmailAdapter = ResendEmailAdapter(
            api_key=cfg.resend_api_key,
            from_email=cfg.resend_from_email,
        )
    else:
        email = SandboxOutboxEmailAdapter(
            outbox_dir=cfg.email_outbox_dir,
            from_email=cfg.resend_from_email,
        )

    local_geo = LocalGeocodingAdapter()
    if cfg.enable_live_geocoding:
        geocoding: GeocodingAdapter = NominatimGeocodingAdapter(
            user_agent=cfg.nominatim_user_agent,
            fallback=local_geo,
        )
    else:
        geocoding = local_geo

    if not cfg.sandbox_mode and cfg.s3_bucket:
        storage: StorageAdapter = S3StorageAdapter(bucket=cfg.s3_bucket)
    else:
        storage = LocalStorageAdapter(storage_dir=cfg.storage_dir)

    navigation: NavigationAdapter = GoogleMapsNavigationAdapter(
        api_key=cfg.google_maps_api_key if not cfg.sandbox_mode else None,
    )

    return IntegrationBundle(
        config=cfg,
        payments=payments,
        email=email,
        geocoding=geocoding,
        storage=storage,
        navigation=navigation,
    )
