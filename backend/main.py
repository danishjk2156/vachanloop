"""FastAPI entry point for the VachanLoop backend with production hardening."""

from contextlib import asynccontextmanager
import json
import logging
import time

from fastapi import FastAPI, HTTPException, Request, status
from fastapi.middleware.cors import CORSMiddleware

from backend.config import get_settings
from backend.db.database import close_pg_pool, get_connection, get_pg_pool, init_db
from backend.models.schemas import HealthResponse
from backend.routes import books, chapters, companion, recall, telemetry


class _JsonFormatter(logging.Formatter):
    """Structured JSON log formatter for clean cloud log aggregation."""

    def format(self, record: logging.LogRecord) -> str:
        payload = {
            "ts": self.formatTime(record, datefmt="%Y-%m-%dT%H:%M:%S"),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
        }
        return json.dumps(payload)


def _configure_logging() -> None:
    handler = logging.StreamHandler()
    handler.setFormatter(_JsonFormatter())
    root = logging.getLogger()
    if not root.handlers:
        root.addHandler(handler)
    root.setLevel(logging.INFO)


def _init_sentry_if_configured(dsn: str) -> None:
    if not dsn:
        return
    try:
        import sentry_sdk

        sentry_sdk.init(dsn=dsn, traces_sample_rate=0.1)
    except ImportError:
        logging.getLogger(__name__).warning(
            "SENTRY_DSN is set but sentry-sdk is not installed."
        )


@asynccontextmanager
async def lifespan(_: FastAPI):
    # WHY: Ensure schema/pool exist before the first HTTP request arrives.
    await init_db()
    try:
        yield
    finally:
        await close_pg_pool()


def create_app() -> FastAPI:
    _configure_logging()
    settings = get_settings()
    _init_sentry_if_configured(settings.sentry_dsn)

    app = FastAPI(title="VachanLoop API", version="1.0.0", lifespan=lifespan)

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    # Optional slowapi rate limiting when installed in the environment.
    try:
        from slowapi import Limiter, _rate_limit_exceeded_handler
        from slowapi.errors import RateLimitExceeded
        from slowapi.middleware import SlowAPIMiddleware
        from slowapi.util import get_remote_address

        limiter = Limiter(key_func=get_remote_address, default_limits=["120/minute"])
        app.state.limiter = limiter
        app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)
        app.add_middleware(SlowAPIMiddleware)
    except ImportError:
        pass

    @app.middleware("http")
    async def log_requests(request: Request, call_next):
        start = time.perf_counter()
        response = await call_next(request)
        elapsed_ms = round((time.perf_counter() - start) * 1000.0, 2)
        logging.getLogger("vachanloop.http").info(
            "%s %s -> %s (%.2fms)",
            request.method,
            request.url.path,
            response.status_code,
            elapsed_ms,
        )
        return response

    @app.get("/health", response_model=HealthResponse, tags=["health"])
    @app.get("/api/health", response_model=HealthResponse, tags=["health"])
    async def health_check() -> HealthResponse:
        return HealthResponse()

    @app.get("/ready", tags=["health"])
    async def readiness_check() -> dict[str, str]:
        """Verify live database connectivity before accepting production traffic."""
        try:
            if settings.is_postgres:
                pool = await get_pg_pool()
                async with pool.acquire() as conn:
                    await conn.fetchval("SELECT 1")
            else:
                conn = await get_connection()
                try:
                    await conn.execute("SELECT 1")
                finally:
                    await conn.close()
        except Exception as exc:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Database unavailable",
            ) from exc
        return {"status": "ready", "db": "postgres" if settings.is_postgres else "sqlite"}

    app.include_router(books.router)
    app.include_router(chapters.router)
    app.include_router(companion.router)
    app.include_router(recall.router)
    app.include_router(telemetry.router)
    return app


app = create_app()
