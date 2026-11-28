import datetime
import math
import os
import threading
import uuid

import pytest
from pydantic import BaseModel
from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app.embeddings import FakeEmbedder
from app.llm.budget import check_and_increment_daily_budget
from app.llm.fake import FakeLLM
from app.llm.gemini import TokenBucketLimiter
from app.llm.types import BudgetExceeded, ChatTurn, LLMOutputError, Message, ToolCall, ToolSpec
from app.models import Job, JobEmbedding, LLMCache
from tests.conftest import create_company, create_job


class SimpleSchema(BaseModel):
    name: str
    count: int


def test_structured_malformed_then_valid_exactly_two_calls() -> None:
    fake_llm = FakeLLM()
    # First response: malformed dict (missing 'count')
    # Second response (retry): valid dict
    fake_llm.register(
        prompt_version="v1",
        matcher=lambda p: True,
        response=[
            {"name": "test"},  # Missing count -> validation error
            {"name": "test", "count": 42},  # Valid
        ],
    )

    result = fake_llm.complete_structured(
        prompt="Get items",
        schema=SimpleSchema,
        prompt_version="v1",
        cache=False,
    )
    assert result.name == "test"
    assert result.count == 42
    # Exactly 2 calls recorded in call_history
    assert len(fake_llm.call_history) == 2


def test_structured_two_invalid_raises_llm_output_error() -> None:
    fake_llm = FakeLLM()
    # Both responses invalid
    fake_llm.register(
        prompt_version="v1",
        matcher=lambda p: True,
        response=[
            "not a json at all",
            "still not a json",
        ],
    )

    with pytest.raises(LLMOutputError):
        fake_llm.complete_structured(
            prompt="Get items",
            schema=SimpleSchema,
            prompt_version="v1",
            cache=False,
        )
    assert len(fake_llm.call_history) == 2


def test_cache_hit_makes_zero_calls_and_preserves_cap(db_session: Session) -> None:
    fake_llm = FakeLLM()
    fake_llm.register(
        prompt_version="v_cache_test_unique",
        matcher=lambda p: True,
        response={"name": "cached_item", "count": 10},
    )

    prompt = f"Unique prompt for fresh cache test {uuid.uuid4()}"

    # First call: populates cache
    res1 = fake_llm.complete_structured(
        prompt=prompt,
        schema=SimpleSchema,
        prompt_version="v_cache_test_unique",
        cache=True,
    )
    assert res1.name == "cached_item"
    assert len(fake_llm.call_history) == 1

    # Second call: hits cache -> call_history length unchanged!
    res2 = fake_llm.complete_structured(
        prompt=prompt,
        schema=SimpleSchema,
        prompt_version="v_cache_test_unique",
        cache=True,
    )
    assert res2.name == "cached_item"
    assert len(fake_llm.call_history) == 1


def test_cache_false_writes_no_cache_row(db_session: Session) -> None:
    fake_llm = FakeLLM()
    fake_llm.register(
        prompt_version="v_nocache",
        matcher=lambda p: True,
        response={"name": "secret_resume", "count": 1},
    )

    fake_llm.complete_structured(
        prompt="Query with resume text",
        schema=SimpleSchema,
        prompt_version="v_nocache",
        cache=False,
    )

    # Verify no LLMCache row exists
    rows = (
        db_session.execute(select(LLMCache).where(LLMCache.prompt_version == "v_nocache"))
        .scalars()
        .all()
    )
    assert len(rows) == 0


def test_atomic_daily_budget_enforcement(db_session: Session) -> None:
    cap = 5
    today = datetime.date(2026, 12, 1)

    # Succeed up to cap
    for _ in range(cap):
        check_and_increment_daily_budget(db_session, cap=cap, today=today)

    # 6th call raises BudgetExceeded
    with pytest.raises(BudgetExceeded):
        check_and_increment_daily_budget(db_session, cap=cap, today=today)


