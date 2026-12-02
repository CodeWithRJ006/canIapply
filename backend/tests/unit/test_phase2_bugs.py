from unittest.mock import MagicMock, patch

import pytest
from fastapi import Request
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.db import get_db
from app.fit.decide import check_hard_requirement, is_skill_evidenced
from app.fit.schema import PostingRequirementItem, VerifiedCandidateProfile
from app.main import app
from app.rate_limit import TokenBucketRateLimiter, fit_rate_limiter, get_client_ip
from app.search import configure_hnsw_session


def _make_profile(city: str | None = "Bengaluru") -> VerifiedCandidateProfile:
    return VerifiedCandidateProfile(
        grad_year=2023,
        degree="B.Tech",
        city=city,
        skills=[],
        dropped_claims=[],
    )


def test_remote_requirement_in_office_city_mismatch() -> None:
    req = PostingRequirementItem(
        type="remote",
        value="false",
        importance="required",
        posting_quote="This is an on-site role in Pune.",
    )
    status, val = check_hard_requirement(req, _make_profile(city="Bengaluru"))
    assert status == "not_met"
    assert val == "Bengaluru"


def test_remote_requirement_not_stated() -> None:
    req = PostingRequirementItem(
        type="remote",
        value="not_stated",
        importance="required",
        posting_quote="Flexible working arrangements.",
    )
    status, _ = check_hard_requirement(req, _make_profile(city="Bengaluru"))
    assert status == "unknown"


def test_is_skill_evidenced_no_false_substring_matches() -> None:
    assert is_skill_evidenced("java", {"javascript"}) is False
    assert is_skill_evidenced("javascript", {"java"}) is False
    assert is_skill_evidenced("c", {"c++", "c#"}) is False
    assert is_skill_evidenced("c++", {"c", "c#"}) is False
    assert is_skill_evidenced("go", {"google", "golang"}) is True
    assert is_skill_evidenced("go", {"google"}) is False
    assert is_skill_evidenced("r", {"react", "rust"}) is False


def test_rate_limit_ignores_xff_by_default() -> None:
    scope = {
        "type": "http",
        "headers": [(b"x-forwarded-for", b"1.2.3.4, 5.6.7.8")],
        "client": ("10.0.0.1", 12345),
    }
    req = Request(scope)
    assert get_client_ip(req, trusted_proxy_hops=0) == "10.0.0.1"
    assert get_client_ip(req, trusted_proxy_hops=1) == "5.6.7.8"
    assert get_client_ip(req, trusted_proxy_hops=2) == "1.2.3.4"


def test_rate_limit_evicts_stale_buckets(monkeypatch: pytest.MonkeyPatch) -> None:
    now = 100.0
    monkeypatch.setattr("app.rate_limit.time.monotonic", lambda: now)
    limiter = TokenBucketRateLimiter(capacity=2.0, refill_rate=1.0, bucket_ttl_seconds=10.0)
    limiter.check_and_consume("old-ip")
    assert "old-ip" in limiter.buckets

    now = 115.0
    limiter.check_and_consume("new-ip")
    assert "old-ip" not in limiter.buckets
    assert "new-ip" in limiter.buckets


def test_configure_hnsw_session_logs_warning_on_sqlalchemy_error() -> None:
    mock_session = MagicMock()
    mock_session.execute.side_effect = SQLAlchemyError("hnsw not supported")
    with patch("app.search.logger") as mock_logger:
        configure_hnsw_session(mock_session)
        mock_logger.warning.assert_called_once()


def test_privacy_no_resume_text_in_db_or_cookie(db_session: Session) -> None:
    fit_rate_limiter.reset()
    app.dependency_overrides[get_db] = lambda: db_session
    try:
        client = TestClient(app)
        sentinel = "UNIQUE_RESUME_SENTINEL_XYZ_98765"
        resume_text = f"Candidate based in Bengaluru. {sentinel} " + ("Python FastAPI " * 20)
        posting_text = "Backend Engineer in Bengaluru. " + ("Python PostgreSQL " * 20)

        resp = client.post(
            "/api/fit",
            json={"posting_text": posting_text, "resume_text": resume_text},
        )
        assert resp.status_code == 200

        # 1. Cookie holds only an opaque UUID, never resume text
        sid_cookie = resp.cookies.get("sid") or ""
        assert sentinel not in sid_cookie
        assert len(sid_cookie) == 36

        # 2. DB tables (fit_checks, sessions, llm_cache) hold no sentinel
        for table in ("fit_checks", "sessions", "llm_cache"):
            rows = db_session.execute(text(f"SELECT * FROM {table}")).fetchall()
            for row in rows:
                assert sentinel not in str(row)
    finally:
        app.dependency_overrides.clear()
        fit_rate_limiter.reset()
