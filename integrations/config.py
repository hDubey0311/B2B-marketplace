"""Environment-driven configuration for PantryBridge integrations.

All secrets are loaded strictly from environment variables (or generated via
CSPRNG and persisted with 0600 permissions inside ``data_dir`` in sandbox mode).
Secret values are excluded from ``repr()`` to avoid accidental leakage in logs.
"""

from __future__ import annotations

import os
import secrets
import stat
from dataclasses import dataclass, field
from pathlib import Path

_WEBHOOK_SECRET_FILENAME = ".webhook_secret"
_TRUTHY = {"1", "true", "yes", "on"}
_FALSY = {"0", "false", "no", "off"}


def _parse_bool(raw: str | None, *, default: bool) -> bool:
    if raw is None:
        return default
    normalized = raw.strip().lower()
    if normalized in _TRUTHY:
        return True
    if normalized in _FALSY:
        return False
    return default


def _clean_optional(raw: str | None) -> str | None:
    if raw is None:
        return None
    stripped = raw.strip()
    return stripped or None


def _load_or_create_sandbox_webhook_secret(data_dir: Path) -> str:
    """Load or atomically create a CSPRNG webhook secret with 0600 permissions."""
    data_dir.mkdir(parents=True, exist_ok=True)
    secret_path = data_dir / _WEBHOOK_SECRET_FILENAME

    if secret_path.exists():
        _enforce_owner_only_permissions(secret_path)
        existing = secret_path.read_text(encoding="utf-8").strip()
        if existing:
            return existing

    new_secret = secrets.token_urlsafe(32)
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL
    try:
        fd = os.open(str(secret_path), flags, 0o600)
    except FileExistsError:
        _enforce_owner_only_permissions(secret_path)
        existing = secret_path.read_text(encoding="utf-8").strip()
        if existing:
            return existing
        # File existed but was empty; overwrite securely.
        temp_path = data_dir / f"{_WEBHOOK_SECRET_FILENAME}.{secrets.token_hex(4)}.tmp"
        tmp_fd = os.open(str(temp_path), os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        try:
            with os.fdopen(tmp_fd, "w", encoding="utf-8") as fh:
                fh.write(new_secret)
                fh.flush()
                os.fsync(fh.fileno())
            os.replace(temp_path, secret_path)
            _enforce_owner_only_permissions(secret_path)
        finally:
            if temp_path.exists():
                try:
                    temp_path.unlink()
                except OSError:
                    pass
        return new_secret
    else:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write(new_secret)
            fh.flush()
            os.fsync(fh.fileno())
        _enforce_owner_only_permissions(secret_path)
        return new_secret


def _enforce_owner_only_permissions(path: Path) -> None:
    try:
        current_mode = stat.S_IMODE(path.stat().st_mode)
        if current_mode != 0o600:
            os.chmod(path, 0o600)
    except OSError:
        # Best-effort tightening on platforms/filesystems without POSIX chmod.
        pass


@dataclass(frozen=True)
class IntegrationConfig:
    """Configuration bundle consumed by ``integrations.factory.get_integrations``."""

    data_dir: str
    email_outbox_dir: str
    storage_dir: str
    payment_webhook_secret: str = field(repr=False)
    sandbox_mode: bool = True
    stripe_secret_key: str | None = field(default=None, repr=False)
    resend_api_key: str | None = field(default=None, repr=False)
    resend_from_email: str = "orders@pantrybridge.local"
    enable_live_geocoding: bool = False
    nominatim_user_agent: str = "PantryBridge/1.0"
    google_maps_api_key: str | None = field(default=None, repr=False)
    s3_bucket: str | None = None

    @classmethod
    def from_env(cls, data_dir: str | None = None) -> IntegrationConfig:
        """Build an ``IntegrationConfig`` from environment variables.

        Raises:
            ValueError: If ``sandbox_mode`` is False and ``PAYMENT_WEBHOOK_SECRET``
                is missing or blank.
        """
        sandbox_mode = _parse_bool(os.environ.get("SANDBOX_MODE"), default=True)

        default_data_dir = str(Path(__file__).resolve().parent.parent / "data")
        resolved_data_dir = Path(
            data_dir or _clean_optional(os.environ.get("DATA_DIR")) or default_data_dir
        ).resolve()

        email_outbox_dir = str(
            Path(
                _clean_optional(os.environ.get("EMAIL_OUTBOX_DIR"))
                or (resolved_data_dir / "outbox")
            ).resolve()
        )
        storage_dir = str(
            Path(
                _clean_optional(os.environ.get("STORAGE_DIR"))
                or (resolved_data_dir / "storage")
            ).resolve()
        )

        webhook_secret = _clean_optional(os.environ.get("PAYMENT_WEBHOOK_SECRET"))
        if not webhook_secret:
            if sandbox_mode:
                webhook_secret = _load_or_create_sandbox_webhook_secret(resolved_data_dir)
            else:
                raise ValueError(
                    "PAYMENT_WEBHOOK_SECRET environment variable is required when "
                    "SANDBOX_MODE is false."
                )

        resend_from = (
            _clean_optional(os.environ.get("RESEND_FROM_EMAIL"))
            or "orders@pantrybridge.local"
        )
        user_agent = (
            _clean_optional(os.environ.get("NOMINATIM_USER_AGENT"))
            or "PantryBridge/1.0"
        )

        return cls(
            sandbox_mode=sandbox_mode,
            data_dir=str(resolved_data_dir),
            email_outbox_dir=email_outbox_dir,
            storage_dir=storage_dir,
            payment_webhook_secret=webhook_secret,
            stripe_secret_key=_clean_optional(os.environ.get("STRIPE_SECRET_KEY")),
            resend_api_key=_clean_optional(os.environ.get("RESEND_API_KEY")),
            resend_from_email=resend_from,
            enable_live_geocoding=_parse_bool(
                os.environ.get("ENABLE_LIVE_GEOCODING"), default=False
            ),
            nominatim_user_agent=user_agent,
            google_maps_api_key=_clean_optional(os.environ.get("GOOGLE_MAPS_API_KEY")),
            s3_bucket=_clean_optional(os.environ.get("S3_BUCKET")),
        )
