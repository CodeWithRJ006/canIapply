import datetime
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict
from sqlalchemy import text
from sqlalchemy.orm import Session as DbSession

from app.db import get_db
from app.models import Job, SavedJob
from app.models import Session as SessionModel
from app.session import get_session

router = APIRouter(prefix="/saved", tags=["saved"])


class SavedJobOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    job_id: int
    title: str
    company: str
    city: str | None
    is_remote: bool | None
    employment_type: str
    posted_at: datetime.datetime | None
    eligibility_stated: bool
    url: str | None
    saved_at: datetime.datetime


class SavedActionResponse(BaseModel):
    status: Literal["saved", "unsaved"]
    job_id: int


@router.get("", response_model=list[SavedJobOut])
def list_saved_jobs(
    session: SessionModel = Depends(get_session),
    db: DbSession = Depends(get_db),
) -> list[SavedJobOut]:
    sql = text(
        """
        SELECT
            j.id AS job_id,
            j.title,
            j.url,
            c.name AS company,
            jf.city,
            jf.is_remote,
            COALESCE(jf.employment_type::text, 'unknown') AS employment_type,
            j.posted_at,
            (jf.grad_year_min IS NOT NULL OR jf.grad_year_max IS NOT NULL) AS eligibility_stated,
            sj.created_at AS saved_at
        FROM saved_jobs sj
        JOIN jobs j ON j.id = sj.job_id
        JOIN companies c ON c.id = j.company_id
        LEFT JOIN job_facts jf ON jf.job_id = j.id
        WHERE sj.session_id = :session_id
        ORDER BY sj.created_at DESC
        """
    )
    rows = db.execute(sql, {"session_id": session.id}).fetchall()

    return [
        SavedJobOut(
            job_id=r.job_id,
            title=r.title,
            company=r.company,
            city=r.city,
            is_remote=r.is_remote,
            employment_type=r.employment_type,
            posted_at=r.posted_at,
            eligibility_stated=bool(r.eligibility_stated),
            url=r.url,
            saved_at=r.saved_at,
        )
        for r in rows
    ]


@router.post("/{job_id}", response_model=SavedActionResponse)
def save_job(
    job_id: int,
    session: SessionModel = Depends(get_session),
    db: DbSession = Depends(get_db),
) -> SavedActionResponse:
    # Verify job exists
    job = db.get(Job, job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")

    # Check if already saved
    existing = (
        db.query(SavedJob)
        .filter(SavedJob.session_id == session.id, SavedJob.job_id == job_id)
        .first()
    )
    if not existing:
        saved_entry = SavedJob(
            session_id=session.id,
            job_id=job_id,
            created_at=datetime.datetime.now(datetime.UTC),
        )
        db.add(saved_entry)
        db.commit()

    return SavedActionResponse(status="saved", job_id=job_id)


@router.delete("/{job_id}", response_model=SavedActionResponse)
def unsave_job(
    job_id: int,
    session: SessionModel = Depends(get_session),
    db: DbSession = Depends(get_db),
) -> SavedActionResponse:
    existing = (
        db.query(SavedJob)
        .filter(SavedJob.session_id == session.id, SavedJob.job_id == job_id)
        .first()
    )
    if existing:
        db.delete(existing)
        db.commit()

    return SavedActionResponse(status="unsaved", job_id=job_id)
