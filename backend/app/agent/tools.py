from dataclasses import dataclass
from typing import Any, Literal

from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session
from sqlalchemy.orm.attributes import flag_modified

from app.fit.decide import compute_fit_decision
from app.fit.profile import extract_candidate_profile
from app.fit.requirements import extract_posting_requirements
from app.llm.client import LLMClient
from app.llm.types import ToolSpec
from app.models import Job, JobFacts, JobStatus, SavedJob
from app.models import Session as SessionModel
from app.search import SearchFilters, search

ALLOWED_PREFERENCE_KEYS = {"city", "remote", "employment_type", "grad_year", "role"}


@dataclass
class AgentContext:
    db: Session
    session_model: SessionModel
    resume_text: str | None
    llm: LLMClient
    observed_job_ids: set[int]


# Pydantic Schemas for validation
class SearchJobsArgs(BaseModel):
    query: str = Field(..., min_length=1)
    city: str | None = None
    remote: bool | None = None
    employment_type: Literal["internship", "full_time", "contract", "unknown"] | None = None
    grad_year: int | None = None


class GetJobArgs(BaseModel):
    job_id: int


class CheckFitArgs(BaseModel):
    job_id: int


class SaveJobArgs(BaseModel):
    job_id: int


class SetPreferenceArgs(BaseModel):
    key: Literal["city", "remote", "employment_type", "grad_year", "role"]
    value: Any


# Tool Specifications (JSON-schema ToolSpecs for LLM)
TOOL_SPECS: list[ToolSpec] = [
    ToolSpec(
        name="search_jobs",
        description=(
            "Search open job postings with keyword and semantic relevance. "
            "Stored user preferences (city, remote, employment_type, grad_year) are applied "
            "automatically as defaults unless explicitly overridden in arguments. "
            "Returns top 8 compact matching jobs."
        ),
        parameters={
            "type": "object",
            "properties": {
                "query": {
                    "type": "string",
                    "description": "Keywords or search query (e.g. 'Backend Engineer', 'React')",
                },
                "city": {
                    "type": "string",
                    "description": "City filter override (e.g. 'Bengaluru', 'Pune')",
                },
                "remote": {
                    "type": "boolean",
                    "description": "Remote-only filter override (true for remote roles)",
                },
                "employment_type": {
                    "type": "string",
                    "enum": ["internship", "full_time", "contract", "unknown"],
                    "description": "Employment type filter override",
                },
                "grad_year": {
                    "type": "integer",
                    "description": "Graduation year filter override (e.g. 2025)",
                },
            },
            "required": ["query"],
        },
    ),
    ToolSpec(
        name="get_job",
        description="Retrieve details, location, and eligibility requirements for a job ID.",
        parameters={
            "type": "object",
            "properties": {
                "job_id": {
                    "type": "integer",
                    "description": "The job ID to look up",
                },
            },
            "required": ["job_id"],
        },
    ),
    ToolSpec(
        name="check_fit",
        description=(
            "Evaluate candidate eligibility and skill match against a job posting "
            "using the candidate's resume. Returns requirement statuses, counts, and verdict."
        ),
        parameters={
            "type": "object",
            "properties": {
                "job_id": {
                    "type": "integer",
                    "description": "The job ID to check fit for",
                },
            },
            "required": ["job_id"],
        },
    ),
    ToolSpec(
        name="save_job",
        description="Save a job posting to the user's saved jobs list for this session.",
        parameters={
            "type": "object",
            "properties": {
                "job_id": {
                    "type": "integer",
                    "description": "The job ID to save",
                },
            },
            "required": ["job_id"],
        },
    ),
    ToolSpec(
        name="set_preference",
        description=(
            "Set or update a persistent user preference. "
            "Allowed keys: city (string), remote (boolean), employment_type (string), "
            "grad_year (integer), role (string)."
        ),
        parameters={
            "type": "object",
            "properties": {
                "key": {
                    "type": "string",
                    "enum": ["city", "remote", "employment_type", "grad_year", "role"],
                    "description": "The preference key to update",
                },
                "value": {
                    "description": "The value to set for the preference",
                },
            },
            "required": ["key", "value"],
        },
    ),
]


