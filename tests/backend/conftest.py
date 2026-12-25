"""Live uvicorn + real SQLite fixtures and stdlib HTTP client for backend tests."""

from __future__ import annotations

import http.cookiejar
import json
import os
import shutil
import socket
import sqlite3
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Generator

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
TEST_ARTIFACTS_ROOT = REPO_ROOT / ".test_artifacts" / "backend"

# Seeded sandbox demo credentials (from backend/seed.py)
ADMIN_CREDS = ("admin@pantrybridge.local", "PantryAdmin!2026")
REST_SOLSTICE = ("chef@solsticekitchen.local", "SolsticeChef!2026")
REST_OLIVE = ("buyer@oliveandoak.local", "OliveOak!2026")
REST_MARIPOSA = ("orders@mariposa.local", "Mariposa!2026")
REST_SAFFRON = ("ops@saffronhouse.local", "Saffron!2026")
SUP_VALLEY = ("sales@valleycrest.local", "ValleyCrest!2026")
SUP_HARBOR = ("desk@harborline.local", "HarborLine!2026")
SUP_HEARTH = ("orders@hearthstone.local", "HearthStone!2026")
SUP_MEADOW = ("hello@meadowbrook.local", "MeadowBrook!2026")
SUP_APEX = ("supply@apexkitchen.local", "ApexKitchen!2026")
SUP_PACIFIC_PENDING = ("hello@pacificroots.local", "PacificRoots!2026")

WEBHOOK_SECRET = "pb_test_webhook_secret_2026_deterministic"


def find_free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        sock.listen(1)
        return int(sock.getsockname()[1])


@dataclass
class HttpResponse:
    status: int
    headers: dict[str, str]
    raw_headers: list[tuple[str, str]]
    body: bytes
    url: str

    @property
    def text(self) -> str:
        return self.body.decode("utf-8", errors="replace")

    def json(self) -> Any:
        return json.loads(self.body.decode("utf-8"))

    def header(self, name: str, default: str = "") -> str:
        target = name.lower()
        for k, v in self.headers.items():
            if k.lower() == target:
                return v
        return default

    def set_cookie_headers(self) -> list[str]:
        return [v for k, v in self.raw_headers if k.lower() == "set-cookie"]


