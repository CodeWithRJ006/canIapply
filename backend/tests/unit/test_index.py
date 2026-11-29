import datetime
from collections.abc import Generator

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.db import get_db
from app.main import app
from app.models import (
    CompanySource,
    EmploymentType,
    IngestRun,
    JobEmbedding,
    JobFacts,
    JobStatus,
)
from tests.conftest import create_company, create_job


@pytest.fixture
def client(db_session: Session) -> Generator[TestClient, None, None]:
    def override_get_db() -> Generator[Session, None, None]:
        yield db_session

    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()


def test_index_status_empty(client: TestClient) -> None:
    resp = client.get("/api/index/status")
    assert resp.status_code == 200
    data = resp.json()
    assert data["totals"] == {
        "open_jobs": 0,
        "with_facts": 0,
        "with_embeddings": 0,
    }
    assert data["runs"] == []


def test_index_status_with_data(client: TestClient, db_session: Session) -> None:
    company = create_company(
        db_session, name="Acme Corp", source=CompanySource.greenhouse, board_token="acme"
    )

    # Job 1: open, has facts and embeddings
    job1 = create_job(
        db_session,
        company=company,
        source_job_id="j1",
        title="Software Engineer",
        status=JobStatus.open,
    )
    facts1 = JobFacts(
        job_id=job1.id,
        city="Bengaluru",
        country="India",
        is_remote=False,
        employment_type=EmploymentType.full_time,
        content_hash="h1" * 32,
    )
    embedding1 = JobEmbedding(
        job_id=job1.id,
        model="BAAI/bge-small-en-v1.5",
        embedding=[0.0] * 384,
        content_hash="h1" * 32,
    )
    db_session.add_all([facts1, embedding1])

    # Job 2: open, has facts only
    job2 = create_job(
        db_session,
        company=company,
        source_job_id="j2",
        title="Frontend Engineer",
        status=JobStatus.open,
    )
    facts2 = JobFacts(
        job_id=job2.id,
        city="Pune",
        country="India",
        is_remote=True,
        employment_type=EmploymentType.full_time,
        content_hash="h2" * 32,
    )
    db_session.add(facts2)

    # Job 3: open, no facts, no embeddings
    create_job(
        db_session,
        company=company,
        source_job_id="j3",
        title="DevOps Engineer",
        status=JobStatus.open,
    )

    # Job 4: expired, has facts and embeddings (should NOT count in totals)
    job4 = create_job(
        db_session,
        company=company,
        source_job_id="j4",
        title="Data Scientist",
        status=JobStatus.expired,
    )
    facts4 = JobFacts(
        job_id=job4.id,
        city="Hyderabad",
        country="India",
        is_remote=False,
        employment_type=EmploymentType.full_time,
        content_hash="h4" * 32,
    )
    embedding4 = JobEmbedding(
        job_id=job4.id,
        model="BAAI/bge-small-en-v1.5",
        embedding=[0.0] * 384,
        content_hash="h4" * 32,
    )
    db_session.add_all([facts4, embedding4])

    # Add 12 IngestRuns to test limit 10 and order
    now = datetime.datetime.now(datetime.UTC)
    for i in range(12):
        run = IngestRun(
            started_at=now - datetime.timedelta(hours=12 - i),
            finished_at=now - datetime.timedelta(hours=12 - i, minutes=-5),
            companies_ok=i + 1,
            companies_failed=1 if i == 0 else 0,
            jobs_new=i * 2,
            jobs_updated=i,
            jobs_expired=0,
            errors={"acme": "timeout"} if i == 0 else None,
        )
        db_session.add(run)

    db_session.commit()

    resp = client.get("/api/index/status")
    assert resp.status_code == 200
    data = resp.json()

    assert data["totals"] == {
        "open_jobs": 3,
        "with_facts": 2,
        "with_embeddings": 1,
    }

    runs = data["runs"]
    assert len(runs) == 10
    # First run in list should be the latest (i=11)
    assert runs[0]["companies_ok"] == 12
    assert runs[0]["jobs_new"] == 22
    # 10th run should be i=2
    assert runs[9]["companies_ok"] == 3
