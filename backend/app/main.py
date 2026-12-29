"""FastAPI application factory."""

from __future__ import annotations

import logging
import re
import time
import uuid

from fastapi import Depends, FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import text
from sqlalchemy.orm import Session
from starlette.exceptions import HTTPException as StarletteHTTPException

from app import __version__
from app.api.v1 import api_keys, auth, evidence, sources, verification
from app.config import Settings, get_settings
from app.core.errors import SourceCheckError
from app.core.logging import configure_logging, correlation_id_ctx
from app.db import get_db

logger = logging.getLogger("sourcecheck.api")
_CORRELATION_RE = re.compile(r"^[A-Za-z0-9._-]{1,64}$")


def error_response(status_code: int, code: str, message: str, details: object = None) -> JSONResponse:
    return JSONResponse(
        status_code=status_code,
        content={
            "error": {
                "code": code,
                "message": message,
                "details": details,
                "correlation_id": correlation_id_ctx.get(),
            }
        },
    )


def register_exception_handlers(app: FastAPI) -> None:
    @app.exception_handler(SourceCheckError)
    async def handle_domain_error(_request: Request, exc: SourceCheckError) -> JSONResponse:
        return error_response(exc.status_code, exc.code, exc.message, exc.details)

    @app.exception_handler(RequestValidationError)
    async def handle_validation_error(_request: Request, exc: RequestValidationError) -> JSONResponse:
        details = [
            {"field": ".".join(str(part) for part in error.get("loc", [])), "message": error.get("msg")}
            for error in exc.errors()
        ]
        return error_response(422, "validation_error", "The request is not valid.", details)

    @app.exception_handler(StarletteHTTPException)
    async def handle_http_error(_request: Request, exc: StarletteHTTPException) -> JSONResponse:
        code = "not_found" if exc.status_code == 404 else "http_error"
        return error_response(exc.status_code, code, str(exc.detail))

    @app.exception_handler(Exception)
    async def handle_unexpected_error(_request: Request, exc: Exception) -> JSONResponse:
        logger.exception("Unhandled error", exc_info=exc)
        return error_response(500, "internal_error", "An unexpected error occurred.")


def create_app(settings: Settings | None = None) -> FastAPI:
    configure_logging()
    settings = settings or get_settings()
    app = FastAPI(
        title="SourceCheck API",
        version=__version__,
        description=(
            "Permission verification and source-trust API. Automated license detection "
            "produces preliminary findings only. Verified permission requires authorized "
            "human review."
        ),
        docs_url="/docs",
        redoc_url="/redoc",
        openapi_url="/openapi.json",
    )
    app.state.settings = settings

    app.add_middleware(
        CORSMiddleware,
        allow_origins=list(settings.cors_origins),
        allow_credentials=False,
        allow_methods=["GET", "POST", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["Authorization", "Content-Type", "X-API-Key", "X-Organization-Id", "X-Correlation-ID"],
        expose_headers=["X-Correlation-ID"],
    )

    @app.middleware("http")
    async def correlation_and_logging(request: Request, call_next):
        incoming = request.headers.get("X-Correlation-ID")
        cid = incoming if incoming and _CORRELATION_RE.match(incoming) else uuid.uuid4().hex
        token = correlation_id_ctx.set(cid)
        started = time.perf_counter()
        try:
            response = await call_next(request)
        finally:
            correlation_id_ctx.reset(token)
        response.headers["X-Correlation-ID"] = cid
        duration_ms = round((time.perf_counter() - started) * 1000, 2)
        logger.info(
            "%s %s -> %s in %sms",
            request.method,
            request.url.path,
            response.status_code,
            duration_ms,
            extra={
                "extra_fields": {
                    "method": request.method,
                    "path": request.url.path,
                    "status": response.status_code,
                    "duration_ms": duration_ms,
                    "correlation_id": cid,
                }
            },
        )
        return response

    register_exception_handlers(app)

    prefix = settings.api_prefix.rstrip("/")
    app.include_router(auth.router, prefix=prefix)
    app.include_router(api_keys.router, prefix=prefix)
    app.include_router(sources.router, prefix=prefix)
    app.include_router(evidence.router, prefix=prefix)
    app.include_router(verification.router, prefix=prefix)

    @app.get("/healthz", tags=["health"])
    def healthz(db: Session = Depends(get_db)) -> dict:
        db.execute(text("SELECT 1"))
        return {"status": "ok", "version": __version__}

    return app


app = create_app()
