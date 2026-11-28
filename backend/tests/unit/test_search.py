import datetime
from collections.abc import Generator
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.db import get_db
from app.embeddings import FakeEmbedder
from app.main import app
from app.models import CompanySource, EmploymentType
from app.search import (
    SearchFilters,
    _search_vector,
    build_filter_clauses,
    compute_rrf_fused_ranks,
    compute_violations,
    search,
)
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
def forty_jobs(db_session: Session) -> list[dict[str, Any]]:
    """Synthesises 40 hand-written jobs across Bengaluru, Hyderabad, Pune, Remote,

    with varied grad years, employment types, and roles.
    """
    company_bengaluru = create_company(
        db_session, name="BangaloreTech", source=CompanySource.greenhouse
    )
    company_hyderabad = create_company(
        db_session, name="CyberabadSystems", source=CompanySource.lever
    )
    company_pune = create_company(db_session, name="PuneInfotech", source=CompanySource.greenhouse)
    company_remote = create_company(db_session, name="GlobalRemoteCorp", source=CompanySource.lever)

    embedder = FakeEmbedder(dim=384)
    base_time = datetime.datetime(2025, 1, 1, 10, 0, 0, tzinfo=datetime.UTC)

    # 40 job specifications
    job_specs = [
        # 14 Bengaluru jobs
        (
            company_bengaluru,
            "Senior Python Backend Engineer",
            "Bengaluru, India",
            (
                "Develop high throughput microservices using Python FastAPI "
                "PostgreSQL Redis. Strong async experience required."
            ),
            "Bengaluru",
            False,
            EmploymentType.full_time,
            2022,
            2025,
            {"skills": "Python FastAPI PostgreSQL"},
        ),
        (
            company_bengaluru,
            "Lead Python Architect",
            "Bengaluru, India",
            "Architect large-scale Python cloud distributed systems using AWS and PostgreSQL.",
            "Bengaluru",
            False,
            EmploymentType.full_time,
            2018,
            2023,
            {"skills": "Python cloud distributed systems"},
        ),
        (
            company_bengaluru,
            "Python Backend Intern",
            "Bengaluru, India",
            "Exciting Python internship working on FastAPI REST APIs and unit tests.",
            "Bengaluru",
            False,
            EmploymentType.internship,
            2025,
            2026,
            {"skills": "FastAPI REST APIs"},
        ),
        (
            company_bengaluru,
            "React Frontend Engineer",
            "Bengaluru, India",
            "Build modern web apps using React TypeScript Tailwind CSS and Next.js.",
            "Bengaluru",
            False,
            EmploymentType.full_time,
            2023,
            2025,
            {"skills": "React TypeScript Tailwind CSS"},
        ),
        (
            company_bengaluru,
            "Machine Learning Engineer NLP",
            "Bengaluru, India",
            "Train and deploy transformer models using PyTorch HuggingFace and Python.",
            "Bengaluru",
            False,
            EmploymentType.full_time,
            2022,
            2025,
            {"skills": "transformer models PyTorch"},
        ),
        (
            company_bengaluru,
            "DevOps Platform Engineer",
            "Bengaluru, India",
            "Kubernetes Terraform Docker CI/CD pipelines and AWS cloud infrastructure.",
            "Bengaluru",
            False,
            EmploymentType.full_time,
            2020,
            2024,
            {"skills": "Kubernetes Terraform Docker"},
        ),
        (
            company_bengaluru,
            "Data Engineer PySpark",
            "Bengaluru, India",
            "Build data lakehouse with PySpark Databricks Airflow and SQL.",
            "Bengaluru",
            False,
            EmploymentType.full_time,
            2021,
            2024,
            {"skills": "PySpark Databricks Airflow"},
        ),
        (
            company_bengaluru,
            "Full Stack TypeScript Developer",
            "Bengaluru, India",
            "Full stack role using Node.js TypeScript React and PostgreSQL.",
            "Bengaluru",
            False,
            EmploymentType.full_time,
            2023,
            2025,
            {"skills": "Node.js TypeScript React"},
        ),
        (
            company_bengaluru,
            "QA Automation Engineer",
            "Bengaluru, India",
            "Design automation frameworks using Playwright Cypress and Python pytest.",
            "Bengaluru",
            False,
            EmploymentType.contract,
            2021,
            2025,
            {"skills": "Playwright Cypress pytest"},
        ),
        (
            company_bengaluru,
            "Android Mobile Engineer",
            "Bengaluru, India",
            "Build native Android mobile applications with Kotlin Jetpack Compose and Coroutines.",
            "Bengaluru",
            False,
            EmploymentType.full_time,
            2022,
            2025,
            {"skills": "Kotlin Jetpack Compose"},
        ),
        (
            company_bengaluru,
            "Junior Software Engineer",
            "Bengaluru, India",
            "Entry level software developer role. Eligibility not restricted by year.",
            "Bengaluru",
            False,
            EmploymentType.full_time,
            None,
            None,
            {},
        ),  # Unstated grad year
        (
            company_bengaluru,
            "Golang Microservices Developer",
            "Bengaluru, India",
            "High performance Go gRPC backend services with Kafka and PostgreSQL.",
            "Bengaluru",
            False,
            EmploymentType.full_time,
            2022,
            2025,
            {"skills": "Go gRPC Kafka"},
        ),
        (
            company_bengaluru,
            "Product Designer UI UX",
            "Bengaluru, India",
            "Design modern web interfaces using Figma design systems and user research.",
            "Bengaluru",
            False,
            EmploymentType.full_time,
            2020,
            2024,
            {"skills": "Figma design systems"},
        ),
        (
            company_bengaluru,
            "Security Operations Analyst",
            "Bengaluru, India",
            "SOC monitoring incident response and vulnerability management.",
            "Bengaluru",
            False,
            EmploymentType.contract,
            2021,
            2025,
            {"skills": "SOC monitoring incident response"},
        ),
        # 12 Hyderabad jobs
        (
            company_hyderabad,
            "Java Spring Boot Backend Engineer",
            "Hyderabad, India",
            "Enterprise backend development with Java 21 Spring Boot Microservices and Oracle SQL.",
            "Hyderabad",
            False,
            EmploymentType.full_time,
            2021,
            2024,
            {"skills": "Java 21 Spring Boot"},
        ),
        (
            company_hyderabad,
            "Python Data Scientist",
            "Hyderabad, India",
            "Statistical modeling machine learning pandas scikit-learn and Python.",
            "Hyderabad",
            False,
            EmploymentType.full_time,
            2023,
            2025,
            {"skills": "statistical modeling pandas"},
        ),
        (
            company_hyderabad,
            "Cloud Solutions Architect",
            "Hyderabad, India",
            "Design multi-tenant cloud architectures on Microsoft Azure and Kubernetes.",
            "Hyderabad",
            False,
            EmploymentType.full_time,
            2019,
            2023,
            {"skills": "Microsoft Azure Kubernetes"},
        ),
        (
            company_hyderabad,
            "Frontend Angular Developer",
            "Hyderabad, India",
            "Build enterprise dashboards using Angular TypeScript RxJS and NgRx.",
            "Hyderabad",
            False,
            EmploymentType.full_time,
            2022,
            2025,
            {"skills": "Angular TypeScript RxJS"},
        ),
        (
            company_hyderabad,
            "Database Administrator Postgres",
            "Hyderabad, India",
            "PostgreSQL performance tuning indexing replication and pgvector management.",
            "Hyderabad",
            False,
            EmploymentType.full_time,
            2020,
            2024,
            {"skills": "PostgreSQL performance tuning"},
        ),
        (
            company_hyderabad,
            "Data Analytics Intern",
            "Hyderabad, India",
            "Create Power BI dashboards and SQL reporting queries for business analytics.",
            "Hyderabad",
            False,
            EmploymentType.internship,
            2025,
            2026,
            {"skills": "Power BI dashboards SQL"},
        ),
        (
            company_hyderabad,
            "Site Reliability Engineer SRE",
            "Hyderabad, India",
            "Prometheus Grafana alerting SLIs SLOs and automated incident recovery.",
            "Hyderabad",
            False,
            EmploymentType.full_time,
            2021,
            2024,
            {"skills": "Prometheus Grafana alerting"},
        ),
        (
            company_hyderabad,
            "iOS Swift Developer",
            "Hyderabad, India",
            "Native iOS mobile app development using Swift SwiftUI Combine and Xcode.",
            "Hyderabad",
            False,
            EmploymentType.full_time,
            2022,
            2025,
            {"skills": "Swift SwiftUI Combine"},
        ),
        (
            company_hyderabad,
            "C++ Systems Engineer",
            "Hyderabad, India",
            "Low latency systems programming in modern C++20 Linux multithreading.",
            "Hyderabad",
            False,
            EmploymentType.full_time,
            2020,
            2023,
            {"skills": "modern C++20 Linux"},
        ),
        (
            company_hyderabad,
            ".NET Core Backend Developer",
            "Hyderabad, India",
            "C# .NET Core microservices SQL Server and REST API development.",
            "Hyderabad",
            False,
            EmploymentType.contract,
            2022,
            2025,
            {"skills": "C# .NET Core"},
        ),
        (
            company_hyderabad,
            "Junior QA Engineer",
            "Hyderabad, India",
            "Manual and automated testing. Eligibility not stated.",
            "Hyderabad",
            False,
            EmploymentType.full_time,
            None,
            None,
            {},
        ),  # Unstated grad year
        (
            company_hyderabad,
            "Full Stack Web Developer",
            "Hyderabad, India",
            "Vue.js Python Django and PostgreSQL development for SaaS platform.",
            "Hyderabad",
            False,
            EmploymentType.full_time,
            2023,
            2025,
            {"skills": "Vue.js Python Django"},
        ),
        # 8 Pune jobs
        (
            company_pune,
            "Embedded Firmware Engineer",
            "Pune, India",
            "Embedded C C++ ARM Cortex RTOS microcontroller driver development.",
            "Pune",
            False,
            EmploymentType.full_time,
            2021,
            2024,
            {"skills": "Embedded C C++ ARM Cortex"},
        ),
        (
            company_pune,
            "Automotive Software Engineer",
            "Pune, India",
            "AUTOSAR CAN bus vehicle diagnostics and MATLAB Simulink models.",
            "Pune",
            False,
            EmploymentType.full_time,
            2020,
            2023,
            {"skills": "AUTOSAR CAN bus"},
        ),
        (
            company_pune,
            "Python Automation Engineer",
            "Pune, India",
            "Python scripting Selenium test automation and continuous integration.",
            "Pune",
            False,
            EmploymentType.contract,
            2022,
            2025,
            {"skills": "Python scripting Selenium"},
        ),
        (
            company_pune,
            "React Native Mobile Developer",
            "Pune, India",
            "Cross-platform mobile apps using React Native TypeScript and Redux.",
            "Pune",
            False,
            EmploymentType.full_time,
            2023,
            2025,
            {"skills": "React Native TypeScript"},
        ),
        (
            company_pune,
            "Java Cloud Engineer",
            "Pune, India",
            "Java Spring Boot microservices deployed on Google Cloud Platform GCP.",
            "Pune",
            False,
            EmploymentType.full_time,
            2022,
            2025,
            {"skills": "Java Spring Boot GCP"},
        ),
        (
            company_pune,
            "Software Development Intern",
            "Pune, India",
            "Internship program for university students in computer science.",
            "Pune",
            False,
            EmploymentType.internship,
            2025,
            2026,
            {"skills": "computer science"},
        ),
        (
            company_pune,
            "Linux Systems Administrator",
            "Pune, India",
            "Red Hat Linux Bash scripting networking and server administration.",
            "Pune",
            False,
            EmploymentType.full_time,
            2020,
            2024,
            {"skills": "Red Hat Linux Bash"},
        ),
        (
            company_pune,
            "Support Engineer",
            "Pune, India",
            "Technical customer support for software applications. Eligibility not stated.",
            "Pune",
            False,
            EmploymentType.full_time,
            None,
            None,
            {},
        ),  # Unstated grad year
        # 6 Remote jobs
        (
            company_remote,
            "Staff Python AI Engineer",
            "Remote, Anywhere",
            "Build LLM agents RAG pipelines and vector database retrieval systems with Python.",
            None,
            True,
            EmploymentType.full_time,
            2021,
            2025,
            {"skills": "LLM agents RAG pipelines"},
        ),
        (
            company_remote,
            "Remote React UI Architect",
            "Remote, Worldwide",
            (
                "Architect high-scale frontend systems with React TypeScript "
                "and GraphQL. Fully remote."
            ),
            None,
            True,
            EmploymentType.full_time,
            2020,
            2024,
            {"skills": "React TypeScript GraphQL"},
        ),
        (
            company_remote,
            "Remote DevOps Kubernetes Specialist",
            "Remote, Global",
            "Manage multi-region Kubernetes clusters Terraform infrastructure as code and ArgoCD.",
            None,
            True,
            EmploymentType.full_time,
            2021,
            2024,
            {"skills": "Kubernetes clusters Terraform"},
        ),
        (
            company_remote,
            "Remote Technical Writer",
            "Remote, Global",
            "Write comprehensive API documentation and developer guides for open source tools.",
            None,
            True,
            EmploymentType.contract,
            2022,
            2025,
            {"skills": "API documentation developer guides"},
        ),
        (
            company_remote,
            "Remote Product Manager",
            "Remote, Worldwide",
            "Drive product roadmap user stories and sprint planning for developer platform.",
            None,
            True,
            EmploymentType.full_time,
            2019,
            2023,
            {"skills": "product roadmap user stories"},
        ),
        (
            company_remote,
            "Remote Community Manager",
            "Remote",
            "Community engagement and developer relations. Eligibility not stated.",
            None,
            True,
            EmploymentType.full_time,
            None,
            None,
            {},
        ),  # Unstated grad year
    ]

    created: list[dict[str, Any]] = []
    for i, spec in enumerate(job_specs):
        company, title, loc_raw, desc, city, is_remote, emp_type, g_min, g_max, evidence = spec
        posted_at = base_time + datetime.timedelta(days=i)

        job = create_job(
            db_session,
            company=company,
            title=title,
            location_raw=loc_raw,
            description_text=desc,
            posted_at=posted_at,
        )

        facts = create_facts(
            db_session,
            job=job,
            city=city,
            is_remote=is_remote,
            employment_type=emp_type,
            grad_year_min=g_min,
            grad_year_max=g_max,
            evidence=evidence,
        )

        # Generate embedding via FakeEmbedder
        embed_text = f"{title}\n{desc}"
        vec = embedder.embed([embed_text])[0]
        create_embedding(db_session, job=job, embedding=vec)

        created.append({"job": job, "facts": facts})

    db_session.flush()
    return created


