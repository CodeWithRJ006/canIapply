from app.evidence import find_quote_offsets
from app.extract.pipeline import CITY_ALIAS_MAP
from app.fit.prompts import FIT_PROFILE_PROMPT_VERSION, make_candidate_profile_prompt
from app.fit.schema import CandidateProfileOut, VerifiedCandidateProfile
from app.llm.client import LLMClient


def normalize_candidate_city(city_raw: str | None) -> str | None:
    if not city_raw:
        return None
    city_norm = city_raw.strip().lower()
    return CITY_ALIAS_MAP.get(city_norm, city_raw.strip())


def extract_candidate_profile(
    llm: LLMClient,
    resume_text: str,
) -> tuple[VerifiedCandidateProfile, bool]:
    """Extracts candidate profile via LLM (cache=False) and verifies all quotes in code."""
    prompt = make_candidate_profile_prompt(resume_text)

    # Rule 14: calls containing resume text MUST be cache=False
    raw_profile = llm.complete_structured(
        prompt=prompt,
        schema=CandidateProfileOut,
        prompt_version=FIT_PROFILE_PROMPT_VERSION,
        cache=False,
    )

    dropped_claims: list[str] = []

    # 1. Grad year
    verified_grad_year: int | None = None
    if raw_profile.grad_year.value is not None:
        quote = raw_profile.grad_year.resume_quote or ""
        ok, _, _ = find_quote_offsets(resume_text, quote)
        if ok:
            verified_grad_year = raw_profile.grad_year.value
        else:
            dropped_claims.append("grad_year")

    # 2. Degree
    verified_degree: str | None = None
    if raw_profile.degree.value is not None:
        quote = raw_profile.degree.resume_quote or ""
        ok, _, _ = find_quote_offsets(resume_text, quote)
        if ok:
            verified_degree = raw_profile.degree.value
        else:
            dropped_claims.append("degree")

    # 3. City
    verified_city: str | None = None
    if raw_profile.city.value is not None:
        quote = raw_profile.city.resume_quote or ""
        ok, _, _ = find_quote_offsets(resume_text, quote)
        if ok:
            verified_city = normalize_candidate_city(raw_profile.city.value)
        else:
            dropped_claims.append("city")

    # 4. Skills
    verified_skills: list[str] = []
    for skill in raw_profile.skills:
        quote = skill.resume_quote or ""
        ok, _, _ = find_quote_offsets(resume_text, quote)
        if ok:
            verified_skills.append(skill.name)
        else:
            dropped_claims.append(f"skill:{skill.name}")

    evidence_valid = len(dropped_claims) == 0

    profile = VerifiedCandidateProfile(
        grad_year=verified_grad_year,
        degree=verified_degree,
        city=verified_city,
        skills=verified_skills,
        dropped_claims=dropped_claims,
    )
    return profile, evidence_valid
