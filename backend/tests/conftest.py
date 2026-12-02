import datetime
import hashlib
import os
import uuid
from collections.abc import Generator
from typing import Any

import pytest
from alembic.config import Config
from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session

from alembic import command
from app.config import settings
from app.models import (
    Company,
    CompanySource,
    EmploymentType,
    Job,
    JobEmbedding,
    JobFacts,
    JobStatus,
)

# Test DB URL: use a dedicated test db or the configured db with prefix/name
TEST_DB_NAME = "caniapply_test"


def pytest_collection_modifyitems(config: pytest.Config, items: list[pytest.Item]) -> None:
    run_live = os.environ.get("RUN_LIVE") == "1"
    skip_live = pytest.mark.skip(reason="skipping live test because RUN_LIVE is not set to 1")
    for item in items:
        if "live" in item.keywords and not run_live:
            item.add_marker(skip_live)


def get_base_db_url() -> str:
    # Derive postgres maintenance database URL from DATABASE_URL
    # e.g., postgresql+psycopg://postgres:postgres@localhost:5432/postgres
    orig_url = settings.DATABASE_URL
    prefix, _, _ = orig_url.rpartition("/")
    return f"{prefix}/postgres"


def get_test_db_url() -> str:
    orig_url = settings.DATABASE_URL
    prefix, _, _ = orig_url.rpartition("/")
    return f"{prefix}/{TEST_DB_NAME}"


@pytest.fixture(scope="session")
def test_db_setup() -> Generator[str, None, None]:
    base_url = get_base_db_url()
    test_url = get_test_db_url()

    # Create test database if not exists
    engine_base = create_engine(base_url, isolation_level="AUTOCOMMIT")
    with engine_base.connect() as conn:
        result = conn.execute(text(f"SELECT 1 FROM pg_database WHERE datname = '{TEST_DB_NAME}'"))
        if not result.scalar():
            conn.execute(text(f"CREATE DATABASE {TEST_DB_NAME}"))
    engine_base.dispose()

    # Apply Alembic upgrade head on test database
    alembic_cfg = Config("alembic.ini")
    alembic_cfg.set_main_option("sqlalchemy.url", test_url)
    command.upgrade(alembic_cfg, "head")

    yield test_url


@pytest.fixture
def db_session(test_db_setup: str) -> Generator[Session, None, None]:
    engine = create_engine(test_db_setup)
    connection = engine.connect()
    transaction = connection.begin()
    session = Session(bind=connection, expire_on_commit=False)

    yield session

    session.close()
    if transaction.is_active:
        transaction.rollback()
    connection.close()
    engine.dispose()


@pytest.fixture
def client(db_session: Session) -> Generator[Any, None, None]:
    from fastapi.testclient import TestClient

    from app.db import get_db
    from app.main import app

    def _override_get_db() -> Generator[Session, None, None]:
        yield db_session

    app.dependency_overrides[get_db] = _override_get_db
    try:
        with TestClient(app) as test_client:
            yield test_client
    finally:
        app.dependency_overrides.clear()


# Factory functions
def create_company(
    session: Session,
    name: str = "TestCorp",
    source: CompanySource = CompanySource.greenhouse,
    board_token: str | None = None,
) -> Company:
    if board_token is None:
        board_token = f"token_{uuid.uuid4().hex[:8]}"
    company = Company(name=name, source=source, board_token=board_token)
    session.add(company)
    session.flush()
    return company


def create_job(
    session: Session,
    company: Company,
    title: str = "Software Engineer",
    source_job_id: str | None = None,
    source: str | None = None,
    location_raw: str = "Remote, US",
    description_text: str = "We are seeking a talented backend software engineer.",
    status: JobStatus = JobStatus.open,
    posted_at: datetime.datetime | None = None,
) -> Job:
    if source is None:
        source = company.source.value
    if source_job_id is None:
        source_job_id = f"job_{uuid.uuid4().hex[:8]}"
    content = f"{title}_{description_text}"
    content_hash = hashlib.sha256(content.encode("utf-8")).hexdigest()

    job = Job(
        company_id=company.id,
        source=source,
        source_job_id=source_job_id,
        title=title,
        location_raw=location_raw,
        url=f"https://boards.greenhouse.io/{company.board_token}/jobs/{source_job_id}",
        description_text=description_text,
        posted_at=posted_at or datetime.datetime.now(datetime.UTC),
        status=status,
        content_hash=content_hash,
    )
    session.add(job)
    session.flush()
    return job


def create_facts(
    session: Session,
    job: Job,
    city: str | None = "San Francisco",
    country: str | None = "USA",
    is_remote: bool | None = True,
    employment_type: EmploymentType = EmploymentType.full_time,
    grad_year_min: int | None = 2022,
    grad_year_max: int | None = 2025,
    degree_requirements: list[str] | None = None,
    stipend_text: str | None = None,
    evidence: dict[str, Any] | None = None,
    confidence: dict[str, Any] | None = None,
    evidence_failures: dict[str, Any] | None = None,
    model: str | None = "fake",
    prompt_version: str | None = "v1",
) -> JobFacts:
    facts = JobFacts(
        job_id=job.id,
        city=city,
        country=country,
        is_remote=is_remote,
        employment_type=employment_type,
        grad_year_min=grad_year_min,
        grad_year_max=grad_year_max,
        degree_requirements=degree_requirements or ["BS Computer Science"],
        stipend_text=stipend_text,
        evidence=evidence or {"skills": ["python", "sql"]},
        confidence=confidence or {"overall": 0.9},
        evidence_failures=evidence_failures or {},
        model=model,
        prompt_version=prompt_version,
        content_hash=job.content_hash,
    )
    session.add(facts)
    session.flush()
    return facts


def create_embedding(
    session: Session,
    job: Job,
    model: str = "BAAI/bge-small-en-v1.5",
    embedding: list[float] | None = None,
) -> JobEmbedding:
    if embedding is None:
        embedding = [0.01 * (i % 10) for i in range(384)]
    job_embedding = JobEmbedding(
        job_id=job.id,
        model=model,
        embedding=embedding,
        content_hash=job.content_hash,
    )
    session.add(job_embedding)
    session.flush()
    return job_embedding