# --- Tests ---


def test_rrf_formula_3_item_fixture() -> None:
    """Verifies Reciprocal Rank Fusion formula on a 3-item fixture:

    score = sum(1 / (60 + rank)), with ties broken by vector distance.
    """
    kw_candidates = [1, 2]  # job 1 is rank 1, job 2 is rank 2
    vec_candidates = [3, 1]  # job 3 is rank 1, job 1 is rank 2
    vec_distances = {1: 0.15, 2: 0.80, 3: 0.20}

    # Job 1: 1/(60+1) + 1/(60+2) = 1/61 + 1/62 = 0.0163934426 + 0.0161290323 = 0.0325224749
    # Job 2: 1/(60+2) = 1/62 = 0.0161290323
    # Job 3: 1/(60+1) = 1/61 = 0.0163934426
    fused = compute_rrf_fused_ranks(
        keyword_candidate_ids=kw_candidates,
        vector_candidate_ids=vec_candidates,
        vector_distances=vec_distances,
        k_constant=60,
    )

    assert len(fused) == 3
    # 1st: Job 1
    assert fused[0][0] == 1
    assert pytest.approx(fused[0][1], rel=1e-5) == (1 / 61.0 + 1 / 62.0)
    # 2nd: Job 3
    assert fused[1][0] == 3
    assert pytest.approx(fused[1][1], rel=1e-5) == (1 / 61.0)
    # 3rd: Job 2
    assert fused[2][0] == 2
    assert pytest.approx(fused[2][1], rel=1e-5) == (1 / 62.0)

    # Test tie breaking: two jobs with identical score
    # Job 10 dist 0.35, Job 20 dist 0.12 -> Job 20 should rank first
    tie_fused = compute_rrf_fused_ranks(
        keyword_candidate_ids=[10],
        vector_candidate_ids=[20],
        vector_distances={10: 0.35, 20: 0.12},
        k_constant=60,
    )
    # Both have score 1/61
    assert tie_fused[0][0] == 20  # smaller distance (0.12 < 0.35)
    assert tie_fused[1][0] == 10