class _NoRedirectHandler(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


class ApiClient:
    """Stdlib urllib + cookiejar HTTP client for live uvicorn integration tests."""

    def __init__(self, base_url: str, default_csrf: bool = True) -> None:
        self.base_url = base_url.rstrip("/")
        self.cookie_jar = http.cookiejar.CookieJar()
        self.opener = urllib.request.build_opener(
            urllib.request.HTTPCookieProcessor(self.cookie_jar),
            _NoRedirectHandler(),
        )
        self.default_csrf = default_csrf

    def cookie_value(self, name: str) -> str | None:
        for c in self.cookie_jar:
            if c.name == name:
                return c.value
        return None

    def clear_cookies(self) -> None:
        self.cookie_jar.clear()

    def request(
        self,
        method: str,
        path: str,
        json_body: Any = None,
        raw_body: bytes | None = None,
        headers: dict[str, str] | None = None,
        include_csrf: bool | None = None,
        content_type: str | None = None,
        timeout: float = 15.0,
    ) -> HttpResponse:
        url = path if path.startswith("http") else f"{self.base_url}{path}"
        req_headers: dict[str, str] = {}
        if include_csrf is None:
            include_csrf = self.default_csrf
        if include_csrf and method.upper() in {"POST", "PATCH", "PUT", "DELETE"}:
            req_headers["X-Requested-With"] = "PantryBridge"

        data: bytes | None = None
        if raw_body is not None:
            data = raw_body
            if content_type:
                req_headers["Content-Type"] = content_type
        elif json_body is not None:
            data = json.dumps(json_body).encode("utf-8")
            req_headers["Content-Type"] = content_type or "application/json"

        if headers:
            req_headers.update(headers)

        req = urllib.request.Request(url=url, data=data, headers=req_headers, method=method.upper())
        try:
            with self.opener.open(req, timeout=timeout) as resp:
                raw_headers = list(resp.headers.items())
                return HttpResponse(
                    status=int(resp.status),
                    headers={k.lower(): v for k, v in raw_headers},
                    raw_headers=raw_headers,
                    body=resp.read(),
                    url=resp.geturl(),
                )
        except urllib.error.HTTPError as err:
            raw_headers = list(err.headers.items()) if err.headers else []
            body = err.read() if err.fp is not None else b""
            return HttpResponse(
                status=int(err.code),
                headers={k.lower(): v for k, v in raw_headers},
                raw_headers=raw_headers,
                body=body,
                url=url,
            )

    def get(self, path: str, headers: dict[str, str] | None = None, timeout: float = 15.0) -> HttpResponse:
        return self.request("GET", path, headers=headers, timeout=timeout)

    def post(
        self,
        path: str,
        json_body: Any = None,
        raw_body: bytes | None = None,
        headers: dict[str, str] | None = None,
        include_csrf: bool | None = None,
        content_type: str | None = None,
    ) -> HttpResponse:
        return self.request(
            "POST",
            path,
            json_body=json_body,
            raw_body=raw_body,
            headers=headers,
            include_csrf=include_csrf,
            content_type=content_type,
        )

    def patch(
        self,
        path: str,
        json_body: Any = None,
        headers: dict[str, str] | None = None,
        include_csrf: bool | None = None,
    ) -> HttpResponse:
        return self.request(
            "PATCH",
            path,
            json_body=json_body,
            headers=headers,
            include_csrf=include_csrf,
        )

    def delete(
        self,
        path: str,
        headers: dict[str, str] | None = None,
        include_csrf: bool | None = None,
    ) -> HttpResponse:
        return self.request("DELETE", path, headers=headers, include_csrf=include_csrf)

    def login(self, email: str, password: str) -> HttpResponse:
        resp = self.post("/api/auth/login", {"email": email, "password": password})
        return resp


class LiveServer:
    """Manages an isolated uvicorn subprocess backed by a real SQLite DB."""

    def __init__(
        self,
        work_dir: Path,
        extra_env: dict[str, str] | None = None,
        port: int | None = None,
    ) -> None:
        self.work_dir = work_dir
        self.data_dir = work_dir / "data"
        self.db_path = self.data_dir / "pantrybridge.db"
        self.log_path = work_dir / "uvicorn.log"
        self.port = port or find_free_port()
        self.base_url = f"http://127.0.0.1:{self.port}"
        self.extra_env = extra_env or {}
        self.proc: subprocess.Popen[bytes] | None = None
        self._log_file = None

    def start(self, timeout: float = 20.0) -> None:
        self.data_dir.mkdir(parents=True, exist_ok=True)
        env = os.environ.copy()
        env.update(
            {
                "ENVIRONMENT": "test",
                "SANDBOX_MODE": "true",
                "SEED_DEMO_DATA": "true",
                "DATA_DIR": str(self.data_dir),
                "DATABASE_PATH": str(self.db_path),
                "PAYMENT_WEBHOOK_SECRET": WEBHOOK_SECRET,
                "COOKIE_SECURE": "false",
                "AUTH_RATE_LIMIT_MAX": "200",
                "AUTH_RATE_LIMIT_WINDOW_SECONDS": "60",
                "PYTHONUNBUFFERED": "1",
                "PYTHONPATH": str(REPO_ROOT),
            }
        )
        env.update(self.extra_env)

        self._log_file = open(self.log_path, "ab")
        python_bin = shutil.which("python3") or sys.executable
        cmd = [
            python_bin,
            "-m",
            "uvicorn",
            "backend.main:app",
            "--host",
            "127.0.0.1",
            "--port",
            str(self.port),
            "--log-level",
            "info",
        ]
        self.proc = subprocess.Popen(
            cmd,
            cwd=str(REPO_ROOT),
            env=env,
            stdout=self._log_file,
            stderr=subprocess.STDOUT,
        )

        deadline = time.monotonic() + timeout
        last_err: Exception | None = None
        while time.monotonic() < deadline:
            if self.proc.poll() is not None:
                logs = self.read_logs()
                raise RuntimeError(
                    f"uvicorn exited early with code {self.proc.returncode}:\n{logs}"
                )
            try:
                with urllib.request.urlopen(f"{self.base_url}/api/health", timeout=1.0) as resp:
                    if resp.status == 200:
                        return
            except Exception as exc:
                last_err = exc
                time.sleep(0.15)
        self.stop()
        raise RuntimeError(
            f"uvicorn failed to become healthy within {timeout}s (last_err={last_err}):\n{self.read_logs()}"
        )

    def stop(self) -> None:
        if self.proc is not None and self.proc.poll() is None:
            self.proc.terminate()
            try:
                self.proc.wait(timeout=5.0)
            except subprocess.TimeoutExpired:
                self.proc.kill()
                self.proc.wait(timeout=5.0)
        self.proc = None
        if self._log_file is not None:
            try:
                self._log_file.close()
            except Exception:
                pass
            self._log_file = None

    def read_logs(self) -> str:
        if self.log_path.exists():
            return self.log_path.read_text(encoding="utf-8", errors="replace")
        return ""

    def connect_db(self) -> sqlite3.Connection:
        conn = sqlite3.connect(str(self.db_path), timeout=5.0)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON;")
        return conn

    def new_client(self) -> ApiClient:
        return ApiClient(self.base_url)


@pytest.fixture(scope="session", autouse=True)
def _prepare_artifacts_dir() -> Generator[Path, None, None]:
    if TEST_ARTIFACTS_ROOT.exists():
        shutil.rmtree(TEST_ARTIFACTS_ROOT, ignore_errors=True)
    TEST_ARTIFACTS_ROOT.mkdir(parents=True, exist_ok=True)
    yield TEST_ARTIFACTS_ROOT


@pytest.fixture(scope="session")
def server() -> Generator[LiveServer, None, None]:
    """Primary shared live uvicorn server with fresh seeded SQLite DB."""
    srv = LiveServer(TEST_ARTIFACTS_ROOT / "primary")
    srv.start()
    try:
        yield srv
    finally:
        srv.stop()


@pytest.fixture(scope="session")
def logged_in_clients(server: LiveServer) -> dict[str, ApiClient]:
    """Reusable authenticated ApiClient sessions for seeded roles."""
    mapping = {
        "admin": ADMIN_CREDS,
        "rest_solstice": REST_SOLSTICE,
        "rest_olive": REST_OLIVE,
        "rest_mariposa": REST_MARIPOSA,
        "rest_saffron": REST_SAFFRON,
        "sup_valley": SUP_VALLEY,
        "sup_harbor": SUP_HARBOR,
        "sup_hearth": SUP_HEARTH,
        "sup_meadow": SUP_MEADOW,
        "sup_apex": SUP_APEX,
        "sup_pacific": SUP_PACIFIC_PENDING,
    }
    clients: dict[str, ApiClient] = {}
    for key, (email, pw) in mapping.items():
        c = server.new_client()
        resp = c.login(email, pw)
        assert resp.status == 200, f"Login failed for {key} ({email}): {resp.status} {resp.text}"
        clients[key] = c
    return clients


@pytest.fixture()
def client(server: LiveServer) -> ApiClient:
    return server.new_client()


@pytest.fixture()
def fresh_server() -> Generator[LiveServer, None, None]:
    """Yields a dedicated isolated live uvicorn server inside .test_artifacts."""
    run_dir = TEST_ARTIFACTS_ROOT / f"isolated_{time.time_ns()}"
    srv = LiveServer(run_dir)
    srv.start()
    try:
        yield srv
    finally:
        srv.stop()


@pytest.fixture(scope="session")
def non_sandbox_server() -> Generator[LiveServer, None, None]:
    """Live uvicorn server running with SANDBOX_MODE=false."""
    srv = LiveServer(
        TEST_ARTIFACTS_ROOT / "non_sandbox",
        extra_env={
            "SANDBOX_MODE": "false",
            "SEED_DEMO_DATA": "true",
        },
    )
    srv.start()
    try:
        yield srv
    finally:
        srv.stop()


@pytest.fixture(scope="session")
def rate_limit_server() -> Generator[LiveServer, None, None]:
    """Live uvicorn server with tight auth rate limit for 429 verification."""
    srv = LiveServer(
        TEST_ARTIFACTS_ROOT / "rate_limit",
        extra_env={
            "AUTH_RATE_LIMIT_MAX": "4",
            "AUTH_RATE_LIMIT_WINDOW_SECONDS": "60",
        },
    )
    srv.start()
    try:
        yield srv
    finally:
        srv.stop()
