"""Exhaustive unit tests for integrations/config.py."""

from __future__ import annotations

import stat
from pathlib import Path

import pytest

from integrations.config import IntegrationConfig


class TestIntegrationConfigFromEnv:
    def test_sandbox_auto_generates_0600_secret_and_persists_across_reloads(
        self, clean_integration_env: None, unit_tmp_dir: Path
    ) -> None:
        cfg1 = IntegrationConfig.from_env(data_dir=str(unit_tmp_dir))
        assert cfg1.sandbox_mode is True
        assert cfg1.data_dir == str(unit_tmp_dir.resolve())
        assert cfg1.email_outbox_dir == str((unit_tmp_dir / "outbox").resolve())
        assert cfg1.storage_dir == str((unit_tmp_dir / "storage").resolve())
        assert len(cfg1.payment_webhook_secret) >= 32

        secret_file = unit_tmp_dir / ".webhook_secret"
        assert secret_file.exists()
        assert stat.S_IMODE(secret_file.stat().st_mode) == 0o600
        assert secret_file.read_text(encoding="utf-8").strip() == cfg1.payment_webhook_secret

        # Reload must return the exact same secret.
        cfg2 = IntegrationConfig.from_env(data_dir=str(unit_tmp_dir))
        assert cfg2.payment_webhook_secret == cfg1.payment_webhook_secret

    def test_tightens_loose_permissions_on_existing_secret_file(
        self, clean_integration_env: None, unit_tmp_dir: Path
    ) -> None:
        secret_file = unit_tmp_dir / ".webhook_secret"
        secret_file.write_text("existing_sandbox_secret_value_123456", encoding="utf-8")
        secret_file.chmod(0o644)

        cfg = IntegrationConfig.from_env(data_dir=str(unit_tmp_dir))
        assert cfg.payment_webhook_secret == "existing_sandbox_secret_value_123456"
        assert stat.S_IMODE(secret_file.stat().st_mode) == 0o600

    def test_empty_secret_file_is_regenerated_with_0600(
        self, clean_integration_env: None, unit_tmp_dir: Path
    ) -> None:
        secret_file = unit_tmp_dir / ".webhook_secret"
        secret_file.write_text("   \n", encoding="utf-8")
        secret_file.chmod(0o644)

        cfg = IntegrationConfig.from_env(data_dir=str(unit_tmp_dir))
        assert len(cfg.payment_webhook_secret) >= 32
        assert stat.S_IMODE(secret_file.stat().st_mode) == 0o600
        assert secret_file.read_text(encoding="utf-8").strip() == cfg.payment_webhook_secret
        # No leftover temp files.
        assert list(unit_tmp_dir.glob("*.tmp")) == []

    def test_env_webhook_secret_overrides_persisted_file(
        self, clean_integration_env: None, unit_tmp_dir: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        (unit_tmp_dir / ".webhook_secret").write_text("file_secret_value", encoding="utf-8")
        monkeypatch.setenv("PAYMENT_WEBHOOK_SECRET", "  env_secret_override  ")

        cfg = IntegrationConfig.from_env(data_dir=str(unit_tmp_dir))
        assert cfg.payment_webhook_secret == "env_secret_override"

    @pytest.mark.parametrize("raw_secret", [None, "", "   "])
    def test_fails_closed_when_sandbox_false_and_secret_missing_or_blank(
        self,
        clean_integration_env: None,
        unit_tmp_dir: Path,
        monkeypatch: pytest.MonkeyPatch,
        raw_secret: str | None,
    ) -> None:
        monkeypatch.setenv("SANDBOX_MODE", "false")
        if raw_secret is not None:
            monkeypatch.setenv("PAYMENT_WEBHOOK_SECRET", raw_secret)

        with pytest.raises(ValueError, match="PAYMENT_WEBHOOK_SECRET"):
            IntegrationConfig.from_env(data_dir=str(unit_tmp_dir))
        # Must NOT auto-create a fallback secret file when failing closed.
        assert not (unit_tmp_dir / ".webhook_secret").exists()

    def test_live_mode_with_explicit_secret_and_custom_dirs(
        self, clean_integration_env: None, unit_tmp_dir: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        custom_outbox = unit_tmp_dir / "custom_mail"
        custom_storage = unit_tmp_dir / "custom_store"
        monkeypatch.setenv("SANDBOX_MODE", "0")
        monkeypatch.setenv("DATA_DIR", str(unit_tmp_dir))
        monkeypatch.setenv("EMAIL_OUTBOX_DIR", str(custom_outbox))
        monkeypatch.setenv("STORAGE_DIR", str(custom_storage))
        monkeypatch.setenv("PAYMENT_WEBHOOK_SECRET", "whsec_live_123")
        monkeypatch.setenv("STRIPE_SECRET_KEY", "sk_live_secret_999")
        monkeypatch.setenv("RESEND_API_KEY", "re_live_secret_888")
        monkeypatch.setenv("RESEND_FROM_EMAIL", "billing@pantrybridge.example")
        monkeypatch.setenv("ENABLE_LIVE_GEOCODING", "yes")
        monkeypatch.setenv("NOMINATIM_USER_AGENT", "PantryBridgeTest/2.0")
        monkeypatch.setenv("S3_BUCKET", "pb-invoices")

        cfg = IntegrationConfig.from_env()
        assert cfg.sandbox_mode is False
        assert cfg.email_outbox_dir == str(custom_outbox.resolve())
        assert cfg.storage_dir == str(custom_storage.resolve())
        assert cfg.payment_webhook_secret == "whsec_live_123"
        assert cfg.stripe_secret_key == "sk_live_secret_999"
        assert cfg.resend_api_key == "re_live_secret_888"
        assert cfg.resend_from_email == "billing@pantrybridge.example"
        assert cfg.enable_live_geocoding is True
        assert cfg.nominatim_user_agent == "PantryBridgeTest/2.0"
        assert cfg.s3_bucket == "pb-invoices"

    def test_repr_redacts_all_secrets(
        self, clean_integration_env: None, unit_tmp_dir: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setenv("PAYMENT_WEBHOOK_SECRET", "whsec_TOP_SECRET_WEBHOOK")
        monkeypatch.setenv("STRIPE_SECRET_KEY", "sk_live_TOP_SECRET_STRIPE")
        monkeypatch.setenv("RESEND_API_KEY", "re_live_TOP_SECRET_RESEND")

        cfg = IntegrationConfig.from_env(data_dir=str(unit_tmp_dir))
        rendered = repr(cfg)
        assert "whsec_TOP_SECRET_WEBHOOK" not in rendered
        assert "sk_live_TOP_SECRET_STRIPE" not in rendered
        assert "re_live_TOP_SECRET_RESEND" not in rendered
        assert "payment_webhook_secret" not in rendered
        assert "stripe_secret_key" not in rendered
        assert "resend_api_key" not in rendered

    @pytest.mark.parametrize(
        ("raw_val", "expected"),
        [
            ("1", True),
            ("true", True),
            ("TRUE", True),
            ("yes", True),
            ("on", True),
            ("0", False),
            ("false", False),
            ("NO", False),
            ("off", False),
            ("maybe", True),  # Unknown falls back to default=True for SANDBOX_MODE
        ],
    )
    def test_sandbox_mode_boolean_parsing(
        self,
        clean_integration_env: None,
        unit_tmp_dir: Path,
        monkeypatch: pytest.MonkeyPatch,
        raw_val: str,
        expected: bool,
    ) -> None:
        monkeypatch.setenv("SANDBOX_MODE", raw_val)
        monkeypatch.setenv("PAYMENT_WEBHOOK_SECRET", "whsec_test_bool")
        cfg = IntegrationConfig.from_env(data_dir=str(unit_tmp_dir))
        assert cfg.sandbox_mode is expected

    def test_blank_optional_env_vars_clean_to_none_or_defaults(
        self, clean_integration_env: None, unit_tmp_dir: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setenv("STRIPE_SECRET_KEY", "   ")
        monkeypatch.setenv("RESEND_API_KEY", "")
        monkeypatch.setenv("RESEND_FROM_EMAIL", "   ")
        monkeypatch.setenv("NOMINATIM_USER_AGENT", "   ")
        monkeypatch.setenv("S3_BUCKET", "  ")
        cfg = IntegrationConfig.from_env(data_dir=str(unit_tmp_dir))
        assert cfg.stripe_secret_key is None
        assert cfg.resend_api_key is None
        assert cfg.resend_from_email == "orders@pantrybridge.local"
        assert cfg.nominatim_user_agent == "PantryBridge/1.0"
        assert cfg.s3_bucket is None
