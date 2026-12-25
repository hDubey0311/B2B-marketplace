"""Shared fixtures for PantryBridge unit tests.

All filesystem artifacts are written strictly under
``/home/antigravity/pantrybridge/.test_artifacts/unit/`` (never ``/tmp``)
and cleaned up after each test.
"""

from __future__ import annotations

import shutil
import sys
import uuid
from pathlib import Path
from typing import Iterator

import pytest

PROJECT_ROOT = Path(__file__).resolve().parents[2]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

UNIT_ARTIFACTS_ROOT = PROJECT_ROOT / ".test_artifacts" / "unit"

_INTEGRATION_ENV_VARS = (
    "SANDBOX_MODE",
    "DATA_DIR",
    "EMAIL_OUTBOX_DIR",
    "STORAGE_DIR",
    "PAYMENT_WEBHOOK_SECRET",
    "STRIPE_SECRET_KEY",
    "RESEND_API_KEY",
    "RESEND_FROM_EMAIL",
    "ENABLE_LIVE_GEOCODING",
    "NOMINATIM_USER_AGENT",
    "S3_BUCKET",
    "S3_REGION",
)


@pytest.fixture
def unit_tmp_dir() -> Iterator[Path]:
    """Provide an isolated temporary directory inside .test_artifacts/unit/."""
    UNIT_ARTIFACTS_ROOT.mkdir(parents=True, exist_ok=True)
    run_dir = UNIT_ARTIFACTS_ROOT / f"run_{uuid.uuid4().hex}"
    run_dir.mkdir(parents=True, exist_ok=False)
    try:
        yield run_dir
    finally:
        shutil.rmtree(run_dir, ignore_errors=True)
        # Clean up empty parent root after last test finishes.
        try:
            if UNIT_ARTIFACTS_ROOT.exists() and not any(UNIT_ARTIFACTS_ROOT.iterdir()):
                UNIT_ARTIFACTS_ROOT.rmdir()
        except OSError:
            pass


@pytest.fixture
def clean_integration_env(monkeypatch: pytest.MonkeyPatch) -> None:
    """Clear all PantryBridge integration env vars for deterministic tests."""
    for name in _INTEGRATION_ENV_VARS:
        monkeypatch.delenv(name, raising=False)
