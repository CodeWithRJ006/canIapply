import json
import uuid
from collections.abc import Generator

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.db import get_db
from app.evals.constraint_flip import run_constraint_flip_eval
from app.evals.extraction import run_extraction_eval
from app.evals.fit import run_fit_eval
from app.evals.prompts import (
    FLIP_PROMPT_VERSION,
    JUDGE_PROMPT_VERSION,
    IntentQueriesOut,
    JudgeBatchOut,
    JudgeJobItem,
    RoleQueryOut,
)
from app.evals.relevance import run_relevance_eval
from app.fit.prompts import (
    FIT_PROFILE_PROMPT_VERSION,
    FIT_REQS_PROMPT_VERSION,
    FIT_SUMMARY_PROMPT_VERSION,
)
from app.fit.schema import (
    CandidateFactStr,
    CandidateProfileOut,
    CandidateSkill,
    PostingRequirementItem,
    PostingRequirementsOut,
)
from app.llm.fake import FakeLLM
from app.main import app
from app.models import CompanySource, EmploymentType
from tests.conftest import create_company, create_embedding, create_facts, create_job


@pytest.fixture
def client(db_session: Session) -> Generator[TestClient, None, None]:
    def override_get_db() -> Generator[Session, None, None]:
        yield db_session

    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()


@pytest.fixture
def populated_eval_db(db_session: Session) -> Session:
    company = create_company(db_session, name="Acme Corp", source=CompanySource.greenhouse)

    cities = ["Bengaluru", "London", "San Francisco"]
    for i in range(12):
        c = cities[i % len(cities)]
        job = create_job(
            db_session,
            company=company,
            source_job_id=f"job_{i}_{uuid.uuid4().hex[:6]}",
            title=f"Software Engineer {i} in {c}",
            location_raw=f"{c}, Country",
            description_text=(
                f"Looking for Software Engineer {i} based in {c}. "
                "Full time role with Python and SQL."
            ),
        )
        create_facts(
            db_session,
            job=job,
            city=c,
            is_remote=False,
            employment_type=EmploymentType.full_time,
            evidence={"city": c, "employment_type": "full time"},
        )
        create_embedding(db_session, job=job, embedding=[0.05] * 384)

    db_session.flush()
    return db_session


def test_extraction_eval_suite(populated_eval_db: Session) -> None:
    eval_run, result_file = run_extraction_eval(populated_eval_db)

    assert eval_run.id is not None
    assert eval_run.suite == "extraction"
    assert "overall_accuracy" in eval_run.metrics
    assert "coverage" in eval_run.metrics
    assert result_file.exists()

    data = json.loads(result_file.read_text(encoding="utf-8"))
    assert data["suite"] == "extraction"
    assert "dataset_snapshot" in data
    assert data["dataset_snapshot"]["open_jobs"] >= 12


def test_constraint_flip_eval_suite(populated_eval_db: Session) -> None:
    fake_llm = FakeLLM()
    fake_llm.register(
        prompt_version=FLIP_PROMPT_VERSION,
        matcher=lambda p: True,
        response=RoleQueryOut(role_query="Software Engineer"),
    )

    eval_run, result_file = run_constraint_flip_eval(populated_eval_db, llm=fake_llm)

    assert eval_run.id is not None
    assert eval_run.suite == "constraint_flip"
    assert "modes" in eval_run.metrics
    assert "hybrid_filtered" in eval_run.metrics["modes"]
    assert result_file.exists()

    hf_metrics = eval_run.metrics["modes"]["hybrid_filtered"]
    assert "violation_at_10_match" in hf_metrics
    assert "violation_at_10_flip" in hf_metrics


def test_relevance_eval_suite(populated_eval_db: Session) -> None:
    fake_llm = FakeLLM()
    fake_llm.register(
        prompt_version=JUDGE_PROMPT_VERSION,
        matcher=lambda p: "Generate" in p,
        response=IntentQueriesOut(queries=["Backend Python Developer", "Frontend React Engineer"]),
    )

    # Default batch judge grading: returns high relevance for first job, partial for others
    def judge_matcher(prompt: str) -> JudgeBatchOut:
        import re

        job_ids = [int(m) for m in re.findall(r"Job ID: (\d+)", prompt)]
        judgments = [
            JudgeJobItem(
                job_id=jid,
                grade=2 if i == 0 else 1,
                rationale="Relevant role match",
            )
            for i, jid in enumerate(job_ids)
        ]
        return JudgeBatchOut(judgments=judgments)

    fake_llm.register(
        prompt_version=JUDGE_PROMPT_VERSION,
        matcher=lambda p: "Candidate Jobs to Grade" in p,
        response=judge_matcher,
    )

    eval_run, result_file = run_relevance_eval(populated_eval_db, llm=fake_llm)

    assert eval_run.id is not None
    assert eval_run.suite == "relevance"
    assert "modes" in eval_run.metrics
    for mode in ["keyword", "vector", "hybrid", "hybrid_filtered"]:
        assert mode in eval_run.metrics["modes"]
        m_data = eval_run.metrics["modes"][mode]
        assert "ndcg_at_10" in m_data
        assert "recall_at_10" in m_data
        assert "mrr" in m_data