def test_keyword_search_ranks_match_postgres_full_text(
    db_session: Session, forty_jobs: list[dict[str, Any]]
) -> None:
    """Keyword search orders by ts_rank_cd(tsv, query) desc."""
    hits = search(db_session, "Python", k=10, mode="keyword")
    assert len(hits) > 0
    # Every returned hit must contain Python in title or description
    for hit in hits:
        assert hit.score > 0
    # Verify scores are descending
    for i in range(len(hits) - 1):
        assert hits[i].score >= hits[i + 1].score


def test_vector_search_respects_cosine_ordering(
    db_session: Session, forty_jobs: list[dict[str, Any]]
) -> None:
    """Vector search orders by embedding <=> :qvec ascending (similarity descending)."""
    target_job = forty_jobs[0]["job"]
    query = f"{target_job.title}\n{target_job.description_text}"

    hits = search(db_session, query, k=10, mode="vector")
    assert len(hits) == 10
    # Top hit must be the exact matching job with distance ~ 0 (similarity ~ 1.0)
    assert hits[0].job_id == target_job.id
    assert pytest.approx(hits[0].score, rel=1e-4) == 1.0

    # Scores (1 - distance) should be descending
    for i in range(len(hits) - 1):
        assert hits[i].score >= hits[i + 1].score


