"""Shared fixtures for PantryBridge Playwright E2E tests.

Spins up a real single-origin uvicorn server (backend API + built frontend/dist)
on an ephemeral free port with an isolated SQLite DB and data dir under
`.test_artifacts/frontend/`. Never touches `/tmp` or production `data/`.
"""

from __future__ import annotations

import os
import shutil
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from pathlib import Path
from typing import Iterator

import pytest
from playwright.sync_api import Browser, BrowserContext, Page, sync_playwright

REPO_ROOT = Path(__file__).resolve().parents[2]
FRONTEND_DIST = REPO_ROOT / "frontend" / "dist"
TEST_ARTIFACTS_ROOT = REPO_ROOT / ".test_artifacts" / "frontend"
SCREENSHOTS_DIR = Path(__file__).resolve().parent / "artifacts"

SEEDED_PASSWORDS = (
    "PantryAdmin!2026",
    "SolsticeChef!2026",
    "ValleyCrest!2026",
    "PacificRoots!2026",
)


def _find_free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


def _wait_for_health(base_url: str, proc: subprocess.Popen[str], timeout_s: float = 20.0) -> None:
    deadline = time.monotonic() + timeout_s
    last_err: Exception | None = None
    while time.monotonic() < deadline:
        if proc.poll() is not None:
            stdout, stderr = proc.communicate(timeout=2)
            raise RuntimeError(
                f"uvicorn exited early with code {proc.returncode}.\nSTDOUT:\n{stdout}\nSTDERR:\n{stderr}"
            )
        try:
            with urllib.request.urlopen(f"{base_url}/api/health", timeout=1.5) as resp:
                if resp.status == 200:
                    return
        except Exception as exc:  # noqa: BLE001
            last_err = exc
        time.sleep(0.2)
    proc.terminate()
    raise RuntimeError(f"Server did not become healthy at {base_url} within {timeout_s}s: {last_err}")


@dataclass
class PageDiagnostics:
    """Tracks runtime errors, unexpected HTTP failures, and broken images."""

    base_url: str
    console_errors: list[str] = field(default_factory=list)
    external_console_errors: list[str] = field(default_factory=list)
    page_errors: list[str] = field(default_factory=list)
    failed_requests: list[str] = field(default_factory=list)
    external_failed_requests: list[str] = field(default_factory=list)
    broken_images: list[str] = field(default_factory=list)
    allowed_status_paths: list[tuple[int, str]] = field(default_factory=list)

    def allow_status(self, status: int, path_substring: str) -> None:
        self.allowed_status_paths.append((status, path_substring))

    def _is_external(self, url: str) -> bool:
        if not url.startswith(("http://", "https://")):
            return False
        return not url.startswith(self.base_url)

    def _is_allowed(self, status: int, url: str) -> bool:
        for allowed_status, substr in self.allowed_status_paths:
            if status == allowed_status and substr in url:
                return True
        return False

    def attach(self, page: Page) -> None:
        def on_console(msg) -> None:
            if msg.type != "error":
                return
            text = msg.text
            loc_url = (msg.location or {}).get("url", "")
            if self._is_external(loc_url) or "fonts.googleapis.com" in text or "fonts.gstatic.com" in text:
                self.external_console_errors.append(f"{text} ({loc_url})")
            elif "401 (Unauthorized)" in text and any(p == "/api/auth/me" for _, p in self.allowed_status_paths):
                return
            else:
                self.console_errors.append(f"{text} ({loc_url})")

        def on_pageerror(err) -> None:
            self.page_errors.append(str(err))

        def on_response(resp) -> None:
            status = resp.status
            if status < 400:
                return
            url = resp.url
            if self._is_allowed(status, url):
                return
            if self._is_external(url):
                self.external_failed_requests.append(f"{status} {url}")
            else:
                self.failed_requests.append(f"{status} {url}")

        page.on("console", on_console)
        page.on("pageerror", on_pageerror)
        page.on("response", on_response)

    def check_images(self, page: Page, label: str = "") -> None:
        broken = page.evaluate(
            """() => {
                const imgs = Array.from(document.querySelectorAll('img'));
                return imgs
                    .filter(img => !img.complete || img.naturalWidth === 0)
                    .map(img => img.getAttribute('src') || '<no-src>');
            }"""
        )
        for src in broken:
            self.broken_images.append(f"{label or page.url}: {src}")

    def assert_clean(self) -> None:
        problems: list[str] = []
        if self.page_errors:
            problems.append(f"pageerrors: {self.page_errors}")
        if self.console_errors:
            problems.append(f"console.error (first-party): {self.console_errors}")
        if self.failed_requests:
            problems.append(f"failed requests (first-party): {self.failed_requests}")
        if self.broken_images:
            problems.append(f"broken images: {self.broken_images}")
        assert not problems, "Runtime/asset errors detected:\n" + "\n".join(problems)


