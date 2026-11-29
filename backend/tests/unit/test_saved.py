from collections.abc import Generator

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.db import get_db
from app.main import app
from app.models import CompanySource
from tests.conftest import create_company, create_job


@pytest.fixture
def client(db_session: Session) -> Generator[TestClient, None, None]:
    def override_get_db() -> Generator[Session, None, None]:
        yield db_session

    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()


def test_saved_jobs_lifecycle(client: TestClient, db_session: Session) -> None:
    company = create_company(
        db_session, name="TechCorp", source=CompanySource.greenhouse, board_token="techcorp"
    )
    job1 = create_job(db_session, company=company, source_job_id="j1", title="Backend Engineer")
    job2 = create_job(db_session, company=company, source_job_id="j2", title="Frontend Engineer")

    # Initial saved list is empty
    resp_init = client.get("/api/saved")
    assert resp_init.status_code == 200
    assert resp_init.json() == []

    # Save job1
    resp_save1 = client.post(f"/api/saved/{job1.id}")
    assert resp_save1.status_code == 200
    assert resp_save1.json() == {"status": "saved", "job_id": job1.id}

    # Verify job1 is in saved list
    resp_list1 = client.get("/api/saved")
    assert resp_list1.status_code == 200
    data1 = resp_list1.json()
    assert len(data1) == 1
    assert data1[0]["job_id"] == job1.id
    assert data1[0]["title"] == "Backend Engineer"

    # Save job2
    resp_save2 = client.post(f"/api/saved/{job2.id}")
    assert resp_save2.status_code == 200

    resp_list2 = client.get("/api/saved")
    assert resp_list2.status_code == 200
    data2 = resp_list2.json()
    assert len(data2) == 2
    assert {d["job_id"] for d in data2} == {job1.id, job2.id}

    # Saving job1 again is idempotent
    resp_save_dup = client.post(f"/api/saved/{job1.id}")
    assert resp_save_dup.status_code == 200
    assert resp_save_dup.json() == {"status": "saved", "job_id": job1.id}
    assert len(client.get("/api/saved").json()) == 2

    # Unsave job1
    resp_unsave1 = client.delete(f"/api/saved/{job1.id}")
    assert resp_unsave1.status_code == 200
    assert resp_unsave1.json() == {"status": "unsaved", "job_id": job1.id}

    # Verify only job2 remains
    data3 = client.get("/api/saved").json()
    assert len(data3) == 1
    assert data3[0]["job_id"] == job2.id

    # Non-existent job returns 404
    resp_404 = client.post("/api/saved/999999")
    assert resp_404.status_code == 404
    assert resp_404.json()["error"]["code"] == "not_found"


def test_saved_jobs_session_isolation(db_session: Session) -> None:
    company = create_company(
        db_session, name="IsoCorp", source=CompanySource.greenhouse, board_token="isocorp"
    )
    job = create_job(db_session, company=company, source_job_id="iso1", title="Iso Engineer")

    def override_get_db() -> Generator[Session, None, None]:
        yield db_session

    app.dependency_overrides[get_db] = override_get_db
    try:
        # Client 1
        with TestClient(app) as client1:
            client1.post(f"/api/saved/{job.id}")
            saved1 = client1.get("/api/saved").json()
            assert len(saved1) == 1
            assert saved1[0]["job_id"] == job.id

        # Client 2 (different session)
        with TestClient(app) as client2:
            saved2 = client2.get("/api/saved").json()
            # Must be empty because it is a different session
            assert saved2 == []
    finally:
        app.dependency_overrides.clear()
