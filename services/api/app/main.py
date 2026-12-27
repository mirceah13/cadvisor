"""
CADVisor API - Main Application Module
"""
from contextlib import asynccontextmanager
from fastapi.encoders import jsonable_encoder
from fastapi import FastAPI, Request, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.trustedhost import TrustedHostMiddleware
from fastapi.responses import JSONResponse
from fastapi.exceptions import RequestValidationError
from slowapi import Limiter, _rate_limit_exceeded_handler
from slowapi.util import get_remote_address
from app.core.hardening import BodyLimit, SecurityHeaders
from slowapi.errors import RateLimitExceeded
import logging
import time
import uuid

from app.core.config import settings
from app.core.database import engine, Base
from app.api.v1.router import api_router
from app.core.logging_config import setup_logging

# Setup logging
setup_logging()
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Application lifespan events"""
    # Startup
    logger.info("Starting CADVisor API...")
    logger.info(f"Environment: {settings.ENVIRONMENT}")
    logger.info(f"Debug mode: {settings.DEBUG}")
    for warning in settings.production_warnings():
        logger.warning(f"Production configuration: {warning}")
    
    # Database tables are created via Alembic migrations
    # await create_db_tables()
    
    yield
    
    # Shutdown
    logger.info("Shutting down CADVisor API...")


# Create FastAPI application
app = FastAPI(
    title="CADVisor API",
    description="API for building submission validation and compliance checking",
    version="1.0.0",
    docs_url="/docs" if settings.DEBUG else None,
    redoc_url="/redoc" if settings.DEBUG else None,
    openapi_url="/openapi.json" if settings.DEBUG else None,
    lifespan=lifespan,
    redirect_slashes=False,
)

# Rate limiter
limiter = Limiter(key_func=get_remote_address)
app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)

# CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.CORS_ORIGINS,
    allow_credentials=settings.CORS_CREDENTIALS,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Content-Type", "Authorization", "X-Request-ID"],
)

# Usage limit enforcement middleware
# Plan limits and roles are enforced per route: see app.core.rbac.require

# Trusted host middleware (production)
if not settings.DEBUG:
    app.add_middleware(
        TrustedHostMiddleware,
        allowed_hosts=settings.ALLOWED_HOSTS,
    )


class AuditRequestInfo:
    """
    Where each request came from, for the audit trail (app.core.audit).

    Plain ASGI on purpose: a value set inside an @app.middleware("http") function
    does not reach the endpoint, which runs in another task.
    """

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] == "http":
            from app.core.audit import request_info
            headers = dict(scope.get("headers") or [])
            client = scope.get("client")
            request_info.set({
                "ip": client[0] if client else None,
                "user_agent": headers.get(b"user-agent", b"").decode("latin-1")[:500],
            })
            # What the request itself writes for the reader (why a run is out of date, how two
            # runs differ, the rule library) is in the language of their interface, which the
            # web app sends. Findings and reports keep the language recorded on their run.
            from app.core import i18n
            language = i18n.enter(headers.get(b"accept-language", b"").decode("latin-1"))
            try:
                await self.app(scope, receive, send)
            finally:
                i18n.leave(language)
            return
        await self.app(scope, receive, send)


app.add_middleware(AuditRequestInfo)
app.add_middleware(BodyLimit)
# Added last, so it is outermost: refusals from the layers above carry the headers too
app.add_middleware(SecurityHeaders)


# Request ID and timing middleware
@app.middleware("http")
async def add_request_id_and_timing(request: Request, call_next):
    request_id = str(uuid.uuid4())
    request.state.request_id = request_id
    
    start_time = time.time()

    # Log request
    logger.info(f"[{request_id}] {request.method} {request.url.path}")
    
    response = await call_next(request)
    
    process_time = time.time() - start_time
    response.headers["X-Request-ID"] = request_id
    response.headers["X-Process-Time"] = str(process_time)
    
    logger.info(
        f"[{request_id}] {request.method} {request.url.path} - {response.status_code} - {process_time:.3f}s"
    )
    
    return response


# Exception handlers
@app.exception_handler(RequestValidationError)
async def validation_exception_handler(request: Request, exc: RequestValidationError):
    logger.warning(f"Validation error: {exc.errors()}")
    return JSONResponse(
        status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
        content={
            # jsonable_encoder: errors raised by custom validators carry the
            # exception object in "ctx", which json.dumps cannot serialize
            "detail": jsonable_encoder(exc.errors(), custom_encoder={Exception: str}),
            "message": "Validation error",
        },
    )


@app.exception_handler(Exception)
async def general_exception_handler(request: Request, exc: Exception):
    request_id = getattr(request.state, "request_id", "unknown")
    from app.core import errors
    # The path with its ids taken out: nothing that names anyone's data goes into the announcement
    errors.report(exc, f"{request.method} {errors.without_ids(request.url.path)}", request_id)
    return JSONResponse(
        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        content={
            "message": "Internal server error",
            "request_id": request_id,
        },
    )


# Health check endpoint
@app.get("/health", tags=["Health"])
async def health_check():
    """Health check endpoint"""
    return {
        "status": "healthy",
        "service": "api",
        "version": "1.0.0",
        "environment": settings.ENVIRONMENT,
    }


def _dependencies() -> dict:
    """Whether each thing the API cannot work without answers right now."""
    from sqlalchemy import text
    from app.core.database import SessionLocal
    from app.core.security import get_redis
    from app.services.storage import StorageService

    def database():
        with SessionLocal() as db:
            db.execute(text("SELECT 1"))

    def storage():
        service = StorageService()
        if not service.client.bucket_exists(service.bucket_name):
            raise RuntimeError("bucket missing")

    checks = {"database": database, "redis": lambda: get_redis().ping(), "storage": storage}
    result = {}
    for name, check in checks.items():
        try:
            check()
            result[name] = "ok"
        except Exception as e:
            # The cause goes to the log, never to whoever asks: this endpoint is public
            logger.error(f"Readiness: {name} failed: {e}")
            result[name] = "unavailable"
    return result


@app.get("/health/ready", tags=["Health"])
def readiness_check():
    """
    Ready to serve: the database, Redis and file storage all answer.

    /health says the process is up (for restarts); this says traffic can be
    sent to it (for load balancers and monitoring). 503 when anything is down.
    """
    checks = _dependencies()
    ready = all(state == "ok" for state in checks.values())
    return JSONResponse(
        status_code=status.HTTP_200_OK if ready else status.HTTP_503_SERVICE_UNAVAILABLE,
        content={"status": "ready" if ready else "not ready", "checks": checks},
    )


def _worker_state() -> dict:
    """Whether a background worker answers, and how much work waits for one."""
    from app.core.celery_app import celery_app
    from app.core.security import get_redis
    state = {"workers": 0, "waiting": None}
    try:
        state["workers"] = len(celery_app.control.ping(timeout=1.0) or [])
    except Exception as e:
        logger.error(f"Worker check: ping failed: {e}")
    try:
        state["waiting"] = int(get_redis().llen("celery"))
    except Exception as e:
        logger.error(f"Worker check: queue length unavailable: {e}")
    return state


@app.get("/health/worker", tags=["Health"])
def worker_check():
    """
    Background work is being done: a worker answers. 503 when none does,
    which is when uploads stay unread and analyses never start. Also says
    how many tasks wait, for an alert on a queue that only grows.
    """
    state = _worker_state()
    ok = state["workers"] > 0
    return JSONResponse(
        status_code=status.HTTP_200_OK if ok else status.HTTP_503_SERVICE_UNAVAILABLE,
        content={"status": "working" if ok else "no worker", **state},
    )


# Include API routes
app.include_router(api_router, prefix="/api/v1")


# Root endpoint
@app.get("/", tags=["Root"])
async def root():
    """Root endpoint"""
    return {
        "message": "CADVisor API",
        "version": "1.0.0",
        "docs": "/docs" if settings.DEBUG else None,
    }
