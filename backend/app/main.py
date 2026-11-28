import logging
import sys
from typing import Any

import structlog
from fastapi import APIRouter, Depends, FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.api.evals import router as evals_router
from app.api.fit import router as fit_router
from app.api.jobs import router as jobs_router
from app.config import settings
from app.db import get_db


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

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

api_router = APIRouter(prefix="/api")


@api_router.get("/health")
def health(db: Session = Depends(get_db)) -> dict[str, Any]:
    db_ok = False
    try:
        db.execute(text("SELECT 1"))
        db_ok = True
    except Exception as exc:
        logger.error("database_healthcheck_failed", error=str(exc))
        db_ok = False

    return {
        "status": "ok",
        "db": db_ok,
        "version": settings.GIT_SHA,
    }


api_router.include_router(jobs_router)
api_router.include_router(fit_router)
api_router.include_router(evals_router)

app.include_router(api_router)
