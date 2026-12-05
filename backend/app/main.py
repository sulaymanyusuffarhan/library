"""TBC MAX API — application entry point.

FastAPI app wiring: CORS, security headers, error envelope, health, routers,
optional in-process job worker (production runs a dedicated worker container
against the same durable queue — ADR-006).
"""
from __future__ import annotations

import logging
import threading
import time
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from .config import ensure_dirs, get_settings
from .db import get_sessionmaker, init_db
from .metrics import render_metrics
from .routers import (admin_content, ads, auth, billing, catalog, licensing, media,
                      ops, payments, playback, users)

log = logging.getLogger("tbcmax")
logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")


def create_app() -> FastAPI:
    settings = get_settings()

    @asynccontextmanager
    async def lifespan(application: FastAPI):
        ensure_dirs(settings)
        if not settings.is_production:
            init_db()  # production schema changes go through Alembic migrations
        if settings.WORKER_ENABLED:
            _start_worker()
        yield

    app = FastAPI(
        title="TBC MAX API",
        version="0.1.0",
        description="Tanzania Broadcasting Corporation — OTT streaming, digital archive and content monetisation platform. "
                    "All production data resides in e-GA-approved Tanzanian infrastructure.",
        docs_url="/docs" if not settings.is_production else None,
        redoc_url=None,
        openapi_url="/openapi.json",
        # Native OTel telemetry is disabled: this platform's monitoring stack is
        # Prometheus/Grafana (Phase 6) and we avoid an extra runtime dependency here.
        telemetry={"tracing": False, "metrics": False, "logs": False},
        lifespan=lifespan,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.middleware("http")
    async def security_headers(request: Request, call_next):
        response = await call_next(request)
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
        response.headers.setdefault("Permissions-Policy", "camera=(), microphone=(), geolocation=()")
        return response

    # ---- error envelope (docs/05-api-design.md) ----
    @app.exception_handler(StarletteHTTPException)
    async def http_exc_handler(request: Request, exc: StarletteHTTPException):
        return JSONResponse(status_code=exc.status_code,
                            content={"error": {"code": _code_for(exc.status_code), "message": str(exc.detail)}})

    @app.exception_handler(RequestValidationError)
    async def validation_exc_handler(request: Request, exc: RequestValidationError):
        return JSONResponse(status_code=422,
                            content={"error": {"code": "validation_error", "message": "Request validation failed.",
                                               "details": exc.errors()[:10]}})

    @app.exception_handler(Exception)
    async def unhandled_exc_handler(request: Request, exc: Exception):
        log.exception("Unhandled error on %s %s", request.method, request.url.path)
        return JSONResponse(status_code=500, content={"error": {"code": "internal_error", "message": "Internal server error."}})

    # ---- routers ----
    for mod in (auth, users, catalog, admin_content, media, billing, payments, ads, licensing, ops, playback):
        app.include_router(mod.router, prefix="/api/v1")

    @app.get("/metrics", tags=["ops"], include_in_schema=False)
    def metrics(request: Request):
        import hmac

        settings = get_settings()
        expected = settings.METRICS_TOKEN
        if not expected:
            raise StarletteHTTPException(status_code=404, detail="Metrics endpoint is disabled.")
        offered = request.headers.get("x-metrics-token")
        auth = request.headers.get("authorization", "")
        if auth.lower().startswith("bearer "):
            offered = auth[7:].strip()
        if not offered or not hmac.compare_digest(offered, expected):
            raise StarletteHTTPException(status_code=403, detail="Metrics token rejected.")
        from fastapi.responses import PlainTextResponse
        body, _ = render_metrics()
        return PlainTextResponse(body, media_type="text/plain; version=0.0.4; charset=utf-8")

    @app.get("/api/v1/health", tags=["ops"])
    def health():
        from .services.media import ffmpeg_available
        from .services.storage import get_storage
        db_ok = True
        try:
            from sqlalchemy import text
            Session = get_sessionmaker()
            db = Session()
            db.execute(text("SELECT 1"))
            db.close()
        except Exception:  # noqa: BLE001
            db_ok = False
        storage_ok = True
        try:
            get_storage()
        except Exception:  # noqa: BLE001
            storage_ok = False
        status = "ok" if (db_ok and storage_ok) else "degraded"
        return {"status": status, "env": settings.APP_ENV, "database": db_ok, "storage": storage_ok,
                "ffmpeg": ffmpeg_available(), "version": app.version}

    return app


_worker_thread: threading.Thread | None = None


def _start_worker() -> None:
    global _worker_thread
    if _worker_thread and _worker_thread.is_alive():
        return

    def loop() -> None:
        from .services import media as media_service
        settings = get_settings()
        Session = get_sessionmaker()
        while True:
            db = Session()
            try:
                media_service.process_due_jobs(db, limit=5)
            except Exception:  # noqa: BLE001
                log.exception("worker tick failed")
            finally:
                db.close()
            time.sleep(settings.WORKER_INTERVAL_SECONDS)

    _worker_thread = threading.Thread(target=loop, name="tbcmax-worker", daemon=True)
    _worker_thread.start()
    log.info("In-process media worker started (interval=%ss)", get_settings().WORKER_INTERVAL_SECONDS)


def _code_for(status_code: int) -> str:
    return {400: "bad_request", 401: "unauthorized", 403: "forbidden", 404: "not_found",
            409: "conflict", 422: "validation_error", 429: "rate_limited", 503: "service_unavailable"}.get(status_code, "error")


app = create_app()
