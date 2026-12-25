"""Application configuration loaded from environment variables."""

from __future__ import annotations

import os
import secrets
from dataclasses import dataclass, field
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent


def _parse_bool(value: str | None, default: bool) -> bool:
    if value is None or value.strip() == "":
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


def _parse_int(value: str | None, default: int) -> int:
    if value is None or value.strip() == "":
        return default
    try:
        return int(value.strip())
    except ValueError:
        return default


def _parse_origins(value: str | None) -> list[str]:
    if not value or not value.strip():
        return [
            "http://127.0.0.1:8000",
            "http://localhost:8000",
            "http://127.0.0.1:5173",
            "http://localhost:5173",
        ]
    return [origin.strip() for origin in value.split(",") if origin.strip()]


def load_or_create_secret(secret_path: Path, env_value: str | None = None) -> str:
    """Return configured session secret or persist a CSPRNG secret with 0600 perms."""
    if env_value and env_value.strip():
        return env_value.strip()
    secret_path.parent.mkdir(parents=True, exist_ok=True)
    if secret_path.exists():
        existing = secret_path.read_text(encoding="utf-8").strip()
        if existing:
            return existing
    generated = secrets.token_urlsafe(48)
    fd = os.open(str(secret_path), os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            handle.write(generated)
    finally:
        try:
            os.chmod(secret_path, 0o600)
        except OSError:
            pass
    return generated


@dataclass
class AppConfig:
    """Runtime settings for PantryBridge."""

    environment: str = "development"
    sandbox_mode: bool = True
    seed_demo_data: bool = True
    data_dir: Path = field(default_factory=lambda: REPO_ROOT / "data")
    database_path: Path = field(default_factory=lambda: REPO_ROOT / "data" / "pantrybridge.db")
    cookie_secure: bool = False
    cookie_name: str = "pb_session"
    session_secret: str = ""
    session_ttl_hours: int = 168
    allowed_origins: list[str] = field(
        default_factory=lambda: [
            "http://127.0.0.1:8000",
            "http://localhost:8000",
            "http://127.0.0.1:5173",
            "http://localhost:5173",
        ]
    )
    static_dist_dir: Path = field(default_factory=lambda: REPO_ROOT / "frontend" / "dist")
    auth_rate_limit_max: int = 30
    auth_rate_limit_window_seconds: int = 60
    demo_seed_password: str | None = None
    default_tax_rate_bps: int = 825  # 8.25% sales/wholesale tax placeholder

    def ensure_dirs(self) -> None:
        self.data_dir.mkdir(parents=True, exist_ok=True)
        self.database_path.parent.mkdir(parents=True, exist_ok=True)
        if not self.session_secret:
            self.session_secret = load_or_create_secret(self.data_dir / ".session_secret")

    @classmethod
    def from_env(cls) -> AppConfig:
        environment = os.getenv("ENVIRONMENT", "development").strip() or "development"
        sandbox_mode = _parse_bool(os.getenv("SANDBOX_MODE"), True)
        seed_demo_data = _parse_bool(os.getenv("SEED_DEMO_DATA"), True)

        raw_data_dir = os.getenv("DATA_DIR", "").strip()
        data_dir = Path(raw_data_dir).expanduser().resolve() if raw_data_dir else (REPO_ROOT / "data")

        raw_db_path = os.getenv("DATABASE_PATH", "").strip()
        database_path = (
            Path(raw_db_path).expanduser().resolve()
            if raw_db_path
            else (data_dir / "pantrybridge.db")
        )

        raw_static = os.getenv("STATIC_DIST_DIR", "").strip()
        static_dist_dir = (
            Path(raw_static).expanduser().resolve()
            if raw_static
            else (REPO_ROOT / "frontend" / "dist")
        )

        cookie_secure = _parse_bool(os.getenv("COOKIE_SECURE"), False)
        session_ttl_hours = max(1, _parse_int(os.getenv("SESSION_TTL_HOURS"), 168))
        auth_rate_limit_max = max(1, _parse_int(os.getenv("AUTH_RATE_LIMIT_MAX"), 30))
        auth_rate_limit_window_seconds = max(
            1, _parse_int(os.getenv("AUTH_RATE_LIMIT_WINDOW_SECONDS"), 60)
        )
        default_tax_rate_bps = max(0, min(3000, _parse_int(os.getenv("DEFAULT_TAX_RATE_BPS"), 825)))

        session_secret = load_or_create_secret(
            data_dir / ".session_secret",
            os.getenv("SESSION_SECRET"),
        )

        cfg = cls(
            environment=environment,
            sandbox_mode=sandbox_mode,
            seed_demo_data=seed_demo_data,
            data_dir=data_dir,
            database_path=database_path,
            cookie_secure=cookie_secure,
            session_secret=session_secret,
            session_ttl_hours=session_ttl_hours,
            allowed_origins=_parse_origins(os.getenv("ALLOWED_ORIGINS")),
            static_dist_dir=static_dist_dir,
            auth_rate_limit_max=auth_rate_limit_max,
            auth_rate_limit_window_seconds=auth_rate_limit_window_seconds,
            demo_seed_password=os.getenv("DEMO_SEED_PASSWORD") or None,
            default_tax_rate_bps=default_tax_rate_bps,
        )
        cfg.ensure_dirs()
        return cfg
