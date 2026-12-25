"""Health check endpoint."""

from __future__ import annotations

from fastapi import APIRouter, Request

from backend.config import AppConfig
from backend.db import Database, utc_now_iso

router = APIRouter(prefix="/api", tags=["health"])


@router.get("/health")
def health_check(request: Request) -> dict:
    db: Database = request.app.state.db
    config: AppConfig = request.app.state.config
    with db.read() as conn:
        ver = conn.execute("SELECT MAX(version) AS v FROM schema_version;").fetchone()["v"]
    return {
        "status": "ok",
        "service": "pantrybridge",
        "sandbox_mode": config.sandbox_mode,
        "schema_version": ver or 0,
        "timestamp": utc_now_iso(),
    }