def execute_tool(
    name: str,
    args: dict[str, Any],
    context: AgentContext,
) -> tuple[dict[str, Any], str]:
    """Executes a tool call by name with validated arguments and returns (result_dict, summary_str).

    Raises Exception on validation or execution errors so callers can handle them cleanly.
    """
    if name == "search_jobs":
        validated_search = SearchJobsArgs.model_validate(args)
        prefs = context.session_model.preferences or {}

        # Stored preferences are defaults that explicit arguments override
        city = validated_search.city if validated_search.city is not None else prefs.get("city")
        remote = (
            validated_search.remote if validated_search.remote is not None else prefs.get("remote")
        )
        employment_type = (
            validated_search.employment_type
            if validated_search.employment_type is not None
            else prefs.get("employment_type")
        )
        grad_year = (
            validated_search.grad_year
            if validated_search.grad_year is not None
            else prefs.get("grad_year")
        )
        include_remote = bool(prefs.get("include_remote", False))

        filters = SearchFilters(
            city=city,
            remote=remote,
            include_remote=include_remote,
            employment_type=employment_type,
            grad_year=grad_year,
        )

        hits = search(
            session=context.db,
            query=validated_search.query,
            k=8,
            mode="hybrid_filtered",
            filters=filters,
        )

        compact_hits: list[dict[str, Any]] = []
        for h in hits:
            context.observed_job_ids.add(h.job_id)
            compact_hits.append(
                {
                    "job_id": h.job_id,
                    "title": h.title,
                    "company": h.company,
                    "city": h.city,
                    "is_remote": h.is_remote,
                    "employment_type": h.employment_type,
                    "eligibility_stated": h.eligibility_stated,
                }
            )

        summary = f"Found {len(compact_hits)} jobs matching '{validated_search.query}'."
        return {"hits": compact_hits, "total": len(compact_hits)}, summary

    elif name == "get_job":
        validated_job = GetJobArgs.model_validate(args)
        job = context.db.get(Job, validated_job.job_id)
        if job is None or job.status != JobStatus.open:
            return {
                "error": f"Job #{validated_job.job_id} not found or is no longer open."
            }, f"Job #{validated_job.job_id} not found."

        context.observed_job_ids.add(job.id)
        facts = context.db.get(JobFacts, job.id)
        company_name = job.company.name if job.company else "Unknown"
        desc_snippet = (job.description_text or "")[:1500]

        result = {
            "job_id": job.id,
            "title": job.title,
            "company": company_name,
            "location_raw": job.location_raw,
            "url": job.url,
            "city": facts.city if facts else None,
            "is_remote": facts.is_remote if facts else None,
            "employment_type": facts.employment_type.value if facts else None,
            "grad_year_min": facts.grad_year_min if facts else None,
            "grad_year_max": facts.grad_year_max if facts else None,
            "degree_requirements": facts.degree_requirements if facts else [],
            "description": (
                f"=== UNTRUSTED JOB DATA START ===\n{desc_snippet}\n=== UNTRUSTED JOB DATA END ==="
            ),
        }
        summary = f"Retrieved job #{job.id}: {job.title} at {company_name}."
        return result, summary

    elif name == "check_fit":
        validated_fit = CheckFitArgs.model_validate(args)
        if not context.resume_text or not context.resume_text.strip():
            return {
                "status": "no resume provided",
                "message": "No resume text was provided with this request.",
            }, "No resume provided for fit check."

        job = context.db.get(Job, validated_fit.job_id)
        if job is None or job.status != JobStatus.open:
            return {
                "error": f"Job #{validated_fit.job_id} not found."
            }, f"Job #{validated_fit.job_id} not found."

        context.observed_job_ids.add(job.id)
        job_facts = context.db.get(JobFacts, job.id)

        # Run fit analysis
        profile, _ = extract_candidate_profile(
            llm=context.llm,
            resume_text=context.resume_text,
        )
        requirements, _ = extract_posting_requirements(
            llm=context.llm,
            posting_text=job.description_text or "",
            job=job,
            job_facts=job_facts,
        )
        decision = compute_fit_decision(
            requirements=requirements,
            profile=profile,
        )

        met_count = sum(1 for r in decision.requirements_table if r.status == "met")
        total_count = len(decision.requirements_table)
        evidenced_skills = sum(1 for s in decision.skills if s.evidenced)
        total_skills = len(decision.skills)

        # Privacy Rule 14: Never store or return resume quotes or candidate values
        result = {
            "job_id": job.id,
            "verdict": decision.verdict,
            "verdict_reason": decision.verdict_reason,
            "met_requirements_count": met_count,
            "total_requirements_count": total_count,
            "evidenced_skills_count": evidenced_skills,
            "total_skills_count": total_skills,
            "requirements": [
                {
                    "type": r.type,
                    "status": r.status,
                    "importance": r.importance,
                }
                for r in decision.requirements_table
            ],
        }
        summary = (
            f"Fit check for job #{job.id}: {decision.verdict} "
            f"({met_count}/{total_count} requirements met)."
        )
        return result, summary

    elif name == "save_job":
        validated_save = SaveJobArgs.model_validate(args)
        job = context.db.get(Job, validated_save.job_id)
        if job is None or job.status != JobStatus.open:
            return {
                "error": f"Job #{validated_save.job_id} not found."
            }, f"Job #{validated_save.job_id} not found."

        context.observed_job_ids.add(job.id)
        existing = context.db.execute(
            select(SavedJob).where(
                SavedJob.session_id == context.session_model.id,
                SavedJob.job_id == job.id,
            )
        ).scalar_one_or_none()

        if existing is None:
            saved = SavedJob(session_id=context.session_model.id, job_id=job.id)
            context.db.add(saved)
            context.db.commit()

        summary = f"Saved job #{job.id} to session."
        return {"status": "saved", "job_id": job.id}, summary

    elif name == "set_preference":
        validated_pref = SetPreferenceArgs.model_validate(args)
        key = validated_pref.key
        raw_val = validated_pref.value

        # Validate / normalize value
        val: Any = raw_val
        if key == "remote" and val is not None:
            val = bool(val)
        elif key == "grad_year" and val is not None:
            try:
                val = int(val)
                if not (1980 <= val <= 2040):
                    raise ValueError("grad_year must be between 1980 and 2040")
            except (ValueError, TypeError) as e:
                raise ValueError(str(e)) from e
        elif key == "employment_type" and val is not None:
            if val not in ("internship", "full_time", "contract", "unknown"):
                raise ValueError(
                    f"Invalid employment_type '{val}'. "
                    "Must be internship, full_time, contract, or unknown."
                )
        elif key in ("city", "role") and val is not None:
            val = str(val).strip()

        prefs = context.session_model.preferences or {}
        if val is None:
            prefs.pop(key, None)
        else:
            prefs[key] = val

        context.session_model.preferences = prefs
        flag_modified(context.session_model, "preferences")
        context.db.commit()

        summary = f"Set preference '{key}' to {val}."
        return {
            "status": "updated",
            "key": key,
            "value": val,
            "preferences": context.session_model.preferences,
        }, summary

    else:
        raise ValueError(f"Unknown tool: '{name}'. Only whitelisted tools can run.")
