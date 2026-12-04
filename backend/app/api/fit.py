import hashlib
import io
import time
import uuid
from pathlib import Path
from typing import Any

from docx import Document
from fastapi import APIRouter, Depends, HTTPException, UploadFile
from pydantic import BaseModel, Field
from pypdf import PdfReader
from sqlalchemy.orm import Session as DbSession

from app.config import settings
from app.db import get_db
from app.fit.decide import compute_fit_decision
from app.fit.profile import extract_candidate_profile
from app.fit.requirements import extract_posting_requirements
from app.fit.schema import FitCheckResponse
from app.fit.summary import generate_safe_summary
from app.llm.client import get_llm
from app.models import FitCheck, Job, JobFacts
from app.models import Session as SessionModel
from app.rate_limit import rate_limit_fit
from app.search import SearchFilters, search
from app.session import get_session

router = APIRouter(tags=["fit"])


class SamplesResponse(BaseModel):
    posting: str
    resume: str
    sample_posting: str
    sample_resume: str


SAMPLE_POSTING = """Role: Senior Backend Engineer
Company: TechFlow Systems
Location: Bengaluru, India (Hybrid)
Employment Type: Full-Time

Requirements:
- Bachelor of Science or Technology in Computer Science or related field required.
- Minimum 4+ years of professional backend development experience.
- Strong proficiency in Python, PostgreSQL, and RESTful API architecture.
- Demonstrated experience in building high-throughput distributed systems.
- Must be located in Bengaluru, India or willing to relocate.
- Preferred: Experience with Redis, Docker, and Kubernetes deployment workflows.
"""

SAMPLE_RESUME = """Candidate: Fictional Candidate (Alice Chen)
Location: Bengaluru, India
Education: Bachelor of Technology in Computer Science, graduated 2019.

Professional Summary:
Backend Software Engineer with 5 years experience architecting distributed services
in Python and PostgreSQL.

Experience:
- Senior Backend Developer at DataWave Technologies (2021 - Present), Bengaluru.
  * Designed and maintained RESTful microservices processing 10k req/s using FastAPI.
  * Reduced database query latency by 40% using PostgreSQL connection pooling and Redis.
  * Mentored junior engineers and maintained CI/CD pipelines in Docker and GitHub Actions.

- Software Engineer at NexaCorp (2019 - 2021), Bengaluru.
  * Developed core Python ETL pipelines and transactional database models.
"""


@router.get("/samples", response_model=SamplesResponse)
def get_sample_inputs() -> SamplesResponse:
    p = SAMPLE_POSTING.strip()
    r = SAMPLE_RESUME.strip()
    return SamplesResponse(
        posting=p,
        resume=r,
        sample_posting=p,
        sample_resume=r,
    )


class FitRequest(BaseModel):
    posting_text: str | None = None
    job_id: int | None = None
    resume_text: str = Field(..., min_length=1)


