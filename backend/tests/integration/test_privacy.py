from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.orm import Session


def test_privacy_no_resume_text_in_db_or_cookie(
    client: TestClient,
    db_session: Session,
) -> None:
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