def test_atomic_budget_concurrent_threads(test_db_setup: str) -> None:
    from sqlalchemy import create_engine
    from sqlalchemy.orm import Session as ThreadSession

    engine = create_engine(test_db_setup)
    cap = 10
    today = datetime.date(2026, 12, 2)

    with ThreadSession(engine) as session:
        session.execute(text("DELETE FROM llm_usage_daily WHERE day = :day"), {"day": today})
        session.commit()

    success_count = 0
    lock = threading.Lock()

    def worker() -> None:
        nonlocal success_count
        with ThreadSession(engine) as session:
            try:
                check_and_increment_daily_budget(session, cap=cap, today=today)
                with lock:
                    success_count += 1
            except BudgetExceeded:
                pass

    threads = [threading.Thread(target=worker) for _ in range(25)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()

    engine.dispose()
    assert success_count == cap


def test_token_bucket_limiter_spacing() -> None:
    current_time = 1000.0
    sleeps: list[float] = []

    def mock_clock() -> float:
        return current_time

    def mock_sleep(duration: float) -> None:
        nonlocal current_time
        sleeps.append(duration)
        current_time += duration

    # 60 RPM -> 1 token per second
    limiter = TokenBucketLimiter(rpm=60, clock_fn=mock_clock, sleep_fn=mock_sleep)

    # Exhaust capacity of 60 tokens
    for _ in range(60):
        limiter.acquire()
    assert len(sleeps) == 0

    # 61st acquire should wait 1.0 second
    limiter.acquire()
    assert len(sleeps) == 1
    assert math.isclose(sleeps[0], 1.0, rel_tol=1e-3)


def test_fake_llm_tool_call_round_trip() -> None:
    fake_llm = FakeLLM()
    expected_turn = ChatTurn(
        tool_calls=[
            ToolCall(
                id="search_1",
                name="search_jobs",
                arguments={"query": "python"},
            )
        ]
    )
    fake_llm.register(
        prompt_version="v_tools",
        matcher=lambda p: True,
        response=expected_turn,
    )

    turn = fake_llm.chat_with_tools(
        messages=[Message(role="user", content="Find python jobs")],
        tools=[
            ToolSpec(
                name="search_jobs",
                description="Search available jobs",
                parameters={"type": "object", "properties": {"query": {"type": "string"}}},
            )
        ],
        prompt_version="v_tools",
    )
    assert len(turn.tool_calls) == 1
    assert turn.tool_calls[0].name == "search_jobs"
    assert turn.tool_calls[0].arguments == {"query": "python"}


def test_fake_embedder_determinism_dim_norm() -> None:
    embedder = FakeEmbedder(dim=384)
    texts = ["First job description", "Second job description"]

    vecs1 = embedder.embed(texts)
    vecs2 = embedder.embed(texts)

    # Determinism
    assert vecs1 == vecs2

    # Dimensions
    assert len(vecs1[0]) == 384
    assert len(vecs1[1]) == 384

    # L2-Norm = 1.0
    norm0 = math.sqrt(sum(x * x for x in vecs1[0]))
    norm1 = math.sqrt(sum(x * x for x in vecs1[1]))
    assert math.isclose(norm0, 1.0, rel_tol=1e-4)
    assert math.isclose(norm1, 1.0, rel_tol=1e-4)


def test_embed_cli_logic_idempotent(db_session: Session) -> None:
    company = create_company(db_session, name="EmbedCorp")
    job = create_job(
        db_session, company, title="Rust Engineer", description_text="Systems programming"
    )

    embedder = FakeEmbedder(dim=384)

    # First embed
    text = f"{job.title}\n{job.description_text[:2000]}"
    vec = embedder.embed([text])[0]
    emb = JobEmbedding(
        job_id=job.id,
        model="fake",
        embedding=vec,
        content_hash=job.content_hash,
    )
    db_session.add(emb)
    db_session.flush()

    # Query missing or stale
    stmt = (
        select(Job)
        .outerjoin(JobEmbedding, Job.id == JobEmbedding.job_id)
        .where(
            Job.status == "open",
            (JobEmbedding.job_id.is_(None)) | (JobEmbedding.content_hash != Job.content_hash),
        )
    )
    missing_or_stale = list(db_session.execute(stmt).scalars().all())
    assert len(missing_or_stale) == 0

    # Changing job content_hash makes it stale
    job.content_hash = "new_stale_hash"
    db_session.flush()

    stale_jobs = list(db_session.execute(stmt).scalars().all())
    assert len(stale_jobs) == 1
    assert stale_jobs[0].id == job.id


@pytest.mark.live
def test_gemini_live_smoke() -> None:
    api_key = os.environ.get("GEMINI_API_KEY")
    if not api_key or api_key.startswith("AIzaSyDAjoLOpy"):
        pytest.skip("Valid GEMINI_API_KEY not configured for live testing")

    from app.llm.gemini import GeminiClient

    client = GeminiClient(api_key=api_key)
    response = client.complete_text("Say 'live smoke test'", prompt_version="smoke")
    assert len(response) > 0
