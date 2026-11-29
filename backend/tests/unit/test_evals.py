from pathlib import Path

from app.evals.constraint_flip import generate_role_query, resolve_ground_truth
from app.evals.prompts import FLIP_PROMPT_VERSION, RoleQueryOut
from app.llm.fake import FakeLLM
from app.models import Job


def test_ground_truth_priority_hand_label_over_parser() -> None:
    job = Job(
        id=1,
        source="greenhouse",
        source_job_id="101",
        title="Developer",
        location_raw="London, UK",
    )
    # Hand label overrides parsed London -> specifies Bristol
    hand_labels = {
        ("greenhouse", "101"): {
            "city": "Bristol",
            "is_remote": True,
        }
    }

    city, is_remote, provenance = resolve_ground_truth(job, hand_labels)
    assert city == "Bristol"
    assert is_remote is True
    assert provenance == "hand_label"


def test_ground_truth_parser_fallback() -> None:
    job = Job(
        id=2,
        source="lever",
        source_job_id="202",
        title="Engineer",
        location_raw="Tokyo, Japan",
    )
    hand_labels: dict[tuple[str, str], dict[str, str | bool | None]] = {}

    city, is_remote, provenance = resolve_ground_truth(job, hand_labels)
    assert city == "Tokyo"
    assert provenance == "parser"


def test_ground_truth_unverifiable() -> None:
    job = Job(
        id=3,
        source="greenhouse",
        source_job_id="303",
        title="Specialist",
        location_raw="",  # Empty location -> unverifiable
    )
    hand_labels: dict[tuple[str, str], dict[str, str | bool | None]] = {}

    city, is_remote, provenance = resolve_ground_truth(job, hand_labels)
    assert city is None
    assert provenance == "unverifiable"


def test_role_query_generation_retries_on_city_inclusion() -> None:
    fake_llm = FakeLLM()
    # First response includes forbidden city "London"
    bad_resp = RoleQueryOut(role_query="Senior Python Engineer in London")
    # Second retry response removes city
    good_resp = RoleQueryOut(role_query="Senior Python Engineer")

    fake_llm.register(
        prompt_version=FLIP_PROMPT_VERSION,
        matcher=lambda p: "CRITICAL ERROR" in p,
        response=good_resp,
    )
    fake_llm.register(
        prompt_version=FLIP_PROMPT_VERSION,
        matcher=lambda p: "CRITICAL ERROR" not in p,
        response=bad_resp,
    )

    query = generate_role_query(
        llm=fake_llm,
        title="Senior Python Engineer",
        description_text="Working on backend systems.",
        city="London",
    )
    assert query == "Senior Python Engineer"
    assert "london" not in query.lower()


def test_evals_methodology_file_exists() -> None:
    repo_root = Path(__file__).resolve().parent.parent.parent.parent
    methodology_file = repo_root / "evals" / "METHODOLOGY.md"
    assert methodology_file.exists()
    content = methodology_file.read_text(encoding="utf-8")
    assert "Independent Ground Truth (Rule 20)" in content
    assert "nDCG@k" in content
    assert "Violation@k" in content
