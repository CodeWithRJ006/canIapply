import datetime

import pytest
from alembic.config import Config
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError, IntegrityError
from sqlalchemy.orm import Session

from alembic import command
from app.models import (
    Company,
    EvalJudge,
    EvalJudgment,
    EvalQuery,
    Job,
    JobEmbedding,
    JobFacts,
    LLMUsageDaily,
)
from tests.conftest import (
    create_company,
    create_embedding,
    create_facts,
    create_job,
)


@pytest.mark.integration
def test_migration_upgrade_downgrade_upgrade(test_db_setup: str) -> None:
    alembic_cfg = Config("alembic.ini")
    alembic_cfg.set_main_option("sqlalchemy.url", test_db_setup)

    # Downgrade to base
    command.downgrade(alembic_cfg, "base")

    # Upgrade back to head
    command.upgrade(alembic_cfg, "head")


@pytest.mark.integration
def test_unique_source_source_job_id(db_session: Session) -> None:
    company = create_company(db_session, name="UniqueCorp")
    create_job(db_session, company, source="greenhouse", source_job_id="job_123")

    # Attempting to insert another job with same (source, source_job_id) should fail
    with pytest.raises(IntegrityError):
        create_job(db_session, company, source="greenhouse", source_job_id="job_123")


@pytest.mark.integration
def test_tsv_auto_populated_and_title_outranks_body(db_session: Session) -> None:
    company = create_company(db_session, name="SearchCorp")

    # Job A has "Golang" in title
    job_a = create_job(
        db_session,
        company,
        title="Senior Golang Engineer",
        description_text="Building backend distributed systems.",
    )

    # Job B has "Golang" only in description
    job_b = create_job(
        db_session,
        company,
        title="Senior Backend Engineer",
        description_text="Experience with Golang and cloud services required.",
    )

    # Check that tsv is auto-populated
    row_a = db_session.execute(
        text("SELECT tsv FROM jobs WHERE id = :id"), {"id": job_a.id}
    ).fetchone()
    assert row_a is not None and row_a[0] is not None

    # Query with cover-density ranking (ts_rank_cd)
    query = text(
        """
        SELECT id, ts_rank_cd(tsv, to_tsquery('english', 'golang')) as rank
        FROM jobs
        WHERE id IN (:id_a, :id_b)
        ORDER BY rank DESC
        """
    )
    results = db_session.execute(query, {"id_a": job_a.id, "id_b": job_b.id}).fetchall()
    assert len(results) == 2
    # Title match ('A' weight) should rank higher than body match ('B' weight)
    assert results[0][0] == job_a.id
    assert results[1][0] == job_b.id
    assert results[0][1] > results[1][1]


@pytest.mark.integration
def test_vector_dimension_validation(db_session: Session) -> None:
    company = create_company(db_session, name="VectorCorp")
    job = create_job(db_session, company)

    # 384 floats succeeds
    vec_384 = [0.05] * 384
    embedding = create_embedding(db_session, job, embedding=vec_384)
    assert embedding.job_id == job.id

    # 383 floats fails
    job_2 = create_job(db_session, company, source_job_id="job_vec_383")
    vec_383 = [0.05] * 383
    with pytest.raises(DBAPIError):
        create_embedding(db_session, job_2, embedding=vec_383)


@pytest.mark.integration
def test_delete_company_cascades_to_jobs_facts_embeddings(db_session: Session) -> None:
    company = create_company(db_session, name="CascadeCorp")
    job = create_job(db_session, company)
    create_facts(db_session, job)
    create_embedding(db_session, job)

    job_id = job.id
    company_id = company.id

    # Verify rows exist
    assert db_session.get(Job, job_id) is not None
    assert db_session.get(JobFacts, job_id) is not None
    assert db_session.get(JobEmbedding, job_id) is not None

    # Delete company
    db_session.delete(company)
    db_session.flush()

    # Verify everything cascaded
    assert db_session.get(Company, company_id) is None
    assert db_session.get(Job, job_id) is None
    assert db_session.get(JobFacts, job_id) is None
    assert db_session.get(JobEmbedding, job_id) is None


@pytest.mark.integration
def test_check_constraint_eval_judgments_grade(db_session: Session) -> None:
    company = create_company(db_session, name="EvalCorp")
    job = create_job(db_session, company)

    query = EvalQuery(
        suite="benchmark_v1",
        query="python intern",
        provenance="curated",
    )
    db_session.add(query)
    db_session.flush()

    # Valid grades 0, 1, 2
    j0 = EvalJudgment(
        query_id=query.id,
        job_id=job.id,
        grade=0,
        judge=EvalJudge.human,
    )
    db_session.add(j0)
    db_session.flush()
    db_session.delete(j0)
    db_session.flush()

    # Invalid grade 3 should fail CheckConstraint
    with pytest.raises(IntegrityError):
        j_invalid = EvalJudgment(
            query_id=query.id,
            job_id=job.id,
            grade=3,
            judge=EvalJudge.human,
        )
        db_session.add(j_invalid)
        db_session.flush()


@pytest.mark.integration
def test_llm_usage_daily_day_primary_key(db_session: Session) -> None:
    today = datetime.date.today()
    usage = LLMUsageDaily(day=today, calls=5)
    db_session.add(usage)
    db_session.flush()

    # Duplicate day as primary key should fail
    with pytest.raises(IntegrityError):
        duplicate_usage = LLMUsageDaily(day=today, calls=10)
        db_session.add(duplicate_usage)
        db_session.flush()
