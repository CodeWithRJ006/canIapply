from typing import Any

from fastapi import APIRouter, Depends
from pydantic import BaseModel, ConfigDict
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db import get_db
from app.models import IngestRun, Job, JobEmbedding, JobFacts, JobStatus

router = APIRouter(prefix="/index", tags=["index"])


class IndexTotals(BaseModel):
    open_jobs: int
    with_facts: int
    with_embeddings: int


class IngestRunOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    started_at: str
    finished_at: str | None
    companies_ok: int
    companies_failed: int
    jobs_new: int
    jobs_updated: int
    jobs_expired: int
    errors: Any | None = None


class IndexStatusOut(BaseModel):
    totals: IndexTotals
    runs: list[IngestRunOut]


@router.get("/status", response_model=IndexStatusOut)
def get_index_status(db: Session = Depends(get_db)) -> dict[str, Any]:
    open_jobs_count = (
        db.execute(select(func.count(Job.id)).where(Job.status == JobStatus.open)).scalar_one() or 0
    )

    with_facts_count = (
        db.execute(
            select(func.count(Job.id))
            .join(JobFacts, Job.id == JobFacts.job_id)
            .where(Job.status == JobStatus.open)
        ).scalar_one()
        or 0
    )

    with_embeddings_count = (
        db.execute(
            select(func.count(Job.id))
            .join(JobEmbedding, Job.id == JobEmbedding.job_id)
            .where(Job.status == JobStatus.open)
        ).scalar_one()
        or 0
    )

    stmt = select(IngestRun).order_by(IngestRun.started_at.desc()).limit(10)
    runs = db.execute(stmt).scalars().all()

    runs_out = [
        {
            "id": r.id,
            "started_at": r.started_at.isoformat() if r.started_at else "",
            "finished_at": r.finished_at.isoformat() if r.finished_at else None,
            "companies_ok": r.companies_ok,
            "companies_failed": r.companies_failed,
            "jobs_new": r.jobs_new,
            "jobs_updated": r.jobs_updated,
            "jobs_expired": r.jobs_expired,
            "errors": r.errors,
        }
        for r in runs
    ]

    return {
        "totals": {
            "open_jobs": open_jobs_count,
            "with_facts": with_facts_count,
            "with_embeddings": with_embeddings_count,
        },
        "runs": runs_out,
    }
