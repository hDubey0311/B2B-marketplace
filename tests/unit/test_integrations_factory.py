"""Exhaustive unit tests for integrations/factory.py."""

from __future__ import annotations

from pathlib import Path

import pytest

from integrations.config import IntegrationConfig
from integrations.email import EmailAdapter, ResendEmailAdapter, SandboxOutboxEmailAdapter
from integrations.factory import get_integrations
from integrations.geocoding import (
    GeocodingAdapter,
    LocalGeocodingAdapter,
    NominatimGeocodingAdapter,
)
from integrations.payments import MockPaymentAdapter, PaymentAdapter, StripePaymentAdapter
from integrations.storage import LocalStorageAdapter, S3StorageAdapter, StorageAdapter


class TestGetIntegrations:
    def test_sandbox_first_even_with_stray_live_credentials_in_env(
        self, clean_integration_env: None, unit_tmp_dir: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setenv("DATA_DIR", str(unit_tmp_dir))
        monkeypatch.setenv("SANDBOX_MODE", "true")
        monkeypatch.setenv("STRIPE_SECRET_KEY", "sk_live_stray_123")
        monkeypatch.setenv("RESEND_API_KEY", "re_live_stray_123")
        monkeypatch.setenv("S3_BUCKET", "stray-live-bucket")

        bundle = get_integrations()
        assert isinstance(bundle.payments, MockPaymentAdapter)
        assert isinstance(bundle.email, SandboxOutboxEmailAdapter)
        assert isinstance(bundle.geocoding, LocalGeocodingAdapter)
        assert isinstance(bundle.storage, LocalStorageAdapter)
        # Verify runtime_checkable protocol compliance
        assert isinstance(bundle.payments, PaymentAdapter)
        assert isinstance(bundle.email, EmailAdapter)
        assert isinstance(bundle.geocoding, GeocodingAdapter)
        assert isinstance(bundle.storage, StorageAdapter)

    def test_live_wiring_only_when_sandbox_false_and_explicit_creds_present(
        self, clean_integration_env: None, unit_tmp_dir: Path
    ) -> None:
        cfg = IntegrationConfig(
            data_dir=str(unit_tmp_dir),
            email_outbox_dir=str(unit_tmp_dir / "outbox"),
            storage_dir=str(unit_tmp_dir / "storage"),
            payment_webhook_secret="whsec_live_123",
            sandbox_mode=False,
            stripe_secret_key="sk_live_123",
            resend_api_key="re_live_123",
            resend_from_email="orders@pantrybridge.example",
            enable_live_geocoding=True,
            nominatim_user_agent="PantryBridge/1.0",
            s3_bucket="pb-live-bucket",
        )
        bundle = get_integrations(cfg)
        assert isinstance(bundle.payments, StripePaymentAdapter)
        assert isinstance(bundle.email, ResendEmailAdapter)
        assert isinstance(bundle.geocoding, NominatimGeocodingAdapter)
        assert isinstance(bundle.storage, S3StorageAdapter)

    def test_sandbox_false_without_optional_creds_keeps_local_adapters(
        self, clean_integration_env: None, unit_tmp_dir: Path
    ) -> None:
        cfg = IntegrationConfig(
            data_dir=str(unit_tmp_dir),
            email_outbox_dir=str(unit_tmp_dir / "outbox"),
            storage_dir=str(unit_tmp_dir / "storage"),
            payment_webhook_secret="whsec_live_only",
            sandbox_mode=False,
            enable_live_geocoding=False,
        )
        bundle = get_integrations(cfg)
        assert isinstance(bundle.payments, MockPaymentAdapter)
        assert isinstance(bundle.email, SandboxOutboxEmailAdapter)
        assert isinstance(bundle.geocoding, LocalGeocodingAdapter)
        assert isinstance(bundle.storage, LocalStorageAdapter)

    def test_enable_live_geocoding_independent_of_sandbox_mode_documented(
        self, clean_integration_env: None, unit_tmp_dir: Path
    ) -> None:
        # Documents exact factory.py line 55 behavior: enable_live_geocoding=True
        # selects NominatimGeocodingAdapter even when sandbox_mode=True.
        cfg = IntegrationConfig(
            data_dir=str(unit_tmp_dir),
            email_outbox_dir=str(unit_tmp_dir / "outbox"),
            storage_dir=str(unit_tmp_dir / "storage"),
            payment_webhook_secret="whsec_sandbox",
            sandbox_mode=True,
            enable_live_geocoding=True,
        )
        bundle = get_integrations(cfg)
        assert isinstance(bundle.payments, MockPaymentAdapter)
        assert isinstance(bundle.email, SandboxOutboxEmailAdapter)
        assert isinstance(bundle.geocoding, NominatimGeocodingAdapter)
        assert isinstance(bundle.storage, LocalStorageAdapter)