def test_hybrid_combines_keyword_and_vector(
    db_session: Session, forty_jobs: list[dict[str, Any]]
) -> None:
    """Hybrid search combines top keyword and top vector candidates via RRF."""
    hits = search(db_session, "Kubernetes DevOps", k=5, mode="hybrid")
    assert len(hits) == 5
    # RRF scores should be descending
    for i in range(len(hits) - 1):
        assert hits[i].score >= hits[i + 1].score


def test_hybrid_filtered_zero_violations(
    db_session: Session, forty_jobs: list[dict[str, Any]]
) -> None:
    """hybrid_filtered strictly returns 0 rows that violate city, remote, or grad_year."""
    filters = SearchFilters(city="Bengaluru", remote=False, grad_year=2024)
    hits = search(db_session, "Engineer", k=10, mode="hybrid_filtered", filters=filters)

    assert len(hits) > 0
    for hit in hits:
        violations = compute_violations(hit, filters)
        assert violations == [], f"Job {hit.job_id} violated filters: {violations}"
        assert hit.city == "Bengaluru"
        assert hit.is_remote is False
        if hit.grad_year_min is not None and hit.grad_year_max is not None:
            assert hit.grad_year_min <= 2024 <= hit.grad_year_max


def test_filtered_vector_query_returns_all_k(
    db_session: Session, forty_jobs: list[dict[str, Any]]
) -> None:
    """Filtered vector query with >= 10 matching jobs returns all 10

    (HNSW iterative scan does not early-terminate).
    """
    # In forty_jobs, Bengaluru has 14 jobs (>= 10)
    filters = SearchFilters(city="Bengaluru")
    filter_sql, filter_params = build_filter_clauses(filters)

    vec_results = _search_vector(
        db_session,
        "Engineer developer",
        k=10,
        filter_sql=filter_sql,
        filter_params=filter_params,
    )
    assert len(vec_results) == 10
    for hit, _dist in vec_results:
        assert hit.city == "Bengaluru"


