import datetime
import hashlib
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import structlog
import yaml
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.ingest.client import GreenhouseClient, LeverClient
from app.ingest.models import NormalizedJob
from app.models import (
    Company,
    CompanySource,
    IngestRun,
    Job,
    JobStatus,
)

logger = structlog.get_logger()


@dataclass
class CompanyConfig:
    name: str
    source: str
    token: str


@dataclass
class IngestSummary:
    started_at: datetime.datetime
    finished_at: datetime.datetime | None = None
    companies_ok: int = 0
    companies_failed: int = 0
    jobs_new: int = 0
    jobs_updated: int = 0
    jobs_expired: int = 0
    errors: dict[str, Any] = field(default_factory=dict)


def compute_content_hash(title: str, location_raw: str, description_text: str) -> str:
    content = f"{title}\n{location_raw}\n{description_text}"
    return hashlib.sha256(content.encode("utf-8")).hexdigest()


def load_companies(config_path: Path | str = "config/companies.yaml") -> list[CompanyConfig]:
    p = Path(config_path)
    if not p.exists():
        # Fall back to root directory if running from backend/
        p_alt = Path("..") / config_path
        if p_alt.exists():
            p = p_alt
        else:
            return []

    with open(p, encoding="utf-8") as f:
        data = yaml.safe_load(f) or []

    return [
        CompanyConfig(name=item["name"], source=item["source"], token=item["token"])
        for item in data
    ]


class IngestionEngine:
    def __init__(
        self,
        greenhouse_client: GreenhouseClient | None = None,
        lever_client: LeverClient | None = None,
    ) -> None:
        self.gh_client = greenhouse_client or GreenhouseClient()
        self.lever_client = lever_client or LeverClient()

    def run(
        self,
        db: Session,
        companies: list[CompanyConfig],
        dry_run: bool = False,
    ) -> IngestSummary:
        now = datetime.datetime.now(datetime.UTC)
        summary = IngestSummary(started_at=now)

        for comp_cfg in companies:
            try:
                # 1. Fetch jobs
                if comp_cfg.source == "greenhouse":
                    fetched_jobs = self.gh_client.fetch_jobs(comp_cfg.token)
                elif comp_cfg.source == "lever":
                    fetched_jobs = self.lever_client.fetch_jobs(comp_cfg.token)
                else:
                    raise ValueError(f"Unsupported company source: {comp_cfg.source}")

                if dry_run:
                    summary.companies_ok += 1
                    summary.jobs_new += len(fetched_jobs)
                    continue

                # 2. Get or create Company in DB
                source_enum = CompanySource(comp_cfg.source)
                company = db.execute(
                    select(Company).where(
                        Company.source == source_enum,
                        Company.board_token == comp_cfg.token,
                    )
                ).scalar_one_or_none()

                if company is None:
                    company = Company(
                        name=comp_cfg.name,
                        source=source_enum,
                        board_token=comp_cfg.token,
                    )
                    db.add(company)
                    db.flush()

                # Process jobs for this company
                self._process_company_jobs(
                    db=db,
                    company=company,
                    fetched_jobs=fetched_jobs,
                    now=now,
                    summary=summary,
                )
                summary.companies_ok += 1

            except Exception as exc:
                logger.error(
                    "ingest_company_failed",
                    company=comp_cfg.name,
                    token=comp_cfg.token,
                    error=str(exc),
                )
                summary.companies_failed += 1
                summary.errors[comp_cfg.token] = str(exc)
                # A company whose fetch FAILED must not touch its jobs.

        summary.finished_at = datetime.datetime.now(datetime.UTC)

        if not dry_run:
            ingest_run = IngestRun(
                started_at=summary.started_at,
                finished_at=summary.finished_at,
                companies_ok=summary.companies_ok,
                companies_failed=summary.companies_failed,
                jobs_new=summary.jobs_new,
                jobs_updated=summary.jobs_updated,
                jobs_expired=summary.jobs_expired,
                errors=summary.errors or None,
            )
            db.add(ingest_run)
            db.commit()

        return summary

    def _process_company_jobs(
        self,
        db: Session,
        company: Company,
        fetched_jobs: list[NormalizedJob],
        now: datetime.datetime,
        summary: IngestSummary,
    ) -> None:
        fetched_ids = {j.source_job_id for j in fetched_jobs}

        # Load existing jobs for this company
        existing_jobs = list(
            db.execute(select(Job).where(Job.company_id == company.id)).scalars().all()
        )
        existing_map = {j.source_job_id: j for j in existing_jobs}

        # Handle fetched jobs: new, changed, or unchanged
        for job_data in fetched_jobs:
            content_hash = compute_content_hash(
                job_data.title, job_data.location_raw, job_data.description_text
            )
            existing_job = existing_map.get(job_data.source_job_id)

            if existing_job is None:
                # NEW -> Insert
                new_job = Job(
                    company_id=company.id,
                    source=company.source.value,
                    source_job_id=job_data.source_job_id,
                    title=job_data.title,
                    location_raw=job_data.location_raw,
                    url=job_data.url,
                    description_text=job_data.description_text,
                    posted_at=job_data.posted_at,
                    first_seen_at=now,
                    last_seen_at=now,
                    status=JobStatus.open,
                    missed_runs=0,
                    content_hash=content_hash,
                )
                db.add(new_job)
                summary.jobs_new += 1
            else:
                if existing_job.content_hash != content_hash:
                    # CHANGED HASH -> update and DELETE that job's job_facts and job_embeddings
                    existing_job.title = job_data.title
                    existing_job.location_raw = job_data.location_raw
                    existing_job.url = job_data.url
                    existing_job.description_text = job_data.description_text
                    if job_data.posted_at is not None:
                        existing_job.posted_at = job_data.posted_at
                    existing_job.last_seen_at = now
                    existing_job.missed_runs = 0
                    existing_job.status = JobStatus.open
                    existing_job.content_hash = content_hash

                    # Delete job_facts and job_embeddings
                    if existing_job.facts is not None:
                        db.delete(existing_job.facts)
                    if existing_job.embedding is not None:
                        db.delete(existing_job.embedding)

                    summary.jobs_updated += 1
                else:
                    # UNCHANGED -> last_seen_at=now, missed_runs=0, status=open
                    existing_job.last_seen_at = now
                    existing_job.missed_runs = 0
                    existing_job.status = JobStatus.open

        # Handle expiry for absent open jobs:
        # For each company fetched successfully, its open jobs absent from response
        # get missed_runs += 1 and become expired at missed_runs >= 2.
        for existing_job in existing_jobs:
            if (
                existing_job.source_job_id not in fetched_ids
                and existing_job.status == JobStatus.open
            ):
                existing_job.missed_runs += 1
                if existing_job.missed_runs >= 2:
                    existing_job.status = JobStatus.expired
                    summary.jobs_expired += 1

        db.flush()
