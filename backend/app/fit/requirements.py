from app.evidence import find_quote_offsets
from app.fit.prompts import FIT_REQS_PROMPT_VERSION, make_posting_requirements_prompt
from app.fit.schema import HighlightItem, PostingRequirementItem, PostingRequirementsOut
from app.llm.client import LLMClient
from app.models import Job, JobFacts


def extract_posting_requirements(
    llm: LLMClient,
    posting_text: str,
    job: Job | None = None,
    job_facts: JobFacts | None = None,
) -> tuple[list[PostingRequirementItem], list[HighlightItem]]:
    """Extracts and verifies posting requirements.

    If job/job_facts is provided, hard requirements come from job_facts,
    while skills and experience come from the LLM.
    """
    raw_reqs: list[PostingRequirementItem] = []

    if job_facts is not None and job is not None:
        # Hard requirements come from job_facts
        evidence = job_facts.evidence or {}

        if job_facts.city:
            quote = evidence.get("city") or job_facts.city
            raw_reqs.append(
                PostingRequirementItem(
                    type="location",
                    value=job_facts.city,
                    importance="required",
                    posting_quote=quote,
                )
            )

        if job_facts.is_remote is not None:
            quote = evidence.get("is_remote") or ("remote" if job_facts.is_remote else "in-office")
            raw_reqs.append(
                PostingRequirementItem(
                    type="remote",
                    value=str(job_facts.is_remote).lower(),
                    importance="required",
                    posting_quote=quote,
                )
            )

        if job_facts.grad_year_min or job_facts.grad_year_max:
            quote = evidence.get("grad_year") or ""
            if job_facts.grad_year_min and job_facts.grad_year_max:
                val = f"{job_facts.grad_year_min}-{job_facts.grad_year_max}"
            else:
                val = str(job_facts.grad_year_min or job_facts.grad_year_max)
            raw_reqs.append(
                PostingRequirementItem(
                    type="grad_year",
                    value=val,
                    importance="required",
                    posting_quote=quote,
                )
            )

        for deg in job_facts.degree_requirements or []:
            quote = evidence.get("degree") or deg
            raw_reqs.append(
                PostingRequirementItem(
                    type="degree",
                    value=deg,
                    importance="required",
                    posting_quote=quote,
                )
            )

        if job_facts.employment_type and job_facts.employment_type.value != "unknown":
            quote = evidence.get("employment_type") or job_facts.employment_type.value
            raw_reqs.append(
                PostingRequirementItem(
                    type="employment_type",
                    value=job_facts.employment_type.value,
                    importance="required",
                    posting_quote=quote,
                )
            )

        # Extract skills and experience from LLM
        prompt = make_posting_requirements_prompt(posting_text)
        llm_out = llm.complete_structured(
            prompt=prompt,
            schema=PostingRequirementsOut,
            prompt_version=FIT_REQS_PROMPT_VERSION,
            cache=True,
        )
        for req in llm_out.requirements:
            if req.type in ("skill", "experience"):
                raw_reqs.append(req)
    else:
        # All requirements come from LLM parsing posting_text
        prompt = make_posting_requirements_prompt(posting_text)
        llm_out = llm.complete_structured(
            prompt=prompt,
            schema=PostingRequirementsOut,
            prompt_version=FIT_REQS_PROMPT_VERSION,
            cache=True,
        )
        raw_reqs = llm_out.requirements

    # Verify all quotes against the posting text (and location_raw if available)
    verified_reqs: list[PostingRequirementItem] = []
    highlights: list[HighlightItem] = []

    location_raw = job.location_raw if job is not None else ""

    for req in raw_reqs:
        quote = req.posting_quote.strip()
        if not quote:
            continue

        ok, start, end = find_quote_offsets(posting_text, quote)
        if ok:
            verified_reqs.append(req)
            highlights.append(HighlightItem(start=start, end=end, quote=quote, type=req.type))
        elif location_raw:
            ok_loc, start_loc, end_loc = find_quote_offsets(location_raw, quote)
            if ok_loc:
                verified_reqs.append(req)
                highlights.append(
                    HighlightItem(
                        start=start_loc,
                        end=end_loc,
                        quote=quote,
                        type=req.type,
                    )
                )
        # Unverifiable items are dropped and flagged, never shown (Rule 6)

    return verified_reqs, highlights