@router.post("/fit", response_model=FitCheckResponse, dependencies=[Depends(rate_limit_fit)])
def run_fit_check(
    req: FitRequest,
    session: SessionModel = Depends(get_session),
    db: DbSession = Depends(get_db),
) -> FitCheckResponse:
    start_time = time.perf_counter()

    # Validations: exactly one of posting_text or job_id
    if (req.posting_text is None and req.job_id is None) or (
        req.posting_text is not None and req.job_id is not None
    ):
        raise HTTPException(
            status_code=422,
            detail="Exactly one of posting_text or job_id must be provided.",
        )

    # Resume length validation: 200..50000 chars
    resume_len = len(req.resume_text)
    if resume_len < 200 or resume_len > 50000:
        raise HTTPException(
            status_code=422,
            detail=f"Resume length must be between 200 and 50000 characters (got {resume_len}).",
        )

    # Determine posting text and job details
    job: Job | None = None
    job_facts: JobFacts | None = None
    posting_text: str = ""

    if req.job_id is not None:
        job = db.get(Job, req.job_id)
        if job is None:
            raise HTTPException(status_code=404, detail="Job not found.")
        job_facts = db.get(JobFacts, req.job_id)
        posting_text = job.description_text or ""
    else:
        posting_text = req.posting_text or ""

    # Posting length validation: 200..30000 chars
    posting_len = len(posting_text)
    if posting_len < 200 or posting_len > 30000:
        raise HTTPException(
            status_code=422,
            detail=f"Posting length must be between 200 and 30000 characters (got {posting_len}).",
        )

    llm = get_llm()

    # Step 1: CandidateProfile (cache=False)
    profile, cand_evidence_valid = extract_candidate_profile(
        llm=llm,
        resume_text=req.resume_text,
    )

    # Step 2: PostingRequirements (cacheable for posting text)
    requirements, highlights = extract_posting_requirements(
        llm=llm,
        posting_text=posting_text,
        job=job,
        job_facts=job_facts,
    )

    # Step 3: Decisions in CODE
    decision = compute_fit_decision(
        requirements=requirements,
        profile=profile,
    )

    # Step 4: Summary (LLM, cache=False, <= 280 chars with code guardrails)
    summary = generate_safe_summary(
        llm=llm,
        decision=decision,
        profile=profile,
    )

    # Step 5: Similar jobs (top 10 hybrid_filtered hits from profile city and top skills)
    top_req_skills = [s.name for s in decision.skills if s.importance == "required"][:3]
    posting_title = job.title if job is not None else "Software Engineer"
    similar_query = f"{posting_title} {' '.join(top_req_skills)}".strip()

    similar_filters = SearchFilters(
        city=profile.city,
        include_remote=True,
        grad_year=profile.grad_year,
    )
    similar_hits = search(
        session=db,
        query=similar_query,
        k=10,
        mode="hybrid_filtered",
        filters=similar_filters,
    )

    # Evidence valid flag
    evidence_valid = cand_evidence_valid and (len(highlights) > 0 or len(requirements) == 0)

    # Hashes & Privacy: Never store raw resume or candidate-derived facts in DB
    posting_hash = hashlib.sha256(posting_text.encode("utf-8")).hexdigest()
    resume_hash = hashlib.sha256(req.resume_text.encode("utf-8")).hexdigest()

    # Store last resume hash in session
    session.last_resume_hash = resume_hash
    db.add(session)

    latency_ms = int((time.perf_counter() - start_time) * 1000)

    # Stored posting-side data ONLY
    posting_side_result: dict[str, Any] = {
        "verdict": decision.verdict,
        "verdict_reason": decision.verdict_reason,
        "requirements": [
            {
                "requirement": r.requirement,
                "type": r.type,
                "importance": r.importance,
                "status": r.status,
                "posting_quote": r.posting_quote,
            }
            for r in decision.requirements_table
        ],
        "skill_counts": {
            "required_evidenced": decision.skill_counts.required_evidenced,
            "required_total": decision.skill_counts.required_total,
            "preferred_evidenced": decision.skill_counts.preferred_evidenced,
            "preferred_total": decision.skill_counts.preferred_total,
        },
        "summary": summary,
        "highlights": [h.model_dump() for h in highlights],
    }

    fit_check_id = uuid.uuid4()
    fit_check = FitCheck(
        id=fit_check_id,
        job_id=job.id if job is not None else None,
        posting_hash=posting_hash,
        resume_hash=resume_hash,
        result=posting_side_result,
        evidence_valid=evidence_valid,
        model=settings.LLM_MODEL,
        prompt_version="fit.profile.v1+fit.reqs.v1+fit.summary.v1",
        latency_ms=latency_ms,
    )
    db.add(fit_check)
    db.commit()

    return FitCheckResponse(
        id=str(fit_check.id),
        verdict=decision.verdict,
        requirements_table=decision.requirements_table,
        skill_evidence={
            "counts": decision.skill_counts.model_dump(),
            "skills": [s.model_dump() for s in decision.skills],
        },
        highlights=highlights,
        dropped_claims=profile.dropped_claims,
        evidence_valid=evidence_valid,
        summary=summary,
        latency_ms=latency_ms,
        similar=[
            {
                "job_id": h.job_id,
                "title": h.title,
                "company": h.company,
                "city": h.city,
                "is_remote": h.is_remote,
                "employment_type": h.employment_type,
                "posted_at": h.posted_at.isoformat() if h.posted_at else None,
                "score": h.score,
                "rank": h.rank,
                "eligibility_stated": h.eligibility_stated,
            }
            for h in similar_hits
        ],
    )