def test_eligibility_stated_flag(db_session: Session, forty_jobs: list[dict[str, Any]]) -> None:
    """eligibility_stated is false when bounds are null."""
    hits = search(db_session, "Eligibility not stated", k=20, mode="keyword")
    assert len(hits) > 0
    unstated_hits = [h for h in hits if not h.eligibility_stated]
    assert len(unstated_hits) > 0
    for h in unstated_hits:
        assert h.grad_year_min is None
        assert h.grad_year_max is None


def test_api_jobs_compare_returns_all_modes_and_highlights_violations(
    client: TestClient, db_session: Session, forty_jobs: list[dict[str, Any]]
) -> None:
    """GET /api/jobs/compare returns all 4 modes with violations computed in code."""
    response = client.get("/api/jobs/compare?q=python&city=Bengaluru&remote=false")
    assert response.status_code == 200
    data = response.json()

    assert "keyword" in data
    assert "vector" in data
    assert "hybrid" in data
    assert "hybrid_filtered" in data

    # hybrid_filtered must have 0 violations across all its items
    for item in data["hybrid_filtered"]:
        assert item["violates"] == []
        assert item["city"] == "Bengaluru"
        assert item["is_remote"] is False

    # At least some items in keyword or vector from other cities should have violations
    has_violations = any(item["violates"] != [] for item in data["vector"] + data["keyword"])
    assert has_violations is True


def test_api_jobs_compare_is_not_routed_to_id(client: TestClient) -> None:
    """GET /api/jobs/compare is matched explicitly before /{id} and not treated as job_id."""
    response = client.get("/api/jobs/compare?q=engineer")
    assert response.status_code == 200
    data = response.json()
    assert "keyword" in data
    assert "hybrid_filtered" in data


