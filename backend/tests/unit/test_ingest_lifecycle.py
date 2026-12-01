import datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.ingest.client import GreenhouseClient
from app.ingest.engine import CompanyConfig, IngestionEngine
from app.ingest.models import NormalizedJob
from app.models import Company, Job, JobEmbedding, JobFacts, JobStatus


class FakeGreenhouseClient(GreenhouseClient):
    def __init__(self, jobs_sequence: list[list[NormalizedJob]]) -> None:
        super().__init__()
        self.jobs_sequence = jobs_sequence
        self.call_idx = 0

    def fetch_jobs(self, token: str) -> list[NormalizedJob]:
        if self.call_idx < len(self.jobs_sequence):
            jobs = self.jobs_sequence[self.call_idx]
            self.call_idx += 1
            return jobs
        return []


class FailingClient(GreenhouseClient):
    def fetch_jobs(self, token: str) -> list[NormalizedJob]:
        raise RuntimeError("Network Timeout connecting to Greenhouse")


def test_ingest_lifecycle_across_runs(db_session: Session) -> None:
    comp_cfg = CompanyConfig(name="Acme", source="greenhouse", token="acme")

    # Run 1: Two jobs: job1 and job2 (NEW)
    j1 = NormalizedJob(
        source_job_id="101",
        title="Backend Engineer",
        location_raw="Remote",
        url="https://acme.com/101",
        description_text="Python engineer needed",
        posted_at=datetime.datetime.now(datetime.UTC),
    )
    j2 = NormalizedJob(
        source_job_id="102",
        title="Frontend Engineer",
        location_raw="New York",
        url="https://acme.com/102",
        description_text="React engineer needed",
        posted_at=datetime.datetime.now(datetime.UTC),
    )

    fake_gh = FakeGreenhouseClient([[j1, j2]])
    engine = IngestionEngine(greenhouse_client=fake_gh)

    summary1 = engine.run(db_session, [comp_cfg])
    assert summary1.companies_ok == 1
    assert summary1.jobs_new == 2
    assert summary1.jobs_updated == 0
    assert summary1.jobs_expired == 0

    # Attach fake facts and embeddings to j1 to verify they get deleted upon update
    job1_db = db_session.execute(select(Job).where(Job.source_job_id == "101")).scalar_one()
    facts = JobFacts(
        job_id=job1_db.id,
        employment_type="full_time",
        content_hash=job1_db.content_hash,
    )
    embedding = JobEmbedding(
        job_id=job1_db.id,
        model="fake",
        embedding=[0.1] * 384,
        content_hash=job1_db.content_hash,
    )
    db_session.add(facts)
    db_session.add(embedding)
    db_session.flush()

    # Run 2:
    # - j1 content changed (UPDATED -> facts & embeddings deleted)
    # - j2 is absent from response (missed_runs=1, still open)
    j1_changed = NormalizedJob(
        source_job_id="101",
        title="Staff Backend Engineer",
        location_raw="Remote",
        url="https://acme.com/101",
        description_text="Staff Python engineer with distributed systems",
        posted_at=datetime.datetime.now(datetime.UTC),
    )

    fake_gh.jobs_sequence = [[j1_changed]]
    fake_gh.call_idx = 0
    summary2 = engine.run(db_session, [comp_cfg])

    assert summary2.jobs_new == 0
    assert summary2.jobs_updated == 1
    assert summary2.jobs_expired == 0

    # Verify j1 updated and facts/embeddings were removed
    db_session.refresh(job1_db)
    assert job1_db.title == "Staff Backend Engineer"
    assert db_session.get(JobFacts, job1_db.id) is None
    assert db_session.get(JobEmbedding, job1_db.id) is None

    # Verify j2 has missed_runs == 1 and still open
    job2_db = db_session.execute(select(Job).where(Job.source_job_id == "102")).scalar_one()
    assert job2_db.missed_runs == 1
    assert job2_db.status == JobStatus.open

    # Run 3:
    # - j1 unchanged (missed_runs=0, status=open)
    # - j2 absent again (missed_runs=2 -> EXPIRED)
    fake_gh.jobs_sequence = [[j1_changed]]
    fake_gh.call_idx = 0
    summary3 = engine.run(db_session, [comp_cfg])

    assert summary3.jobs_new == 0
    assert summary3.jobs_updated == 0
    assert summary3.jobs_expired == 1

    db_session.refresh(job2_db)
    assert job2_db.missed_runs == 2
    assert job2_db.status.value == JobStatus.expired.value


def test_failed_company_does_not_expire_jobs(db_session: Session) -> None:
    comp_cfg = CompanyConfig(name="StableCorp", source="greenhouse", token="stable")

    # Initial run adds a job
    j1 = NormalizedJob(
        source_job_id="201",
        title="DevOps",
        location_raw="Austin, TX",
        url="https://stable.com/201",
        description_text="Devops engineer",
        posted_at=datetime.datetime.now(datetime.UTC),
    )
    fake_gh = FakeGreenhouseClient([[j1]])
    engine = IngestionEngine(greenhouse_client=fake_gh)
    engine.run(db_session, [comp_cfg])

    job_db = db_session.execute(select(Job).where(Job.source_job_id == "201")).scalar_one()
    assert job_db.missed_runs == 0
    assert job_db.status == JobStatus.open

    # Subsequent run fails
    failing_engine = IngestionEngine(greenhouse_client=FailingClient())
    summary = failing_engine.run(db_session, [comp_cfg])

    assert summary.companies_failed == 1
    assert summary.jobs_expired == 0

    # Verify job was untouched
    db_session.refresh(job_db)
    assert job_db.missed_runs == 0
    assert job_db.status == JobStatus.open


def test_dry_run_writes_nothing(db_session: Session) -> None:
    comp_cfg = CompanyConfig(name="DryRunCorp", source="greenhouse", token="dryrun")
    j1 = NormalizedJob(
        source_job_id="999",
        title="Pilot",
        location_raw="Sky",
        url="https://dryrun.com/999",
        description_text="Flying",
        posted_at=datetime.datetime.now(datetime.UTC),
    )
    fake_gh = FakeGreenhouseClient([[j1]])
    engine = IngestionEngine(greenhouse_client=fake_gh)

    summary = engine.run(db_session, [comp_cfg], dry_run=True)
    assert summary.jobs_new == 1

    # Verify nothing was written to database
    company = db_session.execute(
        select(Company).where(Company.board_token == "dryrun")
    ).scalar_one_or_none()
    assert company is None

    job = db_session.execute(select(Job).where(Job.source_job_id == "999")).scalar_one_or_none()
    assert job is None