@router.get("/fit/{id}")
def get_fit_check(
    id: str,
    db: DbSession = Depends(get_db),
) -> dict[str, Any]:
    """Returns the stored posting-side result only (no candidate facts)."""
    try:
        fit_uuid = uuid.UUID(id)
    except (ValueError, TypeError):
        raise HTTPException(status_code=404, detail="Fit check not found.") from None

    fit_check = db.get(FitCheck, fit_uuid)
    if fit_check is None:
        raise HTTPException(status_code=404, detail="Fit check not found.")

    return {
        "id": str(fit_check.id),
        "created_at": fit_check.created_at.isoformat(),
        "job_id": fit_check.job_id,
        "posting_hash": fit_check.posting_hash,
        "resume_hash": fit_check.resume_hash,
        "result": fit_check.result,
        "evidence_valid": fit_check.evidence_valid,
        "latency_ms": fit_check.latency_ms,
    }


@router.get("/samples")
def get_samples() -> dict[str, str]:
    """Returns one sample posting and one FICTIONAL sample resume from tests/fixtures."""
    fixtures_dir = Path(__file__).resolve().parent.parent.parent / "tests" / "fixtures"
    posting_path = fixtures_dir / "sample_posting.txt"
    resume_path = fixtures_dir / "sample_resume.txt"

    posting_text = posting_path.read_text(encoding="utf-8")
    resume_text = resume_path.read_text(encoding="utf-8")

    return {
        "posting": posting_text,
        "resume": resume_text,
    }


MAX_RESUME_UPLOAD_BYTES = 5 * 1024 * 1024  # 5 MB


@router.post("/fit/extract-resume")
async def extract_resume_file(file: UploadFile) -> dict[str, Any]:
    """Extracts plain text from an uploaded PDF, DOCX, TXT, or MD resume in memory only."""
    filename = file.filename or "resume"
    ext = Path(filename).suffix.lower()
    if ext not in {".pdf", ".docx", ".txt", ".md"}:
        raise HTTPException(
            status_code=422,
            detail="Unsupported file type. Please upload a .pdf, .docx, .txt, or .md file.",
        )

    raw_bytes = await file.read()
    if len(raw_bytes) > MAX_RESUME_UPLOAD_BYTES:
        raise HTTPException(status_code=422, detail="File too large (max 5 MB).")

    extracted = ""
    if ext == ".pdf":
        reader = PdfReader(io.BytesIO(raw_bytes))
        extracted = "\n".join(page.extract_text() or "" for page in reader.pages)
    elif ext == ".docx":
        doc = Document(io.BytesIO(raw_bytes))
        parts: list[str] = [p.text for p in doc.paragraphs if p.text.strip()]
        for table in doc.tables:
            for row in table.rows:
                row_text = " | ".join(cell.text.strip() for cell in row.cells if cell.text.strip())
                if row_text:
                    parts.append(row_text)
        extracted = "\n".join(parts)
    else:
        extracted = raw_bytes.decode("utf-8", errors="replace")

    cleaned = "\n".join(line.rstrip() for line in extracted.splitlines()).strip()
    if len(cleaned) < 50:
        raise HTTPException(
            status_code=422,
            detail="Could not extract enough text from file (minimum 50 characters).",
        )
    if len(cleaned) > 50000:
        cleaned = cleaned[:50000]

    return {
        "text": cleaned,
        "filename": filename,
        "char_count": len(cleaned),
    }