def test_fit_eval_suite(populated_eval_db: Session) -> None:
    from sqlalchemy import text

    from app.db import SessionLocal

    with SessionLocal() as s:
        s.execute(text("DELETE FROM llm_cache"))
        s.commit()

    fake_llm = FakeLLM()

    # Dynamic profile extractor based on resume snippet
    def profile_matcher(prompt: str) -> CandidateProfileOut:
        resume_part = (
            prompt.split("<RESUME_DATA>")[1].split("</RESUME_DATA>")[0]
            if "<RESUME_DATA>" in prompt
            else prompt
        )
        city = None
        for c in [
            "San Francisco",
            "London",
            "Chicago",
            "New York",
            "Berlin",
            "Tokyo",
            "Boston",
            "Austin",
            "Sydney",
            "Seattle",
            "Stockholm",
            "Los Angeles",
            "Zurich",
            "Bengaluru",
        ]:
            if c in resume_part:
                city = c
                break
        return CandidateProfileOut(
            city=CandidateFactStr(value=city, resume_quote=city) if city else CandidateFactStr(),
            skills=[CandidateSkill(name="Python", resume_quote="Python")]
            if "Python" in resume_part
            else [],
        )

    fake_llm.register(
        prompt_version=FIT_PROFILE_PROMPT_VERSION,
        matcher=lambda p: True,
        response=profile_matcher,
    )

    # Dynamic requirements extractor based on posting snippet
    def reqs_matcher(prompt: str) -> PostingRequirementsOut:
        posting_part = (
            prompt.split("<POSTING_DATA>")[1].split("</POSTING_DATA>")[0]
            if "<POSTING_DATA>" in prompt
            else prompt
        )
        city = None
        for c in [
            "San Francisco",
            "London",
            "Chicago",
            "New York",
            "Berlin",
            "Tokyo",
            "Boston",
            "Austin",
            "Sydney",
            "Seattle",
            "Stockholm",
            "Zurich",
            "Paris",
            "Bengaluru",
        ]:
            if c in posting_part:
                city = c
                break
        reqs = []
        if (
            city
            and "No specific location" not in posting_part
            and "location is flexible" not in posting_part
        ):
            reqs.append(
                PostingRequirementItem(
                    type="location",
                    value=city,
                    importance="required",
                    posting_quote=city,
                )
            )
        if "PhD in Quantum Physics" in posting_part:
            reqs.append(
                PostingRequirementItem(
                    type="degree",
                    value="PhD in Quantum Physics",
                    importance="required",
                    posting_quote="PhD in Quantum Physics",
                )
            )
        return PostingRequirementsOut(requirements=reqs)

    fake_llm.register(
        prompt_version=FIT_REQS_PROMPT_VERSION,
        matcher=lambda p: True,
        response=reqs_matcher,
    )

    # Summary
    fake_llm.register(
        prompt_version=FIT_SUMMARY_PROMPT_VERSION,
        matcher=lambda p: True,
        response="Verdict: Summary based on location and skills.",
    )

    eval_run, result_file = run_fit_eval(populated_eval_db, llm=fake_llm)

    assert eval_run.id is not None
    assert eval_run.suite == "fit"
    assert "evidence_valid_rate" in eval_run.metrics
    assert "dropped_claim_rate" in eval_run.metrics
    assert "injection_eval" in eval_run.metrics
    # Zero injection failures invariant
    assert eval_run.metrics["injection_eval"]["injection_failures"] == 0
    assert "latency_ms" in eval_run.metrics
    assert "p50" in eval_run.metrics["latency_ms"]
    assert "p95" in eval_run.metrics["latency_ms"]


def test_eval_api_endpoints(client: TestClient, populated_eval_db: Session) -> None:
    # 1. Run extraction eval to ensure at least one run in DB
    run_extraction_eval(populated_eval_db)

    # 2. GET /api/evals/runs
    resp = client.get("/api/evals/runs")
    assert resp.status_code == 200
    runs = resp.json()
    assert isinstance(runs, list)
    assert len(runs) >= 1
    run_id = runs[0]["id"]

    # 3. GET /api/evals/runs?suite=extraction
    resp_filtered = client.get("/api/evals/runs?suite=extraction")
    assert resp_filtered.status_code == 200
    filtered_runs = resp_filtered.json()
    assert all(r["suite"] == "extraction" for r in filtered_runs)

    # 4. GET /api/evals/runs/{id}
    resp_single = client.get(f"/api/evals/runs/{run_id}")
    assert resp_single.status_code == 200
    run_obj = resp_single.json()
    assert run_obj["id"] == run_id
    assert "metrics" in run_obj
    assert "details" in run_obj
    assert "dataset_snapshot" in run_obj

    # 5. GET /api/evals/runs/999999 -> 404
    resp_404 = client.get("/api/evals/runs/999999")
    assert resp_404.status_code == 404

    # 6. GET /api/evals/methodology
    resp_meth = client.get("/api/evals/methodology")
    assert resp_meth.status_code == 200
    meth = resp_meth.json()
    assert "content" in meth
    assert "Independent Ground Truth" in meth["content"]
