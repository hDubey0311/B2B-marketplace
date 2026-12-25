"""FastAPI application factory, security middleware, error handlers, and SPA static hosting."""

from __future__ import annotations

import logging
import os
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse

from backend.config import AppConfig
from backend.db import Database
from backend.errors import AppError, error_payload
from backend.routers import (
    admin,
    auth,
    cart,
    catalog,
    health,
    invoices,
    messages,
    notifications,
    orders,
    par_lists,
    reviews,
    rfqs,
    suppliers,
    webhooks,
)
from backend.schema import init_schema
from backend.security import SlidingWindowRateLimiter
from backend.seed import seed_database
from integrations.config import IntegrationConfig
from integrations.factory import get_integrations

logger = logging.getLogger(__name__)


def _build_integration_bundle(config: AppConfig):
    # Ensure IntegrationConfig aligns with AppConfig data_dir and sandbox_mode
    prev_data_dir = os.environ.get("DATA_DIR")
    prev_sandbox = os.environ.get("SANDBOX_MODE")
    try:
        os.environ["DATA_DIR"] = str(config.data_dir)
        os.environ["SANDBOX_MODE"] = "true" if config.sandbox_mode else "false"
        int_cfg = IntegrationConfig.from_env(data_dir=str(config.data_dir))
    finally:
        if prev_data_dir is None:
            os.environ.pop("DATA_DIR", None)
        else:
            os.environ["DATA_DIR"] = prev_data_dir
        if prev_sandbox is None:
            os.environ.pop("SANDBOX_MODE", None)
        else:
            os.environ["SANDBOX_MODE"] = prev_sandbox
    return get_integrations(int_cfg)


def create_app(config: AppConfig | None = None) -> FastAPI:
    cfg = config if config is not None else AppConfig.from_env()
    cfg.ensure_dirs()

    db = Database(cfg.database_path)
    integrations = _build_integration_bundle(cfg)

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        cfg.ensure_dirs()
        with db.write() as conn:
            init_schema(conn)
            if cfg.seed_demo_data:
                seeded = seed_database(
                    conn,
                    integrations=integrations,
                    password_override=cfg.demo_seed_password,
                )
                if seeded:
                    logger.info("PantryBridge seeded deterministic sandbox demo data.")
        yield

    app = FastAPI(
        title="PantryBridge API",
        version="1.0.0",
        docs_url="/api/docs" if cfg.sandbox_mode else None,
        redoc_url=None,
        lifespan=lifespan,
    )

    app.state.config = cfg
    app.state.db = db
    app.state.integrations = integrations
    app.state.auth_rate_limiter = SlidingWindowRateLimiter(
        max_requests=cfg.auth_rate_limit_max,
        window_seconds=cfg.auth_rate_limit_window_seconds,
    )

    # CORS allowlist
    app.add_middleware(
        CORSMiddleware,
        allow_origins=cfg.allowed_origins,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PATCH", "PUT", "DELETE", "OPTIONS"],
        allow_headers=["Content-Type", "X-Requested-With", "Idempotency-Key", "X-PantryBridge-Signature"],
    )

    # Security headers middleware
    @app.middleware("http")
    async def add_security_headers(request: Request, call_next):
        response = await call_next(request)
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
        if request.url.path.startswith("/api/"):
            response.headers.setdefault("Cache-Control", "no-store")
        else:
            response.headers.setdefault(
                "Content-Security-Policy",
                "default-src 'self'; img-src 'self' data:; style-src 'self' 'unsafe-inline' https://fonts.googleapis.com; font-src 'self' data: https://fonts.gstatic.com; script-src 'self'; connect-src 'self'; frame-ancestors 'none';",
            )
        return response

    # Standardized error handlers
    @app.exception_handler(AppError)
    async def app_error_handler(_request: Request, exc: AppError):
        return JSONResponse(
            status_code=exc.status_code,
            content=error_payload(exc.code, exc.message, exc.details),
        )

    @app.exception_handler(HTTPException)
    async def http_exception_handler(_request: Request, exc: HTTPException):
        message = exc.detail if isinstance(exc.detail, str) else "Request failed."
        return JSONResponse(
            status_code=exc.status_code,
            content=error_payload(f"HTTP_{exc.status_code}", message),
        )

    @app.exception_handler(RequestValidationError)
    async def validation_error_handler(_request: Request, exc: RequestValidationError):
        clean_errors = [
            {
                "loc": [str(part) for part in err.get("loc", [])],
                "msg": str(err.get("msg", "Invalid value")),
                "type": str(err.get("type", "validation_error")),
            }
            for err in exc.errors()
        ]
        return JSONResponse(
            status_code=422,
            content=error_payload(
                "VALIDATION_ERROR",
                "Please check your input fields and try again.",
                {"errors": clean_errors},
            ),
        )

    @app.exception_handler(Exception)
    async def unhandled_exception_handler(_request: Request, exc: Exception):
        logger.exception("Unhandled server exception: %s", exc)
        return JSONResponse(
            status_code=500,
            content=error_payload("INTERNAL_ERROR", "An unexpected server error occurred."),
        )

    # Register all 14 routers
    app.include_router(health.router)
    app.include_router(auth.router)
    app.include_router(catalog.router)
    app.include_router(suppliers.router)
    app.include_router(cart.router)
    app.include_router(orders.router)
    app.include_router(rfqs.router)
    app.include_router(par_lists.router)
    app.include_router(messages.router)
    app.include_router(notifications.router)
    app.include_router(invoices.router)
    app.include_router(webhooks.router)
    app.include_router(reviews.router)
    app.include_router(admin.router)

    # SPA static file serving with strict path traversal guard
    dist_dir: Path = cfg.static_dist_dir.resolve()

    @app.get("/{full_path:path}", include_in_schema=False)
    async def serve_spa(full_path: str):
        if full_path.startswith("api/") or full_path == "api":
            return JSONResponse(
                status_code=404,
                content=error_payload("NOT_FOUND", "API endpoint not found."),
            )
        if not dist_dir.exists() or not (dist_dir / "index.html").is_file():
            return JSONResponse(
                status_code=200,
                content={
                    "service": "pantrybridge",
                    "message": "API running. Frontend bundle not built yet.",
                },
            )
        if full_path:
            candidate = (dist_dir / full_path).resolve()
            try:
                candidate.relative_to(dist_dir)
            except ValueError:
                return JSONResponse(
                    status_code=403,
                    content=error_payload("FORBIDDEN", "Invalid asset path."),
                )
            if candidate.is_file():
                return FileResponse(candidate)
        return FileResponse(dist_dir / "index.html")

    return app


app = create_app()