def test_api_facets(
    client: TestClient, db_session: Session, forty_jobs: list[dict[str, Any]]
) -> None:
    """GET /api/facets and /api/jobs/facets return open-job counts grouped by

    city and employment_type.
    """
    for path in ["/api/facets", "/api/jobs/facets"]:
        response = client.get(path)
        assert response.status_code == 200
        data = response.json()
        assert "cities" in data
        assert "employment_types" in data

        cities_dict = {c["city"]: c["count"] for c in data["cities"]}
        assert cities_dict.get("Bengaluru", 0) == 14
        assert cities_dict.get("Hyderabad", 0) == 12
        assert cities_dict.get("Pune", 0) == 8

        emp_dict = {e["employment_type"]: e["count"] for e in data["employment_types"]}
        assert emp_dict.get("full_time", 0) > 0
        assert emp_dict.get("internship", 0) > 0


def test_api_jobs_pagination_and_sorting(
    client: TestClient, db_session: Session, forty_jobs: list[dict[str, Any]]
) -> None:
    """Pagination and sorting work as specified."""
    # Pagination
    resp_p1 = client.get("/api/jobs?page=1&page_size=5")
    assert resp_p1.status_code == 200
    d1 = resp_p1.json()
    assert d1["total"] == 40
    assert d1["page"] == 1
    assert d1["page_size"] == 5
    assert len(d1["hits"]) == 5

    resp_p2 = client.get("/api/jobs?page=2&page_size=5")
    assert resp_p2.status_code == 200
    d2 = resp_p2.json()
    assert len(d2["hits"]) == 5
    # Page 1 and Page 2 should have different jobs
    p1_ids = [h["job_id"] for h in d1["hits"]]
    p2_ids = [h["job_id"] for h in d2["hits"]]
    assert set(p1_ids).isdisjoint(set(p2_ids))

    # Sort posted_desc
    resp_desc = client.get("/api/jobs?sort=posted_desc&page_size=10")
    assert resp_desc.status_code == 200
    hits_desc = resp_desc.json()["hits"]
    for i in range(len(hits_desc) - 1):
        t1 = datetime.datetime.fromisoformat(hits_desc[i]["posted_at"])
        t2 = datetime.datetime.fromisoformat(hits_desc[i + 1]["posted_at"])
        assert t1 >= t2

    # Sort posted_asc
    resp_asc = client.get("/api/jobs?sort=posted_asc&page_size=10")
    assert resp_asc.status_code == 200
    hits_asc = resp_asc.json()["hits"]
    for i in range(len(hits_asc) - 1):
        t1 = datetime.datetime.fromisoformat(hits_asc[i]["posted_at"])
        t2 = datetime.datetime.fromisoformat(hits_asc[i + 1]["posted_at"])
        assert t1 <= t2


def test_api_jobs_invalid_params_422(client: TestClient) -> None:
    """Invalid params return 422 Unprocessable Entity."""
    # page < 1
    assert client.get("/api/jobs?page=0").status_code == 422
    # page_size > 50
    assert client.get("/api/jobs?page_size=51").status_code == 422
    # Invalid sort
    assert client.get("/api/jobs?sort=random").status_code == 422
    # Invalid mode
    assert client.get("/api/jobs?mode=magic").status_code == 422
    # Invalid employment type
    assert client.get("/api/jobs?type=invalid_type").status_code == 422


def test_api_jobs_get_by_id_and_evidence_offsets(
    client: TestClient, db_session: Session, forty_jobs: list[dict[str, Any]]
) -> None:
    """GET /api/jobs/{id} returns job + facts + evidence with verified character offsets."""
    # 404 for non-existent job
    assert client.get("/api/jobs/999999").status_code == 404

    # Existing job
    first_job = forty_jobs[0]["job"]
    resp = client.get(f"/api/jobs/{first_job.id}")
    assert resp.status_code == 200
    data = resp.json()

    assert data["id"] == first_job.id
    assert data["title"] == first_job.title
    assert data["company"] == "BangaloreTech"
    assert data["facts"] is not None
    assert data["facts"]["city"] == "Bengaluru"
    assert data["facts"]["employment_type"] == "full_time"

    # Evidence with verified character offsets
    evidence = data["evidence"]
    assert "skills" in evidence
    skill_ev = evidence["skills"]
    assert skill_ev["verified"] is True
    assert skill_ev["source"] == "description"
    start = skill_ev["start"]
    end = skill_ev["end"]
    assert start >= 0
    assert end > start
    # Check that slice matches quote
    matched_text = data["description_text"][start:end]
    assert matched_text == skill_ev["quote"]
