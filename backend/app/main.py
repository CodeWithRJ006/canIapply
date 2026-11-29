import logging
import sys
import uuid
from collections.abc import Awaitable, Callable
from typing import Any

import structlog
from fastapi import APIRouter, Depends, FastAPI
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import text
from sqlalchemy.orm import Session
from starlette.exceptions import HTTPException as StarletteHTTPException
from starlette.requests import Request
from starlette.responses import JSONResponse, Response

from app.api.chat import router as chat_router
from app.api.evals import router as evals_router
from app.api.fit import router as fit_router
from app.api.index import router as index_router
from app.api.jobs import router as jobs_router
from app.api.saved import router as saved_router
from app.config import settings
from app.db import get_db
from app.llm.types import BudgetExceeded


def setup_logging() -> None:
    structlog.configure(
        processors=[
            structlog.contextvars.merge_contextvars,
            structlog.processors.add_log_level,
            structlog.processors.TimeStamper(fmt="iso"),
            structlog.processors.JSONRenderer(),
        ],
        logger_factory=structlog.PrintLoggerFactory(file=sys.stdout),
    )
    logging.basicConfig(format="%(message)s", stream=sys.stdout, level=logging.INFO)


setup_logging()
logger = structlog.get_logger()

app = FastAPI(
    title="CanIApply API",
    version=settings.GIT_SHA,
)

MAX_BODY_SIZE = 2 * 1024 * 1024  # 2MB


@app.middleware("http")
async def request_size_limit_middleware(
    request: Request, call_next: Callable[[Request], Awaitable[Response]]
) -> Response:
    content_length = request.headers.get("content-length")
    if content_length:
        try:
            if int(content_length) > MAX_BODY_SIZE:
                return JSONResponse(
                    status_code=413,
                    content={
                        "error": {
                            "code": "request_too_large",
                            "message": "Request body exceeds 2MB limit",
                        }
                    },
                )
        except ValueError:
            pass
    return await call_next(request)


@app.middleware("http")
async def security_headers_middleware(
    request: Request, call_next: Callable[[Request], Awaitable[Response]]
) -> Response:
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    response.headers["Permissions-Policy"] = "camera=(), microphone=(), geolocation=()"
    return response


@app.middleware("http")
async def request_id_and_logging_middleware(
    request: Request, call_next: Callable[[Request], Awaitable[Response]]
) -> Response:
    request_id = request.headers.get("x-request-id") or uuid.uuid4().hex
    structlog.contextvars.clear_contextvars()
    structlog.contextvars.bind_contextvars(request_id=request_id)
    response = await call_next(request)
    response.headers["x-request-id"] = request_id
    return response


@app.exception_handler(BudgetExceeded)
async def budget_exceeded_handler(request: Request, exc: BudgetExceeded) -> JSONResponse:
    return JSONResponse(
        status_code=503,
        content={
            "error": {
                "code": "budget_exceeded",
                "message": "Demo budget reached, try again tomorrow",
            }
        },
    )


@app.exception_handler(StarletteHTTPException)
async def http_exception_handler(request: Request, exc: StarletteHTTPException) -> JSONResponse:
    code_map: dict[int, str] = {
        400: "bad_request",
        401: "unauthorized",
        403: "forbidden",
        404: "not_found",
        413: "request_too_large",
        422: "validation_error",
        429: "rate_limit_exceeded",
        500: "internal_error",
        503: "service_unavailable",
    }
    code = code_map.get(exc.status_code, f"http_{exc.status_code}")
    msg = exc.detail if isinstance(exc.detail, str) else str(exc.detail)
    headers = dict(exc.headers) if exc.headers else {}
    return JSONResponse(
        status_code=exc.status_code,
        content={"error": {"code": code, "message": msg}},
        headers=headers,
    )


@app.exception_handler(RequestValidationError)
async def validation_exception_handler(
    request: Request, exc: RequestValidationError
) -> JSONResponse:
    msg = "Validation failed"
    first_err = exc.errors()[0] if exc.errors() else None
    if first_err:
        loc = " -> ".join(str(p) for p in first_err.get("loc", []) if p != "body")
        err_msg = first_err.get("msg", "Invalid value")
        msg = f"{loc}: {err_msg}" if loc else err_msg
    return JSONResponse(
        status_code=422,
        content={"error": {"code": "validation_error", "message": msg}},
    )


@app.exception_handler(Exception)
async def generic_exception_handler(request: Request, exc: Exception) -> JSONResponse:
    logger.error("unhandled_server_error", error=str(exc))
    return JSONResponse(
        status_code=500,
        content={
            "error": {
                "code": "internal_error",
                "message": "An unexpected error occurred.",
            }
        },
    )


app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

api_router = APIRouter(prefix="/api")


@api_router.get("/health")
def health(db: Session = Depends(get_db)) -> Any:
    db_ok = False
    try:
        db.execute(text("SELECT 1"))
        db_ok = True
    except Exception as exc:
        logger.error("database_healthcheck_failed", error=str(exc))
        db_ok = False

    if not db_ok:
        return JSONResponse(
            status_code=503,
            content={
                "status": "degraded",
                "db": False,
                "version": settings.GIT_SHA,
                "error": {
                    "code": "database_unavailable",
                    "message": "Database is unreachable",
                },
            },
        )

    return {
        "status": "ok",
        "db": True,
        "version": settings.GIT_SHA,
    }


api_router.include_router(jobs_router)
api_router.include_router(saved_router)
api_router.include_router(chat_router)
api_router.include_router(fit_router)
api_router.include_router(evals_router)
api_router.include_router(index_router)

app.include_router(api_router)
