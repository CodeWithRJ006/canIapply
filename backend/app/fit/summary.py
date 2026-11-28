import re

from app.fit.prompts import FIT_SUMMARY_PROMPT_VERSION, make_fit_summary_prompt
from app.fit.schema import DecisionResult, VerifiedCandidateProfile
from app.llm.client import LLMClient


def build_fallback_summary(decision: DecisionResult) -> str:
    verdict_cap = decision.verdict.replace("_", " ").capitalize()
    counts = decision.skill_counts
    if counts.required_total > 0 or counts.preferred_total > 0:
        return (
            f"Verdict: {verdict_cap}. Evidenced {counts.required_evidenced}/"
            f"{counts.required_total} required skills and "
            f"{counts.preferred_evidenced}/{counts.preferred_total} preferred skills."
        )
    return f"Verdict: {verdict_cap}."


def generate_safe_summary(
    llm: LLMClient,
    decision: DecisionResult,
    profile: VerifiedCandidateProfile,
) -> str:
    """Generates an LLM summary (<= 280 chars, cache=False) and validates it in code.

    Rejects and falls back to deterministic template if it:
    - Contains any number not present in computed facts
    - Contradicts the verdict word
    - Exceeds 280 characters
    - Fails to generate
    """
    verdict = decision.verdict
    counts = decision.skill_counts

    eligibility_details = ", ".join(
        f"{r.requirement}: {r.status}" for r in decision.requirements_table
    ) or (decision.verdict_reason or "None")

    skills_summary = (
        f"{counts.required_evidenced}/{counts.required_total} required skills, "
        f"{counts.preferred_evidenced}/{counts.preferred_total} preferred skills"
    )

    prompt = make_fit_summary_prompt(
        verdict=verdict,
        eligibility_details=eligibility_details,
        skills_summary=skills_summary,
    )

    # Allowed numbers: only numbers explicitly present in computed results
    allowed_numbers: set[str] = {
        str(counts.required_evidenced),
        str(counts.required_total),
        str(counts.preferred_evidenced),
        str(counts.preferred_total),
    }
    if profile.grad_year is not None:
        allowed_numbers.add(str(profile.grad_year))
    for r in decision.requirements_table:
        for num in re.findall(r"\b\d+\b", r.requirement):
            allowed_numbers.add(num)

    fallback = build_fallback_summary(decision)

    try:
        raw_summary = llm.complete_text(
            prompt=prompt,
            prompt_version=FIT_SUMMARY_PROMPT_VERSION,
            cache=False,
        ).strip()
    except Exception:
        return fallback

    # Check length
    if len(raw_summary) > 280 or not raw_summary:
        return fallback

    # Check for hallucinated / uncomputed numbers
    numbers_in_summary = set(re.findall(r"\b\d+\b", raw_summary))
    if not numbers_in_summary.issubset(allowed_numbers):
        return fallback

    # Check verdict contradiction
    lower_summary = raw_summary.lower()
    if verdict == "not_eligible":
        if "eligible" in lower_summary and not any(
            neg in lower_summary
            for neg in ("not eligible", "not_eligible", "ineligible", "non-eligible")
        ):
            return fallback
    elif verdict == "eligible":
        if any(
            neg in lower_summary
            for neg in ("not eligible", "ineligible", "not_eligible", "unclear")
        ):
            return fallback
    elif verdict == "unclear":
        if (
            "is eligible" in lower_summary
            or "is not eligible" in lower_summary
            or "ineligible" in lower_summary
        ) and "unclear" not in lower_summary:
            return fallback

    return raw_summary
