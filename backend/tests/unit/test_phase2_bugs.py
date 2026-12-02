import time
from unittest.mock import MagicMock, patch

from fastapi import Request
from sqlalchemy.exc import SQLAlchemyError

from app.fit.decide import check_hard_requirement, is_skill_evidenced
from app.fit.schema import PostingRequirementItem, VerifiedCandidateProfile
from app.rate_limit import TokenBucketRateLimiter, get_client_ip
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


def test_rate_limit_evicts_stale_buckets() -> None:
    limiter = TokenBucketRateLimiter(capacity=2.0, refill_rate=1.0, bucket_ttl_seconds=0.05)
    limiter.check_and_consume("old-ip")
    assert "old-ip" in limiter.buckets
    time.sleep(0.06)
    limiter.check_and_consume("new-ip")
    assert "old-ip" not in limiter.buckets
    assert "new-ip" in limiter.buckets


def test_configure_hnsw_session_logs_warning_on_sqlalchemy_error() -> None:
    mock_session = MagicMock()
    mock_session.execute.side_effect = SQLAlchemyError("hnsw not supported")
    with patch("app.search.logger") as mock_logger:
        configure_hnsw_session(mock_session)
        mock_logger.warning.assert_called_once()
