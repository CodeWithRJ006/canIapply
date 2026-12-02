from unittest.mock import patch

from fastapi.testclient import TestClient

from app.llm.types import BudgetExceeded
from app.main import app
from app.rate_limit import fit_rate_limiter

client = TestClient(app)


def test_fit_rate_limiting_token_bucket() -> None:
    fit_rate_limiter.reset()

    with patch(
        "app.rate_limit.get_client_ip",
        side_effect=lambda req: req.headers.get("X-Forwarded-For", "127.0.0.1"),
    ):
        # Exhaust the 10 tokens with a dummy invalid request (e.g. empty json)
        for i in range(10):
            resp = client.post(
                "/api/fit",
                json={"resume_text": "short"},
                headers={"X-Forwarded-For": "198.51.100.1"},
            )
            # Should be 422 (validation failure), but allowed through rate limiter
            assert resp.status_code == 422, f"Expected 422 on request {i}, got {resp.status_code}"

        # 11th request must be rejected with 429
        resp_rate_limited = client.post(
            "/api/fit",
            json={"resume_text": "short"},
            headers={"X-Forwarded-For": "198.51.100.1"},
        )
        assert resp_rate_limited.status_code == 429
        assert "Retry-After" in resp_rate_limited.headers
        data = resp_rate_limited.json()
        assert data["error"]["code"] == "rate_limit_exceeded"
        assert "Rate limit exceeded" in data["error"]["message"]

        # Different IP should succeed (not rate limited)
        resp_other_ip = client.post(
            "/api/fit",
            json={"resume_text": "short"},
            headers={"X-Forwarded-For": "198.51.100.2"},
        )
        assert resp_other_ip.status_code == 422

    # Clean up
    fit_rate_limiter.reset()


def test_budget_exceeded_surfaced_as_503() -> None:
    fit_rate_limiter.reset()
    valid_resume = "A" * 250
    valid_posting = "B" * 250

    with patch("app.api.fit.extract_candidate_profile", side_effect=BudgetExceeded("Cap exceeded")):
        resp = client.post(
            "/api/fit",
            json={"posting_text": valid_posting, "resume_text": valid_resume},
            headers={"X-Forwarded-For": "198.51.100.99"},
        )
        assert resp.status_code == 503
        data = resp.json()
        assert data["error"]["code"] == "budget_exceeded"
        assert data["error"]["message"] == "Demo budget reached, try again tomorrow"

    fit_rate_limiter.reset()


def test_unhandled_exception_surfaced_as_500_without_stack_trace() -> None:
    fit_rate_limiter.reset()
    valid_resume = "A" * 250
    valid_posting = "B" * 250
    client_safe = TestClient(app, raise_server_exceptions=False)

    with patch(
        "app.api.fit.extract_candidate_profile",
        side_effect=RuntimeError("Secret database password / trace"),
    ):
        resp = client_safe.post(
            "/api/fit",
            json={"posting_text": valid_posting, "resume_text": valid_resume},
            headers={"X-Forwarded-For": "198.51.100.100"},
        )
        assert resp.status_code == 500
        data = resp.json()
        assert data["error"]["code"] == "internal_error"
        assert data["error"]["message"] == "An unexpected error occurred."
        assert "Secret database password" not in resp.text
        assert "Traceback" not in resp.text

    fit_rate_limiter.reset()