@pytest.fixture(scope="session")
def server_url() -> Iterator[str]:
    """Start isolated single-origin uvicorn server for the test session."""
    assert (FRONTEND_DIST / "index.html").is_file(), (
        f"frontend/dist/index.html missing at {FRONTEND_DIST}; run `npm run build` in frontend/ first."
    )
    SCREENSHOTS_DIR.mkdir(parents=True, exist_ok=True)
    TEST_ARTIFACTS_ROOT.mkdir(parents=True, exist_ok=True)

    run_dir = TEST_ARTIFACTS_ROOT / f"run_{int(time.time())}_{os.getpid()}"
    data_dir = run_dir / "data"
    data_dir.mkdir(parents=True, exist_ok=True)

    port = _find_free_port()
    base_url = f"http://127.0.0.1:{port}"

    env = os.environ.copy()
    env.update(
        {
            "ENVIRONMENT": "development",
            "SANDBOX_MODE": "true",
            "SEED_DEMO_DATA": "true",
            "COOKIE_SECURE": "false",
            "DATA_DIR": str(data_dir),
            "DATABASE_PATH": str(data_dir / "pantrybridge.db"),
            "STATIC_DIST_DIR": str(FRONTEND_DIST),
            "ALLOWED_ORIGINS": base_url,
            "AUTH_RATE_LIMIT_MAX": "300",
            "PYTHONUNBUFFERED": "1",
        }
    )

    log_file = (run_dir / "uvicorn.log").open("w+", encoding="utf-8")
    proc = subprocess.Popen(
        [
            sys.executable,
            "-m",
            "uvicorn",
            "backend.main:app",
            "--host",
            "127.0.0.1",
            "--port",
            str(port),
            "--log-level",
            "warning",
        ],
        cwd=str(REPO_ROOT),
        env=env,
        stdout=log_file,
        stderr=subprocess.STDOUT,
        text=True,
    )

    try:
        _wait_for_health(base_url, proc)
        yield base_url
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=8)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait(timeout=5)
        log_file.close()
        # Clean up ephemeral DB artifacts unless KEEP_TEST_ARTIFACTS=1
        if os.environ.get("KEEP_TEST_ARTIFACTS") != "1":
            shutil.rmtree(run_dir, ignore_errors=True)


@pytest.fixture(scope="session")
def browser() -> Iterator[Browser]:
    """Launch real headless Chromium from pre-populated /opt/ms-playwright."""
    with sync_playwright() as pw:
        browser = pw.chromium.launch(headless=True)
        try:
            yield browser
        finally:
            browser.close()


@pytest.fixture()
def new_session(browser: Browser, server_url: str):
    """Factory creating an isolated BrowserContext + Page + PageDiagnostics."""
    created: list[tuple[BrowserContext, PageDiagnostics]] = []

    def _make(viewport: dict[str, int] | None = None) -> tuple[BrowserContext, Page, PageDiagnostics]:
        ctx = browser.new_context(viewport=viewport or {"width": 1440, "height": 900})
        page = ctx.new_page()
        page.set_default_timeout(12000)
        diag = PageDiagnostics(base_url=server_url)
        # /api/auth/me returning 401 when unauthenticated is expected on initial load.
        diag.allow_status(401, "/api/auth/me")
        diag.attach(page)
        created.append((ctx, diag))
        return ctx, page, diag

    yield _make

    for ctx, _ in created:
        ctx.close()


def login_via_ui(page: Page, server_url: str, email: str, password: str, *, use_chip: bool = False) -> None:
    """Log into PantryBridge through the real /login form."""
    page.goto(f"{server_url}/login", wait_until="networkidle")
    if use_chip:
        page.locator("button", has_text=email).first.click()
        assert page.locator("#login-email").input_value() == email
    else:
        page.locator("#login-email").fill(email)
    page.locator("#login-password").fill(password)
    page.get_by_role("button", name="Sign in", exact=True).click()
    page.wait_for_url(lambda url: "/login" not in url, timeout=12000)
    page.wait_for_load_state("networkidle")


def screenshot_path(name: str) -> Path:
    SCREENSHOTS_DIR.mkdir(parents=True, exist_ok=True)
    return SCREENSHOTS_DIR / name
